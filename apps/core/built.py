"""
The studio's own products (admin: Content > Products). Heros is the first; add more in the admin.
EpicOutlet was removed on 2026-11-02 and ZenOS is paused, so neither is listed.
Descriptions state the mechanism, never a guarantee (no uptime or "never fails" claims).

built_products()  -> the first product (kept for templates that show one product)
all_products()    -> every published product
Each is a dict: name, slug, kind, pitch, desc, link, features [{name, kind, desc, link}].
"""
from apps.content.cache import cached_catalog
from apps.content.models import Product, SiteSetting

# Used only before the Product table has rows (e.g. a brand-new database before migrate)
HEROS = {
    'name': 'Heros', 'slug': 'heros', 'kind': 'AI assistant platform',
    'pitch': "HaggLab's AI assistant platform for chat, coding help, and dataset analytics — built on Django.",
    'description': (
        "HaggLab's own flagship product, built with Django and PostgreSQL. Features Baymax intent-aware routing "
        'with a 3-tier model fallback (Gemini, OpenRouter, Groq), Fernet-encrypted keys, OAuth with persistent '
        'and temporary chats, and Infinsight RAG dataset analytics.'
    ),
    'url': 'https://hero-s-ai.alwaysdata.net/landing/',
    'features': [
        {'name': 'Baymax & Halo', 'kind': 'Chat',
         'desc': 'Intent-aware AI chat and task routing with a 3-tier model fallback (Gemini, OpenRouter, Groq), Fernet-encrypted keys, and persistent or temporary chats.',
         'url': 'https://hero-s-ai.alwaysdata.net/'},
        {'name': 'Infinsight', 'kind': 'Data analytics',
         'desc': 'RAG analytics and live pandas analysis over uploaded CSV, Excel, and PDF datasets.',
         'url': 'https://hero-s-ai.alwaysdata.net/infinsight/'},
        {'name': 'Zeno & Zuno', 'kind': 'Browser extension',
         'desc': 'Chrome, Edge, and Brave assistant extension paired with the Zuno music and media assistant.'},
    ],
}


def as_dict(name, slug, kind, pitch, description, url, features):
    return {
        'name': name, 'slug': slug, 'kind': kind, 'pitch': pitch, 'desc': description, 'link': (url or '').strip(),
        'features': [{'name': f.get('name', ''), 'kind': f.get('kind', ''), 'desc': f.get('desc', ''),
                      'link': (f.get('url') or '').strip()} for f in (features or []) if f.get('name')],
    }


def all_products():
    def _build():
        rows = list(Product.objects.filter(published=True).order_by('order', 'name'))
        if rows:
            products = [as_dict(p.name, p.slug, p.kind, p.pitch, p.description, p.url, p.features) for p in rows]
        elif Product.objects.exists():
            return []  # products exist but are all unpublished
        else:
            products = [as_dict(**HEROS)]
        # The old link_heros_ai and link_zeno settings still apply when set in Admin (without personal usernames)
        settings_map = dict(
            SiteSetting.objects.filter(key__in=('link_heros_ai', 'link_zeno')).values_list('key', 'value')
        )
        legacy = (settings_map.get('link_heros_ai') or '').strip()
        zeno_link = (settings_map.get('link_zeno') or '').strip()
        if 'hudsonmathew' in zeno_link.lower():
            zeno_link = ''
        for p in products:
            if p['slug'] == 'heros':
                if legacy:
                    p['link'] = legacy
                if zeno_link:
                    for feat in p['features']:
                        if 'zeno' in feat['name'].lower() and not feat['link']:
                            feat['link'] = zeno_link
        return products
    return cached_catalog('all_products', _build)


def built_products():
    products = all_products()
    return products[0] if products else None
