"""
Meta's webhook. It only checks, stores and answers 200 quickly; the AI reply is made afterwards (service.py),
because Meta resends a webhook that takes too long.
"""
import hmac
import json
import logging
from collections import Counter

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse, HttpResponseForbidden
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from . import hook, service

logger = logging.getLogger(__name__)
MAX_BODY = 256 * 1024


def log_delivery(payload, ignored, results, state):
    """One line per delivery, so "why was there no answer?" can be read from the log. Counts and fixed words only:
    never an ID, a name, message text or a secret."""
    payload = payload if isinstance(payload, dict) else {}
    kind, entries = payload.get('object'), payload.get('entry')
    logger.info(
        'Instagram webhook: signature=ok object=%s entries=%d account_match=%s setting=%s results=%s ignored=%s',
        kind if kind in ('instagram', 'page') else 'other', len(entries) if isinstance(entries, list) else 0,
        'no' if ignored['other_account'] else 'yes' if settings.INSTAGRAM_ACCOUNT_ID and entries
        and not ignored['other_object'] else 'not_checked', state,
        dict(results) or 'none', dict(ignored) or 'none')


@csrf_exempt  # Meta cannot send our CSRF token; the signature below is the check
@require_http_methods(['GET', 'POST'])
def webhook(request):
    if request.method == 'GET':
        token = settings.INSTAGRAM_VERIFY_TOKEN
        given = request.GET.get('hub.verify_token', '')
        if (token and request.GET.get('hub.mode') == 'subscribe'
                and hmac.compare_digest(given.encode(), token.encode())):
            return HttpResponse(request.GET.get('hub.challenge', '')[:200], content_type='text/plain')
        return HttpResponseForbidden()

    try:
        too_big = int(request.META.get('CONTENT_LENGTH') or 0) > MAX_BODY
    except ValueError:
        too_big = True
    if too_big:
        return HttpResponse(status=413)
    signature = request.headers.get('X-Hub-Signature-256', '')
    if not hook.signature_ok(request.body, signature, settings.INSTAGRAM_APP_SECRET):
        logger.warning('Instagram webhook refused: signature=%s', 'no_secret_set' if not settings.INSTAGRAM_APP_SECRET
                       else 'wrong' if signature else 'missing')
        return HttpResponseForbidden()
    try:
        payload = json.loads(request.body)
    except ValueError:
        return HttpResponse(status=400)

    ignored, results, state = Counter(), Counter(), service.switch_state()
    events = hook.parse(payload, settings.INSTAGRAM_ACCOUNT_ID, ignored)
    for event in events:
        results[service.receive(event) if state == 'on' else 'switched_off'] += 1
    if results['stored']:
        transaction.on_commit(service.start_worker)
    log_delivery(payload, ignored, results, state)
    return HttpResponse('ok', content_type='text/plain')
