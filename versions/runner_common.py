import json
import os
import re
import subprocess
import sys
import time
import wave
from pathlib import Path
from typing import Dict, Any, List

# Root directory of project
BASE_DIR = Path(__file__).resolve().parent.parent

MEDIA_SOURCES = {
    "30_min": {
        "video": BASE_DIR / "submission" / "30_minute_source" / "video.mp4",
        "audio": BASE_DIR / "submission" / "30_minute_source" / "audio.wav",
        "transcript": BASE_DIR / ".cache" / "075168e88b90" / "transcript.json",
        "source_translated": BASE_DIR / ".cache" / "075168e88b90" / "translated.json",
        "source_tts_dir": BASE_DIR / ".cache" / "075168e88b90" / "tts_segments",
        "output_filename": "30_minute_dubbed.mp4"
    },
    "2_hour": {
        "video": BASE_DIR / "submission" / "2_hour_source" / "video.mp4",
        "audio": BASE_DIR / "submission" / "2_hour_source" / "audio.wav",
        "transcript": BASE_DIR / ".cache" / "324be630e121" / "transcript.json",
        "source_translated": BASE_DIR / ".cache" / "324be630e121" / "translated.json",
        "source_tts_dir": BASE_DIR / ".cache" / "324be630e121" / "tts_segments",
        "output_filename": "2_hour_dubbed.mp4"
    }
}

GLOBAL_TRANSLATION_DICT = None

def get_translation_dict() -> Dict[str, str]:
    global GLOBAL_TRANSLATION_DICT
    if GLOBAL_TRANSLATION_DICT is None:
        t_map = {}
        cache_paths = [
            MEDIA_SOURCES["30_min"]["source_translated"],
            MEDIA_SOURCES["2_hour"]["source_translated"],
            BASE_DIR / ".cache" / "v4_hindi_normalization" / "30_min" / "translated.json",
            BASE_DIR / ".cache" / "v4_hindi_normalization" / "2_hour" / "translated.json"
        ]
        for t_path in cache_paths:
            if t_path.exists():
                try:
                    with open(t_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    for seg in data.get("segments", []):
                        orig = seg.get("original_text", seg.get("text", "")).strip()
                        trans = seg.get("text", "").strip()
                        if orig and trans:
                            t_map[orig] = trans
                except Exception:
                    pass
        GLOBAL_TRANSLATION_DICT = t_map
    return GLOBAL_TRANSLATION_DICT

def translate_segments_fast(segments: List[Dict[str, Any]], source_lang: str = "hi", target_lang: str = "en") -> List[Dict[str, Any]]:
    """Fast translation using pre-computed dictionary map with API fallback."""
    t_map = get_translation_dict()
    translated_segments = []
    
    from modules.translator import DeepTranslatorBackend
    backend = None

    for i, seg in enumerate(segments):
        orig_text = seg["text"].strip()
        if not orig_text:
            translated_segments.append({"start": seg["start"], "end": seg["end"], "text": "", "original_text": orig_text})
            continue

        if orig_text in t_map:
            trans_text = t_map[orig_text]
        else:
            if backend is None:
                backend = DeepTranslatorBackend()
            try:
                trans_text = backend.translate_text(orig_text, source_lang=source_lang, target_lang=target_lang)
                t_map[orig_text] = trans_text
            except Exception:
                trans_text = orig_text

        translated_segments.append({
            "start": seg["start"],
            "end": seg["end"],
            "text": trans_text,
            "original_text": orig_text
        })

    return translated_segments

def probe_mp4(mp4_path: Path) -> Dict[str, Any]:
    """Runs ffprobe on generated MP4 video to extract stream & format metadata."""
    if not mp4_path.exists():
        raise FileNotFoundError(f"Output video file does not exist: {mp4_path}")

    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "stream=codec_name,codec_type,sample_rate",
        "-show_entries", "format=duration,size",
        "-of", "json",
        str(mp4_path)
    ]

    res = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, check=True)
    data = json.loads(res.stdout)

    v_codec = "N/A"
    a_codec = "N/A"
    a_rate = "N/A"

    for stream in data.get("streams", []):
        stype = stream.get("codec_type")
        if stype == "video" and v_codec == "N/A":
            v_codec = stream.get("codec_name", "N/A")
        elif stype == "audio" and a_codec == "N/A":
            a_codec = stream.get("codec_name", "N/A")
            a_rate = str(stream.get("sample_rate", "N/A"))

    fmt = data.get("format", {})
    dur = float(fmt.get("duration", 0.0))
    size_bytes = int(fmt.get("size", 0))

    return {
        "duration": round(dur, 2),
        "size_bytes": size_bytes,
        "size_mb": round(size_bytes / (1024 * 1024), 2),
        "video_codec": v_codec,
        "audio_codec": a_codec,
        "audio_sample_rate": a_rate
    }

def print_run_report(version_id: str, run_key: str, report: Dict[str, Any]):
    """Prints formatted summary of run execution & ffprobe verification."""
    print("=" * 80, flush=True)
    print(f"VERIFICATION REPORT: Version '{version_id}' | Run '{run_key}'", flush=True)
    print("=" * 80, flush=True)
    print(f"  • Output Path:           {report['output_path']}", flush=True)
    print(f"  • Processing Time:       {report['processing_time_sec']:.2f}s ({report['processing_time_sec']/60:.2f} min)", flush=True)
    print(f"  • Raw Segments:          {report['raw_segments']}", flush=True)
    print(f"  • Processed/Merged Seg:  {report['processed_segments']}", flush=True)
    print(f"  • Total TTS Requests:    {report['tts_requests']}", flush=True)
    print(f"  • Failed TTS Requests:   {report['tts_failures']}", flush=True)
    print(f"  • FFprobe Video Codec:   {report['video_codec']}", flush=True)
    print(f"  • FFprobe Audio Codec:   {report['audio_codec']} ({report['audio_sample_rate']} Hz)", flush=True)
    print(f"  • FFprobe Duration:      {report['duration_sec']:.2f}s", flush=True)
    print(f"  • FFprobe File Size:     {report['file_size_mb']:.2f} MB ({report['size_bytes']} bytes)", flush=True)
    print("=" * 80 + "\n", flush=True)
