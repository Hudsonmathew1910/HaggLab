from django.shortcuts import render, get_object_or_404, redirect
from django.conf import settings
from django.db.models import Prefetch
from django.http import Http404, HttpResponse, JsonResponse
from django.template.loader import render_to_string
from apps.content.cache import cached_catalog
from apps.content.models import Solution, Project, FAQ, SiteSetting, FiverrGig, ClientProject
from apps.core.fiverr import faqs_for_site, fiverr_enabled
from apps.content.gigs import gig_for
from apps.content.services import OLD_SLUGS
from apps.core.built import all_products, built_products
from apps.leads.offers import SLUG_SERVICES, offer_for, lead_service_for_project, starting_price


def _preview_flag():
    return int(bool(getattr(settings, 'PREVIEW_UNFINISHED_PROJECTS', False)))


def _published_solutions_with_projects():
    preview = _preview_flag()
    return cached_catalog(
        f'solutions_with_projects:{preview}',
        lambda: list(
            Solution.objects.filter(published=True)
            .prefetch_related(
                Prefetch('projects', queryset=Project.objects.public().order_by('order'),
                         to_attr='prefetched_public_projects')
            )
            .order_by('order')
        ),
    )


def _public_projects():
    preview = _preview_flag()
    return cached_catalog(
        f'public_projects:{preview}',
        lambda: list(Project.objects.public().prefetch_related('solutions').order_by('order')),
    )


def home_view(request):
    all_solutions = _published_solutions_with_projects()
    solutions = all_solutions[:5]
    public_projects = _public_projects()
    featured_projects = public_projects[:3]
    featured_ids = {p.id for p in featured_projects}
    # Hero shows a project that is not repeated in the featured list below it
    hero_project = (next((p for p in public_projects if p.slug == 'supportflow'), None)
                    or next((p for p in public_projects if p.id not in featured_ids), None))
    fiverr_on = fiverr_enabled()
    faqs = cached_catalog(
        f'home_faqs:{int(fiverr_on)}',
        lambda: faqs_for_site(FAQ.objects.filter(published=True, page__in=['all', 'home']).order_by('order')[:6]),
    )
    stats = {
        'solutions': len(all_solutions),
        'projects': len(public_projects),
        'live_demos': len(public_projects),
        'prototypes': 0,
    }
    return render(request, 'pages/home.html', {
        'solutions': solutions,
        'featured_projects': featured_projects,
        'hero_project': hero_project,
        'client_projects': _published_client_projects(),
        'built': built_products(),
        'products': all_products(),
        'faqs': faqs,
        'live_demos': stats['live_demos'],
        'stats': stats,
        'starting_price': starting_price(),
    })


def solutions_hub_view(request):
    return render(request, 'pages/solutions_hub.html', {
        'solutions': _published_solutions_with_projects(),
    })


def solution_detail_view(request, slug):
    if slug in OLD_SLUGS:  # the services were renamed on 2026-10-31
        return redirect('solution_detail', OLD_SLUGS[slug], permanent=True)
    solution = cached_catalog(
        f'solution:{slug}',
        lambda: Solution.objects.filter(slug=slug, published=True).first(),
    )
    if solution is None:
        raise Http404('No Solution matches the given query.')
    preview = _preview_flag()
    matching_projects = cached_catalog(
        f'solution_projects:{solution.id}:{preview}',
        lambda: list(solution.projects.public().order_by('order')),
    )
    fiverr_on = fiverr_enabled()
    faqs = cached_catalog(
        f'solution_faqs:{slug}:{int(fiverr_on)}',
        lambda: faqs_for_site(FAQ.objects.filter(published=True, solution_slug=slug).order_by('order')),
    )
    # The service's own Fiverr gig, ticked under Services on the gig (empty = contact form, no Fiverr button)
    gig = cached_catalog(
        f'solution_gig:{solution.id}',
        lambda: FiverrGig.objects.filter(active=True, services=solution).order_by('order', 'id').first(),
    )
    solution_gig = gig.url if gig else ''
    return render(request, 'pages/solution_detail.html', {
        'solution': solution,
        'solution_gig': solution_gig,
        'gig': gig,
        'offer': offer_for(solution),
        'lead_service': SLUG_SERVICES.get(slug, ''),  # the /start form's code for this service
        'matching_projects': matching_projects,
        'faqs': faqs,
    })


def _published_client_projects():
    return cached_catalog(
        'published_client_projects',
        lambda: list(ClientProject.objects.filter(published=True).order_by('order', 'name')),
    )


