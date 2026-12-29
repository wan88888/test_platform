"""Permission-filtered projections of existing tasks. No copies of execution payloads."""
import re
from dataclasses import dataclass
from datetime import timedelta

from django.apps import apps
from django.db import transaction
from django.db.models import Case, CharField, F, Q, Value, When
from django.db.models.functions import Coalesce, Lower, Substr
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.api_testing.redaction import redact, sensitive
from apps.api_testing.retry import failed_ids
from .access import scoped
from .models import CenterSettings


@dataclass(frozen=True)
class Source:
    model: str
    title: str
    project: str
    owner: str
    end: str
    created: str = 'created_at'

    def rows(self, user, mine):
        model = apps.get_model(self.model)
        rows = scoped(model.objects.all(), user)
        # Match the generation detail view's owner-only rule for imported documents.
        if self.model == 'requirement_analysis.TestCaseGenerationTask':
            rows = rows.filter(Q(feishu_export=None) | Q(created_by=user))
        if mine:
            rows = rows.filter(**{self.owner: user.pk})
        return rows.order_by()


SOURCES = {
    'api': Source('api_testing.TestExecution', 'test_suite__name', 'test_suite__project_id', 'executed_by_id', 'end_time'),
    'ui': Source('ui_automation.TestCaseExecution', 'test_case__name', 'project_id', 'created_by_id', 'finished_at'),
    'suite': Source('ui_automation.TestExecution', 'test_suite__name', 'project_id', 'executed_by_id', 'finished_at'),
    'browser': Source('ui_automation.AIExecutionRecord', 'case_name', 'project_id', 'executed_by_id', 'end_time', 'start_time'),
    'app': Source('app_automation.AppTestExecution', 'test_case__name', 'test_case__project_id', 'user_id', 'finished_at'),
    'perf': Source('perf_testing.PerfExecution', 'scenario__name', 'project_id', 'executed_by_id', 'end_time'),
    'ai': Source('requirement_analysis.TestCaseGenerationTask', 'title', 'project_id', 'created_by_id', 'completed_at'),
    'analysis': Source('requirement_analysis.AnalysisTask', 'document__title', 'document__project_id', 'document__uploaded_by_id', 'completed_at'),
}
FAILURES = {
    'api': Q(failed_requests__gt=0), 'app': Q(result='failed') | Q(failed_steps__gt=0),
    'perf': Q(sla_result='FAILED') | Q(verdict='FAILED'), 'suite': Q(failed_cases__gt=0),
}
TERMINAL = ('completed', 'failed', 'stopped')


def projection(kind, user, mine):
    source = SOURCES[kind]
    rows = source.rows(user, mine)
    title, project = F(source.title), F(source.project)
    if kind == 'app':
        title = Coalesce(title, 'test_suite__name')
        project = Coalesce(project, 'test_suite__project_id')
    if kind == 'suite':
        title = Coalesce(title, 'test_script__name')
        rows = rows.filter(Q(test_suite=None) | Q(test_suite__project_id=F('project_id')),
                           Q(test_script=None) | Q(test_script__project_id=F('project_id')))
    failure = Q(raw_state__in=['failed', 'error', 'timeout']) | FAILURES.get(kind, Q())
    return rows.alias(raw_state=Lower('status')).annotate(
        cid=F('pk'), ckind=Value(kind), cname=title, cproject=project, cowner=F(source.owner),
        ctime=F(source.created), cend=F(source.end), corder=Coalesce(source.end, source.created),
        cstate=Case(
            When(raw_state='pending', then=Value('pending')),
            When(raw_state__in=['running', 'generating', 'reviewing', 'revising', 'preparing', 'stopping'], then=Value('running')),
            When(raw_state__in=['cancelled', 'stopped', 'aborted'], then=Value('stopped')),
            When(failure, then=Value('failed')),
            default=Value('completed'), output_field=CharField(),
        ),
    ).values('cid', 'ckind', 'cname', 'cproject', 'cowner', 'ctime', 'cend', 'corder', 'cstate')


def merge(parts):
    return parts[0].union(*parts[1:], all=True) if len(parts) > 1 else parts[0]


