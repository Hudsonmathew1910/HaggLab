"""Check that a webhook really came from Meta, and turn it into simple events."""
import hashlib
import hmac
from collections import Counter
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


def parse(payload, account_id='', ignored=None):
    """[{'type': 'message' | 'echo' | 'deleted', 'user', 'mid', 'text', 'sent_at'}, ...]. Anything else is ignored;
    pass a Counter as `ignored` to learn why."""
    events = []
    ignored = Counter() if ignored is None else ignored
    payload = _dict(payload)
    if payload.get('object') != 'instagram':
        ignored['other_object'] += 1
        return events
    for entry in map(_dict, _list(payload.get('entry'))):
        if account_id and str(entry.get('id')) != account_id:
            ignored['other_account'] += 1
            continue
        items = [_dict(i) for i in _list(entry.get('messaging'))]
        items += [_dict(c.get('value')) for c in map(_dict, _list(entry.get('changes'))) if c.get('field') == 'messages']
        for item in items:
            message = _dict(item.get('message'))
            postback = _dict(item.get('postback'))  # a tapped conversation starter
            mid = message.get('mid') or postback.get('mid')
            if message.get('is_self'):
                ignored['self_test'] += 1
                continue
            if not mid or not isinstance(mid, str):  # seen, reaction, handoff notice...
                ignored['not_a_message'] += 1
                continue
            echo = bool(message.get('is_echo'))  # sent from our own account: the visitor is the recipient
            user = str(_dict(item.get('recipient' if echo else 'sender')).get('id') or '')
            if not user or len(user) > 64:
                ignored['no_sender'] += 1
                continue
            text = message.get('text') or postback.get('title') or ''
            events.append({
                'type': 'deleted' if message.get('is_deleted') else 'echo' if echo else 'message',
                'user': user, 'mid': mid, 'text': text if isinstance(text, str) else '',
                'sent_at': _when(item.get('timestamp')),
            })
    return events
