"""Connect transcript generation with validated, atomic quiz storage."""

from django.db import DatabaseError, transaction
from rest_framework.exceptions import ValidationError

from quiz_app.models import Question, Quiz

from .generation import generate_quiz, validate_generated_quiz
from .utils import normalize_youtube_url, transcribe_youtube


@transaction.atomic
def persist_quiz(owner, url, data):
    """Store validated metadata and all questions in one transaction."""
    quiz = Quiz.objects.create(
        owner=owner, video_url=url, title=data['title'],
        description=data['description'],
    )
    for question in data['questions']:
        Question.objects.create(quiz=quiz, **question)
    return quiz


def save_generated_quiz(owner, url, content):
    """Validate all content before writing and report storage failures."""
    canonical_url = normalize_youtube_url(url)
    data = validate_generated_quiz(content)
    try:
        return persist_quiz(owner, canonical_url, data)
    except DatabaseError as error:
        detail = {'detail': 'Could not save the generated quiz.'}
        raise ValidationError(detail) from error


def create_quiz_from_url(owner, url):
    """Run external services before opening the database transaction."""
    canonical_url, transcript = transcribe_youtube(url)
    content = generate_quiz(transcript)
    return save_generated_quiz(owner, canonical_url, content)
