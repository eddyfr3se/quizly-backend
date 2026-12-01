"""Check local transcription and cleanup without downloading model weights."""

import tempfile
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase, override_settings
from rest_framework.exceptions import ValidationError

from quiz_app.api.utils import (
    load_transcription_model, transcribe_audio, transcribe_youtube,
)


class TranscriptionTests(SimpleTestCase):
    """Replace Whisper while checking input, errors and CPU settings."""

    def setUp(self):
        """Prepare a real local path and replace model loading."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / 'audio.webm'
        self.path.write_bytes(b'audio fixture')
        patcher = patch('quiz_app.api.utils.load_transcription_model')
        self.loader = patcher.start()
        self.addCleanup(patcher.stop)
        self.model = self.loader.return_value

    def test_transcription_returns_trimmed_text(self):
        """Keep inference local and disable unsupported CPU half precision."""
        self.model.transcribe.return_value = {'text': '  Spoken words.  '}
        self.assertEqual(transcribe_audio(self.path), 'Spoken words.')
        self.model.transcribe.assert_called_once_with(
            str(self.path), fp16=False,
        )

    def test_missing_file_does_not_load_a_model(self):
        """Reject absent input before loading weights or running inference."""
        self.path.unlink()
        with self.assertRaises(ValidationError):
            transcribe_audio(self.path)
        self.loader.assert_not_called()

    def test_inference_errors_are_controlled(self):
        """Convert expected decoder or audio-reader failures to API errors."""
        for error in (RuntimeError('decode failed'), OSError('unavailable')):
            self.model.transcribe.side_effect = error
            with self.assertRaises(ValidationError):
                transcribe_audio(self.path)

    def test_empty_and_malformed_results_are_rejected(self):
        """Do not continue with silence or an invalid transcription result."""
        for result in ({'text': ''}, {'text': ' '}, {'text': None}, {}, None):
            self.model.transcribe.return_value = result
            with self.assertRaises(ValidationError):
                transcribe_audio(self.path)


@override_settings(WHISPER_MODEL='base')
class TranscriptionModelTests(SimpleTestCase):
    """Check prerequisites and model-loading errors without network calls."""

    def test_missing_ffmpeg_is_reported(self):
        """Fail clearly before attempting to load a transcription model."""
        with patch('quiz_app.api.utils.which', return_value=None):
            with patch('quiz_app.api.utils.whisper.load_model') as loader:
                with self.assertRaises(ValidationError):
                    load_transcription_model()
                loader.assert_not_called()

    @override_settings(WHISPER_MODEL='unsupported')
    def test_unsupported_model_is_reported(self):
        """Treat invalid configuration as a controlled pipeline error."""
        with patch('quiz_app.api.utils.which', return_value='/usr/bin/ffmpeg'):
            with patch('quiz_app.api.utils.whisper.load_model') as loader:
                with self.assertRaises(ValidationError):
                    load_transcription_model()
                loader.assert_not_called()

    def test_selected_model_runs_on_cpu(self):
        """Pass the configured model to Whisper with an explicit CPU device."""
        with patch('quiz_app.api.utils.which', return_value='/usr/bin/ffmpeg'):
            with patch('quiz_app.api.utils.whisper.load_model') as loader:
                self.assertIs(load_transcription_model(), loader.return_value)
                loader.assert_called_once_with('base', device='cpu')

    def test_model_loading_failures_are_controlled(self):
        """Report model-download and runtime failures as controlled errors."""
        with patch('quiz_app.api.utils.which', return_value='/usr/bin/ffmpeg'):
            with patch('quiz_app.api.utils.whisper.load_model') as loader:
                errors = (OSError('offline'), RuntimeError('invalid model'))
                for error in errors:
                    loader.side_effect = error
                    with self.assertRaises(ValidationError):
                        load_transcription_model()


class TranscriptPipelineTests(SimpleTestCase):
    """Exercise real temporary-directory cleanup around replaced services."""

    def setUp(self):
        """Capture the directories used by each pipeline run."""
        self.directories = []

    def fake_download(self, url, directory):
        """Create a local audio stand-in inside the pipeline's directory."""
        self.assertEqual(url, 'https://www.youtube.com/watch?v=jNQXAC9IVRw')
        self.directories.append(Path(directory))
        path = Path(directory) / 'audio.webm'
        path.write_bytes(b'audio fixture')
        return path

    def test_success_returns_url_and_text_and_removes_audio(self):
        """Return plain text while leaving no per-video files behind."""
        with patch('quiz_app.api.utils.download_audio', self.fake_download):
            with patch(
                'quiz_app.api.utils.transcribe_audio', return_value='Text',
            ):
                result = transcribe_youtube('https://youtu.be/jNQXAC9IVRw')
        self.assertEqual(result, (
            'https://www.youtube.com/watch?v=jNQXAC9IVRw', 'Text',
        ))
        self.assertFalse(self.directories[0].exists())

    def test_transcription_failure_still_removes_audio(self):
        """Remove downloaded audio even when model inference fails."""
        with patch('quiz_app.api.utils.download_audio', self.fake_download):
            with patch('quiz_app.api.utils.transcribe_audio') as transcribe:
                transcribe.side_effect = ValidationError('failed')
                with self.assertRaises(ValidationError):
                    transcribe_youtube('https://youtu.be/jNQXAC9IVRw')
        self.assertFalse(self.directories[0].exists())

    def test_download_failure_removes_partial_output(self):
        """Clean up partial files left by a failed download."""
        with patch('quiz_app.api.utils.download_audio', self.failed_download):
            with self.assertRaises(ValidationError):
                transcribe_youtube('https://youtu.be/jNQXAC9IVRw')
        self.assertFalse(self.directories[0].exists())

    def failed_download(self, url, directory):
        """Write a partial fixture and simulate an interrupted transfer."""
        self.fake_download(url, directory)
        raise ValidationError('download failed')

    def test_invalid_url_creates_no_temporary_directory(self):
        """Reject invalid input before starting any processing."""
        with patch('quiz_app.api.utils.TemporaryDirectory') as temporary:
            with self.assertRaises(ValidationError):
                transcribe_youtube('https://example.org/video')
            temporary.assert_not_called()
