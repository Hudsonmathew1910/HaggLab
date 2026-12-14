"""Invalidate cached website copy and catalog queries whenever content models change."""
from django.db.models.signals import m2m_changed, post_delete, post_save
from django.dispatch import receiver

from .cache import bump_catalog_version
from .models import ClientProject, FAQ, FiverrGig, Product, Project, SiteSetting, Solution, WebsiteText
from .website_texts import clear_text_cache

WATCHED = (Solution, Project, ClientProject, FAQ, FiverrGig, SiteSetting, Product, WebsiteText)
WATCHED_M2M = (Project.solutions.through, FiverrGig.projects.through, FiverrGig.services.through)


@receiver(post_save)
@receiver(post_delete)
def invalidate_content_caches(sender, **kwargs):
    """Bump catalog cache version and clear WebsiteText cache when content changes."""
    if sender in WATCHED:
        bump_catalog_version()
        if sender is WebsiteText:
            clear_text_cache()


@receiver(m2m_changed)
def invalidate_m2m_caches(sender, **kwargs):
    """Bump catalog cache version when project/service/gig links change."""
    if sender in WATCHED_M2M:
        bump_catalog_version()
