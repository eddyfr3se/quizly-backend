"""Configure the authentication application."""

from django.apps import AppConfig


class AuthAppConfig(AppConfig):
    """Register authentication models with Django."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'auth_app'
