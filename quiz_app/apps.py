"""Configure the quiz application."""

from django.apps import AppConfig


class QuizAppConfig(AppConfig):
    """Register quiz models with Django."""

    default_auto_field = 'django.db.models.BigAutoField'
    name = 'quiz_app'
