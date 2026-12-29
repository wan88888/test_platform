"""Migration guardrails. No external MySQL instance is needed."""
from datetime import timedelta
from unittest.mock import MagicMock, patch

import pytest
from django.db import connection

from scripts.import_mysql import copy_table, open_source, transfer


def test_source_never_falls_back_to_target_credentials(tmp_path, monkeypatch):
    config = tmp_path / 'source.env'
    config.write_text('DB_HOST=localhost\nDB_PORT=3306\nDB_NAME=legacy\nDB_USER=reader\n')
    monkeypatch.setenv('DB_PASSWORD', 'target')
    with patch('scripts.import_mysql.pymysql.connect') as connect:
        with pytest.raises(SystemExit, match='DB_PASSWORD'):
            open_source(config)
        connect.assert_not_called()


@pytest.mark.django_db
def test_existing_or_local_target_is_refused():
    source = MagicMock()
    with pytest.raises(SystemExit, match='目标库非空|只能导入 PostgreSQL'):
        transfer(source)
    source.cursor.assert_not_called()


@pytest.mark.django_db
def test_copy_preserves_column_mapping_duration_and_sequence():
    if connection.vendor != 'postgresql':
        pytest.skip('PostgreSQL COPY')
    source = MagicMock()
    rows = source.cursor.return_value.__enter__.return_value
    rows.description = [('elapsed',), ('id',), ('details',)]
    rows.__iter__.return_value = [(1234567, 17, '{"label":"中文🙂"}')]
    with connection.connection.cursor() as target:
        target.execute('CREATE TEMP TABLE import_fixture (id bigserial, details jsonb, elapsed interval)')
        assert copy_table(source, target, 'import_fixture', 99) == 1
        target.execute("SELECT id, details->>'label', elapsed FROM import_fixture")
        assert target.fetchone() == (17, '中文🙂', timedelta(microseconds=1234567))
        target.execute('INSERT INTO import_fixture DEFAULT VALUES RETURNING id')
        assert target.fetchone() == (99,)
