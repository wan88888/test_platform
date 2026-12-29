from apps.governance.access import allowed, scoped, as_ids
from rest_framework.exceptions import ValidationError
from apps.governance.policy import ProjectAccessMixin
from rest_framework import pagination, viewsets, status
from rest_framework.response import Response
from rest_framework.decorators import action
from rest_framework import serializers
from django.db import transaction
from .results import locked_case, record_result
from .models import TestPlan, TestRun, TestRunCase, TestRunCaseHistory
from apps.testcases.models import TestCase
from apps.projects.models import Project
from .serializers import (TestPlanSerializer, TestRunSerializer, TestRunCaseSerializer, 
                         TestPlanDetailSerializer, TestRunCaseDetailSerializer, 
                         TestRunCaseHistorySerializer)

class TestPlanPagination(pagination.PageNumberPagination):
    page_size_query_param = 'page_size'
    max_page_size = 100


class TestPlanViewSet(ProjectAccessMixin, viewsets.ModelViewSet):
    """
    测试计划视图集
    """
    queryset = TestPlan.objects.all().order_by('-created_at')
    serializer_class = TestPlanSerializer
    pagination_class = TestPlanPagination

    def base_queryset(self):
        plans = super().base_queryset()
        if self.action == 'retrieve':
            return plans.select_related('creator', 'version').prefetch_related(
                'test_runs__run_cases__testcase__project', 'projects', 'assignees')
        if self.action != 'list':
            return plans
        project = self.request.query_params.get('project')
        active = self.request.query_params.get('is_active', '').lower()
        if project:
            if not project.isdecimal() or len(project) > 18:
                raise ValidationError({'project': '项目编号无效'})
            plans = plans.filter(projects__pk=project)
        if active:
            if active not in ('true', 'false'):
                raise ValidationError({'is_active': '计划状态无效'})
            plans = plans.filter(is_active=active == 'true')
        return plans.select_related('creator', 'version').prefetch_related('projects').order_by('-created_at', '-pk')

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return TestPlanDetailSerializer
        return TestPlanSerializer

    def _sync_test_runs(self, test_plan, project_ids, testcase_ids):
        if not project_ids:
            test_plan.projects.clear()
            test_plan.test_runs.all().delete()
            return

        valid_projects = list(Project.objects.filter(id__in=project_ids))
        valid_project_ids = [project.id for project in valid_projects]
        test_plan.projects.set(valid_project_ids)

        testcase_queryset = TestCase.objects.filter(
            id__in=testcase_ids,
            project_id__in=valid_project_ids
        ).select_related('project')
        if testcase_queryset.count() != len(testcase_ids):
            raise ValidationError('用例与项目不匹配')

        existing_runs = {test_run.project_id: test_run for test_run in test_plan.test_runs.all()}

        for project_id, test_run in list(existing_runs.items()):
            if project_id not in valid_project_ids:
                test_run.delete()
                existing_runs.pop(project_id, None)

        for project in valid_projects:
            test_run = existing_runs.get(project.id)
            if not test_run:
                test_run = TestRun.objects.create(
                    name=f"{test_plan.name} - {project.name} Execution",
                    test_plan=test_plan,
                    project=project,
                    version=test_plan.version,
                    creator=test_plan.creator,
                    assignee=test_plan.creator
                )
                existing_runs[project.id] = test_run
            else:
                test_run.name = f"{test_plan.name} - {project.name} Execution"
                test_run.version = test_plan.version
                test_run.save(update_fields=['name', 'version', 'updated_at'])

            run_testcases = [testcase for testcase in testcase_queryset if testcase.project_id == project.id]
            TestRunCase.objects.filter(test_run=test_run).exclude(
                testcase_id__in=[testcase.id for testcase in run_testcases]
            ).delete()

            existing_case_ids = set(
                TestRunCase.objects.filter(test_run=test_run).values_list('testcase_id', flat=True)
            )
            new_cases = [
                TestRunCase(
                    test_run=test_run,
                    testcase=testcase,
                    priority=testcase.priority
                )
                for testcase in run_testcases
                if testcase.id not in existing_case_ids
            ]
            if new_cases:
                TestRunCase.objects.bulk_create(new_cases)

            test_run.testcases.set([testcase.id for testcase in run_testcases])

    @transaction.atomic
    def perform_create(self, serializer):
        plan = serializer.save(creator=self.request.user)
        self._save_links(plan)

    def _save_links(self, plan):
        data = self.request.data
        projects = set(plan.projects.values_list('pk', flat=True))
        if 'projects' in data or 'project_ids' in data:
            projects = as_ids(data.get('projects', data.get('project_ids')))
        if not projects:
            raise ValidationError('请选择项目')
        if 'version' in data or plan.version_id and projects != set(plan.projects.values_list('pk', flat=True)):
            from apps.versions.models import Version
            version = None
            version_id = data.get('version', plan.version_id)
            if version_id:
                key = serializers.IntegerField(min_value=1, max_value=10**18).run_validation(version_id)
                version = scoped(Version.objects.all(), self.request.user).filter(pk=key).first()
                if not version or not projects <= set(version.projects.values_list('pk', flat=True)):
                    raise ValidationError('版本与项目不匹配')
            plan.version = version
            plan.save(update_fields=['version'])
        if 'projects' in data or 'project_ids' in data or 'testcases' in data:
            cases = as_ids(data['testcases']) if 'testcases' in data else set(
                plan.test_runs.filter(project_id__in=projects).values_list('run_cases__testcase_id', flat=True))
            cases.discard(None)
            self._sync_test_runs(plan, projects, cases)
        if 'version' in data or 'name' in data:
            for run in plan.test_runs.select_related('project'):
                run.version = plan.version
                run.name = f"{plan.name} - {run.project.name} Execution"
                run.save(update_fields=['name', 'version'])
        if 'assignees' in data:
            from django.contrib.auth import get_user_model
            from django.db.models import Q
            people = as_ids(data['assignees'])
            valid = get_user_model().objects.filter(
                Q(owned_projects__in=projects) | Q(joined_projects__in=projects), pk__in=people).distinct()
            if valid.count() != len(people):
                raise ValidationError('执行人必须是项目成员')
            plan.assignees.set(people)

    @action(detail=False, methods=['get'])
    def testcases_by_projects(self, request):
        """
        根据项目获取测试用例
        """
        project_ids = request.query_params.getlist('project_ids')
        if not project_ids:
            return Response({
                'error': '请先选择项目',
                'detail': '请先选择项目后再选择测试用例'
            }, status=status.HTTP_400_BAD_REQUEST)
        
        try:
            # 过滤数字字符串和空值
            project_ids = [int(pid) for pid in project_ids if pid and pid.isdigit()]
            
            if not project_ids:
                return Response({
                    'error': '无效的项目 ID',
                    'detail': '请选择有效的项目'
                }, status=status.HTTP_400_BAD_REQUEST)
            
            # 获取指定项目的测试用例
            testcases = TestCase.objects.filter(
                project_id__in=allowed(request.user, 'projects').filter(pk__in=project_ids),
                status__in=['draft', 'active']  # 包含草稿和激活状态的测试用例
            ).values('id', 'title', 'priority', 'test_type', 'project_id', 'project__name')
            
            return Response({
                'results': list(testcases)
            })
            
        except ValueError:
            return Response({
                'error': '项目 ID 格式错误',
                'detail': '请提供有效的项目 ID'
            }, status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return Response({
                'error': '获取测试用例失败',
                'detail': str(e)
            }, status=status.HTTP_500_INTERNAL_SERVER_ERROR)

    @transaction.atomic
    def perform_update(self, serializer):
        from .results import StaleResult
        current = TestPlan.objects.select_for_update().filter(pk=serializer.instance.pk).first()
        revision = self.request.data.get('revision')
        if (not current or current.updated_at != serializer.instance.updated_at or
                (revision is not None and serializers.DateTimeField().run_validation(revision) != current.updated_at)):
            raise StaleResult('测试计划已更新，请重新打开后再保存。')
        self._save_links(serializer.save())


class TestRunViewSet(ProjectAccessMixin, viewsets.ModelViewSet):
    """
    测试执行视图集
    """
    http_method_names = ['get', 'put', 'patch', 'delete', 'head', 'options']
    queryset = TestRun.objects.all().order_by('-created_at')
    serializer_class = TestRunSerializer

    def base_queryset(self):
        plans = scoped(TestPlan.objects.all(), self.request.user)
        return super().base_queryset().filter(test_plan__in=plans).prefetch_related('run_cases__testcase')

class TestRunCaseViewSet(ProjectAccessMixin, viewsets.ModelViewSet):
    """
    测试执行用例视图集
    """
    http_method_names = ['get', 'patch', 'delete', 'head', 'options']
    queryset = TestRunCase.objects.all()

    def base_queryset(self):
        rows = super().base_queryset().filter(test_run__test_plan__in=scoped(TestPlan.objects.all(), self.request.user))
        if self.action == 'retrieve':
            return rows.select_related('testcase', 'test_run__test_plan').prefetch_related(
                'testcase__step_details')
        return rows

    def partial_update(self, request, *args, **kwargs):
        return self.update_status(request, pk=kwargs['pk'])

    serializer_class = TestRunCaseSerializer

    def get_serializer_class(self):
        if self.action == 'retrieve':
            return TestRunCaseDetailSerializer
        return TestRunCaseSerializer

    @action(detail=True, methods=['patch'])
    @transaction.atomic
    def update_status(self, request, pk=None):
        """
        更新单个用例的执行状态，并自动创建历史记录
        """
        run_case = locked_case(request, pk)
        record_result(request, run_case)
        return Response(TestRunCaseDetailSerializer(run_case, context=self.get_serializer_context()).data)

    @action(detail=True, methods=['get'])
    def history(self, request, pk=None):
        """
        获取用例执行历史记录
        """
        run_case = self.get_object()
        history = run_case.history.select_related('executed_by').prefetch_related('attachments').order_by('-executed_at')
        serializer = TestRunCaseHistorySerializer(history, many=True)
        return Response(serializer.data)

class TestRunCaseHistoryViewSet(ProjectAccessMixin, viewsets.ReadOnlyModelViewSet):
    """
    测试执行历史视图集（只读）
    """
    queryset = TestRunCaseHistory.objects.all().order_by('-executed_at')
    serializer_class = TestRunCaseHistorySerializer

    def base_queryset(self):
        plans = scoped(TestPlan.objects.all(), self.request.user)
        return super().base_queryset().filter(run_case__test_run__test_plan__in=plans).select_related(
            'executed_by').prefetch_related('attachments')
