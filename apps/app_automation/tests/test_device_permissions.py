from unittest.mock import patch

from django.contrib.auth import get_user_model
from rest_framework.exceptions import PermissionDenied
from rest_framework.test import APITestCase

from apps.governance.models import AuditEvent
from ..device_access import acquire, release
from ..models import (AppDevice, AppProject, AppScheduledTask, AppTestCase, AppTestExecution,
                      AppTestSuite, AppTestSuiteCase)
from ..tasks import execute_app_test_task
from ..views.device_views import update_inventory


class DevicePoolTests(APITestCase):
    base = '/api/app-automation/'
    url = base + 'devices/'

    def setUp(self):
        users = get_user_model().objects
        self.admin = users.create(username='admin', is_superuser=True)
        self.owner = users.create(username='owner')
        self.member = users.create(username='member')
        self.a = AppProject.objects.create(name='A', owner=self.owner)
        self.b = AppProject.objects.create(name='B', owner=self.owner)
        self.a.members.add(self.member)
        self.device = AppDevice.objects.create(project=self.a, device_id='a', status='online')
        self.foreign = AppDevice.objects.create(project=self.b, device_id='b', status='online')
        self.free = AppDevice.objects.create(device_id='free', status='online')
        self.case = AppTestCase.objects.create(project=self.a, created_by=self.member)
        self.detail = f'{self.url}{self.device.pk}/'
        self.client.force_authenticate(self.member)

    def test_inventory_and_dashboard(self):
        rows = self.client.get(self.url).data['results']
        self.assertEqual([row['id'] for row in rows], [self.device.pk])
        self.assertNotIn('lease_id', rows[0])
        self.assertEqual(rows[0]['project_name'], 'A')
        for device in (self.foreign, self.free):
            url = f'{self.url}{device.pk}/'
            self.assertEqual(self.client.get(url).status_code, 404)
            for action in ('lock', 'unlock', 'screenshot'):
                self.assertEqual(self.client.post(url + action + '/').status_code, 404)
        dashboard = self.base + 'dashboard/statistics/'
        self.assertEqual(self.client.get(dashboard).data['data']['devices']['total'], 1)
        self.assertEqual(self.client.get(dashboard, {'project': self.b.pk}).data['data']['devices']['total'], 0)
        self.assertEqual(self.client.post(self.url + 'discover/').status_code, 403)
        self.assertEqual(self.client.post(self.url + 'connect/').status_code, 403)
        self.assertEqual(self.client.post(self.detail + 'assign/', {'project': self.b.pk}).status_code, 403)

    def test_manual_lock_and_viewer_restrictions(self):
        self.assertEqual(self.client.post(self.detail + 'lock/').status_code, 200)
        from ..device_access import target_device
        self.assertEqual(target_device(self.member, self.a.pk, pk=self.device.pk), self.device)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.post(self.detail + 'unlock/').status_code, 403)
        self.assertEqual(self.client.post(self.detail + 'screenshot/').status_code, 403)
        result = self.client.patch(f'/api/governance/projects/app/{self.a.pk}/members/',
                                   {'user_id': self.member.pk, 'role': 'viewer'}, format='json')
        self.assertEqual(result.status_code, 200)
        self.client.force_authenticate(self.member)
        self.assertEqual(self.client.post(self.detail + 'unlock/').status_code, 200)
        for action in ('lock', 'screenshot'):
            self.assertEqual(self.client.post(self.detail + action + '/').status_code, 403)

    def test_mixed_project_execution_rejected_for_dual_member(self):
        self.b.members.add(self.member)
        suite = AppTestSuite.objects.create(project=self.a, created_by=self.member)
        AppTestSuiteCase.objects.create(test_suite=suite, test_case=self.case)
        for path in (f'test-cases/{self.case.pk}/execute/', f'test-suites/{suite.pk}/run/'):
            response = self.client.post(self.base + path, {'device_id': self.foreign.device_id})
            self.assertEqual(response.status_code, 404, response.data)
        params = dict(project=self.a.pk, task_type='TEST_CASE', test_case=self.case.pk, name='job',
                      trigger_type='INTERVAL', interval_seconds=120)
        tasks = self.base + 'scheduled-tasks/'
        self.assertEqual(self.client.post(tasks, dict(params, device=self.foreign.pk)).status_code, 400)
        response = self.client.post(tasks, dict(params, device=self.device.pk))
        self.assertEqual(response.status_code, 201, response.data)
        task = AppScheduledTask.objects.get(pk=response.data['id'])
        task.device = self.foreign
        task.save()
        task_url = f'{tasks}{task.pk}/'
        self.assertIsNone(self.client.get(task_url).data['device'])
        self.assertEqual(self.client.post(task_url + 'run_now/').status_code, 404)
        self.assertFalse(AppTestExecution.objects.exists())

    def test_quarantine_cleanup_and_audit(self):
        self.client.force_authenticate(self.admin)
        endpoint = self.detail + 'assign/'
        task = AppScheduledTask.objects.create(project=self.a, created_by=self.owner, device=self.device)
        row = AppTestExecution.objects.create(user=self.member, test_case=self.case, device=self.device)
        self.assertEqual(self.client.patch(self.detail, {'project': self.b.pk}).status_code, 400)
        self.assertEqual(self.client.delete(self.detail).status_code, 400)
        self.assertEqual(self.client.post(endpoint, {'project': None}, format='json').status_code, 400)
        AppTestExecution.objects.filter(pk=row.pk).update(status='completed')
        self.assertEqual(self.client.post(endpoint, {'project': self.b.pk, 'cleaned': True}, format='json').status_code, 400)
        self.assertEqual(self.client.post(endpoint, {'project': None}, format='json').status_code, 200)
        row.refresh_from_db()
        task.refresh_from_db()
        self.assertIsNone(row.device_id)
        self.assertEqual((task.status, task.device_id, task.next_run_time), ('PAUSED', None, None))
        self.assertEqual(self.client.post(endpoint, {'project': self.b.pk}, format='json').status_code, 400)
        result = self.client.post(endpoint, {'project': self.b.pk, 'cleaned': True}, format='json')
        self.assertEqual(result.status_code, 200, result.data)
        actions = AuditEvent.objects.filter(action='assign', status=200).order_by('pk')
        self.assertEqual(list(actions.values_list('project_id', flat=True)), [self.a.pk, self.b.pk])
        self.assertEqual(actions.first().details, {'change': 'released', 'paused_tasks': 1})
        self.client.force_authenticate(self.member)
        self.assertEqual(self.client.get(self.detail).status_code, 404)

    def test_lease_resists_stale_release_discovery_and_reassignment(self):
        self.client.force_authenticate(self.admin)
        first = acquire(self.member, self.a.pk, self.device.pk)
        with self.assertRaises(PermissionDenied):
            acquire(self.member, self.a.pk, self.device.pk)
        update_inventory('a', {'status': 'online'})
        self.assertEqual(self.client.post(self.detail + 'unlock/').status_code, 403)
        self.assertEqual(self.client.post(self.detail + 'assign/', {'project': None}, format='json').status_code, 400)
        release(first)
        second = acquire(self.member, self.a.pk, self.device.pk)
        release(first)
        self.device.refresh_from_db()
        self.assertEqual(self.device.lease_id, second.lease_id)
        release(second)

    @patch('apps.app_automation.executors.test_executor.AppTestExecutor')
    def test_worker_checks_queue_and_current_membership(self, executor):
        for device in (self.foreign, self.device):
            row = AppTestExecution.objects.create(user=self.member, test_case=self.case, device=device)
            if device == self.device:
                self.a.members.remove(self.member)
            execute_app_test_task.run(row.pk)
            row.refresh_from_db()
            self.assertEqual(row.status, 'error')
        executor.assert_not_called()

    def test_subprocess_validates_serial_lease_and_actor_again(self):
        from ..device_access import authorized_case
        row = AppTestExecution.objects.create(user=self.member, test_case=self.case, device=self.device, status='running')
        device = acquire(self.member, self.a.pk, self.device.pk)
        self.assertEqual(authorized_case(row.pk, self.case.pk, 'a', str(device.lease_id)), self.case)
        with self.assertRaises(PermissionDenied):
            authorized_case(row.pk, self.case.pk, 'b', str(device.lease_id))
        self.a.members.remove(self.member)
        with self.assertRaises(PermissionDenied):
            authorized_case(row.pk, self.case.pk, 'a', str(device.lease_id))
        release(device)
        self.assertEqual(list(AuditEvent.objects.order_by('id').values_list('action', flat=True)), ['acquire', 'release'])

    def test_recovery_requires_current_lease_and_confirmation(self):
        from io import StringIO
        from uuid import uuid4
        from django.core.management import call_command
        from django.core.management.base import CommandError
        device = acquire(self.member, self.a.pk, self.device.pk)
        row = AppTestExecution.objects.create(user=self.member, test_case=self.case, device=self.device, status='running')
        for lease, confirmed in ((uuid4(), True), (device.lease_id, False)):
            with self.assertRaises(CommandError):
                call_command('recover_app_device', str(device.pk), lease=lease, workers_stopped=confirmed)
        call_command('recover_app_device', str(device.pk), lease=device.lease_id, workers_stopped=True, stdout=StringIO())
        device.refresh_from_db()
        row.refresh_from_db()
        self.assertEqual((device.lease_id, device.status, row.status), (None, 'offline', 'stopped'))
        self.assertEqual(AuditEvent.objects.first().action, 'recover')

    @patch('apps.app_automation.tasks.execute_app_test_task.delay')
    def test_authorized_submission_and_inaccessible_project_filter(self, submit):
        submit.return_value.id = 'queued'
        response = self.client.post(self.base + f'test-cases/{self.case.pk}/execute/', {'device_id': 'a'})
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['execution']['device'], self.device.pk)
        submit.assert_called_once()
        for project in (self.b.pk, 999):
            self.assertEqual(self.client.get(self.url, {'project': project}).data['results'], [])
        self.client.force_authenticate(self.admin)
        self.assertEqual(self.client.post(f'{self.url}{self.free.pk}/screenshot/').status_code, 403)
