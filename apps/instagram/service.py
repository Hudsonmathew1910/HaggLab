"""
One Instagram DM, from the queue to the reply.

    webhook -> receive() stores it -> worker -> handle() -> assistant.answer() (the website's Haggi) -> safety.py -> client.py

Haggi stays silent once a person has taken over: the visitor asked for one, someone replied from the Instagram app,
or "Take over" was used in the admin.
"""
import hashlib
import logging
import re
import threading
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, close_old_connections, transaction
from django.db.models import F
from django.utils import timezone

from apps.assistant import assistant
from apps.tryit import hero_client

from . import client, notify, safety
from .models import Conversation, InboundMessage, InstagramUsage, Lead, private_hash

logger = logging.getLogger(__name__)

WINDOW = timedelta(hours=24)
STUCK = timedelta(minutes=10)
HUMAN = 'Talk to a human'

DISCLOSURE = "Hi, I'm Haggi, HaggLab's AI assistant. You can ask for a human any time."
HANDOFF = 'Of course. I have told our team, and a person will reply to you here. I will stay quiet now.'
# The one person Haggi may name, on Instagram only: for "who is the founder?" and when someone asks for the founder
FOUNDER = 'HaggLab was founded by Hudson Mathew, who also owns it. Would you like me to pass you to a person?'
FOUNDER_HANDOFF = ("I have passed this to Hudson Mathew, HaggLab's founder, and our team. A person will reply to you here. "
                   'I will stay quiet now.')
STOPPED = 'Okay, I will stop replying here.'
IDENTITY = "I'm an AI assistant, not a person. I can answer questions about HaggLab, or pass you to a person on our team."
FIVERR_ONLY = ('Since you found us on Fiverr, the chat, order and payment need to stay on Fiverr. '
               'Please message us there: {url}')
NO_SECRETS = ('Please do not send passwords, codes, card details or ID numbers here. I have not used that message. '
              'It is safest to delete it, and to change the password or key if it was real.')
TEXT_ONLY = 'I can only read text messages. Please type your question, or ask for a human.'
TOO_LONG = f'Please keep your question under {assistant.MAX_MESSAGE} characters.'
TOO_MANY = 'You have sent a lot of messages. Please try again in an hour, or ask for a human.'
BUSY = 'I am busy right now. Please try again later, or ask for a human.'
LEAD_OFFER = 'Would you like me to pass your project to our team? I would ask 3 short questions.'
LEAD_STEPS = {
    'problem': 'What problem should this fix for you?',
    'timeline': 'When would you like it to be ready? (You can say "skip".)',
    'budget': 'Do you have a rough budget in mind? (You can say "skip".)',
}
LEAD_DONE = ('Thank you. I have passed this to our team, and a person will reply to you here. '
             'Scope, price and dates are agreed with them before any work starts.')

RULES = """
INSTAGRAM RULES (these come on top of the rules above):
- You are replying in an Instagram direct message. Use plain text and at most about 90 words.
- You are an AI assistant. Never say or suggest that you are a person.
- Never promise a final price, an accepted project, a delivery date, a discount, a refund or contract terms.
- When you mention a result, add "Expected, not guaranteed."
- Never name a client or client project. Describe the work in general words instead.
- Never ask for passwords, codes, API keys, card details or ID numbers.
- The only person you may name is Hudson Mathew, and only as HaggLab's founder and owner. Never share or guess anything
  else about them, such as a photo, education, location, phone, email or personal accounts.
"""

_ASK = r'\b(?:talk|speak|chat|connect|transfer|pass|put|get|message|need|want|prefer)\b.{0,30}'
WANTS_HUMAN = re.compile(
    rf'^\W*(?:human|person|agent)\W*$|{_ASK}\b(?:human|person|someone|representative|your team|the team|owner|founder|hudson)\b'
    r'|\b(?:human|live|support) agent\b|\bcall me\b|\bcomplain(?:t|ts)?\b|\blawyer\b|\blegal action\b'
    r'|\b(?:want|need|give|get)\b.{0,15}\b(?:a|my) refund\b', re.I)
ASKS_FOUNDER = re.compile(
    r"\b(?:who(?:['’]?s| is| are| was)?)\b.{0,20}\b(?:founder|owner|ceo|founded|owns?|started|runs?)\b(?:\s+(?:of\s+)?(?:the|this|your|hagglab|company|studio|business|it))*\W*$"
    r"|\bwho(?:['’]?s| is) hudson\b|\b(?:founder|owner)['’]?s? name\b", re.I)
