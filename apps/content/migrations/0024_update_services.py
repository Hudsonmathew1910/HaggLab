# Data migration, 2026-12-11: replace 'SaaS MVPs and AI web apps' with 'Full stack web app'
# and update the 4 Fiverr-aligned services from fiverr_gigs_details.md.

from django.db import migrations

SERVICES = [
    {
        'old_slug': 'ai-chatbots-rag-assistants',
        'slug': 'ai-chatbots-rag-assistants',
        'title': 'AI chatbots and RAG assistants',
        'headline': 'Stop answering the same questions all day',
        'problem': 'Customers and staff ask the same questions all day while answers sit inside long PDFs, spreadsheets and FAQs.',
        'cost_today': 'Someone searches files, copies answers or replies from memory. Replies are slow and uneven.',
        'step1_title': 'Share your content',
        'step1_desc': 'Share your FAQs, PDFs, CSV/Excel files or product list.',
        'step2_title': 'Grounded answers',
        'step2_desc': 'We build the assistant in Python with LangChain, pgvector or Pinecone so it answers from your content, shows sources, and says "I don\'t know" when unsure.',
        'step3_title': 'Fallback & handover',
        'step3_desc': 'We add multi-model fallback across Gemini, OpenRouter or Groq, a human check for sensitive replies, and source code with handover notes.',
        'expected_outcome': 'Fewer repeat questions reach staff and faster first replies.',
        'metrics': 'repeat questions per week, share answered without staff',
        'order': 1,
    },
    {
        'old_slug': 'saas-mvps-ai-web-apps',
        'slug': 'full-stack-web-apps',
        'title': 'Full stack web app',
        'headline': 'Build a full-stack web app with login, admin dashboard and payments',
        'problem': 'You have an app idea, store or donation page that needs login, an admin panel or online checkout, without waiting months before seeing anything working.',
        'cost_today': 'The idea stays in notes, orders and requests are tracked by hand, or a slow agency build starts before anyone has tested the core workflow.',
        'step1_title': 'Core workflow',
        'step1_desc': 'Agree one core workflow, login roles and whether Razorpay checkout is needed.',
        'step2_title': 'Weekly demo',
        'step2_desc': 'We build the web app in Django or Next.js with a database, admin dashboard and server-verified payments, showing a demo every week.',
        'step3_title': 'Clean handover',
        'step3_desc': 'You get tested flows, plain-language run notes and full ownership of the source code.',
        'expected_outcome': 'A working full-stack web app real users can test, with login, admin tools and optional Razorpay checkout.',
        'metrics': 'core workflow completion, server-confirmed payments or admin actions',
        'order': 2,
    },
    {
        'old_slug': 'nlp-machine-learning-models',
        'slug': 'nlp-machine-learning-models',
        'title': 'NLP and ML models',
        'headline': 'Turn your messy text and spreadsheets into predictions',
        'problem': 'You have text, support tickets or sales history, but nobody has time to read it or predict from it.',
        'cost_today': "Messages are sorted by hand, and stock or demand is ordered by gut feeling and last year's numbers.",
        'step1_title': 'Share sample data',
        'step1_desc': 'Share a CSV, Excel file or exported text from your tools.',
        'step2_title': 'Baseline comparison',
        'step2_desc': 'We clean the data, build a simple baseline first, then a stronger model in scikit-learn, XGBoost or CatBoost and compare them.',
        'step3_title': 'Report & API',
        'step3_desc': 'You get the model, a results report showing error and failure cases next to the baseline, source code and an optional FastAPI endpoint.',
        'expected_outcome': 'A classifier or forecast whose accuracy and failure cases are stated next to a simple baseline.',
        'metrics': 'model error compared with a simple baseline',
        'order': 3,
    },
    {
        'old_slug': 'python-programs-automation',
        'slug': 'python-programs-automation',
        'title': 'Python programs, scripts and desktop apps',
        'headline': 'Stop the copy-paste. Let a Python tool do the repeat work.',
        'problem': 'Your team spends hours copying numbers, renaming files or building the same Excel or CSV report every week.',
        'cost_today': 'The same manual steps repeat every week, copy errors slip in, and nobody enjoys the work.',
        'step1_title': 'Describe the steps',
        'step1_desc': 'Share the repeat task, sample files and roughly how many hours a week it takes.',
        'step2_title': 'Build & test safely',
        'step2_desc': 'We build a Python script, Excel/CSV chart tool or Windows desktop app that asks before risky steps and logs every run.',
        'step3_title': 'Handover with undo',
        'step3_desc': 'You get full source code, plain-language run notes and undo for file moves in the desktop tool.',
        'expected_outcome': 'Hours saved on the repeated task and fewer manual copy-paste errors.',
        'metrics': 'hours per week before and after, errors per month',
        'order': 4,
    },
]


def update_services(apps, schema_editor):
    Solution = apps.get_model('content_app', 'Solution')
    FAQ = apps.get_model('content_app', 'FAQ')
    if not Solution.objects.exists():
        return  # empty test DB

    for item in SERVICES:
        data = dict(item)
        old_slug = data.pop('old_slug')
        sol = Solution.objects.filter(slug=data['slug']).first() or Solution.objects.filter(slug=old_slug).first()
        if sol:
            for field, val in data.items():
                setattr(sol, field, val)
            sol.published = True
            sol.save()
        else:
            Solution.objects.create(published=True, **data)

    FAQ.objects.filter(solution_slug='saas-mvps-ai-web-apps').update(solution_slug='full-stack-web-apps')


class Migration(migrations.Migration):

    dependencies = [
        ('content_app', '0023_sync_fiverr_gigs'),
    ]

    operations = [
        migrations.RunPython(update_services, migrations.RunPython.noop),
    ]
