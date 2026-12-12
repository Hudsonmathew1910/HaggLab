from django.apps import AppConfig

class ContentConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.content'
    label = 'content_app'
    verbose_name = 'Content'

    def ready(self):
        from . import signals  # noqa: F401
