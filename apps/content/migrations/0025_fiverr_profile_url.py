# Data migration, 2026-12-11: set fiverr_profile_url if still blank so Fiverr buttons and footer link work.

from django.db import migrations

FIVERR_PROFILE_URL = 'https://www.fiverr.com/hudson_mathew_j'


def set_profile_url(apps, schema_editor):
    SiteSetting = apps.get_model('content_app', 'SiteSetting')
    setting, _ = SiteSetting.objects.get_or_create(
        key='fiverr_profile_url',
        defaults={'label': 'Fiverr profile link (used by every Fiverr button)', 'value': FIVERR_PROFILE_URL},
    )
    if not setting.value.strip():
        setting.value = FIVERR_PROFILE_URL
        setting.save(update_fields=['value'])


class Migration(migrations.Migration):

    dependencies = [
        ('content_app', '0024_update_services'),
    ]

    operations = [
        migrations.RunPython(set_profile_url, migrations.RunPython.noop),
    ]
