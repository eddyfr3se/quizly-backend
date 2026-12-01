"""Check YouTube normalization and deterministic audio-download behavior."""

import tempfile
from pathlib import Path
from unittest.mock import patch

from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError
from yt_dlp.utils import DownloadError

from quiz_app.api.utils import download_audio, normalize_youtube_url


class YouTubeURLTests(SimpleTestCase):
    """Normalize common YouTube links without network access."""

    valid_links = (
        'https://www.youtube.com/watch?v=jNQXAC9IVRw&list=test&t=5',
        ' http://youtube.com/watch?v=jNQXAC9IVRw ',
        'https://YOUTU.BE/jNQXAC9IVRw?si=test',
        'https://m.youtube.com/shorts/jNQXAC9IVRw',
        'https://music.youtube.com/watch?v=jNQXAC9IVRw',
        'https://www.youtube.com/embed/jNQXAC9IVRw',
        'https://www.youtube.com/live/jNQXAC9IVRw/',
    )
    untrusted_links = (
        'https://youtube.com.example.org/watch?v=jNQXAC9IVRw',
        'https://example.org/youtube.com/watch?v=jNQXAC9IVRw',
        'file:///www.youtube.com/watch?v=jNQXAC9IVRw',
        'ftp://www.youtube.com/watch?v=jNQXAC9IVRw',
        'https://user@www.youtube.com/watch?v=jNQXAC9IVRw',
        'https://www.youtube.com:9999/watch?v=jNQXAC9IVRw',
        'https://www.youtube.com:bad/watch?v=jNQXAC9IVRw',
        'https://[broken/watch?v=jNQXAC9IVRw',
    )

    def test_supported_links_become_canonical_watch_urls(self):
        """Accept watch, short, mobile, embed and live video links."""
        for link in self.valid_links:
            with self.subTest(link=link):
                self.assertEqual(normalize_youtube_url(link),
                                 'https://www.youtube.com/watch?v=jNQXAC9IVRw')

    def test_invalid_inputs_are_rejected(self):
        """Require a URL string with exactly one valid video identifier."""
        links = [None, 42, [], '', 'jNQXAC9IVRw',
                 'https://www.youtube.com/watch',
                 'https://www.youtube.com/watch?v=short',
                 'https://www.youtube.com/watch?v=jNQXAC9IVRw&v=jNQXAC9IVRw',
                 'https://youtu.be/jNQXAC9IVRw/extra',
                 'https://www.youtube.com/playlist?list=test',
                 'https://www.youtube.com/watch?v=jNQXAC9IVR!',
                 'https://www.you\ntube.com/watch?v=jNQXAC9IVRw']
        for link in links:
            with self.subTest(link=link):
                with self.assertRaises(ValidationError):
                    normalize_youtube_url(link)

    def test_untrusted_hosts_schemes_credentials_and_ports_are_rejected(self):
        """Never pass arbitrary hosts or credential-bearing URLs to yt-dlp."""
        for link in self.untrusted_links:
            with self.subTest(link=link):
                with self.assertRaises(ValidationError):
                    normalize_youtube_url(link)


class AudioDownloadTests(SimpleTestCase):
    """Replace external downloads while exercising real file checks."""

    def setUp(self):
        """Create a private output directory and a controllable downloader."""
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.path = self.directory / 'audio.webm'
        self.path.write_bytes(b'audio fixture')
        patcher = patch('quiz_app.api.utils.YoutubeDL')
        self.factory = patcher.start()
        self.addCleanup(patcher.stop)
        self.downloader = self.factory.return_value.__enter__.return_value
        self.downloader.prepare_filename.return_value = str(self.path)

    def test_download_uses_a_canonical_url_and_audio_only(self):
        """Strip playlists, select audio and return the actual output file."""
        result = download_audio('https://youtu.be/jNQXAC9IVRw?list=test',
                                self.directory)
        self.assertEqual(result, self.path.resolve())
        self.downloader.extract_info.assert_called_once_with(
            'https://www.youtube.com/watch?v=jNQXAC9IVRw', download=True,
        )
        options = self.factory.call_args.args[0]
        self.assertEqual(options['format'], 'bestaudio')
        self.assertTrue(options['noplaylist'])
        self.assertEqual(options['socket_timeout'], 30)
        self.assertEqual(Path(options['outtmpl']).parent, self.directory)

    def test_invalid_url_does_not_start_a_download(self):
        """Validate input before creating a downloader or contacting a site."""
        with self.assertRaises(ValidationError):
            download_audio('https://example.org/video', self.directory)
        self.factory.assert_not_called()

    def test_network_and_filesystem_errors_are_controlled(self):
        """Convert expected download failures to a field-level error."""
        for error in (DownloadError('unavailable'), OSError('disk error')):
            with self.subTest(error=type(error).__name__):
                self.downloader.extract_info.side_effect = error
                with self.assertRaises(ValidationError) as raised:
                    download_audio(
                        'https://youtu.be/jNQXAC9IVRw', self.directory,
                    )
                self.assertIn('url', raised.exception.detail)

    def test_missing_and_empty_files_are_rejected(self):
        """Do not return a path when no usable audio file was produced."""
        self.path.write_bytes(b'')
        with self.assertRaises(ValidationError):
            download_audio('https://youtu.be/jNQXAC9IVRw', self.directory)
        self.path.unlink()
        with self.assertRaises(ValidationError):
            download_audio('https://youtu.be/jNQXAC9IVRw', self.directory)

    def test_output_outside_the_supplied_directory_is_rejected(self):
        """Do not hand unrelated local files to the transcription step."""
        with tempfile.TemporaryDirectory() as outside:
            path = Path(outside) / 'audio.webm'
            path.write_bytes(b'outside')
            self.downloader.prepare_filename.return_value = str(path)
            with self.assertRaises(ValidationError):
                download_audio('https://youtu.be/jNQXAC9IVRw', self.directory)
