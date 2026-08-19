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

VERSION_ID = "v4_hindi_normalization"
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
        
    # 3. TTS Synthesis & Assembly
    total_duration = get_media_duration(str(video_path))
    sample_rate = 16000
    pcm_buffer = bytearray(int((total_duration + 1.0) * sample_rate) * 2)
    
    tts_requests = 0
    tts_failures = 0
    
    for i, seg in enumerate(translated_segments):
        seg_start = seg["start"]
        seg_end = seg["end"]
        text = seg["text"]
        
        target_duration = max(0.2, seg_end - seg_start)
        raw_tts_wav = tts_dir / f"segment_{i:04d}.wav"
        src_clip = source["source_tts_dir"] / f"segment_{i:04d}.wav"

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

        tts_duration = get_media_duration(str(clip_to_read))
        clip_wav = clip_to_read

        if tts_duration > target_duration and tts_duration > 0.1:
            speed_adjusted_wav = raw_tts_wav.with_suffix(".speed.wav")
            src_speed_wav = src_clip.with_suffix(".speed.wav")
            if src_speed_wav.exists():
                clip_wav = src_speed_wav
            elif speed_adjusted_wav.exists():
                clip_wav = speed_adjusted_wav
            else:
                speed_factor = tts_duration / target_duration
                adjust_audio_speed(str(clip_to_read), str(speed_adjusted_wav), speed_factor, sample_rate=sample_rate)
                clip_wav = speed_adjusted_wav
            
        start_sample = int(seg_start * sample_rate)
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
    return report

def main():
    print(f"=== EXECUTION RUNNER: {VERSION_ID} ===", flush=True)
    r1 = run_version("30_min")
    r2 = run_version("2_hour")
    return r1, r2

if __name__ == "__main__":
    main()
