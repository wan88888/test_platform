from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from apps.executions.models import TestPlan, TestRun, TestRunCase
from apps.projects.models import Project
from apps.testcases.models import TestCase


class DashboardIsolationTests(APITestCase):
    def test_shared_plan_scopes_runs_and_cases_in_all_charts(self):
        owner = get_user_model().objects.create(username='owner')
        member = get_user_model().objects.create(username='member')
        visible = Project.objects.create(name='shared', owner=owner)
        visible.members.add(member)
        hidden = Project.objects.create(name='private', owner=owner)
        plan = TestPlan.objects.create(name='release', creator=owner)
        plan.projects.add(visible, hidden)
        for project in (visible, hidden):
            run = TestRun.objects.create(project=project, test_plan=plan, creator=owner, assignee=owner)
            case = TestCase.objects.create(project=project, title=project.name, author=owner)
            TestRunCase.objects.create(test_run=run, testcase=case, status='failed', executed_by=owner,
                                       defects=[1], executed_at=plan.created_at)
        self.client.force_authenticate(member)
        base = '/api/reports/reports/'
        for params, expected in (({}, 1), ({'project': visible.pk}, 1), ({'project': hidden.pk}, 0)):
            def fetch(action):
                response = self.client.get(base + action + '/', params)
                self.assertEqual(response.status_code, 200)
                return response.json()

            overview = fetch('dashboard')
            for key in ('active_plans', 'total_cases', 'total_defects'):
                self.assertEqual(overview[key], expected)
            self.assertEqual(fetch('status_distribution')['failed'], expected)
            self.assertEqual(sum(i['value'] for i in fetch('defect_distribution')), expected)
            self.assertEqual([i['testcase__title'] for i in fetch('failed_cases_top')], ['shared'] * expected)
            self.assertEqual(sum(i['count'] for i in fetch('execution_trend')), expected)
            self.assertEqual(fetch('ai_efficiency')['ai_vs_manual']['manual'], expected)
            self.assertEqual(sum(i['execution_count'] for i in fetch('team_workload')), expected)
