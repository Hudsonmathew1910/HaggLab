"""
Shared versioned cache for read-only site catalog data (services, projects, settings, gigs).
Every save/delete/M2M change in apps.content bumps the single version key so all views
immediately reflect admin edits while keeping warm page loads at 0-1 DB queries.
"""
import sys

from django.conf import settings
from django.core.cache import cache

VERSION_KEY = 'content_app:catalog_version'
DEFAULT_TTL = 300


def cache_enabled():
    """Enable catalog caching everywhere except test runs unless overridden."""
    return getattr(settings, 'CATALOG_CACHE_ENABLED', 'test' not in sys.argv)


def catalog_version():
    """Return the current catalog cache version, initializing it if unset."""
    version = cache.get(VERSION_KEY)
    if version is None:
        version = 1
        cache.set(VERSION_KEY, version, None)
    return version


def cached_catalog(name, builder, timeout=DEFAULT_TTL):
    """Return cached data for `name`, computing it via `builder()` on a miss."""
    if not cache_enabled():
        return builder()
    key = f'content_app:v{catalog_version()}:{name}'
    value = cache.get(key)
    if value is not None:
        return value
    value = builder()
    cache.set(key, value, timeout)
    return value


def bump_catalog_version():
    """Invalidate all catalog cache entries atomically across workers."""
    try:
        cache.incr(VERSION_KEY)
    except ValueError:
        cache.set(VERSION_KEY, 2, None)
