import json
from pathlib import Path

from django.core.management.base import BaseCommand, CommandError

from apps.governance.archive import retry_pending, verify
from apps.governance.ledger import canonical


class Command(BaseCommand):
    help = '补投待归档审计事件，或独立核验签名链、外部检查点及业务索引'

    def add_arguments(self, parser):
        parser.add_argument('--verify-only', action='store_true')
        parser.add_argument('--checkpoint', type=Path)
        parser.add_argument('--save-checkpoint', type=Path)

    def handle(self, *args, **options):
        try:
            path = options['checkpoint']
            previous = json.loads(path.read_text()) if path else None
            if path and not previous:
                raise ValueError('Invalid checkpoint')
            if not options['verify_only']:
                self.stdout.write(f'已补投 {retry_pending()} 条')
            result = verify(previous)
            if options['save_checkpoint']:
                with options['save_checkpoint'].open('x') as out:
                    out.write(canonical(result) + '\n')
        except Exception as exc:
            raise CommandError(f'归档或校验失败，请检查独立存储、检查点与业务索引 ({type(exc).__name__})') from exc
        self.stdout.write(self.style.SUCCESS(f"校验通过，共 {result['count']} 条"))
