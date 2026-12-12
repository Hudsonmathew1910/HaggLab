"""
Short, clear service names for the five solutions, used in navigation and service cards.
Keyed by Solution slug. The long copy (headline, problem, steps) stays in the Solution model.
"""

SERVICES = {
    'ai-chatbots-rag-assistants': {
        'name': 'AI chatbots and RAG assistants',
        'desc': 'Website chatbots, document Q&A over PDFs, CSV and Excel, tool calling, and multi-model fallback.',
        'icon': 'chat',
        'art': 'service-ai-chatbots',
    },
    'full-stack-web-apps': {
        'name': 'Full stack web app',
        'desc': 'Web apps with login, user roles, admin dashboards, and Razorpay checkout.',
        'icon': 'layers',
        'art': 'service-saas-mvp',
    },
    'nlp-machine-learning-models': {
        'name': 'NLP and ML models',
        'desc': 'Text classification, demand forecasts, baseline comparisons, and FastAPI endpoints.',
        'icon': 'chart',
        'art': 'service-nlp-ml',
    },
    'python-programs-automation': {
        'name': 'Python programs, scripts and desktop apps',
        'desc': 'Python automation scripts, Excel/CSV reports with charts, and Windows desktop tools.',
        'icon': 'repeat',
        'art': 'service-python-automation',
    },
    'ai-integration-support': {
        'name': 'AI integration and support',
        'desc': 'Add AI to the app you already have, and keep it running.',
        'icon': 'gauge',
        'art': 'service-ai-integration',
    },
}

# Slugs of earlier versions of the services, so old links still redirect cleanly
OLD_SLUGS = {
    'answer-customers-staff-faster': 'ai-chatbots-rag-assistants',
    'turn-idea-into-working-product': 'full-stack-web-apps',
    'saas-mvps-ai-web-apps': 'full-stack-web-apps',
    'turn-numbers-into-decisions': 'nlp-machine-learning-models',
    'remove-repetitive-work': 'python-programs-automation',
    'help-visitors-buy-or-book': 'ai-integration-support',
}


def service_for(solution):
    """Return the service card data for a Solution, falling back to its own title."""
    meta = SERVICES.get(solution.slug, {})
    return {
        'name': meta.get('name', solution.title),
        'desc': meta.get('desc', solution.problem),
        'icon': meta.get('icon', 'box'),
        'art': meta.get('art', ''),
    }
