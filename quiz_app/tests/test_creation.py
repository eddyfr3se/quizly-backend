"""Check authenticated quiz creation, cleanup and atomic persistence."""

import json
import secrets
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import DatabaseError, connection
from django.test import TransactionTestCase
from django.urls import reverse
from rest_framework.exceptions import ValidationError
from rest_framework.test import APITestCase

from quiz_app.api.functions import save_generated_quiz
from quiz_app.models import Question, Quiz
from quiz_app.tests.test_generation import quiz_fixture


class QuizCreationTests(APITestCase):
    """Use real cookie login and storage with replaced external services."""

    def setUp(self):
        """Prepare two owners and mock only audio/transcription/provider IO."""
        password = secrets.token_urlsafe(24)
        self.user = get_user_model().objects.create_user(
            username='creator', password=password,
        )
        self.other = get_user_model().objects.create_user(username='other')
        self.url = reverse('quiz-list')
        self.client.post(reverse('login'), {
            'username': self.user.username, 'password': password,
        })
        self.prepare_services()

    def mock_service(self, name):
        """Replace one external boundary and restore it after the test."""
        patcher = patch(f'quiz_app.api.{name}')
        mock = patcher.start()
        self.addCleanup(patcher.stop)
        return mock

    def prepare_services(self):
        """Use real temporary audio files and deterministic generated JSON."""
        self.audio_paths = []
        self.download = self.mock_service('utils.download_audio')
        self.download.side_effect = self.write_audio
        self.transcribe = self.mock_service('utils.transcribe_audio')
        self.transcribe.return_value = 'Facts about planets.'
        self.provider = self.mock_service('generation.request_quiz_text')
        self.provider.return_value = json.dumps(quiz_fixture())

    def write_audio(self, url, directory):
        """Create a real file and retain its path to verify cleanup."""
        path = Path(directory) / 'audio.webm'
        path.write_bytes(b'audio fixture')
        self.audio_paths.append(path)
        return path

    def post_quiz(self, data=None, **headers):
        """Submit a valid short URL unless a different payload is supplied."""
        if data is None:
            data = {'url': 'https://youtu.be/jNQXAC9IVRw'}
        return self.client.post(self.url, data, format='json', **headers)

    def assert_no_records(self):
        """Check failed generation did not leave quizzes or questions."""
        self.assertEqual(Quiz.objects.count(), 0)
        self.assertEqual(Question.objects.count(), 0)

    def assert_audio_removed(self):
        """Require both audio and the per-video directory to be removed."""
        self.assertTrue(self.audio_paths)
        for path in self.audio_paths:
            self.assertFalse(path.exists())
            self.assertFalse(path.parent.exists())

    def test_create_returns_201_and_stores_complete_owned_quiz(self):
        """Persist canonical URL, owner, metadata and ten ordered questions."""
        response = self.post_quiz()
        self.assertEqual(response.status_code, 201)
        quiz = Quiz.objects.get()
        self.assertEqual(quiz.owner, self.user)
        self.assertEqual(quiz.video_url,
                         'https://www.youtube.com/watch?v=jNQXAC9IVRw')
        self.assertEqual(quiz.title, quiz_fixture()['title'])
        self.assertEqual(quiz.description, quiz_fixture()['description'])
        self.assertEqual(list(quiz.questions.values(
            'question_title', 'question_options', 'answer',
        )), quiz_fixture()['questions'])
        self.assert_audio_removed()

    def test_response_matches_documented_creation_fields(self):
        """Return server IDs and timestamps for the quiz and each question."""
        data = self.post_quiz().data
        self.assertEqual(set(data), {
            'id', 'title', 'description', 'created_at', 'updated_at',
            'video_url', 'questions',
        })
        self.assertEqual(len(data['questions']), 10)
        for question in data['questions']:
            self.assert_created_question(question)

    def assert_created_question(self, question):
        """Require server-managed question fields in the creation response."""
        self.assertEqual(set(question), {
            'id', 'question_title', 'question_options', 'answer',
            'created_at', 'updated_at',
        })
        self.assertIsInstance(question['id'], int)
        self.assertTrue(question['created_at'].endswith('Z'))
        self.assertTrue(question['updated_at'].endswith('Z'))

    def test_created_quiz_is_available_in_list_and_detail(self):
        """Read the persisted result without regenerating content."""
        created = self.post_quiz().data
        listed = self.client.get(self.url).data
        detail = self.client.get(reverse(
            'quiz-detail', args=[created['id']],
        )).data
        self.assertEqual(listed, [detail])
        self.assertEqual(detail['id'], created['id'])
        self.assertEqual(len(detail['questions']), 10)
        self.assertNotIn('created_at', detail['questions'][0])
        self.provider.assert_called_once()

    def test_second_owner_cannot_read_created_quiz(self):
        """Hide a new quiz from other lists and deny its detail access."""
        created = self.post_quiz().data
        self.client.force_authenticate(self.other)
        self.assertEqual(self.client.get(self.url).data, [])
        response = self.client.get(reverse(
            'quiz-detail', args=[created['id']],
        ))
        self.assertEqual(response.status_code, 403)

    def test_missing_authentication_does_not_run_services(self):
        """Reject creation before downloading or contacting the provider."""
        self.client.cookies.clear()
        self.assertEqual(self.post_quiz().status_code, 401)
        self.download.assert_not_called()
        self.provider.assert_not_called()
        self.assert_no_records()

    def test_foreign_origins_do_not_run_services(self):
        """Apply origin checks before starting an authenticated creation."""
        for headers in ({'HTTP_ORIGIN': 'https://example.org'},
                        {'HTTP_SEC_FETCH_SITE': 'cross-site'}):
            self.assertEqual(self.post_quiz(**headers).status_code, 403)
        self.download.assert_not_called()
        self.provider.assert_not_called()
        self.assert_no_records()

    def test_trusted_frontend_origin_can_create(self):
        """Accept the supplied frontend's configured local origin."""
        response = self.post_quiz(HTTP_ORIGIN='http://127.0.0.1:5500')
        self.assertEqual(response.status_code, 201)

    def test_invalid_urls_and_payloads_do_not_run_services(self):
        """Reject missing, malformed, unsupported and nonobject input."""
        payloads = ({}, {'url': ''}, {'url': None}, {'url': []},
                    {'url': 42}, {'url': 'https://example.com/video'},
                    {'url': 'https://youtube.com/watch?v=short'},
                    {'url': 'x' * 2049}, [], 'text')
        for data in payloads:
            with self.subTest(data=data):
                self.assertEqual(self.post_quiz(data).status_code, 400)
        self.download.assert_not_called()
        self.provider.assert_not_called()
        self.assert_no_records()

    def test_unknown_and_server_fields_cannot_be_submitted(self):
        """Prevent client assignment of ownership, content or timestamps."""
        for field in ('owner', 'title', 'questions', 'video_url',
                      'id', 'created_at', 'updated_at', 'unknown'):
            data = {'url': 'https://youtu.be/jNQXAC9IVRw', field: 1}
            response = self.post_quiz(data)
            self.assertEqual(response.status_code, 400)
            self.assertIn(field, response.data)
        self.download.assert_not_called()
        self.assert_no_records()

    def test_malformed_json_does_not_run_services(self):
        """Handle parse failures without starting generation."""
        response = self.client.post(
            self.url, '{', content_type='application/json',
        )
        self.assertEqual(response.status_code, 400)
        self.download.assert_not_called()
        self.assert_no_records()

    def fail_download(self, url, directory):
        """Simulate a download failure after creating partial audio."""
        self.write_audio(url, directory)
        raise ValidationError({'url': 'Download failed.'})

    def test_download_failure_cleans_audio_and_skips_later_services(self):
        """Remove partial downloads and leave the database unchanged."""
        self.download.side_effect = self.fail_download
        self.assertEqual(self.post_quiz().status_code, 400)
        self.transcribe.assert_not_called()
        self.provider.assert_not_called()
        self.assert_audio_removed()
        self.assert_no_records()

    def test_transcription_failure_cleans_audio_and_skips_provider(self):
        """Remove audio after inference failure without generating content."""
        self.transcribe.side_effect = ValidationError('Transcription failed.')
        self.assertEqual(self.post_quiz().status_code, 400)
        self.provider.assert_not_called()
        self.assert_audio_removed()
        self.assert_no_records()

    def test_provider_failure_has_no_audio_or_database_leftovers(self):
        """Handle generation failure after transcription cleanup."""
        self.provider.side_effect = ValidationError('Service unavailable.')
        self.assertEqual(self.post_quiz().status_code, 400)
        self.assert_audio_removed()
        self.assert_no_records()

    def test_invalid_last_question_prevents_all_database_writes(self):
        """Validate the entire response before saving even quiz metadata."""
        content = quiz_fixture()
        content['questions'][-1]['answer'] = 'Not an option'
        self.provider.return_value = json.dumps(content)
        response = self.post_quiz()
        self.assertEqual(response.status_code, 400)
        self.assert_audio_removed()
        self.assert_no_records()

    def fail_second_question(self, **fields):
        """Fail only after the quiz and its first question have been saved."""
        if fields['question_title'] == 'Question 2':
            self.assertEqual(Quiz.objects.count(), 1)
            self.assertEqual(Question.objects.count(), 1)
            raise DatabaseError('Private database details')
        return self.original_create(**fields)

    def test_storage_failure_rolls_back_quiz_and_earlier_questions(self):
        """Return a controlled error after a real partial-write rollback."""
        self.original_create = Question.objects.create
        with patch('quiz_app.api.functions.Question.objects.create',
                   side_effect=self.fail_second_question):
            response = self.post_quiz()
        self.assertEqual(response.status_code, 400)
        self.assertEqual(str(response.data['detail']),
                         'Could not save the generated quiz.')
        self.assert_audio_removed()
        self.assert_no_records()


