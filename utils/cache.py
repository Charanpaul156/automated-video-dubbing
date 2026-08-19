import os
import json
import hashlib
from pathlib import Path
from typing import Optional, Dict, Any, List

class CacheManager:
    """Manages intermediate pipeline file caching based on YouTube URL or Video ID."""

    def __init__(self, cache_dir: Path, video_identifier: str):
        # Create a safe folder name from URL/video_id
        safe_id = hashlib.md5(video_identifier.encode('utf-8')).hexdigest()[:12]
        if len(video_identifier) <= 15 and video_identifier.isalnum():
            safe_id = video_identifier

        self.dir = cache_dir / safe_id
        self.dir.mkdir(parents=True, exist_ok=True)
        self.tts_dir = self.dir / "tts_segments"
        self.tts_dir.mkdir(exist_ok=True)

    @property
    def video_path(self) -> Path:
        return self.dir / "video.mp4"

    @property
    def audio_path(self) -> Path:
        return self.dir / "audio.wav"

    @property
    def transcript_path(self) -> Path:
        return self.dir / "transcript.json"

    @property
    def translated_path(self) -> Path:
        return self.dir / "translated.json"

    @property
    def dubbed_audio_path(self) -> Path:
        return self.dir / "dubbed_audio.wav"

    def get_tts_segment_path(self, segment_index: int) -> Path:
        return self.tts_dir / f"segment_{segment_index:04d}.wav"

    def has_media(self) -> bool:
        return self.video_path.exists() and self.audio_path.exists()

    def load_json(self, path: Path) -> Optional[Any]:
        if path.exists():
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return None
        return None

    def save_json(self, path: Path, data: Any):
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)

    def clear(self):
        """Clears all cached files for this video."""
        import shutil
        if self.dir.exists():
            shutil.rmtree(self.dir)
            self.dir.mkdir(parents=True, exist_ok=True)
            self.tts_dir.mkdir(exist_ok=True)
