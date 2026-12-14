"""Check that a webhook really came from Meta, and turn it into simple events."""
import hashlib
import hmac
from datetime import datetime, timezone as tz

from django.utils import timezone


def signature_ok(body, header, secret):
    """X-Hub-Signature-256: sha256=<HMAC of the raw body with the app secret>. No secret = nothing is accepted."""
    if not secret or not header or not header.startswith('sha256='):
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected.encode(), header[7:].encode())


def _when(ms):
    """Meta's time in milliseconds, never later than now."""
    now = timezone.now()
    try:
        return min(datetime.fromtimestamp(int(ms) / 1000, tz.utc), now)
    except (TypeError, ValueError, OverflowError, OSError):
        return now


def _dict(value):
    return value if isinstance(value, dict) else {}


def _list(value):
    return value if isinstance(value, list) else []


def parse(payload, account_id=''):
    """[{'type': 'message' | 'echo' | 'deleted', 'user', 'mid', 'text', 'sent_at'}, ...]. Anything else is ignored."""
    events = []
    payload = _dict(payload)
    if payload.get('object') != 'instagram':
        return events
    for entry in map(_dict, _list(payload.get('entry'))):
        if account_id and str(entry.get('id')) != account_id:
            continue
        items = [_dict(i) for i in _list(entry.get('messaging'))]
        items += [_dict(c.get('value')) for c in map(_dict, _list(entry.get('changes'))) if c.get('field') == 'messages']
        for item in items:
            message = _dict(item.get('message'))
            postback = _dict(item.get('postback'))  # a tapped conversation starter
            mid = message.get('mid') or postback.get('mid')
            if not mid or not isinstance(mid, str) or message.get('is_self'):
                continue
            echo = bool(message.get('is_echo'))  # sent from our own account: the visitor is the recipient
            user = str(_dict(item.get('recipient' if echo else 'sender')).get('id') or '')
            if not user or len(user) > 64:
                continue
            text = message.get('text') or postback.get('title') or ''
            events.append({
                'type': 'deleted' if message.get('is_deleted') else 'echo' if echo else 'message',
                'user': user, 'mid': mid, 'text': text if isinstance(text, str) else '',
                'sent_at': _when(item.get('timestamp')),
            })
    return events
