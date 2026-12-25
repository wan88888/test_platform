"""Project boundaries for scheduled APP runs, including older unassigned tasks."""
from apps.governance.access import allowed
from django.db.models import F, Q
from rest_framework.exceptions import ValidationError

from .models import AppProject, AppScheduledTask, AppTestSuiteCase


def task_projects(user):
    return allowed(user, 'app')


class ProjectResourceScope:
    """Case and suite pickers use the same scope as the task that references them."""

    def get_queryset(self):
        user = self.request.user
        return super().get_queryset().filter(
            Q(project__in=task_projects(user)) | Q(project=None, created_by=user)
        )

    def get_serializer(self, *args, **kwargs):
        serializer = super().get_serializer(*args, **kwargs)
        if 'data' in kwargs:
            serializer.fields['project'].queryset = task_projects(self.request.user)
        return serializer


def validate_case_ids(case_ids, project, user):
    from .models import AppTestCase
    permitted = AppTestCase.objects.filter(project=project)
    if project is None:
        permitted = permitted.filter(created_by=user)
    if not isinstance(case_ids, list) or any(type(pk) is not int for pk in case_ids):
        raise ValidationError({'test_case_ids': '请选择有效的用例'})
    if permitted.filter(pk__in=case_ids).count() != len(set(case_ids)):
        raise ValidationError({'test_case_ids': '用例不在套件的项目范围内'})


def visible_tasks(user):
    projects = task_projects(user)
    tasks = AppScheduledTask.objects.filter(
        Q(project__in=projects) | Q(project=None, created_by=user)
    )
    # Legacy tasks without a project are private; also check their linked resources.
    for field in ('test_case', 'test_suite'):
        resource_scope = (
            Q(**{field: None})
            | Q(**{f'{field}__project': F('project')})
            | Q(project=None, **{f'{field}__project': None, f'{field}__created_by': user})
        )
        tasks = tasks.filter(resource_scope)
    return tasks


def valid_suite_cases(suite, user):
    if suite is None:
        return True
    links = AppTestSuiteCase.objects.filter(test_suite=suite)
    allowed = Q(test_case__project_id=suite.project_id)
    if suite.project_id is None:
        allowed &= Q(test_case__created_by=user)
    return not links.exclude(allowed).exists()


def case_elements(project_id, creator_id):
    from .models import AppElement
    rows = AppElement.objects.filter(is_active=True, project_id=project_id)
    if project_id is not None:
        return rows
    return rows.filter(created_by_id=creator_id) if creator_id else rows.none()


def element_references(flow):
    if isinstance(flow, dict):
        if flow.get('element_id'):
            yield flow['element_id']
        flow = flow.values()
    elif not isinstance(flow, list):
        return
    for child in flow:
        yield from element_references(child)
