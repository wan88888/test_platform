"""Read-only personal workspace. Always scope entire plans and reviews before filtering."""
from datetime import timedelta

from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.api_testing.models import ApiRequest
from apps.app_automation.models import AppTestCase
from apps.defects.models import Defect
from apps.executions.models import TestPlan, TestRunCase, TestRunCaseHistory
from apps.perf_testing.models import PerfScenario
from apps.reviews.models import TestCaseReview
from apps.testcases.models import TestCase
from apps.ui_automation.models import TestCase as UiCase
from .access import allowed, scoped
from .center import projection


def recent_failures(user, since):
    # Keep each query bounded and only expose identifiers, never logs or request data.
    rows = []
    for module in ('api', 'ui', 'app', 'perf'):
        failures = projection(module, user, True).filter(ctime__date__gte=since, cstate='failed')
        for row in failures.order_by('-ctime', '-cid')[:5]:
            rows.append(dict(module=module, id=row['cid'], created=row['ctime'], project=row['cproject']))
    return sorted(rows, key=lambda row: row['created'], reverse=True)[:5]


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def workspace(request):
    user = request.user
    project = request.query_params.get('project')
    plans = scoped(TestPlan.objects.filter(is_active=True), user)
    cases = scoped(TestRunCase.objects.filter(test_run__test_plan__in=plans,
                                               status__in=['untested', 'retest']), user, 'run')
    cases = cases.filter(Q(test_run__test_plan__assignees=user) |
                         Q(test_run__test_plan__assignees=None, test_run__assignee=user)).distinct()
    reviews = scoped(TestCaseReview.objects.filter(
        reviewassignment__reviewer=user, reviewassignment__status='pending',
        status__in=['pending', 'in_progress']), user)
    defects = scoped(Defect.objects.all(), user)
    first_day = timezone.localdate() - timedelta(days=6)
    history = scoped(TestRunCaseHistory.objects.filter(
        run_case__test_run__test_plan__in=scoped(TestPlan.objects.all(), user),
        executed_by=user, executed_at__date__gte=first_day), user)
    if project:
        if not project.isdecimal() or len(project) > 18 or not allowed(user, 'projects').filter(pk=project).exists():
            raise ValidationError({'project': '项目不可用'})
        cases = cases.filter(test_run__project_id=project)
        reviews = reviews.filter(projects__pk=project)
        defects = defects.filter(project_id=project)
        history = history.filter(run_case__test_run__project_id=project)

    assigned = defects.filter(assignee=user, status__in=['new', 'assigned', 'in_progress', 'reopened'])
    verify = defects.filter(reporter=user, status='resolved')
    groups = {'case': cases, 'review': reviews, 'defect': assigned, 'verify': verify}
    counts = {key: qs.count() for key, qs in groups.items()}
    kind = request.query_params.get('kind') or next((k for k, count in counts.items() if count), 'case')
    page = request.query_params.get('page', '1')
    if kind not in groups or not page.isdecimal() or len(page) > 7 or int(page) < 1:
        raise ValidationError('无效待办筛选条件')
    page = min(int(page), max(1, (counts[kind] + 4) // 5))
    offset = (page - 1) * 5
    records = groups[kind].order_by('-updated_at', '-pk')
    if kind == 'case':
        records = records.select_related('test_run__test_plan', 'testcase')
    elif kind != 'review':
        records = records.select_related('project')
    items = []
    for row in records[offset:offset + 5]:
        if kind == 'case':
            items.append(dict(id=row.pk, title=row.testcase.title, context=row.test_run.test_plan.name,
                              plan=row.test_run.test_plan_id, priority=row.testcase.priority))
        elif kind == 'review':
            items.append(dict(id=row.pk, title=row.title, context=row.deadline, priority=row.priority))
        else:
            items.append(dict(id=row.pk, title=row.title, context=f'{row.code} · {row.project.name}',
                              priority=row.priority))
    totals = history.order_by().values(day=TruncDate('executed_at')).annotate(
        total=Count('pk'), passed=Count('pk', filter=Q(status='passed')))
    return Response(dict(counts=counts, items=items, kind=kind, page=page, first_day=first_day,
                         trend=list(totals), failures=recent_failures(user, first_day)))


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def search(request):
    term = request.query_params.get('q', '').strip()
    if not term:
        return Response({'results': []})
    if len(term) > 100:
        raise ValidationError('搜索词过长')
    results = []
    for kind, model, field, project in [
        ('case', TestCase, 'title', 'project_id'),
        ('defect', Defect, 'title', 'project_id'),
        ('plan', TestPlan, 'name', None),
        ('review', TestCaseReview, 'title', None),
        ('api', ApiRequest, 'name', 'collection__project_id'),
        ('perf', PerfScenario, 'name', 'project_id'),
        ('ui', UiCase, 'name', 'project_id'),
        ('app', AppTestCase, 'name', 'project_id'),
    ]:
        match = Q(**{field + '__icontains': term})
        if kind == 'defect':
            match |= Q(code__icontains=term)
        if term.isdecimal() and len(term) <= 18:
            match |= Q(pk=term)
        rows = scoped(model.objects.filter(match), request.user)
        if kind == 'api':
            rows = rows.filter(collection__isnull=False)
        if kind == 'app':
            rows = rows.filter(project__isnull=False)
        fields = ['id', field]
        if project:
            fields.append(project)
        if kind == 'defect':
            fields.append('code')
        for row in rows.order_by('-pk').values(*fields)[:5]:
            results.append(dict(kind=kind, id=row['id'], title=row[field], project=row.get(project),
                                code=row.get('code')))
    return Response({'results': results})
