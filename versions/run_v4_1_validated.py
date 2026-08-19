import json
import os
import re
import shutil
import time
from pathlib import Path

from versions.runner_common import BASE_DIR, MEDIA_SOURCES, translate_segments_fast, probe_mp4, print_run_report
from utils.segment_merger import merge_adjacent_segments
from modules.tts import EdgeTTSBackend
from modules.dubber import AudioVideoDubber
from utils.ffmpeg_utils import get_media_duration

VERSION_ID = "v4_1_validated"
OUTPUT_DIR = BASE_DIR / "output" / VERSION_ID
CACHE_BASE = BASE_DIR / ".cache" / VERSION_ID

HINDI_NUMERAL_MAP = {
    '०': '0', '१': '1', '२': '2', '३': '3', '४': '4',
    '५': '5', '६': '6', '७': '7', '८': '8', '९': '9'
}

def normalize_hindi_text(text: str) -> str:
    for dev_digit, ascii_digit in HINDI_NUMERAL_MAP.items():
        text = text.replace(dev_digit, ascii_digit)
    text = text.replace('।', '.')
    text = re.sub(r'\s+', ' ', text)
    return text.strip()

def validate_and_clean_segment(text: str) -> str:
    cleaned = re.sub(r'\[.*?\]|\(.*?\)', '', text)
    return cleaned.strip()

def run_version(run_key: str):
    print(f"[{VERSION_ID}] Starting run: {run_key}...", flush=True)
    start_time = time.time()
    
    source = MEDIA_SOURCES[run_key]
    video_path = source["video"]
    audio_path = source["audio"]
    transcript_path = source["transcript"]
    
    run_cache_dir = CACHE_BASE / run_key
    run_cache_dir.mkdir(parents=True, exist_ok=True)
    tts_dir = run_cache_dir / "tts_segments"
    tts_dir.mkdir(exist_ok=True)
    
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    final_output_path = OUTPUT_DIR / source["output_filename"]
    
    # 1. Load Raw Transcription, Merge, Validate & Normalize Hindi Text
    with open(transcript_path, "r", encoding="utf-8") as f:
        data = json.load(f)
    raw_segments = data["segments"]
    source_lang = data.get("language", "hi")
    raw_count = len(raw_segments)
    
    merged_segments = merge_adjacent_segments(raw_segments)
    
    normalized_segments = []
    for seg in merged_segments:
        cleaned_text = validate_and_clean_segment(seg["text"])
        if cleaned_text:
            norm_text = normalize_hindi_text(cleaned_text)
            if norm_text:
                s_copy = dict(seg)
                s_copy["text"] = norm_text
                normalized_segments.append(s_copy)
                
    processed_count = len(normalized_segments)
    
    # 2. Translation
    translated_segments = translate_segments_fast(normalized_segments, source_lang=source_lang, target_lang="en")
    
    with open(run_cache_dir / "translated.json", "w", encoding="utf-8") as f:
        json.dump({"target_language": "en", "segments": translated_segments}, f, indent=2)
        
    # Pre-copy clips if present in source_tts_dir
    for i in range(len(translated_segments)):
        src_clip = source["source_tts_dir"] / f"segment_{i:04d}.wav"
        dest_clip = tts_dir / f"segment_{i:04d}.wav"
        if src_clip.exists() and not dest_clip.exists():
            shutil.copy2(src_clip, dest_clip)

    # 3. Production TTS & Hybrid Timeline Synchronization
    class IsolatedCacheManager:
        def __init__(self, cdir: Path):
            self.dir = cdir
            self.tts_dir = tts_dir
        @property
        def video_path(self): return video_path
        @property
        def audio_path(self): return audio_path
        @property
        def dubbed_audio_path(self): return self.dir / "dubbed_audio.wav"
        def get_tts_segment_path(self, idx: int): return self.tts_dir / f"segment_{idx:04d}.wav"

    iso_cache_mgr = IsolatedCacheManager(run_cache_dir)
    tts_backend = EdgeTTSBackend()
    dubber = AudioVideoDubber(tts_backend=tts_backend)
    
    result_video = dubber.process_and_assemble(
        translated_segments=translated_segments,
        video_path=video_path,
        cache_mgr=iso_cache_mgr,
        output_video_path=final_output_path,
        voice="en-US-ChristopherNeural",
        force=False
    )
    
    tts_requests = processed_count
    tts_failures = tts_backend.failed_segments_count
    
    elapsed = time.time() - start_time
    probe_meta = probe_mp4(final_output_path)
    
    report = {
        "output_path": str(final_output_path),
        "processing_time_sec": elapsed,
        "raw_segments": raw_count,
        "processed_segments": processed_count,
        "tts_requests": tts_requests,
        "tts_failures": tts_failures,
        "duration_sec": probe_meta["duration"],
        "size_bytes": probe_meta["size_bytes"],
        "file_size_mb": probe_meta["size_mb"],
        "video_codec": probe_meta["video_codec"],
        "audio_codec": probe_meta["audio_codec"],
        "audio_sample_rate": probe_meta["audio_sample_rate"]
    }
    
    print_run_report(VERSION_ID, run_key, report)
    return report

def main():
    print(f"=== EXECUTION RUNNER: {VERSION_ID} ===", flush=True)
    r1 = run_version("30_min")
    r2 = run_version("2_hour")
    return r1, r2

if __name__ == "__main__":
    main()
