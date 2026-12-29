# -*- coding: utf-8 -*-
"""
pytest 配置文件
"""
import os
from dataclasses import dataclass
from unittest.mock import Mock, call

import django
import pytest
from django.conf import settings as django_settings

# 配置 Django 设置
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backend.settings')
django.setup()


def pytest_addoption(parser):
    """添加命令行选项"""
    parser.addoption("--device-id", action="store", default=None, help="设备ID")
    parser.addoption("--package-name", action="store", default=None, help="应用包名")


@pytest.fixture(scope="session")
def device_id(request):
    """设备ID fixture"""
    return request.config.getoption("--device-id") or os.environ.get('APP_DEVICE_ID')


@pytest.fixture(scope="session")
def package_name(request):
    """应用包名 fixture"""
    return request.config.getoption("--package-name") or os.environ.get('APP_PACKAGE_NAME')


@pytest.fixture(scope="session")
def test_case_id():
    """测试用例ID fixture"""
    return os.environ.get('APP_TEST_CASE_ID')


@pytest.fixture(scope="session")
def execution_id():
    """执行记录ID fixture"""
    return os.environ.get('APP_EXECUTION_ID')


@pytest.fixture(scope="session")
def username():
    """执行用户名 fixture"""
    return os.environ.get('APP_USERNAME', 'unknown')


@dataclass(frozen=True)
class FlowContext:
    execution_id: str | None
    test_case_id: str | None
    device_id: str | None
    lease: str | None
    username: str
    package_name: str | None

    def authorized_case(self):
        from apps.app_automation.device_access import authorized_case
        return authorized_case(self.execution_id, self.test_case_id, self.device_id, self.lease)


@pytest.fixture
def flow_context(request, execution_id, test_case_id, device_id, username, package_name):
    lease = os.environ.get('APP_DEVICE_LEASE')
    # 仅普通 pytest 的隔离测试库允许创建模拟设备。执行器缺少参数时仍由授权检查拒绝。
    if (not any((execution_id, test_case_id, device_id, lease, package_name))
            and request.config.pluginmanager.hasplugin('django')
            and django_settings.SETTINGS_MODULE == 'backend.test_settings'):
        return request.getfixturevalue('simulated_flow')
    return FlowContext(execution_id, test_case_id, device_id, lease, username, package_name)


@pytest.fixture
def simulated_flow(db, django_user_model, settings, monkeypatch, tmp_path):
    """使用真实的项目权限、设备租约、执行记录和 Airtest 调度，只替换 Android 驱动。"""
    from airtest.core.api import G, ST
    from apps.app_automation.device_access import acquire, release
    from apps.app_automation.models import AppDevice, AppProject, AppTestCase, AppTestExecution

    settings.BASE_DIR = tmp_path
    settings.MEDIA_ROOT = tmp_path / 'media'
    user = django_user_model.objects.create_user(username='flow-tester')
    project = AppProject.objects.create(name='UI Flow', owner=user)
    project.members.add(user)
    device = AppDevice.objects.create(project=project, device_id='test-android', status='online')
    case = AppTestCase.objects.create(
        project=project, created_by=user, name='搜索',
        variables=[{'name': 'keyword', 'value': 'TestHub'}],
        ui_flow={'steps': [
            {'type': 'click', 'name': '聚焦', 'config': {'selector_type': 'pos', 'selector': '120,240'}},
            {'type': 'input', 'name': '输入', 'config': {'value': '{{keyword}}'}},
            {'type': 'click', 'name': '提交', 'config': {'selector_type': 'pos', 'selector': [360, 480]}},
        ]},
    )
    row = AppTestExecution.objects.create(user=user, test_case=case, device=device, status='running')

    driver = Mock(spec=['uuid', 'touch', 'text', 'disconnect'], uuid=device.device_id)
    driver.touch.return_value = None
    connect = Mock(return_value=driver)
    monkeypatch.setattr(G, 'DEVICE_LIST', [])
    monkeypatch.setattr(G, '_DEVICE', None)
    monkeypatch.setitem(G.CUSTOM_DEVICES, 'android', connect)
    monkeypatch.setattr(ST, 'SAVE_IMAGE', False)
    # AirtestBase.setup_airtest 会修改全局超时，测试结束后由 monkeypatch 还原。
    monkeypatch.setattr(ST, 'FIND_TIMEOUT', 1)

    leased = acquire(user, project.pk, device.pk)
    try:
        yield FlowContext(str(row.pk), str(case.pk), device.device_id, str(leased.lease_id), user.username, '')
        connect.assert_called_once_with(device.device_id)
        assert driver.method_calls == [
            call.touch((120, 240)), call.text('TestHub', enter=True),
            call.touch((360, 480)), call.disconnect(),
        ]
        row.refresh_from_db()
        assert row.progress == 90
    finally:
        release(leased)
    device.refresh_from_db()
    assert device.lease_id is None
