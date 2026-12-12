"""Invalidate cached website texts whenever WebsiteText changes."""
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import WebsiteText
from .website_texts import clear_text_cache


@receiver(post_save, sender=WebsiteText)
@receiver(post_delete, sender=WebsiteText)
def refresh_website_texts_cache(sender, **kwargs):
    """Clear WebsiteText cache on save or delete."""
    clear_text_cache()
