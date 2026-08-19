import os
from pathlib import Path

# Base Paths
BASE_DIR = Path(__file__).resolve().parent
DEFAULT_OUTPUT_DIR = BASE_DIR / "output"
DEFAULT_CACHE_DIR = BASE_DIR / ".cache"

# Default Model & Voice Settings
DEFAULT_WHISPER_MODEL = "base"
DEFAULT_TTS_VOICE = "en-US-ChristopherNeural"
DEFAULT_TARGET_LANG = "en"

# Supported Whisper Models
SUPPORTED_WHISPER_MODELS = ["tiny", "base", "small", "medium", "large-v3"]

# Audio Settings
SAMPLE_RATE = 16000
AUDIO_CHANNELS = 1
