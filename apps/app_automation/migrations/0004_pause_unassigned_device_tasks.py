from django.db import migrations


def pause_unassigned_tasks(apps, schema_editor):
    tasks = apps.get_model('app_automation', 'AppScheduledTask').objects.using(schema_editor.connection.alias)
    tasks.filter(status='ACTIVE', device__project__isnull=True).update(status='PAUSED', next_run_time=None)


class Migration(migrations.Migration):
    dependencies = [('app_automation', '0003_appdevice_lease_id_appdevice_project')]
    operations = [migrations.RunPython(pause_unassigned_tasks, migrations.RunPython.noop)]
