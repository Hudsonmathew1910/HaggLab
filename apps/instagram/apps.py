from django.apps import AppConfig


class InstagramConfig(AppConfig):
    """Haggi in Instagram DMs. Off by default: see docs/INSTAGRAM_HAGGI.md."""
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.instagram'
    label = 'instagram_app'
    verbose_name = 'Instagram DMs (Haggi)'