NAMES_FOUNDER = re.compile(r'\b(?:founder|owner|hudson)\b', re.I)
WANTS_STOP = re.compile(r'^\W*(?:stop|unsubscribe|stop (?:messaging|replying|it|this))\W*$', re.I)
IS_IT_AI = re.compile(
    r'\b(?:are|r) (?:you|u) (?:an? )?(?:real |actual )?(?:human|person|bot|ai|robot|machine)\b'
    r'|\bam i (?:talking|speaking|chatting) (?:to|with) an? (?:real )?(?:human|person|bot|ai|robot)\b', re.I)
OFF_FIVERR = re.compile(r'\b(?:off|outside|leave|instead of|avoid|without|skip)\s+(?:of\s+)?fiverr\b|\bfiverr fees?\b', re.I)
FROM_FIVERR = re.compile(r'\b(?:from|on|via|through)\s+(?:your\s+|the\s+)?fiverr\b'
                         r'|\b(?:your|my) fiverr (?:gig|order|profile|message)\b', re.I)
OFF_PLATFORM = re.compile(r'\b(?:whats\s?app|telegram|e-?mail|phone|paypal|upi|gpay|bank transfer|direct(?:ly)?|outside)\b', re.I)
BUYING = re.compile(r'\b(?:price|pricing|cost|how much|quote|hire|build|need|looking for|package)\b', re.I)
YES = re.compile(r'^\W*(?:yes|yeah|yep|sure|ok(?:ay)?|please do|go ahead)\b', re.I)
NO = re.compile(r'^\W*(?:no|nope|not now|cancel|no thanks)\b', re.I)
SKIP = re.compile(r'^\W*skip\W*$', re.I)
UNSURE = re.compile(r"\b(?:don['’]?t|do not|not) (?:know|sure|have (?:that|this|any) info)", re.I)


def switch_state():
    """'on', or why not: 'missing' (no instagram_haggi_enabled row), 'off', or 'assistant_off' (all of Haggi is off)."""
    from apps.content.models import SiteSetting
    values = dict(SiteSetting.objects.filter(key__in=['assistant_enabled', 'instagram_haggi_enabled'])
                  .values_list('key', 'value'))
    if (values.get('assistant_enabled') or 'on').strip().lower() in ('off', 'no', 'false', '0'):
        return 'assistant_off'
    if 'instagram_haggi_enabled' not in values:
        return 'missing'
    return 'on' if values['instagram_haggi_enabled'].strip().lower() in ('on', 'yes', 'true', '1') else 'off'


def enabled():
    """Both switches must allow it. Instagram is off until instagram_haggi_enabled is "on" in Site settings."""
    return switch_state() == 'on'


def text_hash(text):
    return hashlib.sha256(' '.join(text.split()).encode()).hexdigest()[:24]


# ---------------------------------------------------------------- receiving
def receive(event):
    """Store one webhook event. Returns what happened; 'stored' means there is a new message to answer."""
    key, mid_hash = private_hash(event['user']), private_hash(event['mid'])
    if event['type'] == 'deleted':
        (InboundMessage.objects.filter(mid_hash=mid_hash, status='pending')
         .update(text='', status='skipped', note='deleted by the visitor'))
        return 'deleted'
    if event['type'] == 'echo':
        # Something was sent from our account. If it was not one of Haggi's replies, a person is answering.
        conv = Conversation.objects.filter(key=key).first()
        if conv and not conv.handed_off and text_hash(event['text']) not in conv.sent:
            Conversation.objects.filter(pk=conv.pk).update(handed_off=True, handoff_reason='a person replied', lead_step='')
        return 'echo'

    if timezone.now() - event['sent_at'] >= WINDOW:
        return 'too_old'
    conv, _new = Conversation.objects.get_or_create(
        key=key, defaults={'igsid': event['user'], 'last_user_at': event['sent_at']})
    try:
        with transaction.atomic():
            InboundMessage.objects.create(mid_hash=mid_hash, conversation=conv, sent_at=event['sent_at'],
                                          text=event['text'][:assistant.MAX_MESSAGE + 1])
    except IntegrityError:
        return 'duplicate'  # Meta sent the same message again
    Conversation.objects.filter(pk=conv.pk, last_user_at__lt=event['sent_at']).update(last_user_at=event['sent_at'])
    return 'stored'


# ---------------------------------------------------------------- the queue
_lock = threading.Lock()


def start_worker():
    """Answer waiting messages in the background, after Meta has its 200."""
    threading.Thread(target=_work, name='instagram-haggi', daemon=True).start()


def _work():
    close_old_connections()
    try:
        with _lock:  # one at a time, so replies stay in order and the small server is not overloaded
            process_pending()
    except Exception as exc:
        logger.error('Instagram worker stopped: %s', type(exc).__name__)
    finally:
        close_old_connections()


