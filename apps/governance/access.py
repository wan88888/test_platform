"""Project authority is derived from current membership, never a token claim."""
from django.apps import apps
from django.db.models import F, Q
from rest_framework.exceptions import PermissionDenied, ValidationError

from .models import MemberRole

PROJECTS = {
    'projects': 'projects.Project',
    'api': 'api_testing.ApiProject',
    'ui': 'ui_automation.UiProject',
    'app': 'app_automation.AppProject',
    'perf': 'perf_testing.PerfProject',
}
ABILITIES = {
    'viewer': ('read',),
    'developer': ('read', 'run'),
    'tester': ('read', 'run', 'edit'),
    'admin': ('read', 'run', 'edit', 'manage'),
    'owner': ('read', 'run', 'edit', 'manage'),
}
ASSIGNABLE = ('viewer', 'developer', 'tester', 'admin')


def project_model(module):
    return apps.get_model(PROJECTS[module])


def memberships(module):
    model = project_model(module)
    through = model.members.through
    return through.objects.all(), model._meta.get_field('members').m2m_field_name() + '_id'


def role_map(module, user):
    if not user.is_authenticated or not user.is_active:
        return {}
    projects = project_model(module).objects
    if user.is_superuser:
        return dict.fromkeys(projects.values_list('pk', flat=True), 'admin')
    rows, field = memberships(module)
    rows = rows.filter(user=user)
    if module == 'projects':
        roles = {pk: role if role in ASSIGNABLE else 'viewer'
                 for pk, role in rows.values_list(field, 'role')}
    else:
        overrides = {(mid, pid): role for mid, pid, role in
                     MemberRole.objects.filter(module=module, user_id=user.pk)
                     .values_list('membership_id', 'project_id', 'role')}
        roles = {pid: overrides.get((mid, pid), 'tester')
                 for mid, pid in rows.values_list('pk', field)}
    roles.update(dict.fromkeys(projects.filter(owner=user).values_list('pk', flat=True), 'owner'))
    return roles


def allowed(user, module, ability='read'):
    model = project_model(module)
    if not user.is_authenticated or not user.is_active:
        return model.objects.none()
    if user.is_superuser:
        return model.objects.all()
    if ability == 'read':
        return model.objects.filter(Q(owner=user) | Q(members=user)).distinct()
    ids = [pk for pk, role in role_map(module, user).items() if ability in ABILITIES.get(role, ())]
    return model.objects.filter(pk__in=ids)


def mark(request, module, ids, **details):
    raw = getattr(request, '_request', request)
    raw.audit_module = module
    raw.audit_projects = set(ids)
    if details:
        raw.audit_details = details


def require(request, module, ids, ability='edit'):
    ids = set(ids)
    if not ids:
        return
    if allowed(request.user, module, ability).filter(pk__in=ids).count() != len(ids):
        if allowed(request.user, module).filter(pk__in=ids).count() == len(ids):
            mark(request, module, ids)
        raise PermissionDenied('没有该项目的操作权限')
    mark(request, module, ids)


# Each path ends at a project. Paths with no project use the explicit private
# owner below. Multiple populated paths must agree, including legacy records.
PATHS = {label: ('pk',) for label in PROJECTS.values()}
for group, names in {
    'projects': 'ProjectEnvironment',
    'testcases': 'TestCase TestCaseImportRecord',
    'executions': 'TestRun',
    'defects': 'Defect',
    'reports': 'TestReport',
    'requirement_analysis': 'RequirementDocument TestCaseGenerationTask',
    'api_testing': 'ApiCollection Environment TestSuite',
    'ui_automation': 'Element ElementGroup TestScript PageObject TestSuite TestExecution TestCase TestCaseExecution UiScheduledTask AICase AIExecutionRecord',
    'app_automation': 'AppElement AppTestCase AppTestSuite AppScheduledTask',
    'perf_testing': 'PerfScenario PerfDataFile PerfExecution PerfComparisonReport',
}.items():
    PATHS.update({f'{group}.{name}': ('project',) for name in names.split()})
