from django.db.models import prefetch_related_objects
from rest_framework import serializers
from .results import execution_version
from apps.defects.models import Defect
from apps.governance.access import scoped
from .models import ExecutionAttachment, TestPlan, TestRun, TestRunCase, TestRunCaseHistory
from apps.users.serializers import UserSimpleSerializer

class EvidenceSerializer(serializers.ModelSerializer):
    class Meta:
        model = ExecutionAttachment
        fields = ('id', 'name', 'file')


class TestRunCaseHistorySerializer(serializers.ModelSerializer):
    attachments = EvidenceSerializer(many=True, read_only=True)
    executed_by = UserSimpleSerializer(read_only=True)
    
    class Meta:
        model = TestRunCaseHistory
        fields = ('id', 'status', 'actual_result', 'comments', 'executed_by', 'executed_at', 'attachments', 'defect_id')

class TestRunCaseSimpleSerializer(serializers.ModelSerializer):
    testcase = serializers.StringRelatedField()
    class Meta:
        model = TestRunCase
        fields = ('id', 'testcase_id', 'testcase', 'status', 'comments', 'actual_result', 'updated_at', 'defects')

class TestRunCaseDetailSerializer(serializers.ModelSerializer):
    testcase = serializers.StringRelatedField()
    executed_by = UserSimpleSerializer(read_only=True)
    history = TestRunCaseHistorySerializer(many=True, read_only=True)
    case_info = serializers.SerializerMethodField()
    linked_defects = serializers.SerializerMethodField()

    def to_representation(self, instance):
        prefetch_related_objects([instance], 'history__attachments', 'history__executed_by')
        return super().to_representation(instance)

    def get_case_info(self, row):
        case = row.testcase
        version = execution_version(row, self.context['request'].user)
        return dict(id=case.pk, title=case.title, description=case.description, priority=case.priority,
                    project=row.test_run.project.name, version=version.name if version else None,
                    preconditions=case.preconditions, steps=case.steps, expected_result=case.expected_result,
                    details=[dict(number=s.step_number, action=s.action, expected=s.expected)
                             for s in case.step_details.all()])

    def get_linked_defects(self, row):
        defects = Defect.objects.filter(pk__in=[i for i in row.defects if isinstance(i, int)],
                                        project_id=row.test_run.project_id, related_testcase_id=row.testcase_id)
        return list(scoped(defects, self.context['request'].user).values('id', 'code', 'title', 'status', 'reporter_id'))
    
    class Meta:
        model = TestRunCase
        fields = ('id', 'testcase', 'status', 'priority', 'actual_result', 'comments', 
                 'defects', 'elapsed_time', 'executed_by', 'executed_at', 'created_at', 
                 'updated_at', 'history', 'case_info', 'linked_defects')

class TestRunSerializer(serializers.ModelSerializer):
    run_cases = TestRunCaseSimpleSerializer(many=True, read_only=True)
    progress = serializers.SerializerMethodField()

    class Meta:
        model = TestRun
        read_only_fields = ('project',)
        fields = ('id', 'name', 'project', 'status', 'assignee', 'progress', 'run_cases')
    
    def get_progress(self, obj):
        return obj.progress_stats


class TestPlanSerializer(serializers.ModelSerializer):
    creator = UserSimpleSerializer(read_only=True)
    projects = serializers.StringRelatedField(many=True, read_only=True)
    project_ids = serializers.PrimaryKeyRelatedField(source='projects', many=True, read_only=True)
    version = serializers.StringRelatedField()

    class Meta:
        model = TestPlan
        fields = ('id', 'name', 'description', 'projects', 'project_ids', 'version', 'creator', 'created_at', 'updated_at', 'is_active')


class TestPlanDetailSerializer(serializers.ModelSerializer):
    version_id = serializers.IntegerField(read_only=True, allow_null=True)
    test_runs = TestRunSerializer(many=True, read_only=True)
    creator = UserSimpleSerializer(read_only=True)
    projects = serializers.StringRelatedField(many=True, read_only=True)
    project_ids = serializers.PrimaryKeyRelatedField(source='projects', many=True, read_only=True)
    version = serializers.StringRelatedField()
    testcases = serializers.SerializerMethodField()

    class Meta:
        model = TestPlan
        fields = '__all__'

    def get_testcases(self, obj):
        testcase_map = {}
        for test_run in obj.test_runs.all():
            for row in test_run.run_cases.all():
                case = row.testcase
                testcase_map[case.id] = {
                    'id': case.id, 'title': case.title, 'priority': case.priority, 'test_type': case.test_type,
                    'project_id': case.project_id, 'project__name': case.project.name if case.project_id else ''
                }
        return list(testcase_map.values())

class TestRunCaseSerializer(serializers.ModelSerializer):
    class Meta:
        model = TestRunCase
        read_only_fields = ['executed_by', 'executed_at']
        fields = '__all__'
