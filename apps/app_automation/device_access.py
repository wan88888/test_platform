"""Inventory belongs to one project. Unallocated devices are quarantined."""
from uuid import uuid4

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.governance.access import allowed, mark
from .models import AppDevice


def inventory(user, ability='read'):
    rows = AppDevice.objects.all()
    if user.is_superuser and ability == 'read':
        return rows
    return rows.filter(project__in=allowed(user, 'app', ability))


def target_device(user, project_id, **lookup):
    if not project_id:
        raise ValidationError({'device': '请先为用例、套件或任务选择所属项目'})
    device = inventory(user, 'run').filter(project_id=project_id, **lookup).first()
    if not device:
        raise NotFound('当前项目没有此设备')
    ensure_available(device, user)
    return device


def ensure_available(device, user):
    if not device.project_id or not device.device_id.strip():
        raise PermissionDenied('设备尚未分配')
    if device.lease_id or device.locked_by_id not in (None, user.pk):
        raise PermissionDenied('设备正在使用')
    if device.status not in ('online', 'available', 'locked') or (device.status == 'locked' and device.locked_by_id != user.pk):
        raise ValidationError({'device': '设备离线或不可用'})


def ensure_idle(device):
    if device.lease_id or device.locked_by_id or device.status == 'locked' or device.executions.filter(
            status__in=('pending', 'running')).exists():
        raise ValidationError({'device': '设备已锁定或仍有执行任务，请先停止任务并解锁'})


@transaction.atomic
def reassign(request, pk, project):
    device = AppDevice.objects.select_for_update().get(pk=pk)
    old_id = device.project_id
    new_id = project.pk if project else None
    mark(request, 'app', {old_id} if old_id else set())
    if old_id == new_id:
        return device
    ensure_idle(device)
    if old_id and new_id:
        raise ValidationError({'project': '请先回收设备并清理设备数据，再分配至新项目'})
    if new_id and request.data.get('cleaned') is not True:
        raise ValidationError({'cleaned': '分配前请确认已清理设备数据'})
    # Do not let historical rows follow a physical device into another tenant.
    device.executions.update(device=None)
    paused = device.scheduled_tasks.update(device=None, status='PAUSED', next_run_time=None)
    device.project = project
    device.save(update_fields=['project', 'updated_at'])
    mark(request, 'app', {old_id or new_id}, change='assigned' if new_id else 'released',
         paused_tasks=paused)
    return device


@transaction.atomic
def acquire(user, project_id, device_pk):
    # The worker is authoritative even if the queued request has become stale.
    device = AppDevice.objects.select_for_update().filter(pk=device_pk).first()
    if not device or not project_id or device.project_id != project_id or not allowed(
            user, 'app', 'run').filter(pk=project_id).exists():
        raise PermissionDenied('设备不属于当前项目或执行权限已失效')
    ensure_available(device, user)
    lease = uuid4()
    if not AppDevice.objects.filter(pk=device.pk, lease_id=None, project_id=project_id,
                                    locked_by_id=device.locked_by_id).update(
            lease_id=lease, status='locked', locked_by=user, locked_at=timezone.now()):
        raise PermissionDenied('设备正在使用')
    device.lease_id = lease
    device.locked_by = user
    log_lease(device, user, 'acquire')
    return device


@transaction.atomic
def release(device):
    if device and device.lease_id:
        released = AppDevice.objects.filter(pk=device.pk, lease_id=device.lease_id).update(
            lease_id=None, status='available', locked_by=None, locked_at=None, updated_at=timezone.now())
        if released:
            log_lease(device, device.locked_by, 'release')


def valid_execution_device(row):
    case = row.test_case
    return bool(row.device_id and case and case.project_id and row.device.project_id == case.project_id)


def authorized_case(execution_id, case_id, serial, lease):
    """Re-read the execution in the device subprocess before making any ADB connection."""
    from apps.governance.access import scoped
    from .models import AppTestExecution

    if not all((execution_id, case_id, serial, lease)):
        raise PermissionDenied('缺少受控执行上下文')
    rows = AppTestExecution.objects.filter(
        pk=execution_id, test_case_id=case_id, status='running',
        device__device_id=serial, device__lease_id=lease, device__status='locked',
    )
    row = rows.select_related('user', 'test_case', 'device').first()
    if (not row or not row.user_id or row.user_id != row.device.locked_by_id or
            not valid_execution_device(row) or not scoped(rows, row.user, 'run').exists()):
        raise PermissionDenied('设备租约或项目执行权限已失效')
    return row.test_case


def log_lease(device, user, action):
    from apps.governance.archive import record
    from apps.governance.models import AuditEvent

    record([AuditEvent(actor_id=user.pk, actor=user.username[:150], module='app', project_id=device.project_id,
                       resource='AppDevice', resource_id=str(device.pk), action=action, method='WORKER', status=200)])
