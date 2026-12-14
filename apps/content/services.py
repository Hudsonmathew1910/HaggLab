"""
Short, clear service names for the five solutions, used in navigation and service cards.
Keyed by Solution slug. The long copy (headline, problem, steps) stays in the Solution model.
"""

SERVICES = {
    'ai-chatbots-rag-assistants': {
        'name': 'AI chatbots and RAG assistants',
        'desc': 'Website chatbots and document Q&A over your PDFs, spreadsheets and help docs, with clear source links.',
        'icon': 'chat',
        'art': 'service-ai-chatbots',
        'video': 'chatbots',
        'video_text': 'A customer asks if an opened item can be returned. The assistant finds the rule in the returns policy and shows the section it used. When a question is not in the documents, it says so and passes it to a person.',
    },
    'full-stack-web-apps': {
        'name': 'Full stack web app',
        'desc': 'Web apps with login, user roles, admin dashboards, and online checkout.',
        'icon': 'layers',
        'art': 'service-saas-mvp',
        'video': 'webapp',
        'video_text': 'A customer picks a free court slot and pays. The server confirms the payment, the booking is saved, and it appears in the admin dashboard.',
    },
    'nlp-machine-learning-models': {
        'name': 'NLP and ML models',
        'desc': 'Sort messages, spot trends and forecast demand from your business data, with clear accuracy checks.',
        'icon': 'chart',
        'art': 'service-nlp-ml',
        'video': 'nlp',
        'video_text': 'Customer messages are sorted into billing, delivery and product. Then past sales become a forecast, with its error shown next to a simple baseline.',
    },
    'python-programs-automation': {
        'name': 'Python programs, scripts and desktop apps',
        'desc': 'Automate repeat spreadsheet and file work, build chart reports, and create Windows desktop tools.',
        'icon': 'repeat',
        'art': 'service-python-automation',
        'video': 'python',
        'video_text': 'The tool asks before it moves eight files into folders, saves a log and offers undo. Then it builds a weekly sales report with a chart.',
    },
    'ai-integration-support': {
        'name': 'AI integration and support',
        'desc': 'Add AI to the app you already have, and keep it running.',
        'icon': 'gauge',
        'art': 'service-ai-integration',
        'video': 'integration',
        'video_text': 'One line adds AI to an existing Python app. When Gemini does not reply, OpenRouter answers instead, and the tests cover that case.',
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
        'video': meta.get('video', ''),  # static/video/services/<video>-wide.mp4 and -tall.mp4
        'video_text': meta.get('video_text', ''),
    }
