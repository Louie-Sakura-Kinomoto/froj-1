from django.apps import AppConfig


class ChatConfig(AppConfig):
    name = 'froj_chat'
    default_auto_field = 'django.db.models.BigAutoField'

    def ready(self):
        # Install the wrapper on the existing registry. The staged installer
        # verifies the actual Jinja environment before switching live source.
        from django.apps import apps
        if apps.is_installed("judge"):
            from .badge_display import install_name_renderer
            install_name_renderer()
