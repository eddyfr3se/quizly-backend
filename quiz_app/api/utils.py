"""Validate YouTube links and download their audio tracks."""

import re
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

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
