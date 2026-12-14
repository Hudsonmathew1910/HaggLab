"""
Packages and extras a visitor can pick on /start, read from each service's active Fiverr gig
(admin: Fiverr gigs). Prices are in US dollars; a rupee estimate is added when the inr_rate setting is set.
"""
import re

from apps.content.cache import cached_catalog
from apps.content.models import FiverrGig, SiteSetting, Solution

FAST_DELIVERY_NAMES = {'faster delivery', 'extra fast delivery'}
TIERS = ('Basic', 'Standard', 'Premium')

# Inquiry.service code -> service page (Solution) slug
SERVICE_SLUGS = {
    'ai_chatbots': 'ai-chatbots-rag-assistants',
    'saas_mvp': 'full-stack-web-apps',
    'nlp_ml': 'nlp-machine-learning-models',
    'python_automation': 'python-programs-automation',
    'ai_integration': 'ai-integration-support',
}
SLUG_SERVICES = {slug: code for code, slug in SERVICE_SLUGS.items()}


def inr_rate():
    """Rupees per US dollar from the inr_rate setting, or None when it is empty or not a number."""
    value = cached_catalog(
        'inr_rate_raw',
        lambda: SiteSetting.objects.filter(key='inr_rate').values_list('value', flat=True).first() or '',
    )
    try:
        rate = float(value.strip().replace(',', ''))
    except ValueError:
        return None
    return rate if rate > 0 else None


def inr_text(usd, rate):
    """'≈ ₹5,700' (rounded to the nearest ₹100), or '' when there is no rate."""
    if not rate:
        return ''
    try:
        rupees = int(float(usd) * rate / 100.0 + 0.5) * 100  # half up: 14,250 -> 14,300
    except (TypeError, ValueError):
        return ''
    return f'≈ ₹{rupees:,}'


def money(usd, rate):
    inr = inr_text(usd, rate)
    return f'${usd} {inr}' if inr else f'${usd}'


def is_fast_delivery(extra):
    """True when an extra replaces package delivery time instead of adding days."""
    return (extra.get('name') or '').strip().lower() in FAST_DELIVERY_NAMES


def fast_delivery_tier(extra):
    """Return 'Basic', 'Standard', or 'Premium' for a fast-delivery extra, or '' when shared."""
    if not is_fast_delivery(extra):
        return ''
    explicit = (extra.get('tier') or '').strip()
    for tier in TIERS:
        if explicit.lower() == tier.lower():
            return tier
    desc = (extra.get('desc') or '').strip().lower()
    for tier in TIERS:
        if tier.lower() in desc:
            return tier
    return ''


def fast_delivery_days(extra):
    """Return the resulting delivery days for a fast-delivery extra."""
    if extra.get('days'):
        return int(extra['days'])
    match = re.search(r'\b(\d+)\s+day', extra.get('desc') or '', re.IGNORECASE)
    return int(match.group(1)) if match else 0


def _normalize_extras(raw_extras):
    normalized = []
    for e in raw_extras or []:
        fast = is_fast_delivery(e)
        item = dict(e)
        item['is_fast'] = fast
        if fast:
            item['tier'] = fast_delivery_tier(e)
            item['days'] = fast_delivery_days(e)
        else:
            item['tier'] = ''
        normalized.append(item)
    return normalized


def offer_for(solution):
    """The packages shown for a service: from its active Fiverr gig when that has packages (so the site and Fiverr
    match), otherwise from the service itself. None when there are none."""
    def _build():
        for gig in FiverrGig.objects.filter(active=True, services=solution).order_by('order', 'id'):
            if gig.packages:
                return {'summary': gig.summary, 'packages': gig.packages,
                        'extras': _normalize_extras(gig.extras),
                        'requirements': gig.requirements or [], 'gig': gig}
        if solution.packages:
            return {'summary': solution.package_summary, 'packages': solution.packages,
                    'extras': _normalize_extras(solution.extras),
                    'requirements': solution.requirements or [], 'gig': None}
        return None
    return cached_catalog(f'offer_for:{solution.id}', _build)


def lead_service_for_project(project):
    """The /start service code for a project page: its first service."""
    for solution in project.solutions.order_by('order'):
        if solution.slug in SLUG_SERVICES:
            return SLUG_SERVICES[solution.slug]
    return ''


def offers():
    """One entry per service with packages, in the order of the service list, for the /start form."""
    def _build():
        rate = inr_rate()
        by_code = {}
        for solution in Solution.objects.filter(published=True, slug__in=SLUG_SERVICES):
            offer = offer_for(solution)
            if not offer:
                continue
            code = SLUG_SERVICES[solution.slug]
            packages = [dict(p, value=f'{code}|{p.get("tier", "")}', inr=inr_text(p.get('price'), rate),
                             label=f'{p.get("tier")}: {p.get("title")} ({money(p.get("price"), rate)})')
                        for p in offer['packages']]
            extras = []
            for i, e in enumerate(offer['extras']):
                if e.get('is_fast'):
                    tier = e.get('tier') or ''
                    fast_days = e.get('days') or 0
                    detail = e.get('desc') or (f'{fast_days} day' + ('' if fast_days == 1 else 's') if fast_days else '')
                    name = f'Faster delivery: {detail}' if detail else 'Faster delivery'
                    when = ''
                    added_days = 0
                    revs = 0
                else:
                    tier = ''
                    fast_days = 0
                    added_days = e.get('days') or 0
                    revs = 1 if 'revision' in (e.get('name') or '').lower() else 0
                    name = e.get('name')
                    when = (f', +{added_days} day' + ('' if added_days == 1 else 's')
                            if added_days else ', no extra time')
                extras.append({
                    'value': f'{code}|{i}',
                    'price': e.get('price', 0),
                    'tier': tier,
                    'days': added_days,
                    'fast_days': fast_days,
                    'extra_revisions': revs,
                    'label': f'{name} (+{money(e.get("price"), rate)}{when})',
                })
            by_code[code] = {'code': code, 'name': solution.title, 'packages': packages, 'extras': extras,
                             'requirements': offer['requirements']}
        return [by_code[c] for c in SERVICE_SLUGS if c in by_code]
    return cached_catalog('offers_list', _build)


def starting_price():
    """Lowest positive package price in USD across published services, or None when unconfigured."""
    def _build():
        prices = [
            int(p['price'])
            for o in offers()
            for p in o.get('packages', [])
            if isinstance(p.get('price'), (int, float)) and p['price'] > 0
        ]
        return min(prices) if prices else None
    return cached_catalog('starting_price', _build)
