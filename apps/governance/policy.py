"""DRF guard for project resources, including custom actions and raw ID lists."""
from django.apps import apps
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import SAFE_METHODS, IsAuthenticated

from .access import (MULTI, PATHS, PROJECTS, allowed, as_ids, mark, namespace,
                     project_ids, require, scoped)

RUN = {'execute', 'run', 'run_now', 'run_suite', 'batch_run', 'update_status',
       'stop', 'stop_task', 'debug', 'preflight', 'run_adhoc', 'ai_analysis',
       'generate_report', 'generate_allure_report', 'retry', 'submit_review'}
MANAGE = {'share_link', 'revoke_share_link', 'clear_history'}
MANAGED = {'projects.ProjectEnvironment', 'api_testing.Environment', 'api_testing.RequestHistory'}
# Extra identifiers consumed directly by custom actions / nested serializers.
EXTRA = {
    'ui_automation.TestSuite': {'test_case_id': 'TestCase', 'test_script': 'TestScript', 'test_script_id': 'TestScript'},
    'ui_automation.UiScheduledTask': {'test_cases': 'TestCase'},
    'ui_automation.PageObject': {'element': 'Element', 'element_id': 'Element'},
    'ui_automation.TestCase': {'test_case_ids': 'TestCase'},
    'api_testing.TestSuite': {'request_ids': 'ApiRequest'},
    'api_testing.ApiRequest': {'environment_id': 'Environment'},
    'perf_testing.PerfBaseline': {'execution_id': 'PerfExecution'},
    'requirement_analysis.BusinessRequirement': {'requirement_ids': 'BusinessRequirement'},
    'requirement_analysis.GeneratedTestCase': {'test_case_ids': 'GeneratedTestCase'},
    'executions.TestPlan': {'testcases': 'testcases.TestCase'},
    'testcases.TestCase': {'version_ids': 'versions.Version'},
}


def references(model, data):
    """Resolve both ordinary DRF relation fields and explicit *_id inputs."""
    for field in [*model._meta.fields, *model._meta.many_to_many]:
        if not field.is_relation:
            continue
        target = field.related_model
        label = target._meta.label
        if label not in PATHS and label not in MULTI:
            continue
        names = {field.name, field.attname}
        if label in PROJECTS.values() and field.many_to_many:
            names.add('project_ids')
        for key in names:
            if key in data and data[key] not in (None, ''):
                value = data.getlist(key) if hasattr(data, 'getlist') and field.many_to_many else data[key]
                yield key, target, as_ids(value)
    for key, name in EXTRA.get(model._meta.label, {}).items():
        if data.get(key) not in ('', None):
            label = name if '.' in name else model._meta.app_label + '.' + name
            yield key, apps.get_model(label), as_ids(data[key])


def check_links(request, model, data, current, ability):
    module = namespace(model)
    label = model._meta.label
    groups = []
    selected = None
    for key, target, ids in references(model, data):
        if label == 'perf_testing.PerfScenarioStep' and key == 'source_request':
            continue  # Read-only provenance, assigned by import_from_api.
        if namespace(target) != module:
            raise ValidationError('请使用专用导入入口')
        if target._meta.label in PROJECTS.values():
            if selected is not None and selected != ids:
                raise ValidationError('项目编号不一致')
            selected = ids
            if ids and allowed(request.user, module).filter(pk__in=ids).count() != len(ids):
                raise ValidationError({key: '无权访问指定项目'})
            continue
        rows = scoped(target.objects.filter(pk__in=ids), request.user)
        if rows.count() != len(ids):
            raise ValidationError({key: '关联资源不存在或无权访问'})
        if label == 'testcases.TestCase' and key == 'version_ids':
            # A union of version projects can include a matching project while
            # individual versions still belong to a different project.
            case_projects = current or (selected if selected is not None else as_ids(data.get('project_id', [])))
            if len(case_projects) != 1 or rows.filter(projects__in=case_projects).count() != len(ids):
                raise ValidationError({key: '每个版本都必须属于当前项目'})
        groups.append((key, project_ids(rows)))
    if label == 'reviews.TestCaseReviewComment':
        ids = current or next((linked for key, linked in groups if key in ('review', 'review_id')), set())
        if any(not linked <= ids for _, linked in groups):
            raise ValidationError('评论关联的用例必须属于该评审项目')
    elif label in MULTI:
        ids = selected if selected is not None else current
        if label == 'executions.TestPlan':
            # A version can cover more projects than the plan, whereas cases
            # must be a subset of the selected projects.
            groups = [(key, linked) for key, linked in groups if key != 'version']
        if not ids or any(not linked <= ids for _, linked in groups):
            raise ValidationError('请选择项目，关联资源必须属于所选项目')
    else:
        if current and selected is not None and selected != current:
            raise ValidationError('禁止直接变更资源所属项目')
        ids = current | (selected or set())
        for key, linked in groups:
            if key in ('version', 'version_ids') and ids:
                if linked and not ids <= linked:
                    raise ValidationError('版本与项目不匹配')
                continue
            ids |= linked
        if len(ids) > 1:
            raise ValidationError('禁止跨项目关联资源')
    require(request, module, ids, ability)
    return ids


