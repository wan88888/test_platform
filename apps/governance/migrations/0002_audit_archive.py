import uuid

from django.db import migrations, models


def populate_ids(apps, schema_editor):
    events = apps.get_model('governance', 'AuditEvent').objects.using(schema_editor.connection.alias)
    while True:
        batch = list(events.filter(archive_id=None).only('id')[:500])
        if not batch:
            break
        for row in batch:
            row.archive_id = uuid.uuid4()
        events.bulk_update(batch, ['archive_id'])


class Migration(migrations.Migration):
    dependencies = [('governance', '0001_initial')]
    operations = [
        migrations.AddField('auditevent', 'archive_id', models.UUIDField(null=True, editable=False)),
        migrations.AddField('auditevent', 'archived_at', models.DateTimeField(null=True, db_index=True, editable=False)),
        migrations.RunPython(populate_ids, migrations.RunPython.noop),
        migrations.AlterField('auditevent', 'archive_id', models.UUIDField(default=uuid.uuid4, unique=True, editable=False)),
    ]
