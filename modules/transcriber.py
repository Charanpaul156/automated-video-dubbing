import os
from pathlib import Path
from typing import List, Dict, Any, Tuple
from utils.logger import print_info, print_warning

class WhisperTranscriber:
    """Handles speech-to-text transcription and timestamp extraction using faster-whisper."""

    def __init__(self, model_size: str = "base", device: str = "cpu", compute_type: str = "int8"):
        self.model_size = model_size
        self.device = device
        self.compute_type = compute_type
        self.model = None

    def _load_model(self):
        if self.model is not None:
            return
        try:
            from faster_whisper import WhisperModel
        except ImportError as e:
            raise RuntimeError("`faster-whisper` package is not installed. Please run `pip install faster-whisper`.") from e

        print_info(f"Loading faster-whisper model: '{self.model_size}' (device={self.device}, compute_type={self.compute_type})...")
        try:
            self.model = WhisperModel(self.model_size, device=self.device, compute_type=self.compute_type)
        except Exception as e:
            # Fallback to float32 if int8 is unsupported on some CPU architectures
            if self.compute_type == "int8":
                print_warning(f"Failed to load with int8 compute_type ({e}). Falling back to float32...")
                self.compute_type = "float32"
                self.model = WhisperModel(self.model_size, device=self.device, compute_type="float32")
            else:
                raise RuntimeError(f"Failed to load Whisper model '{self.model_size}': {e}") from e

    def transcribe(self, audio_path: Path) -> Tuple[List[Dict[str, Any]], str]:
        """
        Transcribes audio file and returns:
        1. List of segments: [{'start': 0.0, 'end': 2.5, 'text': 'Hello world'}]
        2. Detected language code (e.g., 'es', 'hi', 'en')
        """
        if not audio_path.exists():
            raise FileNotFoundError(f"Audio file for transcription does not exist: {audio_path}")

        self._load_model()

        try:
            segments_raw, info = self.model.transcribe(
                str(audio_path),
                beam_size=5,
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=500)
            )

            segments = []
            for s in segments_raw:
                text = s.text.strip()
                if text:
                    segments.append({
                        "start": round(s.start, 3),
                        "end": round(s.end, 3),
                        "text": text
                    })

            if not segments:
                raise RuntimeError("Transcription succeeded but produced no speech segments.")

            return segments, info.language

        except Exception as e:
            raise RuntimeError(f"Transcription failed for file '{audio_path}': {e}") from e
