"""
Make a Haggi answer safe and readable in an Instagram DM: no client names, no contact details, plain links, short.
"""
import re
import unicodedata
from urllib.parse import urlsplit

from django.conf import settings

from . import client

# Clients are never named on Instagram. Any other published client project is hidden by its name in the admin.
CLIENTS = [
    (re.compile(r'(?:https?://)?(?:www\.)?berrystores\.in\S*', re.I), ''),
    (re.compile(r'(?:https?://)?nedivut[\w-]*\.vercel\.app\S*', re.I), ''),
    (re.compile(r"\bberry['’]?\s?s(?:\s?tores?)?\b", re.I), 'clothing web app'),
    (re.compile(r"\bnedivut(?:['’]s)?(?:\s+charitable\s+trust)?", re.I), 'charitable trust web app'),
    (re.compile(r'\s*\(?\bcoimbatore\b\)?', re.I), ''),
]
BANNED = ('berrys', 'nedivut')
SAFE_FALLBACK = "I can't share that here. Ask me about our services, prices or how a project works, or ask for a human."

URL = re.compile(r'https?://[^\s)\]]+')
MARKDOWN_LINK = re.compile(r'\[([^\]]{1,120})\]\([^)\s]+\)')
SITE_PATH = re.compile(r'(?<![\w/.:])/[a-z][a-z0-9/_-]*/(?!\w)')
EMAIL = re.compile(r'[\w.+-]+@[\w-]+\.[\w.-]+')
CHAT_APPS = re.compile(r'\b(?:wa\.me|t\.me|api\.whatsapp\.com)/\S+', re.I)
PHONE = re.compile(r'\+?\d[\d\s()-]{8,}\d')

SECRETS = re.compile(
    r"\b(?:password|passcode|otp|cvv|api[ _-]?key|aadhaar(?: number)?|passport number|secret key)\s*(?:is|:|=|-)\s*\S+"
    r'|\b(?:sk|ghp|AIza)[-_]?[A-Za-z0-9_-]{16,}', re.I)
CARD = re.compile(r'(?<!\d)(?:\d[ -]?){13,19}(?!\d)')


def hide_clients(text):
    """Swap client names for a generic description, in what the AI reads and in what it writes."""
    from apps.content.models import ClientProject
    text = unicodedata.normalize('NFKC', text or '')
    text = re.sub('[​-‏⁠﻿]', '', text)  # invisible characters that could split a name
    for pattern, generic in CLIENTS:
        text = pattern.sub(generic, text)
    for name, url in ClientProject.objects.values_list('name', 'live_url'):
        if url:
            text = text.replace(url, '').replace(url.rstrip('/'), '')
        if len(name) > 2:
            text = re.sub(rf'\b{re.escape(name)}\b', 'client project', text, flags=re.I)
    return text


def names_a_client(text):
    """The last check: a name that is still there, even spaced out or with punctuation inside."""
    letters = re.sub(r'[^a-z]', '', unicodedata.normalize('NFKC', text).casefold())
    return any(name in letters for name in BANNED)


def shares_a_secret(text):
    if SECRETS.search(text):
        return True
    for match in CARD.finditer(text):  # a real card number passes the Luhn check
        digits = [int(c) for c in match.group() if c.isdigit()][::-1]
        total = sum(d if i % 2 == 0 else (d * 2 - 9 if d > 4 else d * 2) for i, d in enumerate(digits))
        if total % 10 == 0:
            return True
    return False


def full_url(url):
    from apps.core.fiverr import fiverr_contact_url
    if url.startswith('/hire/'):
        return fiverr_contact_url()
    return settings.SITE_URL.rstrip('/') + url if url.startswith('/') else url


def allowed_host(url):
    host = (urlsplit(url).hostname or '').lower()
    return host in {urlsplit(settings.SITE_URL).hostname, 'hero-s-ai.alwaysdata.net', 'fiverr.com', 'www.fiverr.com'}


def format_reply(text, links=(), is_fiverr=False):
    """Haggi's website answer -> plain DM text with at most two links."""
    text = hide_clients(text)
    text = MARKDOWN_LINK.sub(r'\1', text)
    text = URL.sub(lambda m: m.group() if allowed_host(m.group()) else '', text)
    text = SITE_PATH.sub(lambda m: full_url(m.group()), text)
    text = CHAT_APPS.sub('', EMAIL.sub('', text))
    text = PHONE.sub(lambda m: '' if sum(c.isdigit() for c in m.group()) >= 10 else m.group(), text)
    text = re.sub(r'(?<!not )(?<!never )\bguaranteed\b', 'expected', text, flags=re.I)
    if re.search(r'\bexpected\b', text, re.I) and 'not guaranteed' not in text.lower():
        text += '\nExpected, not guaranteed.'
    text = re.sub(r'[ \t]{2,}', ' ', text).strip()
    if names_a_client(text):
        text = SAFE_FALLBACK
    for link in list(links)[:2]:
        url = full_url(link['url'])
        line = f'{hide_clients(link["title"])}: {url}'
        if (allowed_host(url) and url not in text and not names_a_client(line)
                and not (is_fiverr and '/start/' in url)):
            text += f'\n{line}'
    return text


def split_message(text, limit=client.MAX_BYTES - 50, most=3):
    """Break a long reply at lines, sentences or words, so each part fits Meta's byte limit."""
    parts, rest = [], text.strip()
    while rest and len(parts) < most:
        if len(rest.encode()) <= limit:
            parts.append(rest)
            break
        head = rest.encode()[:limit].decode('utf-8', 'ignore')
        cut = max((head.rfind(s) + len(s) for s in ('\n', '. ', '? ', '! ', '। ') if s in head), default=0)
        if cut < len(head) // 2:
            cut = head.rfind(' ') + 1 or len(head)
        parts.append(head[:cut].strip())
        rest = rest[cut:].strip()
    return parts
