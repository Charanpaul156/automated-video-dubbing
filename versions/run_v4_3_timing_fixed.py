import asyncio
import json
import os
import re
import shutil
import time
import wave
from pathlib import Path

from versions.runner_common import BASE_DIR, MEDIA_SOURCES, translate_segments_fast, probe_mp4, print_run_report
from utils.segment_merger import merge_adjacent_segments
from utils.ffmpeg_utils import get_media_duration, adjust_audio_speed, mux_audio_video

VERSION_ID = "v4_3_timing_fixed"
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

def get_wav_dur(path: Path) -> float:
    if not path.exists():
        return 0.0
    try:
        with wave.open(str(path), "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            return frames / float(rate)
    except Exception:
        return 0.0

def synthesize_basic_tts(text: str, output_wav_path: Path, voice: str = "en-US-ChristopherNeural") -> bool:
    import edge_tts
    from utils.ffmpeg_utils import convert_audio_to_wav
    
    if not text or not text.strip() or not re.search(r'[\w\u0900-\u097F]', text):
        output_wav_path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(output_wav_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(bytes(16000 * 2 // 2))
        return False

    temp_mp3 = output_wav_path.with_suffix(".temp.mp3")
    try:
        async def _synth():
            comm = edge_tts.Communicate(text, voice)
            await comm.save(str(temp_mp3))
        
        asyncio.run(_synth())
        if temp_mp3.exists() and os.path.getsize(temp_mp3) > 0:
            convert_audio_to_wav(str(temp_mp3), str(output_wav_path))
            return True
        else:
            raise RuntimeError("Empty MP3 generated")
    except Exception:
        output_wav_path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(output_wav_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(16000)
            wf.writeframes(bytes(16000 * 2 // 2))
        return False
    finally:
        if temp_mp3.exists():
            try:
                os.remove(temp_mp3)
            except Exception:
                pass

def calculate_v4_3_timing(translated_segments, total_duration, source_tts_dir, run_cache_dir):
    tts_dir = run_cache_dir / "tts_segments"
    tts_dir.mkdir(parents=True, exist_ok=True)
    
    n = len(translated_segments)
    timing_records = []
    prev_placement_end = 0.0

    tts_requests = 0
    tts_failures = 0

    for i, seg in enumerate(translated_segments):
        orig_start = seg["start"]
        orig_end = seg["end"]
        orig_dur = max(0.1, orig_end - orig_start)
        text = seg["text"]

        if i < n - 1:
            next_orig_start = translated_segments[i+1]["start"]
        else:
            next_orig_start = total_duration

        source_gap = max(0.0, next_orig_start - orig_end)

        # 1. Fetch or synthesize TTS clip
        raw_tts_wav = tts_dir / f"segment_{i:04d}.wav"
        src_clip = source_tts_dir / f"segment_{i:04d}.wav"

        tts_requests += 1
        if src_clip.exists():
            clip_to_read = src_clip
        elif raw_tts_wav.exists():
            clip_to_read = raw_tts_wav
        else:
            success = synthesize_basic_tts(text, raw_tts_wav)
            if not success:
                tts_failures += 1
            clip_to_read = raw_tts_wav

        raw_tts_dur = get_wav_dur(clip_to_read)

        # 2. V4.3 Placement Algorithm
        if i == 0:
            placement_start = orig_start
        else:
            prev_orig_end = translated_segments[i-1]["end"]
            prev_source_gap = max(0.0, orig_start - prev_orig_end)
            
            if prev_source_gap < 0.5:
                # Consecutive speech with little/no genuine source pause:
                # Place immediately after previous TTS plus small natural gap (~0.10s)
                placement_start = prev_placement_end + 0.10
            else:
                # Genuine large pause between separate speech blocks:
                # Keep original first speech onset anchored to Whisper start
                placement_start = max(prev_placement_end + 0.05, orig_start)

        # Ensure no overlap with previous segment's end (Rule 5)
        placement_start = max(prev_placement_end + 0.05, placement_start)

        # Speed adjustment only if clip would overrun next genuine speech block
        if i < n - 1 and (next_orig_start - orig_end) >= 0.5:
            available_window = max(0.2, next_orig_start - placement_start)
            if raw_tts_dur > available_window and available_window > 0.2:
                speed_factor = min(1.35, raw_tts_dur / available_window)
            else:
                speed_factor = 1.0
        else:
            speed_factor = 1.0

        # Prepare final WAV clip
        clip_wav = clip_to_read
        if abs(speed_factor - 1.0) > 0.01:
            speed_adjusted_wav = tts_dir / f"segment_{i:04d}.speed.wav"
            src_speed_wav = source_tts_dir / f"segment_{i:04d}.speed.wav"
            if src_speed_wav.exists():
                clip_wav = src_speed_wav
            elif speed_adjusted_wav.exists():
                clip_wav = speed_adjusted_wav
            else:
                adjust_audio_speed(str(clip_to_read), str(speed_adjusted_wav), speed_factor, sample_rate=16000)
                clip_wav = speed_adjusted_wav

        actual_played_dur = get_wav_dur(clip_wav)
        placement_end = placement_start + actual_played_dur
        prev_placement_end = placement_end

        timing_records.append({
            "index": i,
            "orig_start": round(orig_start, 2),
            "orig_end": round(orig_end, 2),
            "orig_dur": round(orig_dur, 2),
            "next_orig_start": round(next_orig_start, 2),
            "source_gap": round(source_gap, 2),
            "text": text,
            "raw_tts_dur": round(raw_tts_dur, 2),
            "speed_factor": round(speed_factor, 2),
            "played_dur": round(actual_played_dur, 2),
            "placement_start": round(placement_start, 2),
            "placement_end": round(placement_end, 2),
            "clip_wav": str(clip_wav)
        })

    # 3. Compute final_gap and artificial_gap for Rule 9 Timing Diagnostic
    for i in range(n):
        rec = timing_records[i]
        if i < n - 1:
            rec["final_gap"] = round(timing_records[i+1]["placement_start"] - rec["placement_end"], 2)
        else:
            rec["final_gap"] = round(total_duration - rec["placement_end"], 2)
        rec["artificial_gap"] = max(0.0, round(rec["final_gap"] - rec["source_gap"], 2))

    return timing_records, tts_requests, tts_failures

def run_version_30min():
    run_key = "30_min"
    print(f"[{VERSION_ID}] Starting run: {run_key}...", flush=True)
    start_time = time.time()
    
    source = MEDIA_SOURCES[run_key]
    video_path = source["video"]
    transcript_path = source["transcript"]
    
    run_cache_dir = CACHE_BASE / run_key
    run_cache_dir.mkdir(parents=True, exist_ok=True)
    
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
        
    # 3. Calculate V4.3 Timing & Generate Timing Diagnostic (Rule 9)
    total_duration = get_media_duration(str(video_path))
    timing_records, tts_requests, tts_failures = calculate_v4_3_timing(
        translated_segments, total_duration, source["source_tts_dir"], run_cache_dir
    )
    
    # Save V4.3 Timing Diagnostic Report
    diag_path = run_cache_dir / "v4_3_timing_diagnostic.json"
    with open(diag_path, "w", encoding="utf-8") as f:
        json.dump(timing_records, f, indent=2)
    print(f"[{VERSION_ID}] Generated timing diagnostic report: {diag_path}", flush=True)

    # 4. Assemble PCM Audio Timeline using V4.3 Placement
    sample_rate = 16000
    pcm_buffer = bytearray(int((total_duration + 1.0) * sample_rate) * 2)

    for rec in timing_records:
        clip_wav = Path(rec["clip_wav"])
        placement_start = rec["placement_start"]
        start_sample = int(placement_start * sample_rate)
        try:
            with wave.open(str(clip_wav), "rb") as wf:
                clip_bytes = wf.readframes(wf.getnframes())
            start_byte = start_sample * 2
            end_byte = start_byte + len(clip_bytes)
            if end_byte > len(pcm_buffer):
                pcm_buffer.extend(bytearray(end_byte - len(pcm_buffer)))
            pcm_buffer[start_byte:end_byte] = clip_bytes
        except Exception as e:
            print(f"Warning inserting clip {clip_wav}: {e}", flush=True)

    dubbed_audio_path = run_cache_dir / "dubbed_audio.wav"
    target_bytes = int(total_duration * sample_rate) * 2
    final_pcm = bytes(pcm_buffer[:target_bytes])
    with wave.open(str(dubbed_audio_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(final_pcm)
        
    # 5. Multiplexing
    mux_audio_video(str(video_path), str(dubbed_audio_path), str(final_output_path))
    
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
    return report, timing_records

def run_version_2hour():
    run_key = "2_hour"
    print(f"[{VERSION_ID}] Starting run: {run_key}...", flush=True)
    start_time = time.time()
    
    source = MEDIA_SOURCES[run_key]
    video_path = source["video"]
    transcript_path = source["transcript"]
    
    run_cache_dir = CACHE_BASE / run_key
    run_cache_dir.mkdir(parents=True, exist_ok=True)
    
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
        
    # 3. Calculate V4.3 Timing & Generate Timing Diagnostic (Rule 9)
    total_duration = get_media_duration(str(video_path))
    timing_records, tts_requests, tts_failures = calculate_v4_3_timing(
        translated_segments, total_duration, source["source_tts_dir"], run_cache_dir
    )
    
    # Save V4.3 Timing Diagnostic Report
    diag_path = run_cache_dir / "v4_3_timing_diagnostic.json"
    with open(diag_path, "w", encoding="utf-8") as f:
        json.dump(timing_records, f, indent=2)
    print(f"[{VERSION_ID}] Generated timing diagnostic report: {diag_path}", flush=True)

    # 4. Assemble PCM Audio Timeline using V4.3 Placement
    sample_rate = 16000
    pcm_buffer = bytearray(int((total_duration + 1.0) * sample_rate) * 2)

    for rec in timing_records:
        clip_wav = Path(rec["clip_wav"])
        placement_start = rec["placement_start"]
        start_sample = int(placement_start * sample_rate)
        try:
            with wave.open(str(clip_wav), "rb") as wf:
                clip_bytes = wf.readframes(wf.getnframes())
            start_byte = start_sample * 2
            end_byte = start_byte + len(clip_bytes)
            if end_byte > len(pcm_buffer):
                pcm_buffer.extend(bytearray(end_byte - len(pcm_buffer)))
            pcm_buffer[start_byte:end_byte] = clip_bytes
        except Exception:
            pass

    dubbed_audio_path = run_cache_dir / "dubbed_audio.wav"
    target_bytes = int(total_duration * sample_rate) * 2
    final_pcm = bytes(pcm_buffer[:target_bytes])
    with wave.open(str(dubbed_audio_path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(final_pcm)
        
    # 5. Multiplexing
    mux_audio_video(str(video_path), str(dubbed_audio_path), str(final_output_path))
    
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
    return report, timing_records

def main():
    print(f"=== EXECUTION RUNNER: {VERSION_ID} ===", flush=True)
    r1, _ = run_version_30min()
    r2, _ = run_version_2hour()
    return r1, r2

if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1 and sys.argv[1] == "30_min":
        run_version_30min()
    elif len(sys.argv) > 1 and sys.argv[1] == "2_hour":
        run_version_2hour()
    else:
        main()
