from tempfile import TemporaryDirectory

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from apps.defects.models import Defect
from apps.projects.models import Project, ProjectMember
from apps.versions.models import Version
from apps.testcases.models import TestCaseStep
from apps.testcases.models import TestCase
from .models import TestPlan, TestRun, TestRunCase


class ExecutionWorkflowTests(APITestCase):
    def setUp(self):
        self.user = get_user_model().objects.create(username='owner')
        self.client.force_authenticate(self.user)
        self.project = Project.objects.create(owner=self.user, name='A')
        self.plan = TestPlan.objects.create(creator=self.user, name='plan')
        self.plan.projects.add(self.project)
        run = TestRun.objects.create(test_plan=self.plan, project=self.project,
                                     creator=self.user, assignee=self.user, name='A')
        case = TestCase.objects.create(project=self.project, author=self.user, title='login')
        self.row = TestRunCase.objects.create(test_run=run, testcase=case, status='failed',
                                              comments='BUG-12', actual_result='timeout')
        self.url = f'/api/executions/run_cases/{self.row.pk}/update_status/'

    def test_status_only_preserves_result_and_explicit_clear_updates_history(self):
        for payload, expected in [
            ({'status': 'retest'}, ('BUG-12', 'timeout')),
            ({'status': 'failed', 'comments': 'new'}, ('new', 'timeout')),
            ({'status': 'passed', 'comments': '', 'actual_result': ''}, ('', '')),
        ]:
            response = self.client.patch(self.url, payload, format='json')
            self.assertEqual(response.status_code, 200, response.data)
            detail = self.client.get(f'/api/executions/plans/{self.plan.pk}/')
            row = detail.data['test_runs'][0]['run_cases'][0]
            self.assertEqual(row['status'], payload['status'])
            self.assertEqual((row['comments'], row['actual_result']), expected)
            history = self.row.history.first()
            self.assertEqual((history.comments, history.actual_result), expected)
        self.assertEqual(self.row.history.count(), 3)

    def test_invalid_comment_does_not_overwrite(self):
        response = self.client.patch(self.url, {'status': 'passed', 'comments': None}, format='json')
        self.assertEqual(response.status_code, 400)
        self.row.refresh_from_db()
        self.assertEqual(self.row.comments, 'BUG-12')
        self.assertFalse(self.row.history.exists())

    def test_plan_filters_include_closed_status_and_page_size(self):
        other = Project.objects.create(owner=self.user, name='B')
        for project in (self.project, self.project, other):
            plan = TestPlan.objects.create(creator=self.user, name='closed', is_active=False)
            plan.projects.add(project)
        response = self.client.get('/api/executions/plans/', {
            'project': self.project.pk, 'is_active': 'false', 'page_size': 1, 'page': 2,
        })
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data['count'], 2)
        self.assertEqual(len(response.data['results']), 1)
        self.assertFalse(response.data['results'][0]['is_active'])

    defects = '/api/defects/defects/'

    def report(self, **fields):
        data = dict(run_case_id=self.row.pk, status='failed', **fields)
        return self.client.post(self.defects + 'from-execution/', data, format='multipart')

    def test_report_and_regression_only_update_selected_defect(self):
        version = Version.objects.create(name='v1', created_by=self.user)
        version.projects.add(self.project)
        self.plan.version = version
        self.plan.save()
        case = self.row.testcase
        case.preconditions = 'signed out'
        case.save()
        TestCaseStep.objects.create(testcase=case, step_number=1, action='login', expected='welcome')
        result = self.report(comments='mobile', actual_result='500')
        self.assertEqual(result.status_code, 201, result.data)
        defect = Defect.objects.get()
        self.assertEqual((defect.related_testcase, defect.version, defect.project), (case, version, self.project))
        self.assertIn('welcome', defect.expected_result)
        self.assertIn('login', defect.reproduce_steps)
        self.assertIn('signed out', defect.description)
        self.assertIn('mobile', defect.description)
        self.assertEqual(defect.actual_result, '500')
        detail = self.defects + str(defect.pk) + '/'
        self.assertEqual(self.client.get(detail).data['execution']['plan'], self.plan.pk)
        self.assertEqual(self.report().status_code, 201)
        Defect.objects.update(status='resolved')
        url = detail + 'regression/'
        for status, target in [('failed', 'reopened'), ('passed', 'verified')]:
            Defect.objects.filter(pk=defect.pk).update(status='resolved')
            payload = {'run_case_id': self.row.pk, 'status': status, 'actual_result': 'checked'}
            result = self.client.post(url, payload, format='json')
            self.assertEqual(result.status_code, 200, result.data)
            self.assertEqual(self.client.post(url, payload, format='json').status_code, 400)
            self.row.refresh_from_db()
            defect.refresh_from_db()
            self.assertEqual((defect.status, self.row.status, self.row.history.first().defect), (target, status, defect))
            self.assertEqual(self.row.comments, 'mobile')
        self.assertEqual(len(self.row.defects), 2)
        self.assertEqual(self.row.history.count(), 4)
        self.assertEqual(Defect.objects.exclude(pk=defect.pk).get().status, 'resolved')

    def test_protected_evidence_reuse_and_atomic_rejection(self):
        with TemporaryDirectory() as root, override_settings(MEDIA_ROOT=root):
            upload = SimpleUploadedFile('run.txt', b'ok', 'text/plain')
            saved = self.client.patch(self.url, {'status': 'failed', 'files': upload}, format='multipart')
            self.assertEqual(saved.status_code, 200, saved.data)
            evidence = self.row.history.get().attachments.get()
            self.assertEqual(self.report(evidence=[evidence.pk + 1]).status_code, 400)
            invalid = SimpleUploadedFile('run.exe', b'no', 'text/plain')
            self.assertEqual(self.report(files=invalid).status_code, 400)
            self.assertFalse(Defect.objects.exists())
            self.assertEqual(self.row.history.count(), 1)
            self.assertEqual(self.report(evidence=[evidence.pk]).status_code, 201)
            self.assertEqual(Defect.objects.get().attachments.get().file.name, evidence.file.name)
            self.assertEqual(self.client.get(evidence.file.url).status_code, 200)
            self.client.force_authenticate(get_user_model().objects.create(username='outsider'))
            self.assertEqual(self.client.get(evidence.file.url).status_code, 404)

    def test_stale_or_unauthorized_submission_and_wrong_execution(self):
        old = self.row.updated_at.isoformat()
        self.assertEqual(self.report(revision=old).status_code, 201)
        self.assertEqual(self.report(revision=old).status_code, 409)
        member = get_user_model().objects.create(username='viewer')
        ProjectMember.objects.create(project=self.project, user=member, role='viewer')
        self.client.force_authenticate(member)
        self.assertEqual(self.report().status_code, 403)
        self.client.force_authenticate(self.user)
        unlinked = Defect.objects.create(project=self.project, reporter=self.user, status='resolved',
                                         related_testcase=self.row.testcase, title='unrelated')
        url = self.defects + str(unlinked.pk) + '/regression/'
        self.assertEqual(self.client.post(url, {'run_case_id': self.row.pk, 'status': 'passed'}).status_code, 400)
        other = Project.objects.create(owner=member, name='private')
        self.plan.projects.add(other)
        self.assertEqual(self.report().status_code, 404)
        self.assertIsNone(self.client.get(self.defects + str(self.row.history.get().defect_id) + '/').data['execution'])
        self.assertEqual(self.row.history.count(), 1)

    def test_report_counts_follow_regression_and_defect_deletion(self):
        defect = self.report().data
        dashboard = '/api/reports/reports/dashboard/'
        self.assertEqual(self.client.get(dashboard).data['total_defects'], 1)
        detail = self.defects + str(defect['id']) + '/'
        Defect.objects.update(status='resolved')
        invalid = SimpleUploadedFile('run.exe', b'no', 'text/plain')
        result = self.client.post(detail + 'regression/', {
            'run_case_id': self.row.pk, 'status': 'passed', 'files': invalid
        }, format='multipart')
        self.assertEqual(result.status_code, 400)
        self.assertEqual(Defect.objects.get().status, 'resolved')
        self.assertEqual(self.row.history.count(), 1)
        self.assertEqual(self.client.post(detail + 'regression/', {
            'run_case_id': self.row.pk, 'status': 'passed'
        }).status_code, 200)
        self.assertEqual(self.client.get(dashboard).data['pass_rate'], 100)
        self.assertEqual(self.client.delete(detail).status_code, 204)
        self.assertEqual(self.client.get(dashboard).data['total_defects'], 0)
        self.assertEqual(self.row.history.count(), 2)

    def test_plan_round_trip_preserves_description_version_and_concurrent_edits(self):
        extra = Project.objects.create(owner=self.user, name='extra')
        version = Version.objects.create(name='release', created_by=self.user)
        version.projects.add(self.project, extra)
        other = Version.objects.create(name='release', created_by=self.user)
        other.projects.add(extra)
        url = '/api/executions/plans/'
        payload = dict(name='v1', description='notes', version=version.pk, projects=[self.project.pk],
                       testcases=[self.row.testcase_id])
        response = self.client.post(url, payload, format='json')
        self.assertEqual(response.status_code, 201, response.data)
        detail = url + str(response.data['id']) + '/'
        plan = self.client.get(detail).data
        self.assertEqual((plan['description'], plan['version_id']), ('notes', version.pk))
        payload.update(revision=plan['updated_at'], description='saved')
        self.assertEqual(self.client.put(detail, payload, format='json').status_code, 200)
        payload['description'] = 'stale'
        self.assertEqual(self.client.put(detail, payload, format='json').status_code, 409)
        self.assertEqual(self.client.get(detail).data['description'], 'saved')
        self.assertEqual(self.client.patch(detail, {'version': other.pk}, format='json').status_code, 400)

    def test_revoked_plan_hides_history_and_unlinked_evidence(self):
        with TemporaryDirectory() as root, override_settings(MEDIA_ROOT=root):
            upload = SimpleUploadedFile('note.txt', b'note', 'text/plain')
            self.assertEqual(self.client.patch(self.url, {'status': 'failed', 'files': upload},
                                               format='multipart').status_code, 200)
            history = self.row.history.get()
            file = history.attachments.get()
            other = get_user_model().objects.create(username='other')
            self.plan.projects.add(Project.objects.create(name='restricted', owner=other))
            for url in [self.url.replace('update_status/', 'history/'), file.file.url,
                        f'/api/executions/history/{history.pk}/', f'/api/executions/runs/{self.row.test_run_id}/']:
                self.assertEqual(self.client.get(url).status_code, 404, url)
            for name in ('history', 'runs', 'run_cases'):
                self.assertEqual(self.client.get(f'/api/executions/{name}/').data['count'], 0)
            self.assertFalse(self.client.get('/api/governance/workspace/').data['trend'])