PATHS.update({
    'executions.TestRunCase': ('test_run__project', 'testcase__project'),
    'executions.TestRunCaseHistory': ('run_case__test_run__project', 'run_case__testcase__project'),
    'requirement_analysis.RequirementAnalysis': ('document__project',),
    'requirement_analysis.AnalysisTask': ('document__project',),
    'requirement_analysis.BusinessRequirement': ('analysis__document__project',),
    'requirement_analysis.GeneratedTestCase': ('requirement__analysis__document__project',),
    'api_testing.ApiRequest': ('collection__project',),
    'api_testing.RequestHistory': ('request__collection__project',),
    'api_testing.TestSuiteRequest': ('test_suite__project', 'request__collection__project'),
    'api_testing.TestExecution': ('test_suite__project',),
    'api_testing.ScheduledTask': ('test_suite__project', 'api_request__collection__project'),
    'ui_automation.UiScheduledTask': ('project', 'test_suite__project'),
    'ui_automation.TestCaseExecution': ('project', 'test_case__project'),
    'ui_automation.AIExecutionRecord': ('project', 'ai_case__project'),
    'perf_testing.PerfExecution': ('project', 'scenario__project'),
    'reports.TestReport': ('project', 'execution__project'),
    'ui_automation.PageObjectElement': ('page_object__project', 'element__project'),
    'ui_automation.ScriptStep': ('script__project',),
    'ui_automation.ScriptElementUsage': ('script__project', 'element__project'),
    'ui_automation.Screenshot': ('execution__project',),
    'ui_automation.TestCaseStep': ('test_case__project',),
    'ui_automation.UiNotificationLog': ('task__project',),
    'ui_automation.UiTaskNotificationSetting': ('task__project',),
    'app_automation.AppTestExecution': ('test_case__project', 'test_suite__project'),
    'app_automation.AppNotificationLog': ('task__project',),
    'perf_testing.PerfScenarioStep': ('scenario__project',),
    'perf_testing.PerfScheduledTask': ('scenario__project',),
    'perf_testing.PerfBaseline': ('scenario__project',),
})
for name in ('TaskExecutionLog', 'NotificationLog', 'TaskNotificationSetting'):
    PATHS['api_testing.' + name] = tuple('task__' + path for path in PATHS['api_testing.ScheduledTask'])

MULTI = {
    'versions.Version': ('projects', 'created_by'),
    'executions.TestPlan': ('projects', 'creator'),
    'reviews.TestCaseReview': ('projects', 'creator'),
    'reviews.ReviewTemplate': ('project', 'creator'),
    'reviews.TestCaseReviewComment': ('review__projects', 'review__creator'),
}
PRIVATE = {
    'requirement_analysis.RequirementDocument': 'uploaded_by',
    'requirement_analysis.RequirementAnalysis': 'document__uploaded_by',
    'requirement_analysis.AnalysisTask': 'document__uploaded_by',
    'requirement_analysis.BusinessRequirement': 'analysis__document__uploaded_by',
    'requirement_analysis.GeneratedTestCase': 'requirement__analysis__document__uploaded_by',
    'requirement_analysis.TestCaseGenerationTask': 'created_by',
    'api_testing.Environment': 'created_by',
    'api_testing.ApiRequest': 'created_by',
    'api_testing.ScheduledTask': 'created_by',
    'ui_automation.AICase': 'created_by',
    'ui_automation.AIExecutionRecord': 'executed_by',
    'app_automation.AppTestExecution': 'user',
    'app_automation.AppNotificationLog': 'task__created_by',
    **{'app_automation.' + name: 'created_by' for name in
       ('AppTestCase', 'AppTestSuite', 'AppElement', 'AppScheduledTask')},
}


