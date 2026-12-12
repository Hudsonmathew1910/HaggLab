from django.test import override_settings
from django.test import TestCase
from apps.content.models import Solution, Project, FAQ, SiteSetting, ClientProject, WebsiteText

class ContentModelsTest(TestCase):
    def setUp(self):
        self.sol = Solution.objects.create(
            title="Answer faster",
            slug="answer-faster",
            headline="Stop answering repeat questions",
            problem="Questions repeat all day.",
            cost_today="Manual search.",
            step1_desc="Upload docs",
            step2_desc="Assistant retrieves",
            step3_desc="Human reviews",
            expected_outcome="Faster reply",
            metrics="reply time"
        )
        self.proj = Project.objects.create(
            title="DocuMind",
            slug="documind",
            headline="Answers from docs",
            status="Concept",
            problem="Staff repeats questions",
            cost_today="Manual lookup",
            step1_desc="Upload",
            step2_desc="Query",
            step3_desc="Verify"
        )
        self.proj.solutions.add(self.sol)

    def test_project_status_honesty(self):
        # Badge text comes strictly from status field
        self.assertEqual(self.proj.status, "Concept")
        self.assertEqual(self.proj.status_slug, "concept")

    def test_measured_text_empty_by_default(self):
        # Result block must hide if measured_text is empty
        self.assertEqual(self.proj.measured_text, "")

    def test_site_setting_creation(self):
        setting = SiteSetting.objects.create(key="test_key", label="Test Setting", value="")
        self.assertEqual(setting.value, "")


@override_settings(STORAGES={'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
                            'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}})
class ProjectAdminTest(TestCase):
    def test_project_with_old_demo_path_saves_in_admin(self):
        from django.contrib.auth.models import User
        from django.urls import reverse as r
        admin_user = User.objects.create_superuser('boss', 'boss@example.com', 'pw-12345-long')
        self.client.force_login(admin_user)
        from apps.content.models import Project
        project = Project.objects.create(title='DocuMind', slug='documind', headline='h', problem='p',
                                         cost_today='c', step1_desc='a', step2_desc='b', step3_desc='c',
                                         demo_url='/demos/documind/')
        page = self.client.get(r('admin:content_app_project_changelist'))
        self.assertContains(page, 'Try ready')
        form = self.client.get(r('admin:content_app_project_change', args=[project.pk]))
        self.assertNotContains(form, 'name="demo_url"')


class ClientProjectTest(TestCase):
    def test_seeded_client_projects_and_stack_list(self):
        berrys = ClientProject.objects.get(slug='berrys')
        nedivut = ClientProject.objects.get(slug='nedivut')
        self.assertEqual(berrys.live_url, 'https://berrystores.in')
        self.assertEqual(nedivut.live_url, 'https://nedivut-nine.vercel.app')
        self.assertIn('Next.js', berrys.stack_list)
        self.assertIn('Supabase (PostgreSQL + Storage)', nedivut.stack_list)


class GigDetailsSyncTest(TestCase):
    def test_gig_b_uses_full_stack_payments_url_and_packages(self):
        from apps.content import gig_details
        from apps.content.models import FiverrGig
        self.assertIn('build-a-full-stack-web-app-with-login-admin-dashboard-and-payments', gig_details.GIG_B)
        sol = Solution.objects.create(
            title='Full stack web app', slug='full-stack-web-apps', headline='h', problem='p',
            cost_today='c', step1_desc='1', step2_desc='2', step3_desc='3', expected_outcome='e', metrics='m',
        )
        gig = FiverrGig.objects.create(title='Full stack web app', url=gig_details.GIG_B)
        gig.services.add(sol)
        gig_details.apply(FiverrGig, FAQ)
        gig.refresh_from_db()
        self.assertEqual([p['price'] for p in gig.packages], [55, 140, 330])
        self.assertEqual([p['title'] for p in gig.packages], ['Starter App', 'App with Admin', 'App with Payments'])

    def test_fiverr_profile_url_is_set(self):
        self.assertEqual(
            SiteSetting.objects.get(key='fiverr_profile_url').value,
            'https://www.fiverr.com/hudson_mathew_j',
        )


@override_settings(STORAGES={'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage'},
                            'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}})
class WebsiteTextTest(TestCase):
    def test_seeded_website_texts_render_and_live_edits_appear_immediately(self):
        from django.urls import reverse
        wt = WebsiteText.objects.get(key='home.hero_lead')
        self.assertContains(self.client.get(reverse('home')), wt.text)

        wt.text = 'Custom edited hero lead for testing.'
        wt.save()
        home_res = self.client.get(reverse('home'))
        self.assertContains(home_res, 'Custom edited hero lead for testing.')

        wt.text = ''
        wt.save()
        self.assertContains(self.client.get(reverse('home')), wt.default_text)

    def test_missing_key_uses_fallback_default(self):
        from apps.content.website_texts import get_text
        self.assertEqual(get_text('nonexistent.key', 'Fallback text'), 'Fallback text')

    def test_admin_can_list_and_reset_website_texts(self):
        from django.contrib.auth import get_user_model
        from django.urls import reverse
        admin_user = get_user_model().objects.create_superuser('editor', 'editor@example.com', 'pw-12345-long')
        self.client.force_login(admin_user)
        wt = WebsiteText.objects.get(key='faq.lead')
        wt.text = 'Temporary FAQ subtitle.'
        wt.save()
        changelist = reverse('admin:content_app_websitetext_changelist')
        self.assertContains(self.client.get(changelist), 'Temporary FAQ subtitle.')
        self.client.post(changelist, {'action': 'reset_to_default', '_selected_action': [str(wt.pk)]})
        wt.refresh_from_db()
        self.assertEqual(wt.text, wt.default_text)
