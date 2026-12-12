# Data migration, 2026-12-11: add Berrys and Nedivut as delivered client projects.

from django.db import migrations

CLIENT_PROJECTS = [
    {
        'name': 'Berrys',
        'slug': 'berrys',
        'kind': 'Online clothing store',
        'order': 1,
        'summary': "Online storefront for children's clothing with customer accounts, order tracking, and a private staff dashboard.",
        'description': (
            "Built for Berry's: a customer storefront to browse and filter products by category and size, save "
            "favourites, sign in, and follow orders from packing through delivery, alongside a private staff "
            "dashboard for catalog, stock, promotions, analytics, and website content."
        ),
        'stack': 'Next.js, React, TypeScript, Tailwind CSS, PostgreSQL, Drizzle ORM',
        'live_url': 'https://berrystores.in',
        'github_url': 'https://github.com/Hudsonmathew1910/Berrys',
        'published': True,
    },
    {
        'name': 'Nedivut',
        'slug': 'nedivut',
        'kind': 'Charitable trust website',
        'order': 2,
        'summary': 'Public website for Nedivut Charitable Trust with enquiry, education-support, donation, and impact workflows.',
        'description': (
            'Built for Nedivut Charitable Trust, Coimbatore: public programme and impact pages, a spam-protected '
            'enquiry form, an education-support request flow with private document uploads, donation handling '
            'with PDF receipts, and an approved-metrics workflow with audit logs.'
        ),
        'stack': 'Next.js, TypeScript, Tailwind CSS, Supabase (PostgreSQL + Storage), Resend',
        'live_url': 'https://nedivut-nine.vercel.app',
        'github_url': 'https://github.com/Hudsonmathew1910/Nedivut',
        'published': True,
    },
]


def add_client_projects(apps, schema_editor):
    ClientProject = apps.get_model('content_app', 'ClientProject')
    for data in CLIENT_PROJECTS:
        ClientProject.objects.get_or_create(slug=data['slug'], defaults=data)


class Migration(migrations.Migration):

    dependencies = [
        ('content_app', '0021_clientproject'),
    ]

    operations = [
        migrations.RunPython(add_client_projects, migrations.RunPython.noop),
    ]
