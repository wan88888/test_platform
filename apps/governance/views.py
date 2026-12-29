from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response

from .access import (ABILITIES, ASSIGNABLE, PROJECTS, allowed, mark, memberships,
                     project_model, require, role_map)
from .ledger import IntegrityError
from .models import AuditEvent, MemberRole


@api_view(['GET'])
def access(request):
    result = []
    for module in PROJECTS:
        roles = role_map(module, request.user)
        for pk, name in project_model(module).objects.filter(pk__in=roles).values_list('pk', 'name'):
            role = roles[pk]
            result.append(dict(module=module, id=pk, name=name, role=role,
                               permissions=ABILITIES.get(role, ())))
    return Response({'projects': result, 'system_admin': request.user.is_superuser})


@api_view(['GET', 'POST', 'PATCH', 'DELETE'])
@transaction.atomic
def members(request, module, pk):
    if module not in PROJECTS or not 0 < pk < 2**63:
        raise ValidationError('无效项目类型')
    # Keep DISTINCT and the membership join out of PostgreSQL's FOR UPDATE.
    visible = allowed(request.user, module)
    projects = project_model(module).objects.filter(pk__in=visible)
    project = get_object_or_404(projects.select_for_update(), pk=pk)
    require(request, module, {pk}, 'manage')
    rows, field = memberships(module)
    rows = rows.filter(**{field: pk}).exclude(user_id=project.owner_id).select_related('user')
    overrides = dict(MemberRole.objects.filter(module=module, project_id=pk).values_list('membership_id', 'role'))

    def role_of(row):
        return row.role if module == 'projects' else overrides.get(row.pk, 'tester')

    if request.method != 'GET':
        role = request.data.get('role')
        uid = request.data.get('user_id')
        if type(uid) is not int or uid == project.owner_id or not 0 < uid < 2**63:
            raise ValidationError('成员编号无效')
        if request.method == 'DELETE':
            row = get_object_or_404(rows.select_for_update(), user_id=uid)
            mark(request, module, {pk}, user_id=uid, previous_role=role_of(row))
            MemberRole.objects.filter(module=module, membership_id=row.pk, project_id=pk).delete()
            project.members.remove(uid)
            return Response(status=204)
        if role not in ASSIGNABLE:
            raise ValidationError('请选择有效的成员与角色，负责人不可变更')
        if request.method == 'POST':
            user = get_object_or_404(get_user_model(), pk=uid, is_active=True)
            if rows.filter(user=user).exists():
                raise ValidationError('该用户已是项目成员')
            project.members.add(user)
        row = get_object_or_404(rows.select_for_update(), user_id=uid)
        previous = role_of(row) if request.method == 'PATCH' else None
        mark(request, module, {pk}, user_id=uid, previous_role=previous, role=role)
        if module == 'projects':
            row.role = role
            row.save(update_fields=['role'])
        else:
            MemberRole.objects.update_or_create(module=module, membership_id=row.pk,
                                                project_id=pk, user_id=uid, defaults={'role': role})
        return Response({'role': role})

    def item(user, role):
        return dict(user_id=user.pk, username=user.username, name=user.get_display_name(), role=role)
    return Response([item(project.owner, 'owner')] + [item(row.user, role_of(row)) for row in rows])


@api_view(['GET'])
def events(request):
    qs = AuditEvent.objects.all()
    if not request.user.is_superuser:
        visible = Q(pk__in=[])
        for module in PROJECTS:
            visible |= Q(module=module, project_id__in=allowed(request.user, module, 'manage'))
        qs = qs.filter(visible)
    for key in ('module', 'project_id', 'actor_id', 'status', 'action'):
        value = request.query_params.get(key)
        if value:
            if key in ('project_id', 'actor_id', 'status') and (not value.isdecimal() or len(value) > 18):
                raise ValidationError('无效筛选参数')
            qs = qs.filter(**{key: value})
    page = PageNumberPagination()
    page.page_size = 30
    return page.get_paginated_response(page.paginate_queryset(qs.values(), request))


@api_view(['GET'])
def archive_status(request):
    from django.conf import settings
    from .archive import remote_configured, verify

    if not request.user.is_superuser:
        return Response(status=403)
    mode = 'local' if settings.AUDIT_STORE_LOCAL else 'remote' if remote_configured() else 'unconfigured'
    pending = AuditEvent.objects.filter(archived_at=None).count()
    data = {'mode': mode, 'pending': pending}
    if request.query_params.get('verify') == '1':
        if pending:
            data['verification'] = 'pending'
        else:
            try:
                data['count'] = verify()['count']
                data['verification'] = 'passed'
            except IntegrityError:
                data['verification'] = 'mismatch'
            except Exception:
                data['verification'] = 'unavailable'
    return Response(data)
