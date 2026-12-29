from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.governance.access import PROJECTS, allowed


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def user_projects_list(request):
    """下拉框按模块取全部可见项目，仅返回选项所需字段。"""
    module = request.query_params.get('module', 'projects')
    if module not in PROJECTS:
        raise ValidationError({'module': '无效项目类型'})
    fields = ['id', 'name', 'status']
    if module == 'api':
        fields.append('project_type')
    order = 'name' if module == 'projects' else '-created_at'
    projects = allowed(request.user, module).values(*fields).order_by(order, 'id')
    return Response({'results': list(projects)})
