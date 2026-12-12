from django.shortcuts import render, get_object_or_404, redirect
from django.conf import settings
from django.http import Http404, HttpResponse, JsonResponse
from django.template.loader import render_to_string
from apps.content.models import Solution, Project, FAQ, SiteSetting, FiverrGig, ClientProject
from apps.core.fiverr import faqs_for_site, fiverr_enabled
from apps.content.gigs import gig_for
from apps.content.services import OLD_SLUGS
from apps.core.built import all_products, built_products
from apps.leads.offers import SLUG_SERVICES, offer_for, lead_service_for_project

def home_view(request):
    solutions = Solution.objects.filter(published=True).order_by('order')[:5]
    featured_projects = Project.objects.public().order_by('order')[:3]
    # Hero shows a project that is not repeated in the featured list below it
    hero_project = (Project.objects.public().filter(slug='supportflow').first()
                    or Project.objects.public().exclude(id__in=[p.id for p in featured_projects]).order_by('order').first())
    faqs = faqs_for_site(FAQ.objects.filter(published=True, page__in=['all', 'home']).order_by('order')[:6])
    stats = {
        'solutions': Solution.objects.filter(published=True).count(),
        'projects': Project.objects.public().count(),
        'live_demos': Project.objects.public().count(),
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
    })

def solutions_hub_view(request):
    solutions = Solution.objects.filter(published=True).order_by('order')
    return render(request, 'pages/solutions_hub.html', {
        'solutions': solutions,
    })

def solution_detail_view(request, slug):
    if slug in OLD_SLUGS:  # the services were renamed on 2026-10-31
        return redirect('solution_detail', OLD_SLUGS[slug], permanent=True)
    solution = get_object_or_404(Solution, slug=slug, published=True)
    matching_projects = solution.projects.public().order_by('order')
    faqs = faqs_for_site(FAQ.objects.filter(published=True, solution_slug=slug).order_by('order'))
    # The service's own Fiverr gig, ticked under Services on the gig (empty = contact form, no Fiverr button)
    gig = FiverrGig.objects.filter(active=True, services=solution).order_by('order', 'id').first()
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
    return ClientProject.objects.filter(published=True).order_by('order', 'name')


def projects_hub_view(request):
    solution_filter = request.GET.get('solution', '').strip()
    projects = Project.objects.public()
    if solution_filter:
        projects = projects.filter(solutions__slug=solution_filter)
    solutions = Solution.objects.filter(published=True).order_by('order')
    return render(request, 'pages/projects_hub.html', {
        'projects': projects.distinct().order_by('order'),
        'client_projects': _published_client_projects(),
        'solutions': solutions,
        'current_solution': solution_filter,
    })

def project_detail_view(request, slug):
    project = get_object_or_404(Project.objects.public(), slug=slug)
    others = Project.objects.public().exclude(id=project.id)
    # Prefer projects that solve the same problem, then fill up in normal order
    related_projects = list(others.filter(solutions__in=project.solutions.all()).distinct().order_by('order')[:3])
    if len(related_projects) < 3:
        taken = [p.id for p in related_projects]
        related_projects += list(others.exclude(id__in=taken).order_by('order')[:3 - len(related_projects)])
    return render(request, 'pages/project_detail.html', {
        'project': project,
        'lead_service': lead_service_for_project(project),
        'related_projects': related_projects,
        'gig': gig_for(project),
    })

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
    faqs = faqs_for_site(FAQ.objects.filter(published=True).exclude(page='solution').order_by('order'))
    return render(request, 'pages/faq.html', {
        'faqs': faqs,
    })

def hire_fiverr_view(request):
    if not fiverr_enabled():
        return redirect('start_project')  # Fiverr is switched off: old links still lead somewhere useful
    public = Project.objects.public()
    gigs = [{'title': gig.title, 'url': gig.url, 'projects': list(gig.projects.filter(id__in=public).order_by('order'))}
            for gig in FiverrGig.objects.filter(active=True).order_by('order', 'id')]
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
    solutions = Solution.objects.filter(published=True)
    projects = Project.objects.public()
    return render(request, 'pages/sitemap.xml', {
        'fiverr_on': fiverr_enabled(),
        'solutions': solutions,
        'projects': projects,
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
