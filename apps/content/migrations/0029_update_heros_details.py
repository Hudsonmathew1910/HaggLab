# Data migration: set Heros landing page URL, expanded copy, and 3 grouped subproducts (Chat, Data analytics, Browser extension).

from django.db import migrations


OLD_PITCH = 'our AI assistant platform. Chat, coding help and data analysis in one place, live on the web.'
NEW_PITCH = "HaggLab's AI assistant platform for chat, coding help, and dataset analytics — built on Django."
NEW_DESCRIPTION = (
    "HaggLab's own flagship product, built with Django and PostgreSQL. Features Baymax intent-aware routing "
    'with a 3-tier model fallback (Gemini, OpenRouter, Groq), Fernet-encrypted keys, OAuth with persistent '
    'and temporary chats, and Infinsight RAG dataset analytics.'
)
LANDING_URL = 'https://hero-s-ai.alwaysdata.net/landing/'
NEW_FEATURES = [
    {
        'name': 'Baymax & Halo',
        'kind': 'Chat',
        'desc': 'Intent-aware AI chat and task routing with a 3-tier model fallback (Gemini, OpenRouter, Groq), Fernet-encrypted keys, and persistent or temporary chats.',
        'url': 'https://hero-s-ai.alwaysdata.net/',
    },
    {
        'name': 'Infinsight',
        'kind': 'Data analytics',
        'desc': 'RAG analytics and live pandas analysis over uploaded CSV, Excel, and PDF datasets.',
        'url': 'https://hero-s-ai.alwaysdata.net/infinsight/',
    },
    {
        'name': 'Zeno & Zuno',
        'kind': 'Browser extension',
        'desc': 'Chrome, Edge, and Brave assistant extension paired with the Zuno music and media assistant.',
    },
]


def update_heros(apps, schema_editor):
    Product = apps.get_model('content_app', 'Product')
    SiteSetting = apps.get_model('content_app', 'SiteSetting')

    heros_link = SiteSetting.objects.filter(key='link_heros_ai').first()
    if heros_link and heros_link.value.strip().rstrip('/') in ('', 'https://hero-s-ai.alwaysdata.net'):
        heros_link.value = LANDING_URL
        heros_link.save(update_fields=['value'])

    heros = Product.objects.filter(slug='heros').first()
    if not heros:
        return

    features = [dict(f) for f in NEW_FEATURES]
    zeno = (SiteSetting.objects.filter(key='link_zeno').values_list('value', flat=True).first() or '').strip()
    if zeno and 'hudsonmathew' not in zeno.lower():
        features[2]['url'] = zeno

    changed = ['features']
    heros.features = features
    if heros.pitch == OLD_PITCH or not heros.pitch.strip():
        heros.pitch = NEW_PITCH
        changed.append('pitch')
    if 'Pinecone' in heros.description or not heros.description.strip():
        heros.description = NEW_DESCRIPTION
        changed.append('description')
    if heros.url.strip().rstrip('/') in ('', 'https://hero-s-ai.alwaysdata.net'):
        heros.url = LANDING_URL
        changed.append('url')
    heros.save(update_fields=changed)


class Migration(migrations.Migration):

    dependencies = [
        ('content_app', '0028_update_start_lead_text'),
    ]

    operations = [
        migrations.RunPython(update_heros, migrations.RunPython.noop),
    ]
