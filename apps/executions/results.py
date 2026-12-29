"""Manual execution writes shared by the plan and defect endpoints."""
from django.utils import timezone
from rest_framework import serializers
from rest_framework.exceptions import APIException, NotFound, ValidationError

from apps.defects.attachments import validate_attachment
from apps.defects.models import DefectAttachment
from apps.governance.access import mark, require, scoped
from apps.versions.models import Version
from .models import ExecutionAttachment, TestPlan, TestRunCase, TestRunCaseHistory


class StaleResult(APIException):
    status_code = 409
    default_detail = '执行结果已更新，请刷新后核对再提交。'


def visible_cases(user):
    plans = scoped(TestPlan.objects.all(), user)
    return scoped(TestRunCase.objects.filter(test_run__test_plan__in=plans), user)


def locked_case(request, pk):
    key = serializers.IntegerField(min_value=1, max_value=10**18).run_validation(pk)
    row = visible_cases(request.user).select_for_update().filter(pk=key).first()
    if not row:
        raise NotFound()
    projects = {row.test_run.project_id}
    require(request, 'projects', projects, 'run')
    mark(request, 'projects', projects)
    revision = request.data.get('revision')
    if revision is not None and serializers.DateTimeField().run_validation(revision) != row.updated_at:
        raise StaleResult()
    return row


def execution_version(row, user):
    run = row.test_run
    candidates = [run.version_id, run.test_plan.version_id]
    visible = scoped(Version.objects.filter(pk__in=candidates), user).filter(projects=run.project_id)
    options = {item.pk: item for item in visible}
    return next((options[key] for key in candidates if key in options), None)


def record_result(request, row, defect=None, reuse=()):
    """Caller holds the run-case lock until history, links and status are committed."""
    data = request.data
    status = data.get('status')
    if not isinstance(status, str) or status not in dict(TestRunCase.STATUS_CHOICES):
        raise ValidationError({'status': '无效的执行状态'})
    actual = data.get('actual_result', row.actual_result)
    comments = data.get('comments', row.comments)
    if not isinstance(actual, str) or not isinstance(comments, str):
        raise ValidationError('实际结果和备注必须是文本')
    uploads = request.FILES.getlist('files')
    if len(uploads) + len(reuse) > 10:
        raise ValidationError({'files': '每次最多提交 10 个附件'})
    for upload in uploads:
        error = validate_attachment(upload)
        if error:
            raise ValidationError(error.data)

    row.status, row.actual_result, row.comments = status, actual, comments
    row.executed_by, row.executed_at = request.user, timezone.now()
    if defect and defect.pk not in row.defects:
        row.defects = [*row.defects, defect.pk]
    row.save()
    history = TestRunCaseHistory.objects.create(
        run_case=row, defect=defect, status=status, actual_result=actual, comments=comments,
        executed_by=request.user, executed_at=row.executed_at)
    stored = []
    try:
        for upload in uploads:
            item = ExecutionAttachment(history=history, name=upload.name)
            item.file.save(upload.name, upload, save=False)
            stored.append(item)
            item.save()
        if defect:
            for item in [*reuse, *stored]:
                DefectAttachment.objects.get_or_create(
                    defect=defect, file=item.file.name,
                    defaults={'name': item.name, 'uploaded_by': request.user})
    except Exception:
        for item in stored:
            item.file.delete(save=False)
        raise
    return history
