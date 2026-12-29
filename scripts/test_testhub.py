"""Offline regression tests: python -m unittest scripts.test_testhub."""
import contextlib
import io
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import MagicMock, call, patch

from scripts import testhub as services


class ServiceManagerTests(unittest.TestCase):
    def setUp(self):
        self.stack = contextlib.ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(contextlib.redirect_stdout(io.StringIO()))
        root = Path(self.stack.enter_context(tempfile.TemporaryDirectory()))
        self.stack.enter_context(patch.multiple(
            services, RUN=root, STATE=root / 'state.json', LOGS=root / 'logs',
        ))

    def command(self, *args):
        with patch.object(sys, 'argv', ['testhub.sh', *args]):
            return services.main()

    def test_full_environment_and_services(self):
        with patch.dict(os.environ, REDIS_URL='redis://example.test/2'):
            env = services.environment()
        self.assertEqual(env['DJANGO_SETTINGS_MODULE'], 'backend.settings')
        self.assertEqual(env['REDIS_URL'], 'redis://example.test/2')
        self.assertEqual(env['TESTHUB_BACKEND_URL'], 'http://127.0.0.1:8000')
        self.assertEqual(services.PORTS, {'frontend': 3000, 'backend': 8000})
        self.assertEqual(set(services.commands()), {'frontend', 'backend', 'worker', 'scheduler'})

    def test_retired_mode_cannot_start_or_stop_services(self):
        for args in [('start', 'local'), ('restart', 'local'), ('doctor', 'local'), ('logs', '--mode', 'local')]:
            with self.subTest(args=args), contextlib.redirect_stderr(io.StringIO()), \
                    patch.object(services, 'locked') as lock, self.assertRaises(SystemExit) as error:
                self.command(*args)
            self.assertEqual(error.exception.code, 2)
            lock.assert_not_called()

    def test_default_and_explicit_full_support_old_stopped_state(self):
        services.save({'mode': 'local', 'services': {}})
        self.assertEqual(services.load()['mode'], 'full')
        with patch.object(services, 'check_runtime'), patch.object(services, 'check_django') as check, \
                patch.object(services, 'start') as start:
            for args in [('restart',), ('start',), ('start', 'full'), ('restart', 'full')]:
                self.command(*args)
                start.assert_called_once_with()
                start.reset_mock()
            self.assertEqual(check.call_count, 4)

    def test_busy_port_fails_before_initialization(self):
        with socket.socket() as listener, patch.object(services, 'check_django') as setup:
            listener.bind((services.HOST, 0))
            listener.listen()
            port = listener.getsockname()[1]
            with patch.dict(services.PORTS, backend=port):
                with self.assertRaisesRegex(SystemExit, str(port)):
                    self.command('start')
            setup.assert_not_called()

    def test_lock_rejects_concurrent_mutation(self):
        with services.locked(), self.assertRaisesRegex(SystemExit, '正在执行'):
            self.command('stop')

    def test_bad_state_is_rejected(self):
        services.STATE.write_text('{"mode":"full","services":{"backend":{"pid":-1}}}')
        with self.assertRaisesRegex(SystemExit, '状态文件无效'):
            self.command('stop')

    def test_recycled_pid_is_never_signalled(self):
        with subprocess.Popen(['sleep', '30'], start_new_session=True) as other:
            try:
                info = {'pid': other.pid, 'created': 1.0}
                services.save({'mode': 'full', 'services': {'backend': info}})
                self.command('stop')
                self.command('stop')
                self.assertIsNone(other.poll())
                self.assertEqual(services.load()['services'], {})
            finally:
                other.terminate()

    def test_child_exit_rolls_back_its_sibling(self):
        commands = {'backend': ['sleep', '30'], 'frontend': [sys.executable, '-c', 'exit(1)']}
        children = []
        popen = services.psutil.Popen

        def launch(*args, **kwargs):
            children.append(popen(*args, **kwargs))
            return children[-1]

        with patch.object(services, 'commands', return_value=commands), \
                patch.object(services.psutil, 'Popen', side_effect=launch), \
                patch.object(services, 'responds', return_value=False):
            with self.assertRaisesRegex(SystemExit, 'frontend'):
                services.start()
        self.assertFalse((services.RUN / 'starting.json').exists())
        self.assertFalse((services.LOGS / 'worker.log').exists())
        self.assertFalse((services.LOGS / 'scheduler.log').exists())
        self.assertEqual(len(children), 2)
        self.assertTrue(all(p.poll() is not None for p in children))
        self.assertEqual(services.load()['services'], {})

    def test_diagnostics_skip_startup_recovery(self):
        with patch.object(services.subprocess, 'run') as run:
            services.check_django()
            self.assertEqual(run.call_args.kwargs['env']['RUN_MAIN'], 'false')
            self.assertNotIn('--init', run.call_args.args[0])

    def test_inherited_celery_overrides_do_not_redirect_tasks(self):
        keys = ('CELERY_BROKER_URL', 'CELERY_BROKER_READ_URL',
                'CELERY_BROKER_WRITE_URL', 'CELERY_RESULT_BACKEND')
        with patch.dict(os.environ, dict.fromkeys(keys, 'redis://other.test/3'), DEBUG='False'):
            self.assertFalse(set(keys).intersection(services.environment()))
            self.assertEqual(services.environment()['DEBUG'], 'False')

    def test_invalid_process_identity_rejected(self):
        for pid, created in ((2**63, 10), (99, '123'), (99, -1), (99, float('nan'))):
            with self.subTest(pid=pid, created=created):
                info = {'pid': pid, 'created': created}
                services.save({'mode': 'full', 'services': {'backend': info}})
                with self.assertRaisesRegex(SystemExit, '状态文件无效'):
                    self.command('stop')

    def test_live_foreign_process_with_matching_pid_and_timestamp_is_ignored(self):
        for cwd, expected in ((services.RUN, ['sleep', '30']), (services.ROOT, ['sleep', '45'])):
            with self.subTest(cwd=cwd), patch.object(services, 'commands', return_value={'backend': expected}):
                proc = services.psutil.Popen(['sleep', '30'], cwd=cwd, start_new_session=True)
                try:
                    info = {'pid': proc.pid, 'created': proc.create_time()}
                    services.save({'mode': 'full', 'services': {'backend': info}})
                    self.command('stop')
                    self.assertIsNone(proc.poll())
                finally:
                    if proc.poll() is None:
                        proc.terminate()
                    proc.wait()

    def test_interrupted_start_is_recoverable(self):
        pending = services.RUN / 'starting.json'
        with patch.object(services, 'commands', return_value={'backend': ['sleep', '30']}):
            proc = services.psutil.Popen(['sleep', '30'], cwd=services.ROOT, start_new_session=True)
            try:
                info = {'pid': proc.pid, 'created': proc.create_time()}
                services.save({'mode': 'full', 'services': {'backend': info}}, pending)
                with self.assertRaisesRegex(SystemExit, '异常中断'):
                    self.command('start')
                self.command('stop')
                self.assertFalse(pending.exists())
                self.assertIsNotNone(proc.poll())
            finally:
                if proc.poll() is None:
                    proc.terminate()
                proc.wait()

    def test_unhealthy_running_instance_requires_restart(self):
        services.save({'mode': 'full', 'services': {'backend': {'pid': 99, 'created': 1.0}}})
        with patch.object(services, 'running', return_value=True), patch.object(services, 'status', return_value=False), \
                patch.object(services, 'start') as start, self.assertRaisesRegex(SystemExit, 'restart'):
            self.command('start')
        start.assert_not_called()

    def test_restart_runs_preflight_before_stopping(self):
        services.save({'mode': 'full', 'services': {'backend': {'pid': 99, 'created': 1.0}}})
        with patch.object(services, 'running', return_value=True), \
                patch.object(services, 'check_runtime'), \
                patch.object(services, 'check_django', side_effect=SystemExit('broken')) as check, \
                patch.object(services, 'stop') as stop:
            with self.assertRaisesRegex(SystemExit, 'broken'):
                self.command('restart')
            check.assert_called_once_with()
            stop.assert_not_called()

    def test_requires_postgresql(self):
        from scripts import testhub_setup as setup

        with patch.object(setup, 'connection', MagicMock(vendor='sqlite')):
            with self.assertRaisesRegex(SystemExit, 'PostgreSQL'):
                setup.check_services()

    def test_redis_failure_blocks_startup_before_migration_checks(self):
        from scripts import testhub_setup as setup

        db = MagicMock(vendor='postgresql', settings_dict={'OPTIONS': {}})
        with patch.object(setup, 'connection', db), patch.object(setup, 'settings', MagicMock(REDIS_URL='redis://example.test/2')), \
                patch('redis.Redis.from_url', side_effect=ConnectionError), \
                patch.object(setup, 'call_command') as command, self.assertRaisesRegex(SystemExit, 'Redis'):
            setup.check_services()
        command.assert_not_called()

    def test_checks_schema_without_writes(self):
        from scripts import testhub_setup as setup

        db = MagicMock(vendor='postgresql', settings_dict={'OPTIONS': {}})
        with patch.object(setup, 'connection', db), patch.object(setup, 'settings', MagicMock(REDIS_URL='redis://example.test/2')), \
                patch('redis.Redis.from_url') as redis, patch.object(setup, 'call_command') as command:
            setup.check_services()
            db.cursor.return_value.__enter__.return_value.execute.assert_called_once_with('SELECT 1')
            redis.return_value.__enter__.return_value.ping.assert_called_once_with()
            self.assertEqual(command.call_args_list, [
                call('makemigrations', check=True, dry_run=True, interactive=False, verbosity=0),
                call('migrate', check=True, interactive=False, verbosity=0),
            ])
            command.side_effect = [None, SystemExit(1)]
            with self.assertRaisesRegex(SystemExit, 'migrate'):
                setup.check_services()

    def test_postgresql_redis_and_archive_settings(self):
        env = dict(os.environ, DB_NAME='example', DB_USER='tester', DB_PASSWORD='fixture',
                   DB_HOST='db.example.test', DB_PORT='5544', DEBUG='True', SECRET_KEY='fixture-key',
                   AUDIT_STORE_URL='', DEBUG_AUDIT_DIR='fixture-archive')
        subprocess.run([sys.executable, '-c', """
from backend import settings
assert settings.SECRET_KEY == 'fixture-key'
assert settings.AUDIT_STORE_LOCAL == settings.BASE_DIR / 'fixture-archive'
assert settings.CHANNEL_LAYERS['default']['BACKEND'] == 'channels_redis.core.RedisChannelLayer'
db = settings.DATABASES['default']
assert db['ENGINE'] == 'django.db.backends.postgresql'
assert [db[k] for k in ('NAME', 'USER', 'PASSWORD', 'HOST', 'PORT')] == [
    'example', 'tester', 'fixture', 'db.example.test', '5544']
assert 'charset' not in db.get('OPTIONS', {})
assert 'init_command' not in db.get('OPTIONS', {})
"""], env=env, cwd=services.ROOT, check=True)
