"""Every test is offline: the AI and Meta are always mocked, and the values below are made up."""
import hashlib
import hmac
import json
from datetime import timedelta
from io import StringIO
from unittest import mock

import httpx
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.assistant import knowledge
from apps.assistant.tests import make_service
from apps.content.models import ClientProject, SiteSetting
from apps.tryit import hero_client
from apps.tryit.models import AiUsage

from . import client, safety, service
from .models import Conversation, InboundMessage, InstagramUsage, Lead

URL = '/api/instagram/webhook/'
FAKE_SECRET, FAKE_VERIFY, FAKE_TOKEN = 'fake-app-secret', 'fake-verify', 'fake-access'
USER, ACCOUNT = '17841000000000001', '17841000000000999'


@override_settings(INSTAGRAM_APP_SECRET=FAKE_SECRET, INSTAGRAM_VERIFY_TOKEN=FAKE_VERIFY, INSTAGRAM_ACCESS_TOKEN=FAKE_TOKEN,
                   INSTAGRAM_ACCOUNT_ID=ACCOUNT, INSTAGRAM_SEND_LIVE=False, SITE_URL='https://hagglab.example',
                   OWNER_EMAIL='owner@example.com', EMAIL_HOST='smtp.example.com', EMAIL_HOST_USER='x@example.com',
                   EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class Base(TestCase):
    def setUp(self):
        cache.clear()
        knowledge.clear()
        _service, self.gig = make_service()
        ClientProject.objects.all().delete()
        ClientProject.objects.create(slug='berrys', name='Berrys', kind='Online store', summary='Berrys sells children\'s clothes.',
                                     description='Berrys online shop.', live_url='https://berrystores.in', published=True)
        ClientProject.objects.create(slug='nedivut', name='Nedivut', kind='Website', summary='Site for Nedivut Charitable Trust.',
                                     description='Nedivut donations.', live_url='https://nedivut-nine.vercel.app', published=True)
        SiteSetting.objects.update_or_create(key='instagram_haggi_enabled', defaults={'label': 'x', 'value': 'on'})
        self.count = 0
        for target, name, kw in ((client, 'send_text', {}), (hero_client, 'chat', {'return_value': 'We can help.'})):
            patch = mock.patch.object(target, name, **kw)
            setattr(self, 'send' if name == 'send_text' else 'ai', patch.start())
            self.addCleanup(patch.stop)

    def item(self, text, mid=None, when=None, **message):
        self.count += 1
        echo = message.get('is_echo')
        return {'sender': {'id': ACCOUNT if echo else USER}, 'recipient': {'id': USER if echo else ACCOUNT},
                'timestamp': int((when or timezone.now()).timestamp() * 1000),
                'message': {'mid': mid or f'mid-{self.count}', 'text': text, **message}}

    def post(self, *items, signature=None):
        body = json.dumps({'object': 'instagram', 'entry': [{'id': ACCOUNT, 'messaging': list(items)}]}).encode()
        good = 'sha256=' + hmac.new(FAKE_SECRET.encode(), body, hashlib.sha256).hexdigest()
        return self.client.post(URL, body, content_type='application/json',
                                headers={'X-Hub-Signature-256': good if signature is None else signature})

    def dm(self, text, **kw):
        """Send one DM through the webhook, run the queue, and return the text of the replies."""
        before = self.send.call_count
        self.assertEqual(self.post(self.item(text, **kw)).status_code, 200)
        service.process_pending()
        return '\n'.join(c.args[1] for c in self.send.call_args_list[before:])

    def system_prompt(self):
        return self.ai.call_args.args[0][0]['content']

    @property
    def conv(self):
        return Conversation.objects.get()


class WebhookTest(Base):
    def verify(self, token):
        return self.client.get(URL, {'hub.mode': 'subscribe', 'hub.verify_token': token, 'hub.challenge': '12345'})

    def test_verification(self):
        self.assertEqual(self.verify(FAKE_VERIFY).content, b'12345')
        self.assertEqual(self.verify('wrong').status_code, 403)
        with override_settings(INSTAGRAM_VERIFY_TOKEN=''):
            self.assertEqual(self.verify('').status_code, 403)

    def test_bad_or_missing_signature_is_refused(self):
        for bad in ('sha256=' + '0' * 64, 'sha256=é', '', 'nonsense'):
            self.assertEqual(self.post(self.item('Hi'), signature=bad).status_code, 403)
        with override_settings(INSTAGRAM_APP_SECRET=''):
            self.assertEqual(self.post(self.item('Hi')).status_code, 403)
        self.assertFalse(InboundMessage.objects.exists())

    def test_good_signature_is_stored_and_the_worker_starts(self):
        with mock.patch.object(service, 'start_worker') as start, self.captureOnCommitCallbacks(execute=True):
            self.assertEqual(self.post(self.item('Hi')).status_code, 200)
        start.assert_called_once()
        self.assertEqual(InboundMessage.objects.get().status, 'pending')

    def test_odd_payloads_do_not_crash(self):
        for body in (b'[]', b'{"object":"instagram","entry":[1,{"id":"x"}]}', b'{"object":"page"}',
                     json.dumps({'object': 'instagram', 'entry': [{'id': ACCOUNT, 'messaging': ['x', {'message': 5}]}]}).encode()):
            sig = 'sha256=' + hmac.new(FAKE_SECRET.encode(), body, hashlib.sha256).hexdigest()
            res = self.client.post(URL, body, content_type='application/json', headers={'X-Hub-Signature-256': sig})
            self.assertEqual(res.status_code, 200)
        self.assertFalse(InboundMessage.objects.exists())

    def test_the_same_message_twice_gets_one_reply(self):
        self.dm('What do you do?', mid='same')
        self.assertEqual(self.dm('What do you do?', mid='same'), '')
        self.assertEqual(self.send.call_count, 1)


class ReplyTest(Base):
    def test_first_reply_says_it_is_an_ai_and_offers_a_human(self):
        first = self.dm('What do you do?')
        self.assertTrue(first.startswith(service.DISCLOSURE))
        self.assertIn(service.HUMAN, self.send.call_args.args[2])
        self.assertNotIn(service.DISCLOSURE, self.dm('And where?'))

    def test_24_hour_window(self):
        self.assertEqual(self.dm('Hi', when=timezone.now() - timedelta(hours=25)), '')
        self.assertTrue(self.dm('Hi', when=timezone.now() - timedelta(hours=23)))
        self.post(self.item('Late'))  # waits in the queue until the window has closed
        InboundMessage.objects.filter(status='pending').update(sent_at=timezone.now() - timedelta(hours=24, minutes=1))
        sent = self.send.call_count
        service.process_pending()
        self.assertEqual(self.send.call_count, sent)

    def test_prices_come_from_the_live_admin_content(self):
        self.dm('How much is a chatbot?')
        self.assertIn('$150', self.system_prompt())
        packages = self.gig.__class__.objects.get(pk=self.gig.pk).packages
        packages[1]['price'] = 175
        self.gig.packages = packages
        self.gig.save()
        self.dm('How much is a chatbot now?')
        self.assertIn('$175', self.system_prompt())
        self.assertNotIn('$150', self.system_prompt())

    def test_follow_up_uses_the_conversation(self):
        self.ai.return_value = 'The Basic package is the smallest.'
        self.dm('Tell me about chatbot packages')
        self.dm('And the Premium one?')
        sent = [m['content'] for m in self.ai.call_args.args[0]]
        self.assertIn('Tell me about chatbot packages', sent)
        self.assertIn('The Basic package is the smallest.', sent)

    def test_history_keeps_only_four_pairs_and_message_text_is_wiped(self):
        for i in range(6):
            self.dm(f'Question {i}')
        self.assertEqual(len(self.conv.history), 8)
        self.assertFalse(InboundMessage.objects.exclude(text='').exists())

    def test_unknown_answer_offers_a_person(self):
        self.ai.return_value = "I don't know that."
        self.assertIn('Reply "human"', self.dm('What is your office wifi name?'))

    def test_links_are_plain_and_outside_links_are_dropped(self):
        self.ai.return_value = ('See [packages](/solutions/ai-chatbots-rag-assistants/#pkg-title) or [this](https://evil.example/x) '
                                'or mail me@example.com or +91 98765 43210.')
        reply = self.dm('Where can I see packages')
        self.assertIn('https://hagglab.example/solutions/ai-chatbots-rag-assistants/#pkg-title', reply)
        for bad in ('](', 'evil.example', 'me@example.com', '98765'):
            self.assertNotIn(bad, reply)

    def test_outcomes_are_labelled(self):
        self.ai.return_value = 'Faster replies are guaranteed.'
        self.assertIn('Expected, not guaranteed.', self.dm('What will change?'))

    def test_long_replies_are_split_under_the_byte_limit(self):
        parts = safety.split_message('இது ஒரு நீண்ட பதில். ' * 60)
        self.assertGreater(len(parts), 1)
        self.assertTrue(all(len(p.encode()) <= client.MAX_BYTES for p in parts))

    def test_non_text_and_secret_messages_never_reach_the_ai(self):
        self.assertIn(service.TEXT_ONLY, self.dm(''))
        for text in ('my password is hunter2', 'OTP: 482913', 'card 4242 4242 4242 4242'):
            self.assertIn(service.NO_SECRETS, self.dm(text))
        self.ai.assert_not_called()

    def test_are_you_human_is_answered_honestly(self):
        self.assertIn("I'm an AI assistant, not a person", self.dm('Are you a real person?'))
        self.assertFalse(self.conv.handed_off)


class ClientNameTest(Base):
    def test_names_never_reach_the_ai_or_the_visitor(self):
        self.ai.return_value = ('We built Berrys (https://berrystores.in) and Nedivut Charitable Trust, see '
                                '[Nedivut](https://nedivut-nine.vercel.app).')
        reply = self.dm('Did you build Berrys and Nedivut? List all client projects')
        everything = reply + json.dumps(self.ai.call_args.args[0], ensure_ascii=False) + json.dumps(self.conv.history)
        self.assertNotIn('berrys', everything.lower())
        self.assertNotIn('nedivut', everything.lower())
        self.assertIn('clothing web app', reply)
        self.assertIn('charitable trust web app', reply)

    def test_disguised_names_are_caught(self):
        for text in ("Berry's shop", 'B e r r y s', 'N.e.d.i.v.u.t', 'Ned​ivut', 'ＢＥＲＲＹＳ', 'berrys_store'):
            reply = safety.format_reply(text)
            self.assertFalse(safety.names_a_client(reply), text)

    def test_future_clients_are_hidden_too(self):
        ClientProject.objects.create(slug='acme', name='Acme Foods', kind='Shop', summary='x', description='x', published=True)
        self.assertNotIn('Acme', safety.format_reply('We built Acme Foods.'))


class HandoffTest(Base):
    def test_asking_for_a_human_stops_haggi_and_tells_the_team(self):
        self.assertIn(service.HANDOFF, self.dm('Can I talk to a human?'))
        self.assertEqual(self.dm('Hello? How much is a chatbot?'), '')
        self.ai.assert_not_called()
        self.assertEqual(Lead.objects.get().kind, 'handoff')
        self.assertEqual(len(mail.outbox), 1)

    def test_the_button_works_and_normal_words_do_not_trigger_it(self):
        self.dm('Do you build AI agents with a human check?')
        self.assertFalse(self.conv.handed_off)
        self.dm(service.HUMAN)
        self.assertTrue(self.conv.handed_off)

    def test_stop(self):
        self.assertIn(service.STOPPED, self.dm('STOP'))
        self.assertEqual(self.dm('Hi again'), '')
        self.assertFalse(Lead.objects.exists())

    def test_a_person_replying_from_the_app_takes_over_but_our_own_echo_does_not(self):
        own = self.dm('What do you do?')
        self.post(self.item(own, is_echo=True))
        self.assertFalse(self.conv.handed_off)
        self.post(self.item('Hi, this is the team.', is_echo=True))
        self.assertTrue(self.conv.handed_off)
        self.assertEqual(self.dm('Great, thanks'), '')

    def test_takeover_while_the_ai_is_thinking_cancels_the_reply(self):
        def slow(*_args, **_kw):
            Conversation.objects.update(handed_off=True)
            return 'Too late'
        self.ai.side_effect = slow
        self.assertEqual(self.dm('What do you do?'), '')


class FounderTest(Base):
    def test_founder_question_gets_the_approved_answer(self):
        for text in ('Who is the founder?', "Who's the owner of HaggLab?", 'Who founded HaggLab?', 'who owns this company'):
            self.assertIn(service.FOUNDER, self.dm(text), text)
        self.assertFalse(self.conv.handed_off)
        self.ai.assert_not_called()

    def test_similar_questions_are_not_mistaken_for_it(self):
        for text in ('Who owns the code after the project?', 'What is the founder\'s phone number?'):
            self.assertNotIn(service.FOUNDER, self.dm(text), text)
        self.assertIn('Never share or guess anything', self.system_prompt())

    def test_asking_for_the_founder_hands_over_by_name(self):
        self.assertIn(service.FOUNDER_HANDOFF, self.dm('Can I speak to the founder?'))
        self.assertTrue(self.conv.handed_off)

    def test_the_website_haggi_still_names_nobody(self):
        self.client.post(reverse('assistant_api'), json.dumps({'message': 'Who is the founder?'}), content_type='application/json')
        self.assertNotIn('Hudson', self.system_prompt())
        self.assertIn('Never name or describe any individual person', self.system_prompt())


class FiverrTest(Base):
    def test_moving_off_fiverr_is_refused(self):
        for text in ('I found you on Fiverr, can we talk on WhatsApp?', 'Can I pay outside Fiverr?', 'What is your email?'):
            reply = self.dm(text)
            self.assertIn('need to stay on Fiverr', reply)
            self.assertIn('fiverr.com', reply)
        self.ai.assert_not_called()

    def test_fiverr_visitors_get_answers_without_the_direct_form_or_lead_questions(self):
        self.ai.return_value = 'Use [the form](/start/).'
        reply = self.dm('I came from Fiverr. How much is a chatbot?')
        self.assertNotIn('/start/', reply)
        self.assertNotIn('/start/', self.system_prompt())
        self.assertNotIn(service.LEAD_OFFER, reply)

    def test_asking_for_a_person_points_to_fiverr(self):
        self.dm('I came from Fiverr')
        self.assertIn('need to stay on Fiverr', self.dm('Talk to a human'))


class LeadTest(Base):
    def start(self):
        self.assertIn(service.LEAD_OFFER, self.dm('How much is a chatbot?'))
        self.assertIn(service.LEAD_STEPS['problem'], self.dm('Yes'))

    def test_the_whole_flow_creates_one_summary(self):
        self.start()
        self.assertIn(service.LEAD_STEPS['timeline'], self.dm('We answer the same 40 questions a day'))
        self.assertIn(service.LEAD_STEPS['budget'], self.dm('Next month'))
        self.assertIn(service.LEAD_DONE, self.dm('skip'))
        lead = Lead.objects.get()
        self.assertIn('40 questions a day', lead.summary)
        self.assertIn('Next month', lead.summary)
        self.assertNotIn('Budget:', lead.summary)
        self.assertNotIn(USER, lead.summary)
        self.assertTrue(lead.emailed)
        self.assertEqual(self.conv.lead_data, {})
        self.assertEqual(self.ai.call_count, 1)

    def test_a_question_in_the_middle_is_answered_then_the_step_repeats(self):
        self.start()
        self.assertIn(service.LEAD_STEPS['problem'], self.dm('Do you sign an NDA?'))
        self.assertEqual(self.conv.lead_step, 'problem')

    def test_no_thanks_is_respected(self):
        self.dm('How much is a chatbot?')
        self.dm('No thanks')
        self.assertNotIn(service.LEAD_OFFER, self.dm('How much is the Premium one?'))
        self.assertFalse(Lead.objects.exists())


class LimitTest(Base):
    @override_settings(INSTAGRAM_AI_DAILY_CAP=2, AI_DAILY_CAP=300)
    def test_instagram_has_its_own_smaller_share(self):
        self.dm('One')
        self.dm('Two')
        self.assertIn(service.BUSY, self.dm('Three'))
        self.assertEqual(self.ai.call_count, 2)
        self.assertEqual(InstagramUsage.objects.get().calls, 2)
        res = self.client.post(reverse('assistant_api'), json.dumps({'message': 'Hi'}), content_type='application/json')
        self.assertEqual(res.status_code, 200)  # the website still answers

    @override_settings(AI_DAILY_CAP=1)
    def test_the_site_wide_limit_still_applies(self):
        AiUsage.objects.create(day=timezone.now().date(), calls=1)
        self.ai.side_effect = hero_client.DailyCapReached('1')
        self.assertIn(service.BUSY, self.dm('Hi there'))

    @override_settings(INSTAGRAM_HOURLY_LIMIT=2)
    def test_hourly_limit_is_announced_once(self):
        self.dm('One')
        self.dm('Two')
        self.assertIn(service.TOO_MANY, self.dm('Three'))
        self.assertEqual(self.dm('Four'), '')
        self.assertIn(service.HANDOFF, self.dm('human'))  # a person is always reachable


class SwitchTest(Base):
    def test_off_by_default_and_off_with_either_switch(self):
        SiteSetting.objects.filter(key='instagram_haggi_enabled').delete()
        self.assertFalse(service.enabled())
        self.assertEqual(self.dm('Hi'), '')
        self.assertFalse(InboundMessage.objects.exists())  # nothing is stored either
        SiteSetting.objects.create(key='instagram_haggi_enabled', label='x', value='on')
        SiteSetting.objects.update_or_create(key='assistant_enabled', defaults={'label': 'x', 'value': 'off'})
        self.assertFalse(service.enabled())

    def test_switching_off_also_stops_waiting_messages(self):
        self.post(self.item('Hi'))
        SiteSetting.objects.filter(key='instagram_haggi_enabled').update(value='off')
        service.process_pending()
        self.send.assert_not_called()


class PrivacyPageTest(Base):
    def test_the_page_matches_what_is_running(self):
        url = reverse('privacy_policy')
        page = self.client.get(url)
        self.assertContains(page, '8. Instagram messages')
        self.assertContains(page, 'stored in our database so the chat can continue')
        self.assertNotContains(page, 'not in our database')
        SiteSetting.objects.filter(key='instagram_haggi_enabled').delete()
        cache.clear()
        self.assertNotContains(self.client.get(url), 'Instagram messages')


class QueueTest(Base):
    def test_a_crash_before_sending_is_retried_but_never_after(self):
        for status, replies in (('working', 1), ('sending', 0)):
            self.post(self.item('Hi'))
            (InboundMessage.objects.filter(status='pending')
             .update(status=status, claimed_at=timezone.now() - timedelta(minutes=11)))
            before = self.send.call_count
            service.process_pending()
            self.assertEqual(self.send.call_count - before, replies, status)

    def test_errors_do_not_log_what_the_visitor_wrote(self):
        self.ai.side_effect = RuntimeError('private words here')
        with self.assertLogs('apps.instagram', 'ERROR') as logs:
            self.dm('private words here')
        output = ' '.join(logs.output)
        for private in ('private words', USER, FAKE_TOKEN):
            self.assertNotIn(private, output)
        self.assertEqual(InboundMessage.objects.get().status, 'failed')

    def test_cleanup(self):
        self.dm('What do you do?')
        Conversation.objects.update(last_user_at=timezone.now() - timedelta(hours=25))
        service.cleanup()
        self.assertEqual(self.conv.history, [])
        Conversation.objects.update(last_user_at=timezone.now() - timedelta(days=31))
        call_command('instagram_cleanup', stdout=StringIO())
        self.assertFalse(Conversation.objects.exists())
        self.assertFalse(InboundMessage.objects.exists())

    def test_simulate_sends_and_keeps_nothing(self):
        out = StringIO()
        call_command('instagram_simulate', 'What do you do?', stdout=out)
        self.assertIn(service.DISCLOSURE, out.getvalue())
        self.send.assert_not_called()
        self.assertFalse(Conversation.objects.exists())


@override_settings(INSTAGRAM_ACCESS_TOKEN=FAKE_TOKEN, INSTAGRAM_ACCOUNT_ID=ACCOUNT, INSTAGRAM_API_VERSION='v25.0')
class SendApiTest(TestCase):
    def test_nothing_is_sent_until_the_live_switch_is_on(self):
        with mock.patch.object(httpx, 'post') as post, mock.patch.object(httpx, 'get') as get:
            client.send_text(USER, 'Hi')
            client.get_username(USER)
        post.assert_not_called()
        get.assert_not_called()

    @override_settings(INSTAGRAM_SEND_LIVE=True)
    def test_request_shape(self):
        with mock.patch.object(httpx, 'post', return_value=httpx.Response(200)) as post:
            client.send_text(USER, 'Hi', ('Talk to a human',))
        self.assertEqual(post.call_args.args[0], f'https://graph.facebook.com/v25.0/{ACCOUNT}/messages')
        body = post.call_args.kwargs['json']
        self.assertEqual(set(body), {'recipient', 'message'})  # no message tag, so never outside the window
        self.assertEqual(body['message']['quick_replies'][0]['title'], 'Talk to a human')

    @override_settings(INSTAGRAM_SEND_LIVE=True)
    def test_errors_never_carry_the_token_or_the_id(self):
        for kw in ({'return_value': httpx.Response(400, text=FAKE_TOKEN)}, {'side_effect': httpx.ConnectError(FAKE_TOKEN + USER)}):
            with mock.patch.object(httpx, 'post', **kw), self.assertRaises(client.SendError) as caught:
                client.send_text(USER, 'Hi')
            self.assertNotIn(FAKE_TOKEN, str(caught.exception))
            self.assertNotIn(USER, str(caught.exception))


@override_settings(INSTAGRAM_API_VERSION='v27.0')
class UnifiedLoginDeliveryTest(Base):
    """The `messages` payload from Meta's docs (object "instagram", entry.id = our Instagram account ID), from the webhook
    to the dry-run reply. Each delivery must leave one log line that explains the result and holds nothing private."""
    TEXT = 'private words here'

    def deliver(self, *items, entry_id=ACCOUNT, kind='instagram', signature=None):
        body = json.dumps({'object': kind, 'entry': [{'id': entry_id, 'time': 1569262486134, 'messaging': list(items)}]}).encode()
        good = 'sha256=' + hmac.new(FAKE_SECRET.encode(), body, hashlib.sha256).hexdigest()
        with self.assertLogs('apps.instagram', 'INFO') as logs:
            res = self.client.post(URL, body, content_type='application/json',
                                   headers={'X-Hub-Signature-256': good if signature is None else signature})
        line = ' '.join(logs.output)
        for private in (self.TEXT, USER, ACCOUNT, 'mid-', FAKE_SECRET, FAKE_TOKEN, FAKE_VERIFY):
            self.assertNotIn(private, line)
        return res.status_code, line

    def setting(self, value):
        SiteSetting.objects.filter(key='instagram_haggi_enabled').update(value=value)

    def process(self):
        out = StringIO()
        call_command('instagram_process', stdout=out)
        return out.getvalue()

    def test_a_good_delivery_is_stored(self):
        status, line = self.deliver(self.item(self.TEXT))
        self.assertEqual(status, 200)
        self.assertIn("signature=ok object=instagram entries=1 account_match=yes setting=on results={'stored': 1} ignored=none", line)
        self.assertEqual(InboundMessage.objects.get().status, 'pending')

    def test_refused_signatures_say_why(self):
        self.assertIn('signature=wrong', self.deliver(self.item(self.TEXT), signature='sha256=' + '0' * 64)[1])
        self.assertIn('signature=missing', self.deliver(self.item(self.TEXT), signature='')[1])
        with override_settings(INSTAGRAM_APP_SECRET=''):
            status, line = self.deliver(self.item(self.TEXT))
        self.assertEqual(status, 403)
        self.assertIn('signature=no_secret_set', line)
        self.assertFalse(InboundMessage.objects.exists())

    def test_dropped_deliveries_say_why(self):
        self.assertIn("account_match=no setting=on results=none ignored={'other_account': 1}",
                      self.deliver(self.item(self.TEXT), entry_id='17841000000000555')[1])
        self.assertIn("account_match=not_checked setting=on results=none ignored={'other_object': 1}", self.deliver(self.item(self.TEXT), kind='page')[1])
        self.assertIn("ignored={'self_test': 1}", self.deliver(self.item(self.TEXT, is_self=True))[1])
        self.assertIn("{'too_old': 1}", self.deliver(self.item(self.TEXT, when=timezone.now() - timedelta(hours=25)))[1])
        self.setting('off')
        self.assertIn("setting=off results={'switched_off': 1}", self.deliver(self.item(self.TEXT))[1])
        SiteSetting.objects.filter(key='instagram_haggi_enabled').delete()
        self.assertIn('setting=missing', self.deliver(self.item(self.TEXT))[1])
        self.assertFalse(InboundMessage.objects.exists())

    def test_duplicate(self):
        self.deliver(self.item(self.TEXT, mid='mid-same'))
        self.assertIn("{'duplicate': 1}", self.deliver(self.item(self.TEXT, mid='mid-same'))[1])
        self.assertEqual(InboundMessage.objects.count(), 1)

    def test_zero_handled_after_the_website_answered_is_not_a_failure(self):
        self.assertIn('setting: on; received in the last 24 hours: none', self.process())
        self.deliver(self.item(self.TEXT))
        service.process_pending()  # what the website's own worker does seconds after a delivery
        out = self.process()
        self.assertIn('0 waiting message(s) handled', out)
        self.assertIn('1 done (dry run)', out)
        self.assertNotIn(self.TEXT, out)

    def test_dry_run_calls_nobody(self):
        self.send.side_effect = self.real_send
        self.deliver(self.item(self.TEXT))
        with mock.patch.object(httpx, 'post') as post:
            self.assertIn('1 waiting message(s) handled', self.process())
        post.assert_not_called()

    real_send = staticmethod(client.send_text)

    def test_the_admin_switch_exists_and_starts_off(self):
        from importlib import import_module

        from django.apps import apps
        add = import_module('apps.content.migrations.0030_instagram_switch').add_setting
        add(apps, None)
        self.assertEqual(SiteSetting.objects.get(key='instagram_haggi_enabled').value, 'on')  # a chosen value is kept
        SiteSetting.objects.filter(key='instagram_haggi_enabled').delete()
        add(apps, None)
        self.assertEqual(SiteSetting.objects.get(key='instagram_haggi_enabled').value, 'off')


@override_settings(INSTAGRAM_SEND_LIVE=True, INSTAGRAM_API_VERSION='v27.0')
class LiveSendTest(Base):
    """From a webhook delivery to the request Meta would get. Only httpx is mocked, so nothing leaves this computer."""
    real_send = staticmethod(client.send_text)

    def setUp(self):
        super().setUp()
        self.send.side_effect = self.real_send
        for name, reply in (('post', httpx.Response(200)), ('get', httpx.Response(200, json={'username': 'visitor'},
                                                                                        request=httpx.Request('GET', 'https://x')))):
            patch = mock.patch.object(httpx, name, return_value=reply)
            setattr(self, 'meta' if name == 'post' else 'get', patch.start())
            self.addCleanup(patch.stop)

    def receive(self, text='What do you do?', **message):
        self.post(self.item(text, **message))
        return service.process_pending()

    def test_one_reply_to_the_person_who_wrote(self):
        self.receive()
        self.meta.assert_called_once()
        self.assertEqual(self.meta.call_args.args[0], f'https://graph.facebook.com/v27.0/{ACCOUNT}/messages')
        self.assertEqual(self.meta.call_args.kwargs['headers'], {'Authorization': f'Bearer {FAKE_TOKEN}'})
        body = self.meta.call_args.kwargs['json']
        self.assertEqual(set(body), {'recipient', 'message'})
        self.assertEqual(body['recipient'], {'id': USER})  # the ID from the webhook
        self.assertEqual(body['message']['quick_replies'],
                         [{'content_type': 'text', 'title': service.HUMAN, 'payload': service.HUMAN}])
        self.assertEqual(service.process_pending(), 0)
        self.meta.assert_called_once()

    def test_tapping_talk_to_a_human_hands_over(self):
        self.receive(service.HUMAN, quick_reply={'payload': service.HUMAN})  # the shape in Meta's quick reply docs
        self.assertIn(service.HANDOFF, self.meta.call_args.kwargs['json']['message']['text'])
        self.assertTrue(self.conv.handed_off)
        self.assertEqual(self.get.call_args.args[0], f'https://graph.facebook.com/v27.0/{USER}')
        self.assertEqual(Lead.objects.get().username, 'visitor')

    def test_a_refusal_is_logged_safely_and_not_retried(self):
        self.meta.return_value = httpx.Response(400, json={'error': {
            'message': f'{USER} {FAKE_TOKEN} private', 'type': 'OAuthException', 'code': 190, 'error_subcode': 463}})
        with self.assertLogs('apps.instagram', 'ERROR') as logs:
            self.receive()
        line = ' '.join(logs.output)
        self.assertIn('HTTP 400 code 190/463', line)
        for private in (USER, ACCOUNT, FAKE_TOKEN, 'private', 'What do you do?'):
            self.assertNotIn(private, line)
        msg = InboundMessage.objects.get()
        self.assertEqual((msg.status, msg.note, msg.text), ('failed', 'send: HTTP 400 code 190/463', ''))
        self.assertEqual(service.process_pending(), 0)
        self.meta.assert_called_once()

    def test_odd_error_bodies_still_give_the_status(self):
        for res in (httpx.Response(502, text='<html>'), httpx.Response(400, json=[]), httpx.Response(400, json={'error': 'x'})):
            self.meta.return_value = res
            with self.assertRaisesMessage(client.SendError, f'HTTP {res.status_code}'):
                self.real_send(USER, 'Hi')

    @override_settings(INSTAGRAM_ACCOUNT_ID='')
    def test_no_account_id_sends_nothing(self):
        with self.assertRaises(client.SendError):
            self.real_send(USER, 'Hi')
        self.meta.assert_not_called()

    @override_settings(INSTAGRAM_SEND_LIVE=False)
    def test_dry_run_sends_nothing(self):
        self.receive()
        self.meta.assert_not_called()
        self.assertEqual(InboundMessage.objects.get().note, 'dry run')
