"""Validate YouTube links and produce local transcripts from their audio."""

import re
from pathlib import Path
from shutil import which
from tempfile import TemporaryDirectory
from urllib.parse import parse_qs, urlsplit

import whisper
from django.conf import settings
from rest_framework.exceptions import ValidationError
from yt_dlp import YoutubeDL
from yt_dlp.utils import DownloadError


YOUTUBE_HOSTS = (
    'youtube.com', 'www.youtube.com', 'm.youtube.com', 'music.youtube.com',
    'youtu.be', 'www.youtu.be',
)


def parse_youtube_url(value):
    """Accept only HTTP(S) links on an exact YouTube hostname."""
    if not isinstance(value, str) or any(c in value for c in '\r\n\t'):
        raise ValidationError({'url': 'Enter a YouTube video URL.'})
    try:
        parsed = urlsplit(value.strip())
        port = parsed.port
    except ValueError as error:
        raise ValidationError({'url': 'Invalid YouTube URL.'}) from error
    if (parsed.scheme not in ('http', 'https') or
            parsed.hostname not in YOUTUBE_HOSTS or
            parsed.username is not None or port not in (None, 80, 443)):
        raise ValidationError({'url': 'Enter a YouTube video URL.'})
    return parsed


def get_video_id(parsed):
    """Read a video identifier from supported watch, short and embed links."""
    if parsed.hostname in ('youtu.be', 'www.youtu.be'):
        return parsed.path.strip('/')
    parts = parsed.path.strip('/').split('/')
    if parts == ['watch']:
        values = parse_qs(parsed.query, keep_blank_values=True).get('v', [])
        return values[0] if len(values) == 1 else ''
    if len(parts) == 2 and parts[0] in ('shorts', 'embed', 'live'):
        return parts[1]
    return ''


def normalize_youtube_url(value):
    """Build the canonical watch URL required by the supplied frontend."""
    video_id = get_video_id(parse_youtube_url(value))
    if not re.fullmatch(r'[A-Za-z0-9_-]{11}', video_id):
        raise ValidationError({'url': 'Enter a valid YouTube video link.'})
    return f'https://www.youtube.com/watch?v={video_id}'


def get_download_options(directory):
    """Select audio only and keep output inside the supplied directory."""
    return {
        'format': 'bestaudio',
        'outtmpl': str(Path(directory) / 'audio.%(ext)s'),
        'quiet': True, 'noprogress': True, 'noplaylist': True,
        'socket_timeout': 30, 'retries': 2, 'fragment_retries': 2,
        'cachedir': False,
    }


def validate_audio_path(filename, directory):
    """Require a nonempty audio file inside the expected output directory."""
    path = Path(filename).resolve()
    if (not path.is_relative_to(Path(directory).resolve()) or
            not path.is_file() or path.stat().st_size == 0):
        raise ValidationError({'url': 'The audio download produced no file.'})
    return path


def download_audio(url, directory):
    """Download a single validated video and report controlled failures."""
    canonical_url = normalize_youtube_url(url)
    try:
        with YoutubeDL(get_download_options(directory)) as downloader:
            info = downloader.extract_info(canonical_url, download=True)
            filename = downloader.prepare_filename(info)
        return validate_audio_path(filename, directory)
    except (DownloadError, OSError) as error:
        message = {'url': 'Could not download video audio.'}
        raise ValidationError(message) from error


def load_transcription_model():
    """Require FFmpeg and load the configured Whisper model on the CPU."""
    if not which('ffmpeg'):
        raise ValidationError({'url': 'FFmpeg is required for transcription.'})
    if settings.WHISPER_MODEL not in whisper.available_models():
        raise ValidationError({'url': 'Unsupported transcription model.'})
    try:
        return whisper.load_model(settings.WHISPER_MODEL, device='cpu')
    except (OSError, RuntimeError) as error:
        message = {'url': 'Could not load the transcription model.'}
        raise ValidationError(message) from error


def get_transcript_text(result):
    """Reject missing, malformed or empty transcription results."""
    text = result.get('text') if isinstance(result, dict) else None
    if not isinstance(text, str) or not text.strip():
        raise ValidationError({'url': 'No speech could be transcribed.'})
    return text.strip()


def transcribe_audio(path):
    """Transcribe a local audio file without uploading it to a service."""
    if not Path(path).is_file():
        raise ValidationError({'url': 'No audio file is available.'})
    try:
        model = load_transcription_model()
        result = model.transcribe(str(path), fp16=False)
    except (OSError, RuntimeError) as error:
        message = {'url': 'Could not transcribe video audio.'}
        raise ValidationError(message) from error
    return get_transcript_text(result)


def transcribe_youtube(url):
    """Return the canonical URL and transcript, then remove temporary audio."""
    canonical_url = normalize_youtube_url(url)
    with TemporaryDirectory(prefix='quizly-audio-') as directory:
        path = download_audio(canonical_url, directory)
        transcript = transcribe_audio(path)
    return canonical_url, transcript
