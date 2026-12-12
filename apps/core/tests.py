from django.test import TestCase, Client, override_settings
from django.urls import reverse
from apps.content.models import Solution, Project, FAQ

class PagesViewTest(TestCase):
    def setUp(self):
        self.client = Client()
        self.solution = Solution.objects.create(
            title="Answer faster",
            slug="answer-faster",
            headline="Stop answering repeat questions",
            problem="Staff repeats questions all day long.",
            cost_today="Manual lookup.",
            step1_desc="Upload docs",
            step2_desc="Assistant retrieves",
            step3_desc="Human reviews",
            expected_outcome="Faster reply",
            metrics="reply time",
            order=1
        )
        self.project = Project.objects.create(
            title="DocuMind",
            slug="documind",
            headline="Answers from docs",
            status="Concept",
            problem="Staff repeats questions",
            cost_today="Manual lookup",
            step1_desc="Upload",
            step2_desc="Query",
            step3_desc="Verify",
            order=1
        )
        self.project.solutions.add(self.solution)
        self.faq = FAQ.objects.create(
            question="How do you scope a project?",
            answer="Projects are scoped one problem at a time.",
            page="home",
            order=1
        )

    def test_all_marketing_pages_return_200(self):
        urls = [
            reverse('home'),
            reverse('solutions_hub'),
            reverse('solution_detail', kwargs={'slug': self.solution.slug}),
            reverse('projects_hub'),
            reverse('project_detail', kwargs={'slug': self.project.slug}),
            reverse('process'),
            reverse('security_data'),
            reverse('about'),
            reverse('faq'),
            reverse('privacy_policy'),
            reverse('terms_of_service'),
            reverse('robots'),
            reverse('sitemap'),
        ]
        for url in urls:
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, f"URL {url} failed with {response.status_code}")

    def test_fiverr_page_follows_the_switch(self):
        from apps.content.models import SiteSetting
        self.assertEqual(self.client.get(reverse('hire_fiverr')).status_code, 302)  # off by default
        SiteSetting.objects.create(key='fiverr_enabled', label='Fiverr switch', value='on')
        self.assertEqual(self.client.get(reverse('hire_fiverr')).status_code, 200)

    def test_service_page_shows_gig_packages(self):
        from apps.content.models import SiteSetting, FiverrGig
        from apps.content import gig_details
        gig = FiverrGig.objects.create(title='Gig A', url=gig_details.GIG_A)
        gig.services.add(self.solution)
        gig_details.apply(FiverrGig, FAQ)
        url = reverse('solution_detail', kwargs={'slug': self.solution.slug})
        response = self.client.get(url)  # Fiverr switched off: prices still show, Fiverr buttons do not
        self.assertContains(response, 'Packages and prices')
        self.assertContains(response, '≈ ₹14,300')  # inr_rate 95 from migration 0012
        self.assertNotContains(response, 'Order on Fiverr')
        SiteSetting.objects.create(key='fiverr_enabled', label='Fiverr switch', value='on')
        response = self.client.get(url)
        self.assertContains(response, 'Packages and prices')
        self.assertContains(response, '$150')
        self.assertContains(response, 'RAG on your files')
        self.assertContains(response, 'Can the chatbot make things up?')
        # Service FAQs stay on their service page, not the FAQ page
        self.assertNotContains(self.client.get(reverse('faq')), 'Can the chatbot make things up?')

    def test_robots_content(self):
        response = self.client.get(reverse('robots'))
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"User-agent: *", response.content)
        self.assertIn(b"Disallow: /admin/", response.content)

    def test_sitemap_content(self):
        response = self.client.get(reverse('sitemap'))
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"<loc>", response.content)
        self.assertIn(b"documind", response.content)


