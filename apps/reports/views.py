from rest_framework import serializers
from apps.governance.access import allowed
from apps.governance.policy import ProjectAccessMixin
from rest_framework import viewsets, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from django.db.models import Count, Q, Sum, F, Avg
from django.db.models.functions import TruncDate, Length
from django.utils import timezone
from collections import defaultdict
from datetime import timedelta, datetime
from .models import TestReport, ReportTemplate
from apps.projects.models import Project
from apps.executions.models import TestPlan, TestRun, TestRunCase
from apps.testcases.models import TestCase
from apps.requirement_analysis.models import RequirementAnalysis, GeneratedTestCase, BusinessRequirement

class TestReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = TestReport
        fields = '__all__'
        read_only_fields = ['generated_by']


class TestReportViewSet(ProjectAccessMixin, viewsets.ModelViewSet):
    """测试报告视图集"""
    queryset = TestReport.objects.all()
    serializer_class = TestReportSerializer

    def perform_create(self, serializer):
        serializer.save(generated_by=self.request.user)

    permission_classes = [permissions.IsAuthenticated]
    
    def scoped_projects(self):
        user = self.request.user
        projects = allowed(user, 'projects')
        project_id = self.request.query_params.get('project')
        if project_id:
            if not project_id.isascii() or not project_id.isdecimal() or len(project_id) > 19:
                return projects.none()
            projects = projects.filter(pk=project_id)
        return projects

    def base_queryset(self):
        return TestReport.objects.filter(project__in=self.scoped_projects())

    def scoped_run_cases(self):
        projects = self.scoped_projects()
        return TestRunCase.objects.filter(test_run__project__in=projects, testcase__project__in=projects)

    @action(detail=False, methods=['get'])
    def dashboard(self, request):
        """获取概览数据"""
        projects = self.scoped_projects()
        plans_qs = TestPlan.objects.filter(is_active=True, projects__in=projects).distinct()
        cases_qs = TestCase.objects.filter(project__in=projects)
        all_runs = TestRun.objects.filter(test_plan__in=plans_qs, project__in=projects)

        # 统计数据
        total_plans = plans_qs.count()
        total_cases = cases_qs.count()
        
        # Scope both sides: a plan can span projects, and old runs can contain foreign cases.
        visible_cases = Q(run_cases__testcase__project__in=projects)
        tested = visible_cases & Q(run_cases__status__in=['passed', 'failed', 'blocked', 'retest'])
        run_stats = all_runs.annotate(
            total=Count('run_cases', filter=visible_cases),
            tested=Count('run_cases', filter=tested),
            passed=Count('run_cases', filter=visible_cases & Q(run_cases__status='passed')),
        ).order_by('-created_at').values('test_plan_id', 'total', 'tested', 'passed')

        progress = defaultdict(list)
        total_executed = total_passed = 0
        for index, run in enumerate(run_stats):
            percent = round(100 * run['tested'] / run['total'], 1) if run['total'] else 0
            progress[run['test_plan_id']].append(percent)
            if index < 10:
                total_executed += run['tested']
                total_passed += run['passed']
        avg_plan_progress = round(sum(sum(v) / len(v) for v in progress.values()) / len(progress), 1) if progress else 0
        pass_rate = round(total_passed * 100 / total_executed, 1) if total_executed else 0
        defects = self.scoped_run_cases().filter(test_run__in=all_runs).values_list('defects', flat=True)
        defects_count = sum(len(items) for items in defects if isinstance(items, list))

        return Response({
            'active_plans': total_plans,
            'plan_progress': avg_plan_progress,
            'total_cases': total_cases,
            'total_defects': defects_count,
            'pass_rate': pass_rate
        })

    @action(detail=False, methods=['get'])
    def status_distribution(self, request):
        """获取执行状态分布"""
        version_id = request.query_params.get('version')
        
        cases = self.scoped_run_cases()
        if version_id:
            cases = cases.filter(test_run__version_id=version_id)
        distribution = cases.values('status').annotate(
            count=Count('id')
        )
        
        result = {item['status']: item['count'] for item in distribution}
        for status, _ in TestRunCase.STATUS_CHOICES:
            if status not in result:
                result[status] = 0
                
        return Response(result)

    @action(detail=False, methods=['get'])
    def defect_distribution(self, request):
        """获取缺陷分布 (按优先级)"""
        qs = self.scoped_run_cases().filter(status='failed')

        distribution = qs.values('priority').annotate(count=Count('id'))
        
        # 映射优先级显示
        priority_map = dict(TestRunCase.PRIORITY_CHOICES)
        result = []
        for item in distribution:
            result.append({
                'name': priority_map.get(item['priority'], item['priority']),
                'value': item['count']
            })
            
        return Response(result)

    @action(detail=False, methods=['get'])
    def failed_cases_top(self, request):
        """获取失败用例TOP榜"""
        
        qs = self.scoped_run_cases().filter(status='failed')
            
        # 按 testcase 分组统计失败次数
        top_failed = qs.values(
            'testcase__id', 'testcase__title'
        ).annotate(
            fail_count=Count('id')
        ).order_by('-fail_count')[:10]
        
        return Response(top_failed)

    @action(detail=False, methods=['get'])
    def execution_trend(self, request):
        """获取每日执行趋势"""
        days = int(request.query_params.get('days', 7))
        
        # 获取当前时区的今天开始时间
        current_tz = timezone.get_current_timezone()
        local_now = timezone.localtime(timezone.now())
        today = local_now.date()
        
        # 计算起始日期
        start_date = today - timedelta(days=days - 1)
        
        # 构造起始时间的 datetime 对象 (00:00:00)
        start_datetime = datetime.combine(start_date, datetime.min.time())
        start_datetime = timezone.make_aware(start_datetime, current_tz)
        
        qs = self.scoped_run_cases().filter(
            executed_at__gte=start_datetime,
            status__in=['passed', 'failed', 'blocked', 'retest']
        )

        # 由于数据库聚合(TruncDate)在某些环境下返回None，改为Python内存聚合
        # 获取所有符合条件的记录的执行时间
        executions = qs.values_list('executed_at', flat=True)
        
        # 初始化日期映射
        date_map = {}
        
        for executed_at in executions:
            if executed_at:
                # 转换为本地时间
                local_time = executed_at.astimezone(current_tz)
                date_str = local_time.date().strftime('%Y-%m-%d')
                date_map[date_str] = date_map.get(date_str, 0) + 1
        
        # 补全日期
        result = []
        for i in range(days):
            date = start_date + timedelta(days=i)
            date_str = date.strftime('%Y-%m-%d')
            result.append({
                'date': date_str,
                'count': date_map.get(date_str, 0)
            })
            
        return Response(result)

    @action(detail=False, methods=['get'])
    def ai_efficiency(self, request):
        """获取AI效能分析"""
        
        projects = self.scoped_projects()
        cases_qs = TestCase.objects.filter(project__in=projects)
        requirements_qs = BusinessRequirement.objects.filter(analysis__document__project__in=projects)
        generated_qs = GeneratedTestCase.objects.filter(requirement__in=requirements_qs)

        # 1. AI生成 vs 人工创建
        ai_count = generated_qs.count()
        adopted_ai_count = generated_qs.filter(status='adopted').count()
        total_cases = cases_qs.count()
        manual_count = max(0, total_cases - adopted_ai_count)
        
        # 2. 生成采纳率
        adoption_rate = round((adopted_ai_count / ai_count * 100), 1) if ai_count > 0 else 0
        
        # 3. 需求覆盖率
        total_reqs = requirements_qs.count()
        covered_reqs = generated_qs.filter(status='adopted').values('requirement').distinct().count()
        coverage_rate = round((covered_reqs / total_reqs * 100), 1) if total_reqs > 0 else 0
        
        # 4. 节省时间估算
        saved_hours = round(ai_count * 15 / 60, 1)
        
        return Response({
            'ai_vs_manual': {
                'ai': ai_count,
                'manual': manual_count
            },
            'adoption_rate': adoption_rate,
            'requirement_coverage': coverage_rate,
            'saved_hours': saved_hours
        })

    @action(detail=False, methods=['get'])
    def team_workload(self, request):
        """获取团队工作量"""
        
        qs = self.scoped_run_cases().filter(
            status__in=['passed', 'failed', 'blocked', 'retest'],
            executed_by__isnull=False
        )

        # 统计执行数量
        execution_stats = qs.values(
            'executed_by__username'
        ).annotate(
            count=Count('id')
        ).order_by('-count')[:10]
        
        # 统计发现缺陷数量
        defect_stats = {}
        defect_qs = qs.filter(status__in=['failed', 'blocked'])
        defect_data = defect_qs.values('executed_by__username').annotate(count=Count('id'))
        for item in defect_data:
            defect_stats[item['executed_by__username']] = item['count']
            
        result = []
        for item in execution_stats:
            username = item['executed_by__username']
            result.append({
                'username': username,
                'execution_count': item['count'],
                'defect_count': defect_stats.get(username, 0)
            })
            
        return Response(result)