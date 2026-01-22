# userapp/apps.py
from django.apps import AppConfig


class UserappConfig(AppConfig):
    name = "userapp"

    def ready(self):
        # import signals so they register on startup
        import userapp.signals  # noqa: F401
