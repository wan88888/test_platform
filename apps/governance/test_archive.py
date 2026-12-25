import io
import json
import os
import sqlite3
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import transaction
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APITestCase

from .apps import check_audit_store
from .archive import call, record, retry_pending, snapshot, verify
from .ledger import IntegrityError, Ledger, application, canonical, fingerprint
from .models import AuditEvent


class LedgerTests(SimpleTestCase):
    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.directory = Path(td.name)
        self.ledger = Ledger(td.name, os.urandom(32))
        self.ledger.initialize()
        self.event = dict(archive_id=str(uuid4()), actor='测试人员', action='lock')

    def test_concurrent_delivery_is_idempotent_and_conflict_is_atomic(self):
        events = [dict(self.event, archive_id=str(uuid4())) for _ in range(12)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            list(pool.map(self.ledger.append, [[event, self.event] for event in events]))
        result = self.ledger.verify()
        self.assertEqual(result['count'], 13)
        with self.assertRaises(IntegrityError):
            self.ledger.append([dict(self.event, archive_id=str(uuid4())), dict(self.event, actor='changed')])
        self.assertEqual(result, self.ledger.verify())

    def test_modification_truncation_and_key_replacement(self):
        self.ledger.append([self.event, dict(self.event, archive_id=str(uuid4()))])
        with self.assertRaises(IntegrityError):
            Ledger(self.directory, os.urandom(32)).verify()
        for statement in ('UPDATE entries SET payload="a"', 'DELETE FROM entries'):
            with self.assertRaises(sqlite3.IntegrityError), self.ledger.connection(write=True) as db:
                db.execute(statement)
        with self.ledger.connection(write=True) as db:
            db.execute('DROP TRIGGER deny_UPDATE')
            db.execute("UPDATE entries SET payload='{}' WHERE seq=1")
        with self.assertRaises(IntegrityError):
            self.ledger.verify()
        with self.ledger.connection(write=True) as db:
            db.execute('DROP TRIGGER deny_DELETE')
            db.execute('DELETE FROM entries WHERE seq=2')
        with self.assertRaises(IntegrityError):
            self.ledger.append([self.event])

    def test_checkpoint_detects_rollback_of_whole_store(self):
        before = self.ledger.path.read_bytes()
        checkpoint = self.ledger.append([self.event])
        self.ledger.append([dict(self.event, archive_id=str(uuid4()))])
        self.assertEqual(self.ledger.verify(checkpoint)['count'], 2)
        self.ledger.path.write_bytes(before)
        with self.assertRaises(IntegrityError):
            self.ledger.verify(checkpoint)
        with self.assertRaises(IntegrityError):
            self.ledger.verify({'count': 12, 'head': None})
        self.ledger.path.unlink()
        with self.assertRaises(sqlite3.OperationalError):
            self.ledger.append([self.event])

    def test_collector_authorization_and_allowlist(self):
        key = self.directory / 'key'
        key.write_bytes(self.ledger.key)
        token = uuid4().hex

        def send(path, payload, auth=token):
            raw = canonical(payload).encode()
            env = {'PATH_INFO': path, 'REQUEST_METHOD': 'POST', 'CONTENT_LENGTH': str(len(raw)),
                   'wsgi.input': io.BytesIO(raw), 'HTTP_AUTHORIZATION': 'Bearer ' + auth}
            status = []
            body = application(env, lambda code, headers: status.append(int(code.split()[0])))
            return status[0], json.loads(body[0])

        with patch.dict(os.environ, AUDIT_STORE_KEY_FILE=str(key), AUDIT_STORE_TOKEN=token,
                        AUDIT_STORE_DIR=str(self.directory)):
            self.assertEqual(send('/append', [self.event], 'invalid')[0], 403)
            self.assertEqual(send('/delete', {})[0], 404)
            code, receipt = send('/append', [self.event])
            self.assertEqual(code, 200)
            self.assertEqual(send('/verify', receipt), (200, receipt))
            self.assertEqual(send('/compare', {self.event['archive_id']: fingerprint(self.event)}), (200, {'matched': 1}))
            self.assertEqual(send('/append', [dict(self.event, action='edit')])[0], 409)
            self.assertEqual(send('/compare', {self.event['archive_id']: 'changed'})[0], 409)

    @override_settings(AUDIT_STORE_LOCAL=None, AUDIT_STORE_TOKEN='a' * 32, AUDIT_STORE_URL='http://example.test')
    @patch('apps.governance.archive.requests.post')
    def test_remote_transport(self, post):
        self.assertTrue(check_audit_store(None))
        with self.assertRaises(RuntimeError):
            call('append', [self.event])
        post.assert_not_called()
        with self.settings(AUDIT_STORE_URL='https://example.test'):
            self.assertFalse(check_audit_store(None))
            post.return_value.status_code = 302
            with self.assertRaises(RuntimeError):
                call('append', [self.event])
            self.assertFalse(post.call_args.kwargs['allow_redirects'])
            post.return_value.status_code = 200
            post.return_value.json.return_value = {'count': 0, 'head': ''}
            with self.assertRaises(RuntimeError):
                call('append', [self.event])
            post.return_value.status_code = 409
            with self.assertRaises(IntegrityError):
                call('append', [self.event])


class ArchiveTests(APITestCase):
    url = '/api/governance/audit/archive/'

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.path = Path(td.name)
        settings = override_settings(AUDIT_STORE_LOCAL=self.path)
        settings.enable()
        self.addCleanup(settings.disable)
        self.row = AuditEvent(actor_id=5, actor='name', project_id=1, action='assign', method='POST',
                              module='app', resource='AppDevice', resource_id='2', status=200,
                              details={'change': 'assigned'})

    def test_commit_and_comparison(self):
        with self.captureOnCommitCallbacks(execute=True):
            record([self.row])
        self.row.refresh_from_db()
        self.assertIsNotNone(self.row.archived_at)
        self.assertEqual(verify()['count'], 1)
        call('append', [snapshot(self.row)])
        self.assertEqual(verify()['count'], 1)
        AuditEvent.objects.update(actor='other')
        with self.assertRaises(IntegrityError):
            verify()
        AuditEvent.objects.all().delete()
        with self.assertRaises(IntegrityError):
            verify()

    def test_rollback(self):
        with self.captureOnCommitCallbacks(execute=True), transaction.atomic():
            record([self.row])
            transaction.set_rollback(True)
        self.assertFalse(AuditEvent.objects.exists())
        self.assertEqual(verify()['count'], 0)

    def test_outage_recovery_and_admin_status(self):
        admin = get_user_model().objects.create(username='super', is_superuser=True)
        self.client.force_authenticate(admin)
        with patch('apps.governance.archive.call', side_effect=TimeoutError), self.captureOnCommitCallbacks(execute=True):
            record([self.row])
        self.assertEqual(self.client.get(self.url, {'verify': 1}).data['verification'], 'pending')
        with self.assertRaises(CommandError):
            call_command('sync_audit_archive', verify_only=True)
        checkpoint = self.path / 'checkpoint'
        call_command('sync_audit_archive', save_checkpoint=checkpoint, stdout=io.StringIO())
        call_command('sync_audit_archive', checkpoint=checkpoint, verify_only=True, stdout=io.StringIO())
        self.assertEqual(retry_pending(), 0)
        self.assertEqual(self.client.get(self.url, {'verify': 1}).data['verification'], 'passed')
        AuditEvent.objects.update(status=403)
        self.assertEqual(self.client.get(self.url, {'verify': 1}).data['verification'], 'mismatch')
        self.client.force_authenticate(get_user_model().objects.create(username='member'))
        self.assertEqual(self.client.get(self.url, {'verify': 1}).status_code, 403)