def summary(row, user):
    kind, pk = row['ckind'], row['cid']
    return dict(id=pk, key=f'{kind}:{pk}', kind=kind, title=excerpt(row['cname']) or f'#{pk}',
                project=row['cproject'], own=row['cowner'] == user.pk, status=row['cstate'],
                created=row['ctime'], finished=row['cend'])


def fill_progress(items, user):
    # Fetch counters only for the current page. Never include request bodies or screenshots.
    counters = {'api': 'requests', 'app': 'steps', 'suite': 'cases'}
    for kind, source in SOURCES.items():
        group = {item['id']: item for item in items if item['kind'] == kind}
        if not group:
            continue
        if kind == 'ui':
            running = [i for i, item in group.items() if item['status'] == 'running']
            for pk, log in source.rows(user, False).filter(pk__in=running).values_list('pk', Substr('execution_logs', 1, 30)):
                if re.fullmatch(r'[0-9]+/[1-9][0-9]*', log or ''):
                    done, total = map(int, log.split('/'))
                    group[pk]['progress'] = min(99, round(100 * done / total))
            continue
        fields = []
        unit = counters.get(kind)
        if unit:
            fields = [f'{prefix}_{unit}' for prefix in ('total', 'passed', 'failed')]
        if kind in ('ai', 'analysis', 'app'):
            fields.append('progress')
        if kind == 'perf':
            fields.extend(['status', 'load_snapshot', 'start_time'])
        if not fields:
            continue
        for record in source.rows(user, False).filter(pk__in=group).only(*fields):
            item = group[record.pk]
            if unit:
                total, passed, failed = [getattr(record, name) or 0 for name in fields[:3]]
                item.update(total=total, passed=passed, failed=failed)
                if total:
                    item['progress'] = min(100, round(100 * (passed + failed) / total))
            if hasattr(record, 'progress'):
                item['progress'] = record.progress


class Query(serializers.Serializer):
    scope = serializers.ChoiceField(choices=['mine', 'all'], default='mine')
    kind = serializers.ChoiceField(choices=list(SOURCES), required=False)
    status = serializers.ChoiceField(choices=['running', 'pending', *TERMINAL], required=False)
    q = serializers.CharField(max_length=100, required=False, allow_blank=True)
    page = serializers.IntegerField(min_value=1, max_value=1000000, default=1)


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def tasks(request):
    query = Query(data=request.query_params)
    query.is_valid(raise_exception=True)
    opts = query.validated_data
    parts = []
    for kind in [opts['kind']] if opts.get('kind') else SOURCES:
        part = projection(kind, request.user, opts['scope'] == 'mine')
        if opts.get('q'):
            part = part.filter(cname__icontains=opts['q'])
        if opts.get('status'):
            part = part.filter(cstate=opts['status'])
        parts.append(part)
    rows = merge(parts).order_by('-ctime', 'ckind', '-cid')
    offset = (opts['page'] - 1) * 20
    items = [summary(row, request.user) for row in rows[offset:offset + 20]]
    fill_progress(items, request.user)
    return Response({'count': rows.count(), 'results': items})


class Preferences(serializers.Serializer):
    scope = serializers.ChoiceField(choices=['mine', 'all'], default='mine')
    interval = serializers.ChoiceField(choices=[5, 15, 30, 60], default=15)
    notify = serializers.ChoiceField(choices=['all', 'failed', 'off'], default='all')
    modules = serializers.ListField(child=serializers.ChoiceField(choices=list(SOURCES)),
                                    allow_empty=False, max_length=len(SOURCES), default=list(SOURCES))
    toast = serializers.BooleanField(default=True)


class Read(serializers.Serializer):
    keys = serializers.ListField(child=serializers.RegexField(r'^(?:' + '|'.join(SOURCES) + r'):[0-9]{1,20}$'),
                                 max_length=100, allow_empty=False)


