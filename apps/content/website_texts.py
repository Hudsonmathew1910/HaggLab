"""
Editable website copy catalog and cached lookup helpers.

Every entry is seeded into WebsiteText so the owner can modify headings, intros, CTAs, and
footer copy in the Django admin without touching HTML templates.
"""
from django.core.cache import cache
from django.db import DatabaseError

CACHE_KEY = 'content_app:website_texts:v1'
CACHE_TIMEOUT = 300

# (key, page, label, default_text)
WEBSITE_TEXTS = [
    # Global (header, footer, CTA)
    ('global.brand_tag', 'global', 'Header tagline next to HaggLab', 'Software & AI studio'),
    ('global.footer_desc', 'global', 'Footer studio summary',
     'HaggLab, a software and AI studio. Try any of our projects before you hire.'),
    ('global.footer_analytics', 'global', 'Footer analytics note',
     'We use privacy-friendly, first-party analytics.'),
    ('global.cta_title', 'global', 'Bottom CTA heading',
     'Tell us the problem. We’ll tell you if we can fix it.'),
    ('global.cta_text', 'global', 'Bottom CTA description',
     'One short message and one starting number is enough to begin. We reply with what is possible and what is not.'),

    # Home
    ('home.kicker_label', 'home', 'Hero kicker badge', 'Software & AI'),
    ('home.kicker_text', 'home', 'Hero kicker subtitle', 'Working tools for small businesses and startups'),
    ('home.hero_title', 'home', 'Hero main heading (line 1)',
     'AI assistants, MVPs and machine learning models.'),
    ('home.hero_subtitle', 'home', 'Hero main heading (muted line 2)',
     'Built around one business problem.'),
    ('home.hero_lead', 'home', 'Hero intro paragraph',
     'Chatbots, web apps, ML models and Python tools. Try them before you hire.'),
    ('home.services_title', 'home', 'Services section heading', 'Problems we fix'),
    ('home.services_lead', 'home', 'Services section intro',
     'Pick the problem that sounds like yours. Each page shows how the fix works, the related projects, and what to expect.'),
    ('home.projects_title', 'home', 'Try-it projects section heading', 'Try it before you hire'),
    ('home.projects_lead', 'home', 'Try-it projects section intro',
     'Each project solves one business problem. Click one and try it right now.'),
    ('home.process_title', 'home', 'Process section heading', 'How a project works'),

    # Services hub
    ('solutions.title', 'solutions', 'Page heading', 'Business problems we fix'),
    ('solutions.lead', 'solutions', 'Page intro',
     'Pick the problem that sounds like yours. Each page shows how the fix works, the related projects, and what to expect.'),
    ('solutions.aside_title', 'solutions', 'Side box heading', 'Not sure which one fits?'),
    ('solutions.aside_text', 'solutions', 'Side box description',
     'Describe the problem in a few sentences and we will tell you whether we can fix it.'),

    # Projects hub & client projects section
    ('projects.title', 'projects', 'Page heading', 'Projects: problems we set out to solve'),
    ('projects.lead', 'projects', 'Page intro',
     'Each project solves one business problem. Pick one and try it right now.'),
    ('projects.client_title', 'projects', 'Client work section heading', 'Delivered for our clients'),
    ('projects.client_lead', 'projects', 'Client work section intro',
     'Live web applications built and shipped by HaggLab.'),

    # About
    ('about.title', 'about', 'Page heading', 'A small studio that shows its work'),
    ('about.lead', 'about', 'Page intro',
     'HaggLab builds working AI and data tools for small businesses and startups. We fix one business problem at a time, show a working demo before you hire, and hand over a tool you can run.'),
    ('about.no_middlemen_title', 'about', 'Side note heading', 'No middlemen'),
    ('about.no_middlemen_text', 'about', 'Side note description',
     'You deal directly with the studio that builds your project, from the first message to handover.'),
    ('about.stack_lead', 'about', 'Capabilities section intro',
     'Proven tools, chosen so you can keep running what we hand over.'),
    ('about.dont_do_title', 'about', 'Scope limits heading', 'What we don’t do yet'),

    # Process
    ('process.title', 'process', 'Page heading', 'How a project works'),
    ('process.lead', 'process', 'Page intro',
     'Four steps: tell us the problem, agree the scope, see it grow, take it over.'),
    ('process.why_lead', 'process', 'Why choose us intro',
     'You deal directly with the studio that builds your project, and you see it working before you decide.'),
    ('process.dont_do_text', 'process', 'What we do not do yet text',
     'Mobile apps, phone-call bots, WordPress or Shopify work, and Ruby on Rails. (Razorpay checkout is offered for full-stack web apps.)'),

    # Security and data
    ('security.title', 'security', 'Page heading', 'Security and data'),
    ('security.lead', 'security', 'Page intro',
     'How we handle uploads, keys and your data. Each point below describes how the system works, not a promise that nothing can go wrong.'),
    ('security.known_limits', 'security', 'Side note on AI limits',
     'AI tools can be wrong. We test them and show where they fail.'),

    # FAQ
    ('faq.title', 'faq', 'Page heading', 'Frequently asked questions'),
    ('faq.lead', 'faq', 'Page intro', 'Answers about trying our tools, ordering, ownership and data.'),

    # Start a project
    ('start.title', 'start', 'Page heading', 'Tell us the problem'),
    ('start.lead_prefix', 'start', 'Page intro (reply time is added automatically if set)',
     'It takes two minutes. We read every message'),

    # Hire on Fiverr
    ('hire_fiverr.title', 'hire_fiverr', 'Page heading', 'Hire us on Fiverr'),
    ('hire_fiverr.lead', 'hire_fiverr', 'Page intro',
     'Fiverr gives you buyer protection, order tracking and secure payment. We keep chat, orders and payment there.'),
    ('hire_fiverr.gigs_title', 'hire_fiverr', 'Gigs section heading',
     'Find the gig closest to your problem'),
    ('hire_fiverr.gigs_note', 'hire_fiverr', 'Gigs section note',
     'Not sure which gig? Message us on Fiverr and describe the problem. Use the brief checklist below.'),
]


def get_all_texts():
    """Return {key: text} for all WebsiteText rows, cached briefly in memory/Django cache."""
    cached = cache.get(CACHE_KEY)
    if cached is not None:
        return cached
    from apps.content.models import WebsiteText
    try:
        rows = WebsiteText.objects.values_list('key', 'text', 'default_text')
        mapping = {k: (t.strip() or d) for k, t, d in rows if (t.strip() or d)}
    except DatabaseError:
        return {}
    cache.set(CACHE_KEY, mapping, CACHE_TIMEOUT)
    return mapping


def get_text(key, default=''):
    """Return the configured website text for key, falling back to default."""
    return get_all_texts().get(key) or default


def clear_text_cache():
    """Clear the cached WebsiteText lookup map."""
    cache.delete(CACHE_KEY)


def seed_website_texts(model, overwrite=False):
    """Create missing WebsiteText rows without overwriting admin edits unless overwrite=True."""
    for key, page, label, default_text in WEBSITE_TEXTS:
        obj, created = model.objects.get_or_create(
            key=key,
            defaults={'page': page, 'label': label, 'text': default_text, 'default_text': default_text},
        )
        if created:
            continue
        changed = []
        if obj.page != page:
            obj.page = page
            changed.append('page')
        if obj.label != label:
            obj.label = label
            changed.append('label')
        if obj.default_text != default_text:
            obj.default_text = default_text
            changed.append('default_text')
        if overwrite and obj.text != default_text:
            obj.text = default_text
            changed.append('text')
        if changed:
            obj.save(update_fields=changed)
