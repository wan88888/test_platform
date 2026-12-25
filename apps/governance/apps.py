from django.apps import AppConfig
from django.conf import settings
from django.core.checks import Error, Tags, register


class GovernanceConfig(AppConfig):
    name = 'apps.governance'


@register(Tags.security, deploy=True)
def check_audit_store(app_configs, **kwargs):
    from .archive import remote_configured
    if settings.AUDIT_STORE_LOCAL or not remote_configured():
        return [Error('生产环境必须配置独立 HTTPS 审计服务和专用令牌', id='governance.E001')]
    return []