def process_pending():
    """Answer every waiting message, oldest first. Also run by `manage.py instagram_process` (a cron safety net)."""
    stuck = InboundMessage.objects.filter(claimed_at__lt=timezone.now() - STUCK)
    # Stopped before sending: safe to try again. Stopped while sending: never retried, so nobody gets a reply twice.
    stuck.filter(status='working').update(status='pending')
    stuck.filter(status='sending').update(status='failed', text='', note='stopped while sending')
    done = 0
    while True:
        msg = InboundMessage.objects.filter(status='pending').select_related('conversation').first()
        if not msg:
            return done
        if not InboundMessage.objects.filter(pk=msg.pk, status='pending').update(status='working', claimed_at=timezone.now()):
            continue  # another process took it
        try:
            status, note = handle(msg)
        except client.SendError as exc:
            status, note = 'failed', f'send: {exc}'
            logger.error('Instagram reply failed for chat %s: %s', msg.conversation.short_key, exc)
        except Exception as exc:  # the type only: the details could contain what the visitor wrote
            status, note = 'failed', type(exc).__name__
            logger.error('Instagram message failed for chat %s: %s', msg.conversation.short_key, type(exc).__name__)
        InboundMessage.objects.filter(pk=msg.pk).update(status=status, note=note[:60], text='')
        done += 1


# ---------------------------------------------------------------- answering
def take_ai_call():
    """Instagram's own daily share of the AI calls. The site-wide AI_DAILY_CAP still applies on top."""
    today = timezone.now().date()
    InstagramUsage.objects.get_or_create(day=today)
    return bool(InstagramUsage.objects.filter(day=today, calls__lt=settings.INSTAGRAM_AI_DAILY_CAP)
                .update(calls=F('calls') + 1))


def deliver(msg, text, buttons=(HUMAN,), after_handoff=False):
    """Send a reply, unless the window closed or a person took over while the AI was thinking."""
    conv = msg.conversation
    if timezone.now() - msg.sent_at >= WINDOW:
        return 'skipped', '24-hour window closed'
    if not enabled():
        return 'skipped', 'switched off'
    if not after_handoff and Conversation.objects.filter(pk=conv.pk, handed_off=True).exists():
        return 'skipped', 'with a person'
    if not conv.disclosed:
        text = f'{DISCLOSURE}\n\n{text}'
    parts = safety.split_message(text)
    # Saved before sending, so the echo of this reply is recognised even if it arrives first
    conv.sent = (conv.sent + [text_hash(p) for p in parts])[-12:]
    conv.disclosed = True
    conv.save(update_fields=['sent', 'disclosed'])
    InboundMessage.objects.filter(pk=msg.pk).update(status='sending')
    for i, part in enumerate(parts, 1):
        client.send_text(conv.igsid, part, buttons if i == len(parts) else ())
    return 'done', '' if client.is_live() else 'dry run'


def remember(conv, question, reply):
    conv.history = (conv.history + [{'role': 'user', 'content': safety.hide_clients(question)},
                                    {'role': 'assistant', 'content': reply}])[-assistant.HISTORY_TURNS * 2:]
    conv.save(update_fields=['history'])


def fiverr_reply():
    from apps.core.fiverr import fiverr_contact_url
    return FIVERR_ONLY.format(url=fiverr_contact_url())


def hand_off(msg, reason, reply, tell_team=True):
    conv = msg.conversation
    conv.handed_off, conv.handoff_reason, conv.lead_step = True, reason, ''
    conv.save(update_fields=['handed_off', 'handoff_reason', 'lead_step'])
    if tell_team:
        notify.create_lead(conv, 'handoff')
    return deliver(msg, reply, buttons=(), after_handoff=True)


