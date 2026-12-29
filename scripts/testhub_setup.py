"""Check PostgreSQL, Redis and migrations without initializing data."""
from importlib.util import find_spec

import django
from django.conf import settings
from django.core.management import call_command
from django.db import connection


def check_services():
    from redis import Redis

    if connection.vendor != 'postgresql':
        raise SystemExit('TestHub 需要 PostgreSQL，请检查数据库配置。')
    errors = []
    try:
        connection.settings_dict['OPTIONS']['connect_timeout'] = 4
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
        print('PostgreSQL 连接正常')
    except Exception as exc:
        errors.append(f'PostgreSQL 连接失败 ({type(exc).__name__})，请检查服务和 .env 的 DB_*。')
    try:
        with Redis.from_url(settings.REDIS_URL, socket_connect_timeout=4, socket_timeout=4) as redis:
            redis.ping()
        print('Redis 连接正常')
    except Exception as exc:
        errors.append(f'Redis 连接失败 ({type(exc).__name__})，请检查服务和 .env 的 REDIS_URL。')
    if errors:
        raise SystemExit('\n'.join(errors))

    try:
        call_command('makemigrations', check=True, dry_run=True, interactive=False, verbosity=0)
        call_command('migrate', check=True, interactive=False, verbosity=0)
    except SystemExit as exc:
        if exc.code:
            raise SystemExit('请先核对数据库，按部署步骤执行 python manage.py makemigrations 和 python manage.py migrate。')


if __name__ == '__main__':
    for module in ('daphne', 'channels', 'celery', 'redis', 'psycopg'):
        if find_spec(module) is None:
            raise SystemExit(f'缺少 {module}，请在虚拟环境执行 python -m pip install -r requirements.txt。')
    django.setup()
    call_command('check')
    check_services()
