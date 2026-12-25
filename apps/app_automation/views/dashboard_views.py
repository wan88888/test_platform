# -*- coding: utf-8 -*-
"""APP自动化仪表盘视图"""
from ..device_access import inventory
from apps.governance.access import as_ids, scoped
from rest_framework import viewsets, status
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from django.utils import timezone
from datetime import timedelta
import logging

from ..models import (
    AppTestCase,
    AppTestExecution,
)
from ..serializers import AppTestExecutionSerializer

logger = logging.getLogger(__name__)


class AppDashboardViewSet(viewsets.ViewSet):
    """APP自动化测试Dashboard"""
    permission_classes = [IsAuthenticated]
    
    @action(detail=False, methods=['get'])
    def statistics(self, request):
        """获取统计数据"""
        projects = as_ids(request.query_params['project']) if request.query_params.get('project') else None
        try:
            # 设备统计
            devices = inventory(request.user)
            if projects:
                devices = devices.filter(project_id__in=projects)
            total_devices = devices.count()
            online_devices = devices.filter(status='online').count()
            locked_devices = devices.filter(status='locked').count()
            
            # 测试用例统计
            cases = scoped(AppTestCase.objects.all(), request.user)
            
            # 执行统计（最近30天）
            thirty_days_ago = timezone.now() - timedelta(days=30)
            
            visible = scoped(AppTestExecution.objects.all(), request.user)
            if projects:
                cases = cases.filter(project_id__in=projects)
                visible = visible.filter(test_case__project_id__in=projects)
            total_cases = cases.count()
            executions = visible.filter(
                created_at__gte=thirty_days_ago
            )
            
            total_executions = executions.count()
            success_executions = executions.filter(result='passed').count()
            failed_executions = executions.filter(result='failed').count()
            
            pass_rate = round((success_executions / total_executions * 100) if total_executions > 0 else 0, 2)
            
            # 最近执行记录
            recent_executions = visible.select_related('device', 'test_case', 'user').order_by('-created_at')[:10]
            recent_executions_data = AppTestExecutionSerializer(recent_executions, many=True).data
            
            return Response({
                'success': True,
                'data': {
                    'devices': {
                        'total': total_devices,
                        'online': online_devices,
                        'locked': locked_devices,
                        'available': devices.filter(project__isnull=False, status__in=('online', 'available')).count()
                    },
                    'test_cases': {
                        'total': total_cases
                    },
                    'executions': {
                        'total': total_executions,
                        'success': success_executions,
                        'failed': failed_executions,
                        'pass_rate': pass_rate
                    },
                    'recent_executions': recent_executions_data
                }
            })
        except Exception as e:
            logger.error(f"获取统计数据失败: {str(e)}")
            return Response({
                'success': False,
                'message': f'获取统计数据失败: {str(e)}'
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)
