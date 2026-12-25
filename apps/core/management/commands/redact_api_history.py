"""Remove credentials from existing API execution diagnostics in bounded batches."""
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.api_testing.models import RequestHistory, ScheduledTask, TaskExecutionLog, TestExecution
from apps.api_testing.redaction import redact


class Command(BaseCommand):
    help = '扫描接口历史、执行结果和任务日志中的凭证。添加 --apply 写回脱敏结果。'

    def add_arguments(self, parser):
        parser.add_argument('--apply', action='store_true', help='将脱敏后的数据写回数据库')

    def handle(self, *args, **options):
        for model, fields in (
            (RequestHistory, ('request_data', 'response_data', 'assertions_results', 'extract_results', 'error_message')),
            (TestExecution, ('results',)),
            (ScheduledTask, ('last_result', 'error_message')),
            (TaskExecutionLog, ('result', 'error_message')),
        ):
            last_pk = 0
            count = 0
            while True:
                with transaction.atomic():
                    rows = model.objects.filter(pk__gt=last_pk).order_by('pk').only('pk', *fields)
                    if options['apply']:
                        rows = rows.select_for_update()
                    batch = list(rows[:100])
                    if not batch:
                        break
                    for row in batch:
                        updates = {}
                        for field in fields:
                            old = getattr(row, field)
                            new = redact(old)
                            if old != new:
                                updates[field] = new
                        if updates:
                            count += 1
                            if options['apply']:
                                model.objects.filter(pk=row.pk).update(**updates)
                    last_pk = batch[-1].pk
            mode = '已处理' if options['apply'] else '待处理'
            self.stdout.write(f'{model.__name__}: {mode} {count}')
