"""One-time, offline import from a read-only MySQL snapshot into an empty PostgreSQL DB."""
import argparse
import os
from datetime import timedelta

import django
import pymysql
from decouple import RepositoryEnv
from django.core.management import call_command
from django.db import connection, transaction
from django.db.migrations.executor import MigrationExecutor
from psycopg import postgres, sql


def open_source(path):
    # Read the old file directly. Never inherit the target's DB_* variables.
    env = RepositoryEnv(path)
    required = {'DB_HOST', 'DB_PORT', 'DB_USER', 'DB_PASSWORD', 'DB_NAME'}
    missing = required.difference(env.data)
    if missing:
        raise SystemExit(f'源库配置缺少 {", ".join(sorted(missing))}。')
    host = env['DB_HOST']
    return pymysql.connect(
        host=host, unix_socket=host if host.startswith('/') else None,
        port=int(env['DB_PORT']), database=env['DB_NAME'], user=env['DB_USER'],
        password=env['DB_PASSWORD'], charset='utf8mb4', connect_timeout=5,
    )


def copy_table(source, target, table, next_id):
    name = sql.Identifier(table)
    target.execute(sql.SQL('SELECT * FROM {} LIMIT 0').format(name))
    columns = [col.name for col in target.description]
    # MySQL stores DurationField as microseconds, PostgreSQL as interval.
    interval_oid = postgres.types['interval'].oid
    durations = [i for i, col in enumerate(target.description) if col.type_code == interval_oid]
    with source.cursor(pymysql.cursors.SSCursor) as rows:
        rows.execute(f"SELECT * FROM `{table.replace('`', '``')}`")
        keys = [col[0] for col in rows.description]
        if set(keys) != set(columns):
            raise SystemExit(f'{table} 字段不匹配，请先核对两端的模型版本。')
        order = [keys.index(col) for col in columns]
        count = 0
        with target.copy(sql.SQL('COPY {} FROM STDIN').format(name)) as stream:
            for row in rows:
                values = [row[i] for i in order]
                for i in durations:
                    if values[i] is not None:
                        values[i] = timedelta(microseconds=values[i])
                stream.write_row(values)
                count += 1
    target.execute(sql.SQL('SELECT count(*) FROM {}').format(name))
    if target.fetchone()[0] != count:
        raise SystemExit(f'{table} 行数校验失败。')
    if next_id is not None:
        # Preserve gaps left by deleted records, including on empty tables.
        target.execute(sql.SQL("""
            SELECT setval(pg_get_serial_sequence(%s, 'id'),
                          greatest(%s, coalesce(max(id), 0) + 1), false) FROM {}
        """).format(name), (table, next_id))
        if target.fetchone()[0] is None:
            raise SystemExit(f'{table} 缺少自增序列。')
    return count


@transaction.atomic
def transfer(source):
    if connection.vendor != 'postgresql':
        raise SystemExit('只能导入 PostgreSQL。')
    if connection.introspection.table_names(include_views=True):
        raise SystemExit('目标库非空，拒绝导入。请指定未执行 migrate 的新库。')
    with source.cursor() as cursor:
        cursor.execute('SET SESSION information_schema_stats_expiry = 0')
        cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ')
        cursor.execute('START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY')
        cursor.execute("""SELECT TABLE_NAME, AUTO_INCREMENT, ENGINE FROM information_schema.TABLES
                          WHERE TABLE_SCHEMA = DATABASE() AND TABLE_TYPE = 'BASE TABLE'""")
        counters = {}
        for table, counter, engine in cursor.fetchall():
            if engine != 'InnoDB':
                raise SystemExit(f'{table} 不支持 InnoDB 一致性快照，拒绝导入。')
            counters[table] = counter

    # Build the schema without post_migrate seeding content types/permissions
    # before the original IDs and all membership through rows are restored.
    executor = MigrationExecutor(connection)
    executor.migrate(executor.loader.graph.leaf_nodes())
    tables = set(connection.introspection.table_names())
    if tables != counters.keys():
        raise SystemExit(f'两端表不匹配，检查迁移和可选模块：{sorted(tables ^ counters.keys())}')
    tables.remove('django_migrations')
    total = 0
    with connection.connection.cursor() as target:
        target.execute("SET LOCAL TIME ZONE 'UTC'")
        target.execute('SET CONSTRAINTS ALL DEFERRED')
        for table in sorted(tables):
            total += copy_table(source, target, table, counters[table])
        target.execute('SET CONSTRAINTS ALL IMMEDIATE')
    return len(tables), total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-env', required=True, help='原 MySQL 只读连接配置文件')
    parser.add_argument('--target', required=True, help='再次核对 PostgreSQL 新库名')
    args = parser.parse_args()
    os.environ.update(DJANGO_SETTINGS_MODULE='backend.settings', RUN_MAIN='false')
    django.setup()
    if connection.settings_dict['NAME'] != args.target:
        raise SystemExit('目标库与 PostgreSQL 配置不一致，拒绝导入。')
    call_command('makemigrations', dry_run=True, check=True, interactive=False, verbosity=0)
    with open_source(args.source_env) as source:
        tables, rows = transfer(source)
    print(f'已导入并核对 {tables} 张表，共 {rows} 行。')


if __name__ == '__main__':
    main()