class ProjectAccessMixin:
    """Views can customize base_queryset; get_queryset always applies the policy."""
    def get_serializer(self, *args, **kwargs):
        serializer = super().get_serializer(*args, **kwargs)
        model = getattr(getattr(serializer, 'Meta', None), 'model', None)
        if 'data' in kwargs and model and model._meta.label in PROJECTS.values():
            self._project_serializer = serializer
            if serializer.instance:
                self._previous_members = set(serializer.instance.members.values_list('pk', flat=True))
        return serializer

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        serializer = getattr(self, '_project_serializer', None)
        if serializer and serializer.instance and response.status_code < 300:
            project = serializer.instance
            previous = getattr(self, '_previous_members', set())
            members = set(project.members.values_list('pk', flat=True))
            changes = {}
            if previous != members:
                changes = dict(added=sorted(members - previous), removed=sorted(previous - members))
            mark(request, namespace(type(project)), {project.pk}, **changes)
        return response

    def base_queryset(self):
        return super().get_queryset()

    def get_queryset(self):
        qs = self.base_queryset()
        share = getattr(self.request, '_perf_share_execution', None)
        if share is not None and qs.model._meta.label == 'perf_testing.PerfExecution':
            return qs.filter(pk=share)
        return scoped(qs, self.request.user)

    def initial(self, request, *args, **kwargs):
        super().initial(request, *args, **kwargs)
        action = getattr(self, 'action', '')
        share = getattr(request, '_perf_share_execution', None)
        if share is not None:
            request._request.audit_shared_report = True
            if action not in ('report', 'download_raw') or str(kwargs.get('pk')) != str(share):
                raise NotFound()
            mark(request, 'perf', project_ids(self.get_queryset()), shared=True)
            return
        if not request.user.is_authenticated:
            self.permission_denied(request)
        if request.method == 'OPTIONS':
            return
        if request.method in SAFE_METHODS and not kwargs:
            return
        qs = self.get_queryset()
        model = qs.model
        label = model._meta.label
        module = namespace(model)
        field = self.lookup_field
        pk = kwargs.get(self.lookup_url_kwarg or field)
        current = set()
        if pk is not None:
            if field == 'pk' and (not str(pk).isdigit() or len(str(pk)) > 18):
                raise NotFound()
            rows = qs.filter(**{field: pk})
            if not rows.exists():
                raise NotFound()
            current = project_ids(rows)
            mark(request, module, current)
        if request.method in SAFE_METHODS:
            if action == 'ai_analysis':
                require(request, module, current, 'run')
            return
        if action in ('reap_stale', 'delete_image_category', 'create_image_category') and not request.user.is_superuser:
            raise PermissionDenied()
        ability = 'run' if action in RUN or module == 'projects' and model._meta.app_label == 'defects' else 'edit'
        if (label in PROJECTS.values() or label in MANAGED or action in MANAGE or
                label.endswith('TaskNotificationSetting') and 'custom_webhook_bots' in request.data):
            ability = 'manage'
        require(request, module, current, ability)
        if label in PROJECTS.values():
            mark(request, module, current)
            return
        data = request.data
        if not hasattr(data, 'get'):
            raise ValidationError('请求数据格式错误')
        if 'project_id' in kwargs:
            require(request, module, {kwargs['project_id']}, ability)
        if pk and current and 'project' in PATHS.get(label, ()) and any(
                k in data and not data[k] for k in ('project', 'project_id')):
            raise ValidationError('不能解除所属项目')
        if label == 'api_testing.Environment' and current and data.get('scope') == 'GLOBAL':
            raise ValidationError('项目环境不能转为个人环境')
        ids = check_links(request, model, data, current, ability)
        if action == 'bulk_action' and data.get('defect_ids'):
            batch = as_ids(data['defect_ids'])
            rows = qs.filter(pk__in=batch)
            if rows.count() != len(batch):
                raise PermissionDenied()
            require(request, module, project_ids(rows), 'edit')
        if action == 'batch_delete' and data.get('ids'):
            batch = as_ids(data['ids'])
            rows = qs.filter(pk__in=batch)
            if rows.count() != len(batch):
                raise PermissionDenied()
            require(request, module, project_ids(rows), ability)
        if label in ('ui_automation.TestCase', 'ui_automation.ScriptStep') and data.get('steps'):
            step = apps.get_model('ui_automation.ScriptStep' if action == 'batch_create'
                                  else 'ui_automation.TestCaseStep')
            for item in data['steps']:
                if not isinstance(item, dict):
                    raise ValidationError('步骤格式错误')
                check_links(request, step, item, ids, ability)


class AdminWrite(IsAuthenticated):
    def has_permission(self, request, view):
        return super().has_permission(request, view) and (
            request.method in SAFE_METHODS or request.user.is_superuser)
