from django.apps import AppConfig

class SecurityConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'apps.security'
    label = 'security_app'
    verbose_name = 'Security'

    def ready(self):
        import apps.security.signals
