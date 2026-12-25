from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from apps.app_automation.models import AppProject, AppScheduledTask, AppTestCase


class TaskAccessTests(APITestCase):
    url = '/api/app-automation/scheduled-tasks/'

    def setUp(self):
        self.owner = get_user_model().objects.create(username='owner')
        self.member = get_user_model().objects.create(username='member')
        self.project = AppProject.objects.create(owner=self.owner)
        self.private = AppProject.objects.create(owner=self.owner)
        self.project.members.add(self.member)
        self.client.force_authenticate(self.member)

    def test_guessed_id_actions_and_project_filter(self):
        task = AppScheduledTask.objects.create(project=self.private, created_by=self.owner)
        url = f'{self.url}{task.pk}/'
        self.assertEqual(self.client.get(self.url, {'project': self.private.pk}).data['count'], 0)
        self.assertEqual(self.client.get(url).status_code, 404)
        for action in ('pause', 'resume', 'run_now'):
            self.assertEqual(self.client.post(url + action + '/').status_code, 404)
        self.assertEqual(self.client.delete(url).status_code, 404)
        task.refresh_from_db()
        self.assertEqual(task.status, 'ACTIVE')

    def test_create_patch_and_legacy_private_tasks(self):
        mine = AppTestCase.objects.create(project=self.project, created_by=self.owner)
        foreign = AppTestCase.objects.create(project=self.private, created_by=self.owner)
        payload = dict(project=self.project.pk, task_type='TEST_CASE', test_case=mine.pk,
                       trigger_type='INTERVAL', interval_seconds=120, name='run')
        self.assertEqual(self.client.post(self.url, dict(payload, project=self.private.pk)).status_code, 400)
        self.assertEqual(self.client.post(self.url, dict(payload, test_case=foreign.pk)).status_code, 400)
        response = self.client.post(self.url, payload)
        self.assertEqual(response.status_code, 201, response.data)
        url = f"{self.url}{response.data['id']}/"
        self.assertEqual(self.client.patch(url, {'test_case': foreign.pk}).status_code, 400)
        self.assertEqual(self.client.post(url + 'pause/').status_code, 200)
        legacy = AppScheduledTask.objects.create(created_by=self.owner)
        self.assertEqual(self.client.get(f'{self.url}{legacy.pk}/').status_code, 404)
        self.client.force_authenticate(self.owner)
        self.assertEqual(self.client.get(f'{self.url}{legacy.pk}/').status_code, 200)

    def test_task_resource_picker_and_legacy_mixed_suite(self):
        from apps.app_automation.models import AppTestSuite, AppTestSuiteCase
        case = AppTestCase.objects.create(name='private-secret', project=self.private, created_by=self.owner)
        suite = AppTestSuite.objects.create(project=self.project, created_by=self.owner)
        AppTestSuiteCase.objects.create(test_suite=suite, test_case=case)
        task = AppScheduledTask.objects.create(project=self.project, created_by=self.owner, test_suite=suite)
        response = self.client.post(f'{self.url}{task.pk}/run_now/')
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.client.patch(f'/api/app-automation/test-cases/{case.pk}/',
                                          {'project': self.project.pk}).status_code, 404)
        detail = self.client.get(f'/api/app-automation/test-suites/{suite.pk}/')
        self.assertEqual(detail.status_code, 200)
        self.assertNotIn(case.name, detail.content.decode())