@api_view(['GET', 'PATCH', 'POST'])
@permission_classes([IsAuthenticated])
def inbox(request):
    user = request.user
    if request.method != 'GET':
        form = Read(data=request.data) if request.method == 'POST' else Preferences(data=request.data, partial=True)
        form.is_valid(raise_exception=True)
        with transaction.atomic():
            settings, _ = CenterSettings.objects.select_for_update().get_or_create(user_id=user.pk)
            if request.method == 'POST':
                settings.seen = list(dict.fromkeys(form.validated_data['keys'] + settings.seen))[:1000]
            else:
                settings.options.update(form.validated_data)
            settings.save()
    else:
        settings = CenterSettings.objects.filter(user_id=user.pk).first() or CenterSettings()
    options = Preferences(settings.options).data
    running, notices = [], []
    since = timezone.now() - timedelta(days=7)
    for kind in SOURCES:
        part = projection(kind, user, True)
        running.append(part.filter(cstate='running').values('cid'))
        if options['notify'] != 'off' and kind in options['modules']:
            states = ['failed'] if options['notify'] == 'failed' else TERMINAL
            notices.append(part.filter(cstate__in=states, corder__gte=since))
    results = []
    if notices:
        seen = set(settings.seen)
        for row in merge(notices).order_by('-corder', 'ckind', '-cid')[:100]:
            item = summary(row, user)
            results.append(dict(item, read=item['key'] in seen))
    return Response(dict(options=options, running=merge(running).count(), results=results))


def excerpt(value):
    # Do not cut a secret away from the key that identifies it. Bound the
    # input and discard a partial first line before masking the final excerpt.
    text = str(value or '')
    if len(text) > 16000:
        text = text[-16000:].partition('\n')[2]
    text = redact(text)
    lines = []
    for line in text.splitlines():
        for match in re.finditer(r"""(?<![\w-])([\w-]{1,128})["']?\s*[:=]\s*""", line):
            if sensitive(match[1]):
                line = line[:match.end()] + '******'
                break
        lines.append(line)
    return '\n'.join(lines)[-4000:]


@api_view(['GET'])
@permission_classes([IsAuthenticated])
def detail(request, kind, pk):
    if kind not in SOURCES or pk >= 2**63:
        raise NotFound()
    user = request.user
    row = get_object_or_404(projection(kind, user, False), pk=pk)
    item = summary(row, user)
    fill_progress([item], user)
    record = get_object_or_404(SOURCES[kind].rows(user, False), pk=pk)
    item['reason'] = excerpt(getattr(record, 'error_message', ''))
    item['log'] = excerpt(getattr(record, {'ui': 'execution_logs', 'browser': 'logs',
                                          'ai': 'generation_log'}.get(kind, ''), ''))
    retry = item['own'] and item['status'] == 'failed'
    if kind == 'api':
        results = record.results if isinstance(record.results, list) else []
        lines = [f"{r.get('name', '')} · {r.get('status_code') or '—'} · {r.get('error') or '✗'}"
                 for r in results if isinstance(r, dict) and r.get('passed') is False]
        if lines:
            item['reason'] = excerpt(lines[0])[:300]
        item['log'] = excerpt('\n'.join(lines[:50]))
        if retry and failed_ids(record):
            item['retry'] = dict(id=record.test_suite_id, params={'retry_execution': pk})
    elif kind == 'ui':
        item['images'] = [s['url'] for s in (record.screenshots or []) if isinstance(s, dict)
                          and isinstance(s.get('url'), str) and s['url'].startswith(
                              ('data:image/png;base64,', 'data:image/jpeg;base64,', 'data:image/webp;base64,'))][-5:]
        if retry:
            item['retry'] = dict(id=record.test_case_id, params=dict(
                engine=record.engine, browser=record.browser, headless=record.headless))
    elif kind == 'app' and retry and record.test_case_id and record.device_id and item['project']:
        if record.device.project_id == item['project']:
            item['retry'] = dict(id=record.test_case_id, params=dict(device_id=record.device.device_id))
    elif kind == 'ai':
        item['task'] = record.task_id
    elif kind == 'perf':
        item['log'] = f'{record.execution_no} · SLA {record.sla_result} · {record.verdict}'
    return Response(item)
