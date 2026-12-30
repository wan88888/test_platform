# -*- coding: utf-8 -*-
"""APP测试执行管理视图"""
from apps.governance.access import mark, project_ids, scoped
from apps.governance.policy import ProjectAccessMixin
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.filters import SearchFilter
from django.conf import settings
from django.db.models import F, Q
from django_filters.rest_framework import DjangoFilterBackend
from django.utils import timezone
from django.http import FileResponse, Http404
from rest_framework.decorators import api_view
from rest_framework.mixins import DestroyModelMixin
import logging
import os

from ..models import AppTestExecution
from ..serializers import AppTestExecutionSerializer
from ..tasks import send_execution_update
from .test_case_views import AppPagination

logger = logging.getLogger(__name__)


def _websocket_available(request):
    # Django 将 ASGI scope 保存在 request.scope，WSGI 请求没有该属性。
    if not getattr(request, 'scope', {}).get('testhub.app_websocket'):
        return False
    try:
        from channels.layers import get_channel_layer

        if get_channel_layer() is None:
            return False
        layer = settings.CHANNEL_LAYERS['default']
        if layer['BACKEND'].startswith('channels_redis.'):
            # 创建通道层时不会连接 Redis，短超时探测失败时让页面使用轮询。
            from redis import Redis

            for url in layer['CONFIG']['hosts']:
                with Redis.from_url(url, socket_connect_timeout=0.4, socket_timeout=0.4) as redis:
                    if not redis.ping():
                        return False
        return True
    except Exception:
        logger.warning('APP WebSocket 通道检查失败，将使用轮询')
        return False


class AppTestExecutionViewSet(ProjectAccessMixin, DestroyModelMixin, viewsets.ReadOnlyModelViewSet):
    """APP测试执行记录 ViewSet"""
    queryset = AppTestExecution.objects.all()
    serializer_class = AppTestExecutionSerializer
    permission_classes = [IsAuthenticated]
    filter_backends = [DjangoFilterBackend, SearchFilter]
    filterset_fields = ['id', 'status', 'test_case']
    search_fields = ['test_case__name', 'user__username', 'device__name', 'device__device_id']
    pagination_class = AppPagination
    
    def base_queryset(self):
        queryset = super().base_queryset().select_related('test_case', 'device', 'user')
        device_id = self.request.query_params.get('device')
        if device_id:
            if not device_id.isdecimal() or len(device_id) > 18:
                return queryset.none()
            queryset = queryset.filter(device_id=int(device_id))
        if device_id or self.request.query_params.get('search'):
            queryset = queryset.filter(Q(device=None) | Q(device__project_id=F('test_case__project_id')))

        # 支持 test_suite__isnull 过滤，用于区分单独执行和套件执行
        suite_isnull = self.request.query_params.get('test_suite__isnull')
        if suite_isnull is not None:
            queryset = queryset.filter(test_suite__isnull=(suite_isnull.lower() in ('true', '1')))

        # 支持按项目间接过滤（通过 test_case.project）
        project_id = self.request.query_params.get('project')
        if project_id:
            queryset = queryset.filter(Q(test_case__project_id=project_id) |
                                       Q(test_case=None, test_suite__project_id=project_id))

        search_value = (self.request.query_params.get('search') or '').strip()
        if not search_value:
            return queryset
        return queryset.filter(
            Q(test_case__name__icontains=search_value) |
            Q(device__name__icontains=search_value) |
            Q(device__device_id__icontains=search_value) |
            Q(user__username__icontains=search_value)
        )
    
    @action(detail=False, methods=['get'])
    def ws_status(self, request):
        """检查 WebSocket 是否可用"""
        return Response({'websocket': _websocket_available(request)})

    @action(detail=True, methods=['post'])
    def stop(self, request, pk=None):
        """停止执行"""
        execution = self.get_object()
        
        if execution.status not in ['pending', 'running']:
            return Response({
                'success': False,
                'message': '只能停止待执行或执行中的任务'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            # 停止 Celery 任务
            if execution.task_id:
                from celery import current_app
                current_app.control.revoke(execution.task_id, terminate=True, signal='SIGTERM')
                logger.info(f"Celery任务已终止: task_id={execution.task_id}")
            
            execution.status = 'stopped'
            execution.finished_at = timezone.now()
            if execution.started_at:
                execution.duration = (execution.finished_at - execution.started_at).total_seconds()
            execution.save()
            send_execution_update(
                execution.id,
                status='stopped',
                progress=execution.progress,
                message='任务已停止',
                report_path=execution.report_path,
                finished_at=execution.finished_at
            )
            
            return Response({
                'success': True,
                'message': '任务已停止'
            })
        except Exception as e:
            logger.error(f"停止任务失败: {str(e)}")
            return Response({
                'success': False,
                'message': f'停止任务失败: {str(e)}'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@api_view(['GET'])
def serve_report_file(request, execution_id, file_path=''):
    """提供 Allure 报告文件访问"""
    try:
        rows = scoped(AppTestExecution.objects.filter(id=execution_id), request.user)
        execution = rows.get()
        mark(request, 'app', project_ids(rows))
        if not execution.report_path:
            raise Http404("报告路径不存在")

        if not file_path:
            file_path = 'index.html'

        report_dir = execution.report_path
        full_path = os.path.join(report_dir, file_path)

        report_dir_abs = os.path.realpath(report_dir)
        full_path_abs = os.path.realpath(full_path)
        if os.path.commonpath([full_path_abs, report_dir_abs]) != report_dir_abs:
            raise Http404("无效的文件路径")

        if not os.path.exists(full_path_abs) or not os.path.isfile(full_path_abs):
            raise Http404("文件不存在")

        response = FileResponse(open(full_path_abs, 'rb'), content_type=_get_content_type(file_path))
        response['Cache-Control'] = 'private, no-store'
        return response
    except AppTestExecution.DoesNotExist:
        raise Http404("执行记录不存在")


def _get_content_type(file_path):
    ext = os.path.splitext(file_path)[1].lower()
    content_types = {
        '.html': 'text/html',
        '.js': 'application/javascript',
        '.css': 'text/css',
        '.json': 'application/json',
        '.png': 'image/png',
        '.jpg': 'image/jpeg',
        '.jpeg': 'image/jpeg',
        '.gif': 'image/gif',
        '.svg': 'image/svg+xml',
        '.ico': 'image/x-icon',
        '.woff': 'font/woff',
        '.woff2': 'font/woff2',
        '.ttf': 'font/ttf',
        '.eot': 'application/vnd.ms-fontobject',
        '.txt': 'text/plain',
    }
    return content_types.get(ext, 'application/octet-stream')