def projects_hub_view(request):
    solution_filter = request.GET.get('solution', '').strip()
    if solution_filter:
        preview = _preview_flag()
        projects = cached_catalog(
            f'projects_filtered:{solution_filter}:{preview}',
            lambda: list(Project.objects.public().filter(solutions__slug=solution_filter).distinct().order_by('order')),
        )
    else:
        projects = _public_projects()
    return render(request, 'pages/projects_hub.html', {
        'projects': projects,
        'client_projects': _published_client_projects(),
        'solutions': _published_solutions_with_projects(),
        'current_solution': solution_filter,
    })


def project_detail_view(request, slug):
    preview = _preview_flag()
    project = cached_catalog(
        f'project:{slug}:{preview}',
        lambda: Project.objects.public().prefetch_related('solutions').filter(slug=slug).first(),
    )
    if project is None:
        raise Http404('No Project matches the given query.')
    related_projects = cached_catalog(
        f'related_projects:{project.id}:{preview}',
        lambda: _build_related_projects(project),
    )
    return render(request, 'pages/project_detail.html', {
        'project': project,
        'lead_service': lead_service_for_project(project),
        'related_projects': related_projects,
        'gig': gig_for(project),
    })


def _build_related_projects(project):
    others = Project.objects.public().exclude(id=project.id)
    # Prefer projects that solve the same problem, then fill up in normal order
    related = list(others.filter(solutions__in=project.solutions.all()).distinct().order_by('order')[:3])
    if len(related) < 3:
        taken = [p.id for p in related]
        related += list(others.exclude(id__in=taken).order_by('order')[:3 - len(related)])
    return related

def process_view(request):
    return render(request, 'pages/process.html', {})

def security_view(request):
    return render(request, 'pages/security.html', {})

def about_view(request):
    return render(request, 'pages/about.html', {
        'built': built_products(),
        'products': all_products(),
        'client_projects': _published_client_projects(),
    })

def faq_view(request):
    fiverr_on = fiverr_enabled()
    faqs = cached_catalog(
        f'faq_page:{int(fiverr_on)}',
        lambda: faqs_for_site(FAQ.objects.filter(published=True).exclude(page='solution').order_by('order')),
    )
    return render(request, 'pages/faq.html', {
        'faqs': faqs,
    })

def hire_fiverr_view(request):
    if not fiverr_enabled():
        return redirect('start_project')  # Fiverr is switched off: old links still lead somewhere useful
    preview = _preview_flag()
    gigs = cached_catalog(
        f'hire_gigs:{preview}',
        lambda: [{'title': gig.title, 'url': gig.url,
                  'projects': list(gig.projects.filter(id__in=Project.objects.public()).order_by('order'))}
                 for gig in FiverrGig.objects.filter(active=True).order_by('order', 'id')],
    )
    return render(request, 'pages/hire_fiverr.html', {
        'gigs': gigs,
    })

def privacy_view(request):
    return render(request, 'pages/privacy.html', {})

def terms_view(request):
    return render(request, 'pages/terms.html', {})

def styleguide_view(request):
    # Internal design reference: only on this computer (DEBUG), a normal 404 on the live site
    if not settings.DEBUG:
        raise Http404
    return render(request, 'pages/styleguide.html', {})

def rate_limited_view(request, exception=None):
    return render(request, 'pages/429.html', status=429)

def custom_404_view(request, exception=None):
    return render(request, 'pages/404.html', status=404)

def custom_500_view(request):
    # Rendered without the request so no context processor (and no database query) runs
    return HttpResponse(render_to_string('pages/500.html'), status=500)

def health_check(request):
    return JsonResponse({'status': 'ok'})

def robots_txt_view(request):
    # Google needs the sitemap's full address. /api/ holds the chat, Try it and analytics endpoints, not pages.
    # (The real admin address is secret, so it is deliberately not listed here.)
    site = settings.SITE_URL.rstrip('/')
    content = ("User-agent: *\nAllow: /\nDisallow: /api/\nDisallow: /admin/\nDisallow: /private_uploads/\n"
               f"Sitemap: {site}/sitemap.xml\n")
    return HttpResponse(content, content_type="text/plain")

def sitemap_xml_view(request):
    return render(request, 'pages/sitemap.xml', {
        'fiverr_on': fiverr_enabled(),
        'solutions': _published_solutions_with_projects(),
        'projects': _public_projects(),
    }, content_type="application/xml")


def google_verification_view(request, filename='google848a3ada06e16e93.html'):
    """Google Search Console's HTML-file verification: this exact one-line text at the site root."""
    return HttpResponse(f'google-site-verification: {filename}', content_type='text/html; charset=utf-8')


def favicon_view(request):
    """The site icon at /favicon.ico, where browsers and Google look for it first."""
    from django.contrib.staticfiles import finders
    from django.http import FileResponse, Http404
    path = finders.find('img/icons/favicon.ico')
    if not path:
        raise Http404
    response = FileResponse(open(path, 'rb'), content_type='image/x-icon')
    response['Cache-Control'] = 'public, max-age=604800'
    return response
