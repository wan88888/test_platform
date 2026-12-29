"""
测试专用 Django Settings
使用 SQLite 作为测试数据库，避免依赖外部 PostgreSQL 服务
"""
import os
import tempfile
from pathlib import Path

from backend.settings import *  # noqa: F401,F403
from backend.settings import BASE_DIR

if os.environ.get('TESTHUB_TEST_POSTGRES') == '1':
    # 只读 libpq 的 PG* 连接参数。使用独立库名，避免 pytest 重建已有测试库。
    from uuid import uuid4
    DATABASES = {'default': {
        'ENGINE': 'django.db.backends.postgresql',
        'NAME': f'testhub_ci_{uuid4().hex}',
    }}
else:
    DATABASES = {'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'test_db.sqlite3',
    }}
    # SQLite 无法写入字段和表注释。只忽略这两项后端能力提示。
    SILENCED_SYSTEM_CHECKS = ['fields.W163', 'models.W046']

# 测试时禁用密码验证器，简化用户创建
AUTH_PASSWORD_VALIDATORS = []

# 测试时关闭 Channels（WebSocket 需要 Redis，测试环境不依赖）
CHANNEL_LAYERS = {
    'default': {
        'BACKEND': 'channels.layers.InMemoryChannelLayer',
    },
}

# 测试时关闭 Celery eager 模式（同步执行）
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# 缓存使用本地内存
CACHES = {
    'default': {
        'BACKEND': 'django.core.cache.backends.locmem.LocMemCache',
        'LOCATION': 'test-cache',
    }
}

# Isolate every test process from developer and production archives.
_test_archive = tempfile.TemporaryDirectory()
AUDIT_STORE_LOCAL = Path(_test_archive.name) / 'ledger'
AUDIT_STORE_TOKEN = AUDIT_STORE_URL = ''
