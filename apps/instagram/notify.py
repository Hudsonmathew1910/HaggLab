"""Save a lead or a request for a person, then email it to OWNER_EMAIL. It is always saved first."""
import logging

from django.conf import settings
from django.core.mail import EmailMessage

from apps.leads.notify import email_configured

from . import client
from .models import Lead

logger = logging.getLogger(__name__)


def build_summary(conv, kind, username=''):
    lines = [
        f'Type: {dict(Lead.KINDS)[kind]}',
        f'Instagram user: {"@" + username if username else "see the latest DMs"} (chat {conv.short_key})',
        f'Came from Fiverr: {"yes, keep everything on Fiverr" if conv.is_fiverr else "no"}',
    ]
    if conv.handoff_reason:
        lines.append(f'Reason: {conv.handoff_reason}')
    for key, label in (('problem', 'Problem'), ('timeline', 'Timeline'), ('budget', 'Budget')):
        if conv.lead_data.get(key):
            lines.append(f'{label}: {conv.lead_data[key]}')
    asked = [h['content'] for h in conv.history if h['role'] == 'user'][-4:]
    if asked:
        lines += ['', 'What they asked:'] + [f'- {text}' for text in asked]
    lines += ['', 'Written by Haggi from the chat. Nothing has been agreed: no price, date or acceptance was promised.']
    return '\n'.join(lines)


def create_lead(conv, kind):
    username = client.get_username(conv.igsid)
    lead = Lead.objects.create(kind=kind, conversation=conv, username=username,
                               summary=build_summary(conv, kind, username))
    if not email_configured():
        logger.warning('Instagram lead %s saved, but email is not configured.', lead.pk)
        return lead
    try:
        EmailMessage(
            subject=f'[HaggLab] Instagram: {lead.get_kind_display()}',
            body=f'{lead.summary}\n\nReply in the Instagram app. '
                 f'All leads: {settings.SITE_URL.rstrip("/")}/{settings.ADMIN_URL_PATH}instagram_app/lead/',
            to=[settings.OWNER_EMAIL],
        ).send(fail_silently=False)
    except Exception as exc:
        logger.error('Instagram lead %s saved, but the email failed: %s', lead.pk, type(exc).__name__)
    else:
        lead.emailed = True
        lead.save(update_fields=['emailed'])
    return lead
