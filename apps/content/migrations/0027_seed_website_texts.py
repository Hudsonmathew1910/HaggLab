# Data migration: pre-fill WebsiteText entries so all editable site copy is ready in the admin.

from django.db import migrations
from apps.content.website_texts import seed_website_texts


def seed_texts(apps, schema_editor):
    WebsiteText = apps.get_model('content_app', 'WebsiteText')
    seed_website_texts(WebsiteText, overwrite=False)


class Migration(migrations.Migration):

    dependencies = [
        ('content_app', '0026_websitetext'),
    ]

    operations = [
        migrations.RunPython(seed_texts, migrations.RunPython.noop),
    ]
