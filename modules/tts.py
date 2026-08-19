import asyncio
import os
import re
import time
import wave
import array
from abc import ABC, abstractmethod
from pathlib import Path
from utils.logger import print_info, print_warning
from utils.ffmpeg_utils import convert_audio_to_wav

class BaseTTS(ABC):
    """Abstract base class for Text-to-Speech backends (EdgeTTS, VoiceCloning, etc.)."""

    @abstractmethod
    def generate_speech(self, text: str, output_wav_path: Path, voice: str) -> Path:
        """Generates speech audio for given text and saves as mono 16kHz WAV."""
        pass


def _safe_remove(path: Path):
    if not path.exists():
        return
    for _ in range(5):
        try:
            os.remove(path)
            return
        except OSError:
            time.sleep(0.1)


def _create_silent_wav(output_wav_path: Path, duration_sec: float = 0.5, sample_rate: int = 16000) -> Path:
    """Creates a short silent WAV file for non-pronounceable or symbol-only text segments."""
    num_samples = int(duration_sec * sample_rate)
    silent_data = bytes(num_samples * 2)
    output_wav_path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(output_wav_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(silent_data)
    return output_wav_path


def trim_wav_silence(wav_path: Path, silence_threshold: int = 300) -> Path:
    """Trims digital silence padding (leading/trailing frames) from a PCM WAV file."""
    if not wav_path.exists():
        return wav_path
    try:
        with wave.open(str(wav_path), "rb") as wf:
            params = wf.getparams()
            nframes = wf.getnframes()
            frames = wf.readframes(nframes)

        samples = array.array('h', frames)
        if not samples:
            return wav_path

        start_idx = 0
        while start_idx < len(samples) and abs(samples[start_idx]) < silence_threshold:
            start_idx += 1

        end_idx = len(samples) - 1
        while end_idx > start_idx and abs(samples[end_idx]) < silence_threshold:
            end_idx -= 1

        if end_idx <= start_idx:
            return wav_path

        trimmed_samples = samples[start_idx : end_idx + 1]
        trimmed_bytes = array.array('h', trimmed_samples).tobytes()

        with wave.open(str(wav_path), "wb") as wf:
            wf.setparams(params)
            wf.writeframes(trimmed_bytes)
    except Exception:
        pass
    return wav_path


class EdgeTTSBackend(BaseTTS):
    """Edge-TTS backend using Microsoft Edge Neural Voices with retry logic & fallback."""

    def __init__(self):
        self.failed_segments_count = 0

    def generate_speech(self, text: str, output_wav_path: Path, voice: str = "en-US-ChristopherNeural") -> Path:
        if not text or not text.strip():
            self.failed_segments_count += 1
            return _create_silent_wav(output_wav_path)

        # Check if text contains any pronounceable letters/digits
        if not re.search(r'[\w\u0900-\u097F]', text):
            print_warning(f"Text segment '{text[:20]}' contains no pronounceable characters. Generating silence clip.")
            self.failed_segments_count += 1
            return _create_silent_wav(output_wav_path)

        try:
            import edge_tts
        except ImportError as e:
            raise RuntimeError("`edge-tts` package is not installed. Please run `pip install edge-tts`.") from e

        temp_mp3 = output_wav_path.with_suffix(".temp.mp3")

        async def _synthesize(v_name: str):
            communicate = edge_tts.Communicate(text, v_name)
            await communicate.save(str(temp_mp3))

        # 1. Try primary voice (up to 3 retries with exponential backoff)
        success = False
        max_primary_attempts = 3
        for attempt in range(max_primary_attempts):
            try:
                asyncio.run(_synthesize(voice))
                if temp_mp3.exists() and os.path.getsize(temp_mp3) > 0:
                    success = True
                    break
            except Exception as e:
                _safe_remove(temp_mp3)
                if attempt < max_primary_attempts - 1:
                    time.sleep(1.0 * (2 ** attempt))

        # 2. Try fallback voice ONLY if primary voice fails all attempts
        if not success:
            fallback_voice = "en-US-EricNeural" if "Christopher" in voice else "en-US-AvaNeural"
            print_warning(f"Primary voice '{voice}' failed for '{text[:20]}...'. Trying fallback voice '{fallback_voice}'...")
            max_fallback_attempts = 2
            for attempt in range(max_fallback_attempts):
                try:
                    asyncio.run(_synthesize(fallback_voice))
                    if temp_mp3.exists() and os.path.getsize(temp_mp3) > 0:
                        success = True
                        break
                except Exception:
                    _safe_remove(temp_mp3)
                    if attempt < max_fallback_attempts - 1:
                        time.sleep(1.0)

        # 3. Only if all attempts (primary + fallback) fail, generate silence clip
        if not success or not temp_mp3.exists() or os.path.getsize(temp_mp3) == 0:
            print_warning(f"All TTS synthesis attempts failed for '{text[:20]}...'. Generating silence clip.")
            self.failed_segments_count += 1
            return _create_silent_wav(output_wav_path)

        # Convert MP3 to mono 16kHz WAV and trim digital padding silence
        try:
            convert_audio_to_wav(str(temp_mp3), str(output_wav_path))
            trim_wav_silence(output_wav_path)
        finally:
            _safe_remove(temp_mp3)

        return output_wav_path
