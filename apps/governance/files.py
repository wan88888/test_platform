"""Protected downloads. Public media is explicitly allowlisted in urls.py."""
import re
from pathlib import Path

from django.apps import apps
from django.conf import settings
from django.http import FileResponse, Http404
from rest_framework.decorators import api_view

from .access import scoped, mark, namespace, project_ids

FILES = {
    'execution_evidence': ('executions.TestRunCaseHistory', 'attachments__file'),
    'defect_attachments': ('defects.Defect', 'attachments__file'),
    'testcase_attachments': ('testcases.TestCase', 'attachments__file'),
    'testcase_imports': ('testcases.TestCaseImportRecord', 'import_file'),
    'testcase_import_failures': ('testcases.TestCaseImportRecord', 'failure_report_file'),
    'requirement_docs': ('requirement_analysis.RequirementDocument', 'file'),
    'perf-testing': ('perf_testing.PerfDataFile', 'file'),
    'ui_screenshots': ('ui_automation.Screenshot', 'image'),
    'ai_recording': ('ui_automation.AIExecutionRecord', 'gif_path'),
}


@api_view(['GET'])
def download(request, path):
    if '..' in path.split('/') or '\\' in path:
        raise Http404
    folder = path.split('/')[0]
    report = re.fullmatch(r'api-testing/allure-reports/execution_([0-9]{1,18})/summary.html', path)
    if report:
        model = apps.get_model('api_testing.TestExecution')
        rows = model.objects.filter(pk=report[1])
    elif folder in FILES:
        label, field = FILES[folder]
        model = apps.get_model(label)
        rows = model.objects.filter(**{field: 'media/' + path if folder == 'ai_recording' else path})
    else:
        raise Http404
    if folder == 'execution_evidence':
        plans = scoped(apps.get_model('executions.TestPlan').objects.all(), request.user)
        rows = rows.filter(run_case__test_run__test_plan__in=plans)
    rows = scoped(rows, request.user)
    # Linked defects retain access to their evidence if the original plan is deleted.
    if folder == 'execution_evidence' and not rows.exists():
        model = apps.get_model('defects.Defect')
        rows = scoped(model.objects.filter(attachments__file=path), request.user)
    root = Path(settings.MEDIA_ROOT).resolve()
    file = (root / path).resolve()
    if not rows.exists() or not file.is_relative_to(root) or not file.is_file():
        raise Http404
    mark(request, namespace(model), project_ids(rows))
    response = FileResponse(file.open('rb'), as_attachment=not report and folder not in ('ui_screenshots', 'ai_recording'))
    response['Cache-Control'] = 'private, no-store'
    response['Content-Security-Policy'] = "sandbox; default-src 'none'; style-src 'unsafe-inline'; img-src data:"
    return response


@api_view(['GET'])
def template_download(request, path):
    from apps.app_automation.models import AppElement
    from apps.app_automation.utils.image_helpers import pending_upload, template_file

    file = template_file(path)
    elements = AppElement.objects.filter(is_active=True, config__image_path=path)
    if elements.exists():
        rows = scoped(elements, request.user)
        if not rows.exists():
            raise Http404
        mark(request, 'app', project_ids(rows))
    elif not pending_upload(request, path):
        raise Http404
    if not file.is_file():
        raise Http404
    response = FileResponse(file.open('rb'))
    response['Cache-Control'] = 'private, no-store'
    return response