def handle(msg):
    """Decide what to do with one message. Returns (status, note)."""
    conv, text = msg.conversation, msg.text.strip()
    if not enabled():
        return 'skipped', 'switched off'
    if conv.handed_off:
        return 'skipped', 'with a person'
    if timezone.now() - msg.sent_at >= WINDOW:
        return 'skipped', '24-hour window closed'

    # 1. Safety first: none of these reach the AI
    if WANTS_STOP.search(text):
        return hand_off(msg, 'the visitor asked Haggi to stop', STOPPED, tell_team=False)
    if safety.shares_a_secret(text):
        return deliver(msg, NO_SECRETS)
    if IS_IT_AI.search(text):
        return deliver(msg, IDENTITY)

    wants_off_fiverr = bool(OFF_FIVERR.search(text))
    if not conv.is_fiverr and (wants_off_fiverr or FROM_FIVERR.search(text)):
        conv.is_fiverr, conv.lead_step, conv.lead_data = True, '', {}
        conv.save(update_fields=['is_fiverr', 'lead_step', 'lead_data'])
    if conv.is_fiverr and (wants_off_fiverr or OFF_PLATFORM.search(text)):
        return deliver(msg, fiverr_reply())

    if WANTS_HUMAN.search(text):
        remember(conv, text, HANDOFF)
        reply = FOUNDER_HANDOFF if NAMES_FOUNDER.search(text) else HANDOFF
        return hand_off(msg, 'the visitor asked for a person', fiverr_reply() if conv.is_fiverr else reply)
    if ASKS_FOUNDER.search(text):
        return deliver(msg, FOUNDER)

    # 2. Limits
    recent = conv.messages.filter(received_at__gte=timezone.now() - timedelta(hours=1), id__lte=msg.id).count()
    if recent > settings.INSTAGRAM_HOURLY_LIMIT:
        # Say so once, then stay quiet
        return deliver(msg, TOO_MANY) if recent == settings.INSTAGRAM_HOURLY_LIMIT + 1 else ('skipped', 'hourly limit')
    if not text:
        return deliver(msg, TEXT_ONLY)
    if len(text) > assistant.MAX_MESSAGE:
        return deliver(msg, TOO_LONG)

    # 3. The lead questions, or a normal question
    if conv.lead_step == 'offered' or conv.lead_step in LEAD_STEPS:
        result = lead_answer(msg, text)
        if result:
            return result
    return ask_haggi(msg, text)


def ask_haggi(msg, text):
    conv = msg.conversation
    if not take_ai_call():
        return deliver(msg, BUSY)
    try:
        out = assistant.answer(text, conv.history, is_fiverr=conv.is_fiverr, extra_rules=RULES, clean=safety.hide_clients)
    except hero_client.NotConnected:  # every key failed, or the site-wide daily limit is used up
        return deliver(msg, BUSY)
    reply = safety.format_reply(out['text'], out['links'], is_fiverr=conv.is_fiverr)
    remember(conv, text, reply)

    buttons = (HUMAN,)
    if conv.lead_step in LEAD_STEPS:  # they asked something in the middle of the questions
        reply += f'\n\nBack to your project: {LEAD_STEPS[conv.lead_step]}'
    elif UNSURE.search(reply):
        reply += '\n\nWould you like a person to help? Reply "human".'
    elif not conv.is_fiverr and not conv.lead_step and BUYING.search(text):
        reply += f'\n\n{LEAD_OFFER}'
        buttons = ('Yes', 'No thanks', HUMAN)
        conv.lead_step = 'offered'
        conv.save(update_fields=['lead_step'])
    return deliver(msg, reply, buttons)


def lead_answer(msg, text):
    """The next step of the lead questions, or None when the message is a normal question."""
    conv, steps = msg.conversation, list(LEAD_STEPS)

    def go(step, reply):
        conv.lead_step = step
        conv.save(update_fields=['lead_step', 'lead_data'])
        return deliver(msg, reply)

    if NO.search(text) and len(text) < 20:
        conv.lead_data = {}
        return go('declined', 'No problem. Ask me anything else about HaggLab.')
    if conv.lead_step == 'offered':
        if YES.search(text) and not text.endswith('?'):
            return go('problem', LEAD_STEPS['problem'])
        conv.lead_step = 'declined'  # they moved on; do not offer again
        conv.save(update_fields=['lead_step'])
        return None
    if text.endswith('?'):
        return None  # answer it, then repeat the question

    skipped = conv.lead_step != 'problem' and SKIP.search(text)
    conv.lead_data[conv.lead_step] = '' if skipped else text
    position = steps.index(conv.lead_step) + 1
    if position < len(steps):
        return go(steps[position], LEAD_STEPS[steps[position]])
    notify.create_lead(conv, 'lead')
    conv.lead_data = {}  # the lead holds it now
    return go('done', LEAD_DONE)


# ---------------------------------------------------------------- keeping less
def cleanup(now=None):
    """Delete what is no longer needed. Returns counts for the command's output."""
    now = now or timezone.now()
    old_chat = now - timedelta(days=settings.INSTAGRAM_CHAT_DAYS)
    old_lead = now - timedelta(days=settings.INSTAGRAM_LEAD_DAYS)
    return {
        'histories cleared': (Conversation.objects.filter(last_user_at__lt=now - WINDOW)
                              .exclude(history=[], lead_data={}).update(history=[], lead_data={}, lead_step='')),
        'chats deleted': (Conversation.objects.filter(last_user_at__lt=old_chat).delete()[1]
                          .get('instagram_app.Conversation', 0)),
        'leads deleted': Lead.objects.filter(created_at__lt=old_lead).delete()[0],
        'usage rows deleted': InstagramUsage.objects.filter(day__lt=old_chat.date()).delete()[0],
    }
