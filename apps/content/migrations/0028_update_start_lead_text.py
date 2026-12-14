# Data migration: remove the optimistic "It takes two minutes." prefix on /start/ unless edited in admin.

from django.db import migrations


OLD_START_LEAD = 'It takes two minutes. We read every message'
NEW_START_LEAD = 'Tell us what you need built. We read every message'


def update_start_lead(apps, schema_editor):
    WebsiteText = apps.get_model('content_app', 'WebsiteText')
    WebsiteText.objects.filter(key='start.lead_prefix', default_text=OLD_START_LEAD).update(default_text=NEW_START_LEAD)
    WebsiteText.objects.filter(key='start.lead_prefix', text=OLD_START_LEAD).update(text=NEW_START_LEAD)


class Migration(migrations.Migration):

    dependencies = [
        ('content_app', '0027_seed_website_texts'),
    ]

    operations = [
        migrations.RunPython(update_start_lead, migrations.RunPython.noop),
    ]
