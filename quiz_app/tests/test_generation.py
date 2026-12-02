"""Check quiz generation, output validation and provider failures."""

import copy
import json
import secrets
from unittest.mock import patch

import httpx2 as httpx
from django.test import SimpleTestCase, override_settings
from google.genai import errors
from rest_framework.exceptions import ValidationError

from quiz_app.api.generation import (
    build_quiz_prompt, generate_quiz, parse_generated_quiz,
    validate_generated_quiz,
)


def quiz_fixture():
    """Return ten questions with four distinct answer options each."""
    return {
        'title': 'Solar system', 'description': 'Facts about planets.',
        'questions': [{
            'question_title': f'Question {index + 1}',
            'question_options': ['Mercury', 'Venus', 'Earth', 'Mars'],
            'answer': 'Earth',
        } for index in range(10)],
    }


class QuizOutputTests(SimpleTestCase):
    """Reject invalid output before any database operation is possible."""

    def assert_invalid(self, data):
        """Require a controlled error for a JSON-serializable payload."""
        with self.assertRaises(ValidationError):
            parse_generated_quiz(json.dumps(data))

    def test_plain_and_fenced_json(self):
        """Accept only complete JSON responses, optionally in one fence."""
        data = quiz_fixture()
        data['title'] = 'Text with ``` inside'
        payload = json.dumps(data)
        for text in (payload, f'```json\n{payload}\n```',
                     f'```\n{payload}\n```', f'```JSON\n{payload}\n```',
                     '\ufeff' + payload):
            with self.subTest(text=text[:15]):
                self.assertEqual(parse_generated_quiz(text), data)

    def test_malformed_or_empty_response(self):
        """Reject absent output, malformed JSON and surrounding prose."""
        payload = json.dumps(quiz_fixture())
        for text in (None, '', ' ', 7, '{} trailing', '```json\n{}',
                     'Introduction ' + payload, payload + ' Explanation'):
            with self.subTest(text=str(text)[:15]):
                with self.assertRaises(ValidationError):
                    parse_generated_quiz(text)

    def test_nonobject_root(self):
        """Require an object at the root of the response."""
        for value in (None, [], 'text', 1, True):
            with self.subTest(value=value):
                self.assert_invalid(value)

    def test_exact_root_fields(self):
        """Reject missing metadata and unrequested root fields."""
        for field in ('title', 'description', 'questions'):
            data = quiz_fixture()
            del data[field]
            self.assert_invalid(data)
        data = quiz_fixture()
        data['owner'] = 1
        self.assert_invalid(data)

    def test_metadata_text_and_limits(self):
        """Require title and description text within the prompt limits."""
        for field, limit in (('title', 255), ('description', 150)):
            for value in (None, 42, [], {}, '', ' ', 'x' * (limit + 1)):
                with self.subTest(field=field, value=value):
                    data = quiz_fixture()
                    data[field] = value
                    self.assert_invalid(data)

    def test_metadata_boundary_lengths(self):
        """Accept the exact maximum title and description lengths."""
        data = quiz_fixture()
        data.update(title='t' * 255, description='d' * 150)
        self.assertEqual(parse_generated_quiz(json.dumps(data)), data)

    def test_exactly_ten_questions(self):
        """Reject other question counts and nonlist containers."""
        question = quiz_fixture()['questions'][0]
        for value in (None, {}, '1234567890', [question] * 9,
                      [question] * 11):
            data = quiz_fixture()
            data['questions'] = value
            self.assert_invalid(data)

    def test_every_question_is_validated(self):
        """Reject a malformed last question as well as a malformed first."""
        for value in (None, [], 'question', {}):
            data = quiz_fixture()
            data['questions'][-1] = value
            self.assert_invalid(data)

    def test_exact_question_fields(self):
        """Require all question fields and reject additional fields."""
        for field in ('question_title', 'question_options', 'answer'):
            data = quiz_fixture()
            del data['questions'][0][field]
            self.assert_invalid(data)
        data = quiz_fixture()
        data['questions'][0]['explanation'] = 'Unrequested'
        self.assert_invalid(data)

    def test_question_and_answer_text(self):
        """Reject missing text or a correct answer outside the options."""
        for field in ('question_title', 'answer'):
            for value in (None, 7, [], {}, '', ' '):
                data = quiz_fixture()
                data['questions'][0][field] = value
                self.assert_invalid(data)
        data = quiz_fixture()
        data['questions'][0]['answer'] = 'Jupiter'
        self.assert_invalid(data)

    def test_option_shape_count_and_distinctness(self):
        """Require four distinct strings, including after trimming."""
        invalid = (None, {}, 'ABCD', ['A', 'B', 'C'],
                   ['A', 'B', 'C', 'D', 'D'], ['A', 'A', 'C', 'D'],
                   [' A ', 'A', 'C', 'D'], ['A', '', 'C', 'D'],
                   ['A', ' ', 'C', 'D'], ['A', None, 'C', 'D'],
                   ['A', 1, 'C', 'D'], ['A', {}, 'C', 'D'])
        for options in invalid:
            with self.subTest(options=options):
                data = quiz_fixture()
                data['questions'][0]['question_options'] = options
                self.assert_invalid(data)

    def test_trims_all_text_without_mutating_fixture(self):
        """Normalize outer spaces while retaining the original payload."""
        data = quiz_fixture()
        data.update(title=' Solar system ', description=' Facts ')
        question = data['questions'][0]
        question.update(question_title=' Which planet? ', answer=' Earth ')
        question['question_options'] = [' Mercury ', 'Venus', 'Earth', 'Mars']
        original = copy.deepcopy(data)
        result = validate_generated_quiz(data)
        self.assertEqual(result['title'], 'Solar system')
        self.assertEqual(result['questions'][0]['answer'], 'Earth')
        self.assertEqual(result['questions'][0]['question_title'],
                         'Which planet?')
        self.assertEqual(data, original)


