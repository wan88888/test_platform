from uuid import UUID

from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from apps.app_automation.models import AppDevice
from apps.governance.archive import record
from apps.governance.models import AuditEvent


class Command(BaseCommand):
    help = '仅限运维确认执行器和真机子进程均已停止后，按设备及原租约恢复异常占用'

    def add_arguments(self, parser):
        parser.add_argument('device', type=int)
        parser.add_argument('--lease', type=UUID)
        parser.add_argument('--workers-stopped', action='store_true')

    @transaction.atomic
    def handle(self, *args, **options):
        device = AppDevice.objects.select_for_update().filter(pk=options['device']).first()
        if not device or not device.lease_id:
            raise CommandError('设备不存在或没有执行租约')
        if not options['lease'] and not options['workers_stopped']:
            self.stdout.write(f'设备 #{device.pk}，项目 #{device.project_id}，当前租约 {device.lease_id}')
            return
        if not options['workers_stopped'] or options['lease'] != device.lease_id:
            raise CommandError('需确认执行器和子进程已停止，且租约与当前占用一致')
        stopped = device.executions.filter(status__in=('pending', 'running')).update(
            status='stopped', finished_at=timezone.now())
        device.lease_id = None
        device.status = 'offline'
        device.locked_at = device.locked_by = None
        device.save(update_fields=['lease_id', 'status', 'locked_at', 'locked_by', 'updated_at'])
        record([AuditEvent(actor='recover_app_device', module='app', project_id=device.project_id,
                           resource='AppDevice', resource_id=str(device.pk), action='recover',
                           method='COMMAND', status=200, details={'stopped_executions': stopped})])
        self.stdout.write(f'设备已设为离线，停止 {stopped} 条记录，请重新发现设备')
