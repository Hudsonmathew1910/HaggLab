"""
Meta's webhook. It only checks, stores and answers 200 quickly; the AI reply is made afterwards (service.py),
because Meta resends a webhook that takes too long.
"""
import hmac
import json
import logging

from django.conf import settings
from django.db import transaction
from django.http import HttpResponse, HttpResponseForbidden
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_http_methods

from . import hook, service

logger = logging.getLogger(__name__)
MAX_BODY = 256 * 1024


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
    if not hook.signature_ok(request.body, request.headers.get('X-Hub-Signature-256', ''), settings.INSTAGRAM_APP_SECRET):
        logger.warning('Instagram webhook refused: bad signature')
        return HttpResponseForbidden()
    try:
        payload = json.loads(request.body)
    except ValueError:
        return HttpResponse(status=400)

    if service.enabled():
        queued = [service.receive(event) for event in hook.parse(payload, settings.INSTAGRAM_ACCOUNT_ID)]
        if any(queued):
            transaction.on_commit(service.start_worker)
    return HttpResponse('ok', content_type='text/plain')