class NotFoundPageTest(TestCase):
    @override_settings(DEBUG=False)
    def test_unknown_address_shows_the_hagglab_404_page(self):
        res = self.client.get('/this-page-does-not-exist/')
        self.assertEqual(res.status_code, 404)
        self.assertContains(res, 'We can’t find that page.', status_code=404)
        self.assertContains(res, '/this-page-does-not-exist/', status_code=404)

    @override_settings(DEBUG=True)
    def test_unknown_address_shows_the_hagglab_404_page_locally_too(self):
        res = self.client.get('/no-such-page/')
        self.assertContains(res, 'We can’t find that page.', status_code=404)
        self.assertNotContains(res, 'Using the URLconf', status_code=404)

    @override_settings(DEBUG=False)
    def test_styleguide_is_hidden_in_production(self):
        self.assertEqual(self.client.get('/styleguide/').status_code, 404)

    @override_settings(DEBUG=True)
    def test_missing_project_shows_the_hagglab_404_page_locally(self):
        self.assertContains(self.client.get('/projects/no-such-project/'), 'Error 404', status_code=404)


class GoogleVerificationTest(TestCase):
    def test_search_console_files_are_served_at_the_root(self):
        for filename in ('google848a3ada06e16e93.html', 'googlebd2d4f725711ef4f.html'):
            r = self.client.get(f'/{filename}')
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.content.decode(), f'google-site-verification: {filename}')


class RobotsSitemapTest(TestCase):
    @override_settings(SITE_URL='https://hagglab.alwaysdata.net')
    def test_robots_gives_the_full_sitemap_address_and_hides_the_api(self):
        body = self.client.get(reverse('robots')).content.decode()
        self.assertIn('Sitemap: https://hagglab.alwaysdata.net/sitemap.xml', body)
        self.assertIn('Disallow: /api/', body)

    @override_settings(SITE_URL='https://hagglab.alwaysdata.net')
    def test_sitemap_uses_full_addresses(self):
        body = self.client.get(reverse('sitemap')).content.decode()
        self.assertIn('<loc>https://hagglab.alwaysdata.net/</loc>', body)
        self.assertNotIn('localhost', body)


class SiteNameAndIconTest(TestCase):
    def test_favicon_is_served_at_the_root(self):
        r = self.client.get('/favicon.ico')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r['Content-Type'], 'image/x-icon')

    @override_settings(SITE_URL='https://hagglab.alwaysdata.net')
    def test_home_page_tells_google_the_site_name_and_logo(self):
        import json, re
        html = self.client.get(reverse('home')).content.decode()
        block = re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1)
        data = json.loads(block)  # must be valid JSON for Google to read it
        site = next(x for x in data['@graph'] if x['@type'] == 'WebSite')
        org = next(x for x in data['@graph'] if x['@type'] == 'Organization')
        self.assertEqual(site['name'], 'HaggLab')
        self.assertEqual(site['url'], 'https://hagglab.alwaysdata.net/')
        self.assertTrue(org['logo'].endswith('/static/img/icons/icon-512.png'))
        self.assertIn('href="/favicon.ico"', html)


class ClientProjectsViewTest(TestCase):
    def test_home_projects_and_about_show_published_client_projects_without_personal_github(self):
        for route in ('home', 'projects_hub', 'about'):
            res = self.client.get(reverse(route))
            self.assertContains(res, 'Delivered for our clients')
            self.assertContains(res, 'Berrys')
            self.assertContains(res, 'Nedivut')
            self.assertContains(res, 'https://berrystores.in')
            self.assertContains(res, 'https://nedivut-nine.vercel.app')
            self.assertNotContains(res, 'Hudsonmathew1910')

    def test_projects_hub_shows_client_projects_before_filters(self):
        body = self.client.get(reverse('projects_hub')).content.decode()
        self.assertLess(body.index('Delivered for our clients'), body.index('Filter projects'))

    def test_unpublished_client_project_is_hidden(self):
        from apps.content.models import ClientProject
        ClientProject.objects.filter(slug='nedivut').update(published=False)
        res = self.client.get(reverse('projects_hub'))
        self.assertContains(res, 'Berrys')
        self.assertNotContains(res, 'Nedivut')


class ServiceRenameRedirectTest(TestCase):
    def test_old_saas_mvp_slug_redirects_to_full_stack_web_apps(self):
        res = self.client.get('/solutions/saas-mvps-ai-web-apps/')
        self.assertEqual(res.status_code, 301)
        self.assertTrue(res['Location'].endswith('/solutions/full-stack-web-apps/'))
