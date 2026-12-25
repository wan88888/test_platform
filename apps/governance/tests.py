from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from apps.api_testing.models import ApiCollection, ApiRequest, Environment, RequestHistory
from apps.app_automation.models import AppTestExecution, AppTestCase, AppProject, AppScheduledTask
from apps.executions.models import TestPlan, TestRun, TestRunCase
from apps.perf_testing.models import PerfExecution, PerfProject, PerfScenario
from apps.projects.models import Project, ProjectMember
from apps.testcases.models import TestCase
from apps.ui_automation.models import UiProject, TestCase as UiCase
from .access import PROJECTS, project_model, role_map, scoped
from .models import AuditEvent


class GovernanceTests(APITestCase):
    def setUp(self):
        self.owner, self.member, self.outsider = [
            get_user_model().objects.create(username=name) for name in ('owner', 'member', 'other')]
        self.client.force_authenticate(self.owner)
        self.project = Project.objects.create(owner=self.owner, name='A')
        self.private = Project.objects.create(owner=self.outsider, name='B')
        self.project.members.add(self.member)

    def change(self, module, project, role, method='patch'):
        url = f'/api/governance/projects/{module}/{project.pk}/members/'
        return getattr(self.client, method)(url, {'user_id': self.member.pk, 'role': role}, format='json')

    def test_membership_lifecycle_and_isolation_across_namespaces(self):
        for module in PROJECTS:
            with self.subTest(module=module):
                project = project_model(module).objects.create(owner=self.owner, name='team')
                self.assertEqual(self.change(module, project, 'viewer', 'post').status_code, 200)
                self.assertEqual(role_map(module, self.member)[project.pk], 'viewer')
                self.assertEqual(self.change(module, project, 'owner').status_code, 400)
                self.client.force_authenticate(self.member)
                self.assertEqual(self.change(module, project, 'admin').status_code, 403)
                self.client.force_authenticate(self.owner)
                self.assertEqual(self.change(module, project, 'admin').status_code, 200)
                self.assertEqual(role_map(module, self.member)[project.pk], 'admin')
                project.members.remove(self.member)
                self.assertNotIn(project.pk, role_map(module, self.member))
                project.members.add(self.member)
                self.assertEqual(role_map(module, self.member)[project.pk], 'tester')
                self.assertEqual(self.change(module, project, None, 'delete').status_code, 204)
                self.assertNotIn(project.pk, role_map(module, self.member))

    def test_manager_audit_and_denied_write(self):
        self.change('projects', self.project, 'viewer')
        self.client.force_authenticate(self.member)
        r = self.client.patch(f'/api/projects/{self.project.pk}/', {'name': 'secret-value'})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client.get('/api/governance/audit/').data['count'], 0)
        self.assertEqual(self.client.get(f'/api/projects/{self.private.pk}/').status_code, 404)
        self.assertEqual([p['id'] for p in self.client.get('/api/projects/all/').data], [self.project.pk])
        self.client.force_authenticate(self.owner)
        response = self.client.get('/api/governance/audit/')
        self.assertEqual({r['status'] for r in response.data['results']}, {200, 403})
        self.assertNotIn('secret-value', response.content.decode())
        self.assertEqual(response.data['results'][-1]['details']['previous_role'], 'tester')
        self.assertTrue(AuditEvent.objects.filter(status=404).exists())
        self.assertEqual(self.client.delete('/api/governance/audit/').status_code, 405)

    def test_plan_links_validated_before_sync_and_patch_preserves_results(self):
        case = TestCase.objects.create(project=self.project, author=self.owner, title='ok')
        hidden = TestCase.objects.create(project=self.private, author=self.outsider, title='hidden')
        url = '/api/executions/plans/'
        payload = {'name': 'release', 'projects': [self.project.pk], 'testcases': [case.pk]}
        self.assertEqual(self.client.post(url, dict(payload, testcases=[hidden.pk]), format='json').status_code, 400)
        self.assertFalse(TestPlan.objects.exists())
        response = self.client.post(url, payload, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        plan = TestPlan.objects.get()
        run_case = TestRunCase.objects.get()
        detail = f'{url}{plan.pk}/'
        self.assertEqual(self.client.patch(detail, {'name': 'updated'}, format='json').status_code, 200)
        self.assertTrue(TestRunCase.objects.filter(pk=run_case.pk).exists())
        self.assertEqual(self.client.get(detail).data['project_ids'], [self.project.pk])
        plan.projects.add(self.private)
        self.assertEqual(self.client.get(detail).status_code, 404)
        self.assertEqual(self.client.get(url).data['count'], 0)
        self.assertEqual(self.client.delete(detail).status_code, 404)
        self.assertTrue(TestRun.objects.exists())

    def test_run_role_and_project_mismatch(self):
        plan = TestPlan.objects.create(name='x', creator=self.owner)
        plan.projects.add(self.project)
        run = TestRun.objects.create(project=self.project, test_plan=plan, creator=self.owner, assignee=self.owner)
        case = TestCase.objects.create(project=self.project, author=self.owner, title='ok')
        row = TestRunCase.objects.create(test_run=run, testcase=case)
        url = f'/api/executions/run_cases/{row.pk}/'
        self.client.force_authenticate(self.member)
        membership = ProjectMember.objects.get(project=self.project)
        for role, expected in [('viewer', 403), ('developer', 200)]:
            membership.role = role
            membership.save()
            self.assertEqual(self.client.patch(url + 'update_status/', {'status': 'passed'}).status_code, expected)
            self.assertEqual(self.client.delete(url).status_code, 403)
        self.assertEqual(row.history.count(), 1)
        self.project.members.remove(self.member)
        self.assertEqual(self.client.get(url + 'history/').status_code, 404)

    def test_app_dashboard_tasks_and_revocation(self):
        project = AppProject.objects.create(owner=self.owner)
        project.members.add(self.member)
        private = AppProject.objects.create(owner=self.outsider)
        for p in (project, private):
            case = AppTestCase.objects.create(project=p, created_by=p.owner, name=p.owner.username)
            AppTestExecution.objects.create(test_case=case, user=p.owner)
        task = AppScheduledTask.objects.create(project=project, created_by=self.member)
        self.change('app', project, 'viewer')
        self.client.force_authenticate(self.member)
        root = '/api/app-automation/'
        self.assertEqual(self.client.get(root + 'dashboard/statistics/').data['data']['executions']['total'], 1)
        self.assertEqual(self.client.get(root + 'executions/').data['count'], 1)
        self.assertEqual(self.client.post(root + f'scheduled-tasks/{task.pk}/pause/').status_code, 403)
        self.assertFalse(scoped(AppScheduledTask.objects.all(), self.member, 'edit').exists())
        self.assertEqual(self.client.get(root + f'executions/{AppTestExecution.objects.get(user=self.outsider).pk}/report/').status_code, 404)

    def test_ui_run_and_steps(self):
        project = UiProject.objects.create(owner=self.owner, name='shared')
        project.members.add(self.member)
        case = UiCase.objects.create(project=project, name='case', created_by=self.owner)
        self.change('ui', project, 'viewer')
        self.client.force_authenticate(self.member)
        root = '/api/ui-automation/'
        self.assertEqual(self.client.get(root + 'test-case-steps/').status_code, 200)
        r = self.client.post(root + f'test-cases/{case.pk}/run/', {}, format='json')
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.client.patch(root + f'test-cases/{case.pk}/', {'name': 'new'}).status_code, 403)

    def test_api_history_and_secret_protection(self):
        project = project_model('api').objects.create(owner=self.owner, name='api')
        project.members.add(self.member)
        collection = ApiCollection.objects.create(project=project)
        api = ApiRequest.objects.create(collection=collection, created_by=self.owner, headers={'Authorization': 'private-value'})
        env = Environment.objects.create(scope='LOCAL', project=project, created_by=self.owner,
                                         variables={'password': 'private-value'})
        RequestHistory.objects.create(request=api, executed_by=self.owner, request_data={})
        self.client.force_authenticate(self.member)
        root = '/api/api-testing/'
        for path in ('requests/', 'environments/'):
            self.assertNotIn('private-value', self.client.get(root + path).content.decode())
        self.assertEqual(self.client.patch(root + f'environments/{env.pk}/', {'name': 'change'}).status_code, 403)
        self.assertEqual(self.client.post(root + f'requests/{api.pk}/execute/',
                                          {'environment_id': env.pk}).status_code, 403)
        self.assertEqual(self.client.post(root + f'requests/{api.pk}/execute/',
                                          {'url': 'https://example.test/'}).status_code, 403)
        self.assertEqual(self.client.post(root + 'histories/clear/').status_code, 403)
        self.client.force_authenticate(self.owner)
        self.change('api', project, 'admin')
        self.client.force_authenticate(self.member)
        self.assertTrue(self.client.get(root + 'histories/').data['can_clear'])
        self.assertEqual(self.client.post(root + 'histories/clear/').data['deleted_count'], 1)

    def test_perf_compares_and_share_token_scoped_to_execution(self):
        project = PerfProject.objects.create(name='team', owner=self.owner)
        scenario = PerfScenario.objects.create(project=project, name='scenario', created_by=self.owner)
        first, second = [PerfExecution.objects.create(project=project, scenario=scenario,
                         execution_no=no, executed_by=self.owner) for no in ['a', 'b']]
        token = first.generate_share_token(1)
        root = '/api/perf-testing/'
        project.members.add(self.member)
        self.change('perf', project, 'viewer')
        self.client.force_authenticate(self.member)
        self.assertEqual(self.client.get(root + f'executions/{first.pk}/ai-analysis/').status_code, 403)
        self.client.force_authenticate(None)
        from tempfile import NamedTemporaryFile
        from unittest.mock import patch
        with NamedTemporaryFile('w') as stream:
            stream.write('report')
            stream.flush()
            with patch('apps.perf_testing.views._ensure_report_file', return_value=(stream.name, None)):
                result = self.client.get(root + f'executions/{first.pk}/report/', {'token': token})
                self.assertEqual(result.content, b'report')
        event = AuditEvent.objects.get(module='perf', project_id=project.pk, action='report')
        self.assertIsNone(event.actor_id)
        self.assertTrue(event.details['shared'])
        self.assertNotIn(token, str(event.details))
        self.client.force_authenticate(self.outsider)
        self.assertEqual(self.client.get(root + 'executions/dashboard/').data['total_executions'], 0)
        self.assertEqual(self.client.get(root + f'scenarios/{scenario.pk}/').status_code, 404)
        for user in (self.outsider, None):
            self.client.force_authenticate(user)
            response = self.client.get(root + f'executions/{second.pk}/report/', {'token': token})
            self.assertEqual(response.status_code, 404)

    def test_staff_flag_does_not_grant_global_access(self):
        self.outsider.is_staff = True
        self.outsider.save()
        self.client.force_authenticate(self.outsider)
        self.assertEqual(self.client.get(f'/api/projects/{self.project.pk}/').status_code, 404)
        self.assertEqual(self.client.post('/api/requirement-analysis/ai-models/', {}).status_code, 403)
        self.assertEqual(self.client.delete(f'/api/users/users/{self.owner.pk}/').status_code, 404)
        self.outsider.is_superuser = True
        self.outsider.save()
        self.assertEqual(self.client.get(f'/api/projects/{self.project.pk}/').status_code, 200)

    def test_app_element_links_and_template_preview_follow_membership(self):
        from tempfile import TemporaryDirectory
        from types import SimpleNamespace
        from apps.app_automation.models import AppElement
        from apps.app_automation.utils.image_helpers import new_image, pending_upload, template_file
        from rest_framework.exceptions import ValidationError
        project = AppProject.objects.create(owner=self.owner)
        project.members.add(self.member)
        other = AppProject.objects.create(owner=self.owner)
        case = AppTestCase.objects.create(project=project, created_by=self.owner)
        with TemporaryDirectory() as root, self.settings(BASE_DIR=root):
            req = SimpleNamespace(user=self.owner)
            file = new_image(req, 'common', '.png')
            file.parent.mkdir(parents=True)
            file.write_bytes(b'image')
            path = 'common/' + file.name
            self.assertTrue(pending_upload(req, path))
            self.assertFalse(pending_upload(SimpleNamespace(user=self.member), path))
            with self.assertRaises(ValidationError):
                template_file('../outside.png')
            element = AppElement.objects.create(project=other, created_by=self.owner, element_type='image',
                                                 config={'image_path': path})
            url = f'/api/app-automation/test-cases/{case.pk}/'
            body = {'ui_flow': {'steps': [{'element_id': element.pk}]}}
            self.assertEqual(self.client.patch(url, body, format='json').status_code, 400)
            self.client.force_authenticate(self.member)
            url_image = '/app-automation-templates/' + path
            self.assertEqual(self.client.get(url_image).status_code, 404)
            element.project = project
            element.save()
            self.assertEqual(self.client.patch(url, body, format='json').status_code, 200)
            self.assertEqual(b''.join(self.client.get(url_image).streaming_content), b'image')
            project.members.remove(self.member)
            self.assertEqual(self.client.get(url_image).status_code, 404)

    def test_auth_opaque_mask_roundtrip(self):
        project = project_model('api').objects.create(owner=self.owner, name='api')
        collection = ApiCollection.objects.create(project=project)
        auth = {'type': 'custom', 'value': 'opaque-secret'}
        api = ApiRequest.objects.create(collection=collection, created_by=self.owner, auth=auth)
        url = f'/api/api-testing/requests/{api.pk}/'
        response = self.client.get(url)
        self.assertNotIn('opaque-secret', response.content.decode())
        self.assertEqual(self.client.patch(url, {'auth': response.data['auth']}, format='json').status_code, 200)
        api.refresh_from_db()
        self.assertEqual(api.auth, auth)

    def test_project_form_member_change_audited(self):
        project = AppProject.objects.create(owner=self.owner, name='team')
        response = self.client.patch(f'/api/app-automation/projects/{project.pk}/',
                                     {'members': [self.member.pk]}, format='json')
        self.assertEqual(response.status_code, 200)
        event = AuditEvent.objects.get(module='app', project_id=project.pk)
        self.assertEqual(event.details, {'added': [self.member.pk], 'removed': []})

    def test_perf_bulk_step_save_matches_secrets_by_step_id(self):
        from apps.perf_testing.models import PerfScenarioStep
        project = PerfProject.objects.create(name='team', owner=self.owner)
        scenario = PerfScenario.objects.create(project=project, name='scenario', created_by=self.owner)
        step = PerfScenarioStep.objects.create(scenario=scenario, name='query', url='https://example.test',
                                                headers={'Authorization': 'opaque-secret'})
        url = f'/api/perf-testing/scenarios/{scenario.pk}/'
        response = self.client.get(url)
        self.assertNotIn('opaque-secret', response.content.decode())
        data = response.data['steps']
        result = self.client.post(url + 'save-steps/', {'steps': data}, format='json')
        self.assertEqual(result.status_code, 200, result.data)
        self.assertNotIn('opaque-secret', result.content.decode())
        updated = scenario.steps.get()
        self.assertEqual(updated.headers, step.headers)
        self.assertEqual(result.data['steps'][0]['id'], updated.id)
        data[0]['id'] = updated.id + 10
        self.assertEqual(self.client.post(url + 'save-steps/', {'steps': data}, format='json').status_code, 400)
        self.assertTrue(scenario.steps.filter(pk=updated.id).exists())

    def test_project_scope_queries_compile(self):
        from django.apps import apps
        from .access import PATHS, MULTI
        for label in PATHS.keys() | MULTI.keys():
            with self.subTest(label=label):
                scoped(apps.get_model(label).objects.all(), self.owner).exists()