def namespace(model):
    return {'api_testing': 'api', 'ui_automation': 'ui', 'app_automation': 'app',
            'perf_testing': 'perf'}.get(model._meta.app_label, 'projects')


def scoped(qs, user, ability='read'):
    if not getattr(user, 'is_authenticated', False) or not user.is_active:
        return qs.none()
    label = qs.model._meta.label
    module = namespace(qs.model)
    projects = allowed(user, module, ability)
    if label in MULTI:
        path, owner = MULTI[label]
        outside = project_model(module).objects.exclude(pk__in=projects)
        result = qs.exclude(**{path + '__in': outside}).filter(
            Q(**{path + '__isnull': False}) | Q(**{owner: user})).distinct()
        if label == 'executions.TestPlan':
            result = result.exclude(test_runs__project__in=outside).exclude(
                test_runs__run_cases__testcase__project__in=outside).exclude(test_runs__testcases__project__in=outside)
        if label == 'reviews.TestCaseReview':
            result = result.exclude(testcases__project__in=outside)
        return result
    paths = PATHS[label]
    if paths == ('pk',):
        return qs.filter(pk__in=projects)
    valid = Q(**{paths[0] + '__in': projects})
    if len(paths) == 2:
        a, b = paths
        valid = (valid & (Q(**{b: None}) | Q(**{b: F(a)}))) | Q(**{a: None, b + '__in': projects})
    if label in PRIVATE:
        valid |= Q(**{path: None for path in paths}, **{PRIVATE[label]: user})
    if label == 'executions.TestRun':
        outside = project_model(module).objects.exclude(pk__in=projects)
        qs = qs.exclude(run_cases__testcase__project__in=outside).exclude(testcases__project__in=outside)
    if label in ('api_testing.TestSuite', 'api_testing.ScheduledTask'):
        # A private environment is never inherited through somebody else's task.
        same_project = Q()
        for path in paths:
            same_project |= Q(environment__project=F(path))
        qs = qs.filter(Q(environment=None) | same_project |
                       Q(environment__project=None, environment__created_by=user))
    if label == 'api_testing.TestSuite':
        qs = qs.exclude(pk__in=apps.get_model('api_testing.TestSuiteRequest').objects.exclude(
            request__collection__project=F('test_suite__project')).values('test_suite'))
    if label == 'ui_automation.TestSuite':
        for link, target in [('TestSuiteTestCase', 'test_case'), ('TestSuiteScript', 'test_script')]:
            invalid = apps.get_model('ui_automation', link).objects.exclude(
                **{target + '__project': F('test_suite__project')})
            qs = qs.exclude(pk__in=invalid.values('test_suite'))
    if label == 'api_testing.ScheduledTask':
        qs = qs.filter(Q(api_request=None) | Q(api_request__collection__isnull=False) |
                       Q(api_request__created_by=user, test_suite=None))
    if label == 'app_automation.AppScheduledTask':
        for name in ('test_case', 'test_suite'):
            qs = qs.filter(Q(**{name: None}) | Q(**{name + '__project': F('project')}) |
                           Q(project=None, **{name + '__project': None, name + '__created_by': user}))
    if label in ('api_testing.ScheduledTask', 'ui_automation.UiScheduledTask'):
        suites = apps.get_model(qs.model._meta.app_label, 'TestSuite')
        qs = qs.filter(Q(test_suite=None) | Q(test_suite__in=scoped(suites.objects.all(), user)))
    return qs.filter(valid)


def project_ids(qs):
    label = qs.model._meta.label
    paths = (MULTI[label][0],) if label in MULTI else PATHS[label]
    return {pk for row in qs.values_list(*paths) for pk in row if pk is not None}


def as_ids(values):
    if not isinstance(values, (tuple, list)):
        values = [values]
    if any(isinstance(v, bool) or not str(v).isascii() or not str(v).isdigit()
           or len(str(v)) > 18 for v in values):
        raise ValidationError('项目或资源编号无效')
    return {int(v) for v in values}
