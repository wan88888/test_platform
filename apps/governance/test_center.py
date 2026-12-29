from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.utils import timezone
from requests import Response
from rest_framework.test import APITestCase

from apps.api_testing.models import ApiCollection, ApiProject, ApiRequest, Environment, TestExecution, TestSuite, TestSuiteRequest
from apps.app_automation.models import AppDevice, AppProject, AppTestCase, AppTestExecution
from apps.perf_testing.models import PerfExecution, PerfProject, PerfScenario
from apps.requirement_analysis.models import AnalysisTask, FeishuCaseExport, RequirementDocument, TestCaseGenerationTask
from apps.ui_automation.models import (
    AIExecutionRecord, TestCase as UiCase, TestCaseExecution, TestExecution as SuiteExecution, UiProject,
)


class CenterTests(APITestCase):
    center = '/api/governance/center/'
    inbox = '/api/governance/inbox/'
    preflight = '/api/governance/preflight/'

    def setUp(self):
        self.user, self.other = [get_user_model().objects.create(username=name) for name in ('one', 'two')]
        self.client.force_authenticate(self.user)
        self.project = ApiProject.objects.create(name='API', owner=self.user)
        self.suite = TestSuite.objects.create(project=self.project, name='Checkout', created_by=self.user)
        self.execute = f'/api/api-testing/test-suites/{self.suite.pk}/execute/'
        self.api_check = self.preflight + f'api/{self.suite.pk}/'
        collection = ApiCollection.objects.create(project=self.project, name='Checkout')
        self.requests = []
        for i in range(2):
            req = ApiRequest.objects.create(collection=collection, created_by=self.user, name='Same name',
                                            url=f'https://example.invalid/{i}')
            TestSuiteRequest.objects.create(test_suite=self.suite, request=req, order=i)
            self.requests.append(req)

    def execution(self, owner=None, **kwargs):
        return TestExecution.objects.create(test_suite=self.suite, executed_by=owner or self.user, **kwargs)

    def test_aggregation_and_terminal_precedence(self):
        self.execution(status='RUNNING', total_requests=2, failed_requests=1)
        ui = UiProject.objects.create(owner=self.user)
        case = UiCase.objects.create(project=ui, created_by=self.user)
        TestCaseExecution.objects.create(project=ui, test_case=case, created_by=self.user,
                                         status='running', execution_logs='2/5')
        SuiteExecution.objects.create(project=ui, executed_by=self.user, status='ABORTED')
        AIExecutionRecord.objects.create(project=ui, executed_by=self.user, status='passed')
        app = AppProject.objects.create(owner=self.user)
        mobile = AppTestCase.objects.create(project=app, created_by=self.user)
        AppTestExecution.objects.create(test_case=mobile, user=self.user, status='completed', result='failed')
        perf = PerfProject.objects.create(owner=self.user)
        scenario = PerfScenario.objects.create(name='Perf', project=perf, created_by=self.user)
        PerfExecution.objects.create(scenario=scenario, project=perf, executed_by=self.user,
                                     status='COMPLETED', sla_result='FAILED', execution_no='perf1')
        TestCaseGenerationTask.objects.create(created_by=self.user, task_id='AI1', status='reviewing', progress=60)
        doc = RequirementDocument.objects.create(uploaded_by=self.user, title='Doc')
        AnalysisTask.objects.create(document=doc, task_id='doc1', status='pending')
        rows = {item['kind']: item for item in self.client.get(self.center).data['results']}
        self.assertEqual(len(rows), 8)
        self.assertEqual([rows[k]['progress'] for k in ['api', 'ui', 'ai']], [50, 40, 60])
        self.assertEqual(rows['suite']['status'], 'stopped')
        self.assertEqual(rows['analysis']['status'], 'pending')
        self.assertEqual(self.client.get(self.inbox).data['running'], 3)
        failed = self.client.get(self.center, {'status': 'failed'}).data
        self.assertEqual({item['kind'] for item in failed['results']}, {'app', 'perf'})

    def test_permissions_private_and_revocation(self):
        self.project.members.add(self.other)
        row = self.execution(owner=self.other, status='FAILED')
        private = TestCaseGenerationTask.objects.create(created_by=self.other, task_id='AI1')
        self.assertEqual(self.client.get(self.center).data['count'], 0)
        self.assertEqual(self.client.get(self.center, {'scope': 'all'}).data['count'], 1)
        self.assertEqual(self.client.get(self.center + f'ai/{private.pk}/').status_code, 404)
        url = self.center + f'api/{row.pk}/'
        self.assertFalse(self.client.get(url).data['own'])
        self.client.force_authenticate(self.other)
        self.assertEqual(len(self.client.get(self.inbox).data['results']), 1)
        self.project.members.remove(self.other)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.assertEqual(self.client.get(self.inbox).data['results'], [])
        self.assertEqual(self.client.post(self.api_check).status_code, 404)
        self.client.force_authenticate(None)
        self.assertIn(self.client.get(self.center).status_code, [401, 403])

    def test_paged_search_and_inbox_limits(self):
        TestExecution.objects.bulk_create([
            TestExecution(test_suite=self.suite, executed_by=self.user, status='COMPLETED') for _ in range(105)
        ])
        opts = {'q': 'check', 'kind': 'api'}
        first = self.client.get(self.center, opts).data
        last = self.client.get(self.center, dict(opts, page=6)).data
        self.assertEqual((first['count'], len(first['results']), len(last['results'])), (105, 20, 5))
        self.assertEqual(len(self.client.get(self.inbox).data['results']), 100)
        self.assertEqual(self.client.get(self.center, {'page': 0}).status_code, 400)
        self.assertEqual(self.client.get(self.center, {'kind': 'bad'}).status_code, 400)

    def test_notice_preferences_are_account_local(self):
        self.execution(status='FAILED', end_time=timezone.now() - timedelta(days=8))
        row = self.execution(status='FAILED')
        self.execution(status='COMPLETED')
        self.assertEqual(len(self.client.get(self.inbox).data['results']), 2)
        options = {'interval': 30, 'scope': 'all', 'modules': ['api'], 'notify': 'failed'}
        response = self.client.patch(self.inbox, options, format='json')
        self.assertEqual(len(response.data['results']), 1)
        self.assertFalse(response.data['results'][0]['read'])
        self.client.post(self.inbox, {'keys': [f'api:{row.pk}']}, format='json')
        self.assertTrue(self.client.get(self.inbox).data['results'][0]['read'])
        self.assertEqual(self.client.patch(self.inbox, {'interval': 1}, format='json').status_code, 400)
        self.assertEqual(self.client.patch(self.inbox, {'notify': 'off'}, format='json').data['results'], [])
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(self.inbox).data['options']['scope'], 'mine')

    def test_ui_diagnostics_safe_images_and_blocked_steps(self):
        ui = UiProject.objects.create(owner=self.user)
        case = UiCase.objects.create(project=ui, created_by=self.user)
        row = TestCaseExecution.objects.create(
            project=ui, test_case=case, created_by=self.user, status='failed',
            error_message='access_token: secret123', execution_logs='Bearer secret123',
            screenshots=[{'url': 'https://example.invalid'}, {'url': 'data:image/png;base64,AA=='}])
        detail = self.client.get(self.center + f'ui/{row.pk}/')
        self.assertNotIn(b'secret123', detail.content)
        self.assertEqual(detail.data['images'], ['data:image/png;base64,AA=='])
        self.assertEqual(detail.data['retry']['id'], case.pk)
        check = self.client.post(self.preflight + f'ui/{case.pk}/', {'engine': 'unknown'}, format='json')
        self.assertFalse(check.data['passed'])
        self.assertEqual([c['code'] for c in check.data['checks'] if c['level'] == 'error'], ['steps', 'engine'])

    def test_device_check_is_read_only_and_project_specific(self):
        project = AppProject.objects.create(owner=self.user)
        case = AppTestCase.objects.create(project=project, created_by=self.user, ui_flow={'steps': [{'type': 'click'}]})
        url = self.preflight + f'app/{case.pk}/'
        device = AppDevice.objects.create(project=project, device_id='serial', status='online', locked_by=self.other)
        params = {'device_id': device.device_id}
        self.assertFalse(self.client.post(url, params, format='json').data['passed'])
        device.locked_by = None
        device.save()
        self.assertTrue(self.client.post(url, params, format='json').data['passed'])
        device.project = AppProject.objects.create(owner=self.user)
        device.save()
        self.assertFalse(self.client.post(url, params, format='json').data['passed'])
        self.assertFalse(AppTestExecution.objects.exists())

    def test_environment_check_honors_extraction_order(self):
        first, second = self.requests
        first.extract_rules = [{'name': 'extracted'}]
        first.save()
        second.headers = [{'value': '{{extracted}}'}, {'value': '{{ACCESS_TOKEN}}'},
                          {'value': '{{disabled}}', 'enabled': False}]
        second.save()
        response = self.client.post(self.api_check, {}, format='json')
        self.assertEqual(response.data['checks'][-1], dict(code='variables', level='warning', info='ACCESS_TOKEN'))
        self.assertFalse(TestExecution.objects.exists())

    @patch('apps.api_testing.views.requests.request')
    def test_empty_json_response_does_not_trigger_retry(self, send):
        response = Response()
        response.status_code = 204
        response.headers['Content-Type'] = 'application/json'
        response._content = b''
        send.return_value = response
        result = self.client.post(self.execute, {}, format='json')
        self.assertEqual(result.status_code, 200, result.data)
        self.assertEqual(result.data['passed_requests'], 2)
        self.assertEqual(result.data['failed_requests'], 0)

    @patch('apps.api_testing.views.requests.request')
    def test_retry_only_failed_even_with_duplicate_names(self, send):
        response = Response()
        response.status_code = 200
        response._content = b'{}'
        send.side_effect = [response, ValueError('offline'), response]
        first = self.client.post(self.execute, {}, format='json')
        self.assertEqual(first.status_code, 200, first.data)
        self.assertEqual(first.data['failed_requests'], 1)
        row = TestExecution.objects.get()
        self.assertEqual(row.results[1]['request_id'], self.requests[1].pk)
        detail = self.client.get(self.center + f'api/{row.pk}/').data
        opts = detail['retry']['params']
        self.assertTrue(self.client.post(self.api_check, opts, format='json').data['passed'])
        retry = self.client.post(self.execute, opts, format='json')
        self.assertEqual(retry.data['total_requests'], 1)
        self.assertEqual(send.call_count, 3)
        self.assertEqual(send.call_args.kwargs['url'], self.requests[1].url)
        TestSuiteRequest.objects.filter(request=self.requests[1]).update(enabled=False)
        self.assertFalse(self.client.post(self.api_check, opts, format='json').data['passed'])
        self.assertEqual(self.client.post(self.execute, opts, format='json').status_code, 400)
        self.assertEqual(send.call_count, 3)

    @patch('apps.api_testing.views.requests.request')
    def test_legacy_or_foreign_retry_never_falls_back_to_all(self, send):
        legacy = self.execution(status='FAILED', failed_requests=1, results=[{'passed': False}])
        foreign = self.execution(owner=self.other, status='FAILED', failed_requests=1,
                                 results=[{'passed': False, 'request_id': self.requests[0].pk}])
        for value in [legacy.pk, foreign.pk, None, True, '1']:
            res = self.client.post(self.execute, {'retry_execution': value}, format='json')
            self.assertEqual(res.status_code, 400)
        send.assert_not_called()
        self.assertEqual(TestExecution.objects.count(), 2)

    def test_malformed_environment_fails_preflight_and_execution(self):
        self.suite.environment = Environment.objects.create(
            project=self.project, created_by=self.user, name='Invalid', scope='LOCAL',
            variables=[{'key': 'NAME', 'value': 'test'}])
        self.suite.save()
        response = self.client.post(self.api_check, {}, format='json')
        self.assertFalse(response.data['passed'])
        self.assertEqual(response.data['checks'][-1]['code'], 'environment')
        self.assertEqual(self.client.post(self.execute, {}, format='json').status_code, 400)
        self.assertFalse(TestExecution.objects.exists())

    def test_restricted_environment_does_not_reveal_variables(self):
        self.project.members.add(self.other)
        self.suite.environment = Environment.objects.create(
            project=self.project, created_by=self.user, name='Secret', scope='LOCAL',
            variables={'access_token': 'credential-value'})
        self.suite.save()
        self.client.force_authenticate(self.other)
        response = self.client.post(self.api_check, {}, format='json')
        self.assertFalse(response.data['passed'])
        self.assertEqual(response.data['checks'][-1]['code'], 'environment')
        self.assertNotIn(b'credential-value', response.content)
        self.assertNotIn(b'access_token', response.content)

    @patch('apps.ui_automation.playwright_engine.PlaywrightTestEngine.check_execution_environment_sync')
    def test_browser_check_matches_execution_engine(self, verify):
        ui = UiProject.objects.create(owner=self.user)
        case = UiCase.objects.create(project=ui, created_by=self.user)
        case.steps.create(step_number=1, action_type='wait')
        path = self.preflight + f'ui/{case.pk}/'
        verify.return_value = (False, 'private server path')
        response = self.client.post(path, {'browser': 'firefox'}, format='json')
        self.assertFalse(response.data['passed'])
        self.assertNotIn(b'private server path', response.content)
        verify.assert_called_once_with('firefox')
        verify.return_value = (True, None)
        self.assertTrue(self.client.post(path, {'browser': 'firefox'}, format='json').data['passed'])
        self.assertFalse(TestCaseExecution.objects.exists())

    def test_imported_generation_only_visible_to_creator_in_shared_project(self):
        from apps.projects.models import Project
        project = Project.objects.create(name='Shared', owner=self.user)
        project.members.add(self.other)
        task = TestCaseGenerationTask.objects.create(created_by=self.other, project=project, task_id='private')
        FeishuCaseExport.objects.create(task=task)
        self.assertEqual(self.client.get(self.center, {'scope': 'all'}).data['count'], 0)
        self.assertEqual(self.client.get(self.center + f'ai/{task.pk}/').status_code, 404)
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(self.center).data['count'], 1)

    def test_notice_and_long_error_are_masked_before_truncation(self):
        self.suite.name = 'GET /?api_key=masked-value'
        self.suite.save()
        row = self.execution(status='FAILED', results=[
            {'name': 'request', 'passed': False, 'error': 'Authorization: ' + 'masked-value' * 500}])
        for path in (self.center, self.inbox, self.center + f'api/{row.pk}/'):
            response = self.client.get(path)
            self.assertNotIn(b'masked-value', response.content)
            self.assertIn(b'******', response.content)

    @patch('apps.api_testing.views.requests.request')
    def test_ambiguous_failure_ids_do_not_start_a_retry(self, send):
        row = self.execution(status='FAILED', failed_requests=2, results=[
            {'request_id': self.requests[0].pk, 'passed': False}] * 2)
        response = self.client.post(self.execute, {'retry_execution': row.pk}, format='json')
        self.assertEqual(response.status_code, 400)
        send.assert_not_called()
