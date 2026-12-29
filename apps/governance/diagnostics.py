"""Read-only checks. Execution endpoints still enforce access and device leases."""
from importlib.util import find_spec
import json
import re

from django.apps import apps
from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import APIException, NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.api_testing.retry import execution_requests
from apps.api_testing.utils import check_environment
from apps.app_automation.device_access import target_device
from .access import scoped

TARGETS = {'api': 'api_testing.TestSuite', 'ui': 'ui_automation.TestCase', 'app': 'app_automation.AppTestCase'}


def missing_variables(suite, rows):
    supplied = set()
    variables = suite.environment.variables if suite.environment else {}
    for key, value in (variables or {}).items():
        if isinstance(value, dict):
            value = value.get('currentValue') or value.get('initialValue')
        if value is not None and str(value).strip():
            supplied.add(key)
    missing = set()
    for row in rows:
        req = row.request
        fields = [req.url, req.body]
        for field in (req.headers, req.params):
            fields.append([i for i in field if isinstance(i, dict) and i.get('enabled', True)]
                          if isinstance(field, list) else field)
        required = re.findall(r'\{\{([\w.-]{1,100})\}\}', json.dumps(fields, ensure_ascii=False))
        missing.update(set(required) - supplied)
        supplied.update(rule.get('name') for rule in (req.extract_rules or []) if isinstance(rule, dict)
                        and isinstance(rule.get('name'), str))
    return sorted(missing)


@api_view(['POST'])
@permission_classes([IsAuthenticated])
def preflight(request, kind, pk):
    if kind not in TARGETS or pk >= 2**63:
        raise NotFound()
    if not isinstance(request.data, dict):
        raise ValidationError()
    model = apps.get_model(TARGETS[kind])
    target = get_object_or_404(scoped(model.objects.all(), request.user), pk=pk)
    checks = []

    def check(code, valid, info='', warning=False):
        checks.append(dict(code=code, level='ok' if valid else ('warning' if warning else 'error'), info=info))

    runnable = scoped(model.objects.all(), request.user, 'run').filter(pk=pk).exists()
    check('permission', runnable)
    if runnable and kind == 'api':
        try:
            check_environment(target.environment, request.user, target.project_id)
        except APIException:
            check('environment', False)
            return Response(dict(checks=checks, passed=False))
        check('environment', True)
        try:
            rows = execution_requests(target, request.user, request.data)
        except ValidationError:
            check('retry', False)
        else:
            check('requests', bool(rows), str(len(rows)))
            missing = missing_variables(target, rows)
            check('variables', not missing, ', '.join(missing[:20]), warning=True)
    elif runnable and kind == 'ui':
        steps = target.steps.exists()
        check('steps', steps)
        engine = request.data.get('engine', 'playwright')
        browser = str(request.data.get('browser', 'chrome')).lower()
        installed = engine in ('playwright', 'selenium') and find_spec(engine) is not None
        check('engine', installed)
        if steps and installed:
            ready = False
            if browser in ('chrome', 'edge', 'firefox', 'safari', 'chromium', 'webkit'):
                try:
                    if engine == 'selenium':
                        from apps.ui_automation.selenium_engine import SeleniumTestEngine
                        ready, _ = SeleniumTestEngine.check_execution_environment(browser)
                    else:
                        from apps.ui_automation.playwright_engine import PlaywrightTestEngine
                        ready, _ = PlaywrightTestEngine.check_execution_environment_sync(browser)
                except ImportError:
                    ready = False
            check('browser', ready, browser[:30])
    elif runnable and kind == 'app':
        flow = target.ui_flow
        steps = flow.get('steps') if isinstance(flow, dict) else flow
        check('flow', isinstance(steps, list) and bool(steps))
        try:
            target_device(request.user, target.project_id, device_id=request.data.get('device_id'))
        except APIException as exc:
            check('busy' if exc.status_code == 403 else 'device', False)
        else:
            check('device', True)
    return Response(dict(checks=checks, passed=not any(c['level'] == 'error' for c in checks)))
