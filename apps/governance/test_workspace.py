from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from apps.api_testing.models import ApiCollection, ApiProject, ApiRequest, TestExecution, TestSuite
from apps.app_automation.models import AppProject, AppTestCase, AppTestExecution
from apps.defects.models import Defect
from apps.executions.models import TestPlan, TestRun, TestRunCase, TestRunCaseHistory
from apps.projects.models import Project
from apps.reviews.models import ReviewAssignment, TestCaseReview
from apps.testcases.models import TestCase
from apps.ui_automation.models import TestCase as UiCase, TestCaseExecution, UiProject


class WorkspaceTests(APITestCase):
    url = '/api/governance/workspace/'
    search = '/api/governance/search/'

    def setUp(self):
        self.me, self.other = [get_user_model().objects.create(username=name) for name in ('me', 'other')]
        self.client.force_authenticate(self.me)
        self.project = Project.objects.create(name='A', owner=self.me)
        self.private = Project.objects.create(name='B', owner=self.other)
        self.plan = TestPlan.objects.create(creator=self.me, name='Release plan')
        self.plan.projects.add(self.project)
        self.run = TestRun.objects.create(test_plan=self.plan, project=self.project, creator=self.me,
                                          assignee=self.me, name='Release')
        self.review = TestCaseReview.objects.create(title='Release review', creator=self.other)
        self.review.projects.add(self.project)
        self.assignment = ReviewAssignment.objects.create(review=self.review, reviewer=self.me)
        for i in range(7):
            case = TestCase.objects.create(project=self.project, author=self.me, title=f'Case {i}')
            TestRunCase.objects.create(test_run=self.run, testcase=case)
        TestCase.objects.create(project=self.private, author=self.other, title='Release hidden')

    def test_my_queue_and_trend(self):
        row = self.run.run_cases.first()
        TestRunCaseHistory.objects.create(run_case=row, status='passed', executed_by=self.me)
        TestRunCaseHistory.objects.create(run_case=row, status='failed', executed_by=self.other)
        for i, (status, reporter, assignee) in enumerate([
            ('assigned', self.other, self.me), ('assigned', self.me, self.other),
            ('resolved', self.me, self.other), ('resolved', self.other, self.me)
        ]):
            Defect.objects.create(title='Issue', code=f'BUG-{i}', project=self.project, reporter=reporter,
                                  assignee=assignee, status=status)
        data = self.client.get(self.url, {'kind': 'case', 'page': 2}).data
        self.assertEqual(data['counts'], dict(case=7, review=1, defect=1, verify=1))
        self.assertEqual(len(data['items']), 2)
        self.assertEqual(data['trend'][0]['total'], 1)
        self.assertEqual(data['trend'][0]['passed'], 1)
        self.assertEqual(self.client.get(self.url, {'kind': 'verify'}).data['items'][0]['context'], 'BUG-2 · A')
        self.assertEqual(self.client.get(self.search, {'q': 'BUG-2'}).data['results'][0]['code'], 'BUG-2')
        self.plan.assignees.add(self.other)
        self.assignment.status = 'approved'
        self.assignment.save()
        self.assertEqual(self.client.get(self.url).data['counts'], dict(case=0, review=0, defect=1, verify=1))

    def test_scope_applied_before_project_filter(self):
        self.review.projects.add(self.private)
        self.plan.projects.add(self.private)
        data = self.client.get(self.url, {'project': self.project.pk}).data
        self.assertEqual(data['counts']['case'], 0)
        self.assertEqual(data['counts']['review'], 0)
        self.assertEqual(self.client.get(self.search, {'q': 'Release'}).data['results'], [])
        self.assertEqual(self.client.get(self.url, {'project': self.private.pk}).status_code, 400)

    def test_search_returns_only_navigation_data_and_current_access(self):
        project = ApiProject.objects.create(owner=self.other, name='Shared')
        project.members.add(self.me)
        collection = ApiCollection.objects.create(project=project, name='Billing')
        ApiRequest.objects.create(collection=collection, created_by=self.other, name='Balance',
                                  url='https://example.invalid/private', headers={'test': 'private'})
        suite = TestSuite.objects.create(project=project, name='Suite', created_by=self.other)
        failed = TestExecution.objects.create(test_suite=suite, executed_by=self.me, status='FAILED')
        TestExecution.objects.create(test_suite=suite, executed_by=self.other, status='FAILED')
        response = self.client.get(self.search, {'q': 'Balance'})
        self.assertNotIn('private', response.content.decode())
        self.assertEqual(response.data['results'][0]['project'], project.pk)
        self.assertEqual([r['id'] for r in self.client.get(self.url).data['failures']], [failed.pk])
        self.assertEqual(self.client.get('/api/api-testing/test-executions/', {'id': failed.pk}).data['count'], 1)
        project.members.remove(self.me)
        self.assertEqual(self.client.get(self.search, {'q': 'Balance'}).data['results'], [])
        self.assertEqual(self.client.get(self.url).data['failures'], [])

    def test_automation_search_and_failures_follow_membership(self):
        ui = UiProject.objects.create(name='Web', owner=self.other)
        app = AppProject.objects.create(name='Mobile', owner=self.other)
        ui.members.add(self.me)
        app.members.add(self.me)
        web = UiCase.objects.create(name='Cart web', project=ui, created_by=self.other)
        mobile = AppTestCase.objects.create(name='Cart mobile', project=app, created_by=self.other)
        TestCaseExecution.objects.create(project=ui, created_by=self.me, test_case=web, status='failed')
        AppTestExecution.objects.create(test_case=mobile, user=self.me, status='error')

        for expected in ({'app', 'ui'}, {'app'}, set()):
            hits = self.client.get(self.search, {'q': 'Cart'}).data['results']
            failures = self.client.get(self.url).data['failures']
            self.assertEqual({r['kind'] for r in hits}, expected)
            self.assertEqual({r['module'] for r in failures}, expected)
            if expected:
                (ui if 'ui' in expected else app).members.remove(self.me)

    def test_validation_and_auth(self):
        self.assertEqual(self.client.get(self.search).data['results'], [])
        self.assertEqual(self.client.get(self.search, {'q': 'x' * 101}).status_code, 400)
        for params in ({'project': 'abc'}, {'kind': 'x'}, {'page': -1}):
            self.assertEqual(self.client.get(self.url, params).status_code, 400)
        self.client.force_authenticate(None)
        for path in (self.url, self.search):
            self.assertEqual(self.client.get(path).status_code, 401)

    def test_recent_failures_agree_with_center_for_partial_and_active_results(self):
        project = ApiProject.objects.create(owner=self.me, name='API')
        suite = TestSuite.objects.create(project=project, name='suite', created_by=self.me)
        for status in ('RUNNING', 'CANCELLED', 'COMPLETED'):
            row = TestExecution.objects.create(test_suite=suite, executed_by=self.me, status=status, failed_requests=1)
        failures = self.client.get(self.url).data['failures']
        self.assertEqual([item['id'] for item in failures], [row.pk])
