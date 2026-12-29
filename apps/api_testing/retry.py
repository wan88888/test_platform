from rest_framework.exceptions import ValidationError

from .models import TestExecution, TestSuiteRequest


def failed_ids(execution):
    results = execution.results
    if not isinstance(results, list) or not all(isinstance(row, dict) for row in results):
        return set()
    failed = [row.get('request_id') for row in results if row.get('passed') is False]
    if len(failed) != execution.failed_requests or not all(type(i) is int and 0 < i < 2**63 for i in failed):
        return set()
    return set(failed) if len(set(failed)) == len(failed) else set()


def execution_requests(suite, user, options):
    requests = TestSuiteRequest.objects.filter(
        test_suite=suite, request__collection__project_id=suite.project_id, enabled=True
    ).select_related('request').order_by('order', 'id')
    if not isinstance(options, dict):
        raise ValidationError('无效的执行参数')
    if 'retry_execution' not in options:
        return list(requests)
    pk = options['retry_execution']
    previous = None
    if type(pk) is int and 0 < pk < 2**63:
        previous = TestExecution.objects.filter(
            pk=pk, test_suite=suite, executed_by=user, status__in=('FAILED', 'COMPLETED')
        ).first()
    ids = failed_ids(previous) if previous else set()
    selected = list(requests.filter(request_id__in=ids))
    if not ids or len(selected) != len(ids):
        raise ValidationError({'retry_execution': '无法完整定位失败请求，请检查原执行记录和套件配置。'})
    return selected
