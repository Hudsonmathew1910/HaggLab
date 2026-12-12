# Data migration, 2026-12-11: remove deleted Django MVP gig, add new Full Stack Web App + Payments gig,
# and sync all 4 Fiverr gigs' titles, packages, extras and FAQs with fiverr_gigs_details.md.

from django.db import migrations
from apps.content import gig_details

DELETED_GIG_URL = 'https://www.fiverr.com/hudson_mathew_j/build-a-custom-python-django-web-app-and-mvp-for-your-idea'

OLD_GIG_B_FAQS = [
    'Can you build a custom web app from my idea?',
    'Which technology do you use?',
    'Will I receive the source code?',
    'Do you build mobile apps or take online payments?',
]

CURRENT_GIGS = [
    (
        1,
        'Custom AI chatbots and RAG assistants',
        gig_details.GIG_A,
        ['documind', 'insightdesk', 'shopassist', 'pagemind'],
        ['ai-chatbots-rag-assistants'],
    ),
    (
        2,
        'Full stack web app with login, admin dashboard and payments',
        gig_details.GIG_B,
        ['bookit', 'mvpstarter'],
        ['saas-mvps-ai-web-apps'],
    ),
    (
        3,
        'NLP and machine learning models',
        gig_details.GIG_C,
        ['supportflow', 'forecastboard'],
        ['nlp-machine-learning-models'],
    ),
    (
        4,
        'Custom Python programs, scripts and desktop applications',
        gig_details.GIG_D,
        ['reportbot', 'deskpilot'],
        ['python-programs-automation'],
    ),
]


def sync_gigs(apps, schema_editor):
    FiverrGig = apps.get_model('content_app', 'FiverrGig')
    Solution = apps.get_model('content_app', 'Solution')
    Project = apps.get_model('content_app', 'Project')
    FAQ = apps.get_model('content_app', 'FAQ')

    if not Solution.objects.exists():
        return  # empty database (e.g. test runner): seed_content creates the gigs

    FiverrGig.objects.filter(url__in=[DELETED_GIG_URL, DELETED_GIG_URL.replace('https://', 'http://')]).delete()
    FAQ.objects.filter(solution_slug='saas-mvps-ai-web-apps', question__in=OLD_GIG_B_FAQS).delete()

    for order, title, url, project_slugs, service_slugs in CURRENT_GIGS:
        gig = FiverrGig.objects.filter(url__in=[url, url.replace('https://', 'http://')]).first()
        if gig:
            gig.title = title
            gig.url = url
            gig.order = order
            gig.active = True
            gig.save(update_fields=['title', 'url', 'order', 'active'])
        else:
            gig = FiverrGig.objects.create(title=title, url=url, order=order, active=True)
        if not gig.projects.exists():
            gig.projects.set(Project.objects.filter(slug__in=project_slugs))
        if not gig.services.exists():
            gig.services.set(Solution.objects.filter(slug__in=service_slugs))

    gig_details.apply(FiverrGig, FAQ, only_empty=False)

    FAQ.objects.filter(question='What do you not build?').update(
        answer='Mobile apps, phone-call bots, WordPress or Shopify work, and Ruby on Rails. '
               '(Razorpay checkout is offered for full-stack web apps.)'
    )


class Migration(migrations.Migration):

    dependencies = [
        ('content_app', '0022_add_client_projects'),
    ]

    operations = [
        migrations.RunPython(sync_gigs, migrations.RunPython.noop),
    ]
