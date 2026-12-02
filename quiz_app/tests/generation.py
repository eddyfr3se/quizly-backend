"""Provide explicit, offline-only generation fixtures for the test server."""

import json
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest.mock import patch


def fixture_audio(url, directory):
    """Replace a network download with a real temporary fixture file."""
    path = Path(directory) / 'audio.webm'
    path.write_bytes(b'local audio fixture')
    return path


def fixture_content():
    """Return visibly fictional quiz data for integration checks."""
    return {
        'title': 'Local generation fixture',
        'description': 'Fictional questions for offline integration checks.',
        'questions': [{
            'question_title': f'Practice question {index + 1}',
            'question_options': ['A', 'B', 'C', 'D'], 'answer': 'A',
        } for index in range(10)],
    }


@contextmanager
def generation_fixtures():
    """Replace external IO while retaining real validation and storage."""
    with ExitStack() as stack:
        stack.enter_context(patch(
            'quiz_app.api.utils.download_audio', side_effect=fixture_audio,
        ))
        stack.enter_context(patch(
            'quiz_app.api.utils.transcribe_audio', return_value='Local text.',
        ))
        stack.enter_context(patch(
            'quiz_app.api.generation.request_quiz_text',
            return_value=json.dumps(fixture_content()),
        ))
        yield
