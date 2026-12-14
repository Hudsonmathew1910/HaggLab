"""
The only file that talks to Meta (Instagram API with Instagram Login, graph.instagram.com).

With INSTAGRAM_SEND_LIVE off (the default) nothing leaves this server: send_text() only reports a dry run.
Message text, Instagram IDs and the access token are never logged.
"""
import logging

import httpx
from django.conf import settings

logger = logging.getLogger(__name__)

HOST = 'https://graph.instagram.com'
MAX_BYTES = 1000  # Meta's limit for one text message, in UTF-8 bytes


class SendError(Exception):
    pass


def is_live():
    return bool(settings.INSTAGRAM_SEND_LIVE and settings.INSTAGRAM_ACCESS_TOKEN)


def _headers():
    return {'Authorization': f'Bearer {settings.INSTAGRAM_ACCESS_TOKEN}'}


def send_text(igsid, text, buttons=()):
    """Send one plain reply, with optional quick-reply buttons. No message tag is ever set, so nothing here can
    be used to send automation outside the 24-hour window."""
    if len(text.encode('utf-8')) > MAX_BYTES:
        raise SendError('message too long')
    message = {'text': text}
    if buttons:
        message['quick_replies'] = [{'content_type': 'text', 'title': b[:20], 'payload': b[:20]} for b in buttons]
    if not is_live():
        logger.info('Instagram dry run: reply not sent')
        return
    url = f'{HOST}/{settings.INSTAGRAM_API_VERSION}/{settings.INSTAGRAM_ACCOUNT_ID or "me"}/messages'
    try:
        res = httpx.post(url, json={'recipient': {'id': igsid}, 'message': message}, headers=_headers(), timeout=20)
    except httpx.HTTPError as exc:
        raise SendError(type(exc).__name__) from None
    if res.status_code >= 400:
        raise SendError(f'HTTP {res.status_code}')


def get_username(igsid):
    """The visitor's @name, so a person can find the chat. Looked up only for a lead or a handoff. '' if unknown."""
    if not is_live():
        return ''
    try:
        res = httpx.get(f'{HOST}/{settings.INSTAGRAM_API_VERSION}/{igsid}', params={'fields': 'username'},
                        headers=_headers(), timeout=10)
        res.raise_for_status()
        return str(res.json().get('username', ''))[:60]
    except (httpx.HTTPError, ValueError, AttributeError) as exc:
        logger.warning('Instagram username lookup failed: %s', type(exc).__name__)
        return ''
