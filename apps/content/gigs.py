"""
Fiverr gig button labels for each project. The gig links themselves live in the admin under
Content > Fiverr gigs: one entry per gig, with every project it covers ticked.
"""
from .cache import cached_catalog
from .models import FiverrGig

GIGS = {
    'documind': ('A document assistant', 'Get a document assistant built'),
    'insightdesk': ('A data dashboard', 'Get a data dashboard built'),
    'shopassist': ('An AI shopping assistant', 'Add an AI shopping assistant'),
    'bookit': ('A booking website', 'Get a booking website built'),
    'mvpstarter': ('An MVP', 'Get an MVP built'),
    'supportflow': ('A support triage tool', 'Get a support triage tool built'),
    'forecastboard': ('A prediction model', 'Get a prediction model built'),
    'pagemind': ('AI integration', 'Add AI to my site or browser workflow'),
    'deskpilot': ('A desktop or automation tool', 'Get a desktop tool built'),
    'reportbot': ('Automated reports', 'Automate my reports'),
}


def gig_for(project):
    """Return {'name', 'button', 'url'} for a project's Fiverr gig. url is '' until set."""
    name, button = GIGS.get(project.slug, (project.title, 'Order on Fiverr'))
    gig_info = cached_catalog(
        f'project_gig:{project.id}',
        lambda: (FiverrGig.objects.filter(active=True, projects=project)
                 .order_by('order', 'id').values('title', 'url').first()),
    )
    return {'name': gig_info['title'] if gig_info else name, 'button': button, 'url': gig_info['url'] if gig_info else ''}
