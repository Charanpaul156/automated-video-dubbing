import os
import re
from pathlib import Path
from typing import Tuple
from utils.logger import print_info, print_error
from utils.ffmpeg_utils import extract_audio_from_video, get_ffmpeg_executable

class YouTubeDownloader:
    """Handles downloading video and extracting audio from YouTube URLs using yt-dlp."""

    @staticmethod
    def is_valid_url(url: str) -> bool:
        """Validates YouTube URL format."""
        youtube_regex = (
            r'(https?://)?(www\.)?'
            '(youtube|youtu|youtube-nocookie)\.(com|be)/'
            '(watch\?v=|embed/|v/|.+\?v=)?([^&=%\?]{11})'
        )
        return bool(re.match(youtube_regex, url))

    @staticmethod
    def download(url: str, output_video_path: Path, output_audio_path: Path) -> Tuple[Path, Path]:
        """
        Downloads YouTube video and extracts mono 16kHz WAV audio.
        Raises ValueError or RuntimeError on failure.
        """
        if not YouTubeDownloader.is_valid_url(url):
            raise ValueError(f"Invalid YouTube URL provided: '{url}'. Please check the link and try again.")

        try:
            import yt_dlp
        except ImportError as e:
            raise RuntimeError("`yt-dlp` is not installed. Please run `pip install yt-dlp`.") from e

        ffmpeg_bin = get_ffmpeg_executable()

        ydl_opts = {
            'format': 'best[ext=mp4]/bestvideo[ext=mp4]+bestaudio[ext=m4a]/best',
            'outtmpl': str(output_video_path),
            'ffmpeg_location': ffmpeg_bin,
            'overwrites': True,
            'quiet': True,
            'no_warnings': True,
            'extractor_args': {'youtube': {'player_client': ['android', 'web']}},
        }

        print_info(f"Downloading video from YouTube: {url}")
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([url])
        except Exception as e:
            raise RuntimeError(f"Failed to download YouTube video from '{url}'. Error: {e}") from e

        if not output_video_path.exists():
            raise RuntimeError(f"Download appeared to succeed, but expected file was not created: {output_video_path}")

        print_info("Extracting mono 16kHz WAV audio from video...")
        try:
            extract_audio_from_video(str(output_video_path), str(output_audio_path))
        except Exception as e:
            raise RuntimeError(f"Failed to extract audio track from downloaded video: {e}") from e

        return output_video_path, output_audio_path