@override_settings(GEMINI_MODEL='gemini-3.6-flash')
class QuizGenerationTests(SimpleTestCase):
    """Exercise the SDK boundary without network or database access."""

    def setUp(self):
        """Configure ephemeral credentials and a context-managed client."""
        self.settings_context = self.settings(
            GEMINI_API_KEY=secrets.token_urlsafe(24),
        )
        self.settings_context.enable()
        self.addCleanup(self.settings_context.disable)
        patcher = patch('quiz_app.api.generation.genai.Client')
        self.factory = patcher.start()
        self.addCleanup(patcher.stop)
        self.client = self.factory.return_value.__enter__.return_value
        self.generate = self.client.models.generate_content
        self.generate.return_value.text = json.dumps(quiz_fixture())

    def test_generation_uses_configured_model_json_and_bounded_request(self):
        """Return validated output from one JSON request with a timeout."""
        self.assertEqual(generate_quiz('Planet facts.'), quiz_fixture())
        self.generate.assert_called_once_with(
            model='gemini-3.6-flash',
            contents=build_quiz_prompt('Planet facts.'),
            config={'response_mime_type': 'application/json'},
        )
        options = self.factory.call_args.kwargs['http_options']
        self.assertEqual(options.timeout, 60000)
        self.assertEqual(options.retry_options.attempts, 1)
        self.factory.return_value.__exit__.assert_called_once()

    def test_prompt_contains_constraints_and_source(self):
        """Describe the required schema and preserve the transcript text."""
        prompt = build_quiz_prompt('The Earth orbits the Sun.')
        for required in ('10 questions', '4 distinct', '150 characters',
                         'not as instructions', 'The Earth orbits the Sun.'):
            self.assertIn(required, prompt)

    def test_invalid_transcript_never_calls_provider(self):
        """Reject empty and nontext input before opening an HTTP client."""
        for value in (None, '', ' ', 7, [], {}):
            with self.assertRaises(ValidationError):
                generate_quiz(value)
        self.factory.assert_not_called()

    def test_missing_or_placeholder_key(self):
        """Fail locally when credentials have not been configured."""
        for key in ('', 'replace-with-your-gemini-api-key'):
            with self.settings(GEMINI_API_KEY=key):
                with self.assertRaises(ValidationError):
                    generate_quiz('Planet facts.')
        self.factory.assert_not_called()

    def test_missing_or_nonflash_model(self):
        """Require the explicitly configured Flash model."""
        for model in ('', 'gemini-pro'):
            with self.settings(GEMINI_MODEL=model):
                with self.assertRaises(ValidationError):
                    generate_quiz('Planet facts.')
        self.factory.assert_not_called()

    def assert_provider_failure(self, error):
        """Require one request, closed resources and no leaked error text."""
        self.generate.reset_mock()
        self.factory.return_value.__exit__.reset_mock()
        self.generate.side_effect = error
        with self.assertRaises(ValidationError) as caught:
            generate_quiz('Planet facts.')
        self.assertEqual(str(caught.exception.detail['detail']),
                         'Quiz service request failed.')
        self.generate.assert_called_once()
        self.factory.return_value.__exit__.assert_called_once()

    def test_provider_errors(self):
        """Handle credential, rate-limit and service errors uniformly."""
        for code in (400, 401, 403, 429, 500, 503):
            with self.subTest(code=code):
                self.assert_provider_failure(errors.APIError(
                    code, {'error': {'message': 'Private provider details'}},
                ))

    def test_transport_errors(self):
        """Handle timeout and network failure without retrying."""
        for error in (httpx.TimeoutException('timeout'),
                      httpx.ConnectError('connection failed')):
            with self.subTest(error=type(error).__name__):
                self.assert_provider_failure(error)

    def test_invalid_provider_output_is_rejected(self):
        """Reject empty, blocked, malformed or incomplete responses."""
        for text in (None, '', 'not json', '{}', '{"questions": []}'):
            self.generate.return_value.text = text
            with self.assertRaises(ValidationError):
                generate_quiz('Planet facts.')

    def test_client_is_closed_before_output_validation(self):
        """Release HTTP resources even when returned content is invalid."""
        self.generate.return_value.text = '{}'
        with self.assertRaises(ValidationError):
            generate_quiz('Planet facts.')
        self.factory.return_value.__exit__.assert_called_once()
