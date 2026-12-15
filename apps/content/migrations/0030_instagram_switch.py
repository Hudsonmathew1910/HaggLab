# Data migration, 2026-12-15: the admin switch for Haggi in Instagram DMs. Off by default; an existing value is kept.

from django.db import migrations


def add_setting(apps, schema_editor):
    apps.get_model('content_app', 'SiteSetting').objects.get_or_create(key='instagram_haggi_enabled', defaults={
        'label': 'Haggi in Instagram DMs: on = read and answer DMs, off = ignore them', 'value': 'off'})


class Migration(migrations.Migration):

    dependencies = [
        ('content_app', '0029_update_heros_details'),
    ]

    operations = [
        migrations.RunPython(add_setting, migrations.RunPython.noop),
    ]