class QuizStorageTests(TransactionTestCase):
    """Guard direct helper calls and transaction boundaries."""

    def setUp(self):
        """Prepare an owner without invoking authentication services."""
        self.user = get_user_model().objects.create_user(username='storage')

    def test_save_revalidates_content_and_url_before_writing(self):
        """Never trust callers to have validated content or its video URL."""
        with self.assertRaises(ValidationError):
            save_generated_quiz(self.user, 'https://example.com',
                                quiz_fixture())
        with self.assertRaises(ValidationError):
            save_generated_quiz(self.user, 'https://youtu.be/jNQXAC9IVRw', {})
        self.assertFalse(Quiz.objects.exists())
        self.assertFalse(Question.objects.exists())

    def transcribe_outside_transaction(self, url):
        """Verify audio/transcription runs before the write transaction."""
        self.assertFalse(connection.in_atomic_block)
        return 'https://youtu.be/jNQXAC9IVRw', 'Transcript'

    def generate_outside_transaction(self, transcript):
        """Verify provider calls run before the write transaction."""
        self.assertFalse(connection.in_atomic_block)
        return quiz_fixture()

    def test_external_services_finish_before_storage_transaction(self):
        """Keep the atomic block around writes rather than remote work."""
        from quiz_app.api.functions import create_quiz_from_url
        with patch('quiz_app.api.functions.transcribe_youtube',
                   side_effect=self.transcribe_outside_transaction):
            with patch('quiz_app.api.functions.generate_quiz',
                       side_effect=self.generate_outside_transaction):
                quiz = create_quiz_from_url(self.user, 'input')
        self.assertEqual(quiz.questions.count(), 10)
        self.assertFalse(connection.in_atomic_block)
