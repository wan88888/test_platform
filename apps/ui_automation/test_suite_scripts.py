from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from . import models


class SuiteScriptTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create(username='suite-owner')
        self.client.force_authenticate(self.user)
        self.project = models.UiProject.objects.create(name='Web', owner=self.user)
        self.suite = models.TestSuite.objects.create(name='Smoke', project=self.project)
        self.url = f'/api/ui-automation/test-suites/{self.suite.pk}/add_script/'

    def test_add_script_to_suite_from_url(self):
        script = models.TestScript.objects.create(name='Login', project=self.project)
        response = self.client.post(self.url, {'test_script_id': script.pk, 'order': 2}, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        link = self.suite.suite_scripts.get()
        self.assertEqual(link.test_script_id, script.pk)
        self.assertEqual(link.order, 2)

    def test_reject_script_from_another_project(self):
        other = models.UiProject.objects.create(name='Other', owner=self.user)
        script = models.TestScript.objects.create(name='Login', project=other)
        response = self.client.post(self.url, {'test_script_id': script.pk}, format='json')
        self.assertEqual(response.status_code, 400, response.data)
        self.assertFalse(self.suite.suite_scripts.exists())
