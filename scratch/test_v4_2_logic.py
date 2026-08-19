import json
import wave
import sys
import os
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
BASE_DIR = Path(__file__).resolve().parent.parent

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

def main():
    v4_translated_path = BASE_DIR / ".cache" / "v4_hindi_normalization" / "30_min" / "translated.json"
    v4_tts_dir = BASE_DIR / ".cache" / "v4_hindi_normalization" / "30_min" / "tts_segments"
    src_tts_dir = BASE_DIR / ".cache" / "075168e88b90" / "tts_segments"

    with open(v4_translated_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    segments = data["segments"]
    n = len(segments)
    total_video_dur = 1653.76

    results = []
    
    current_time = 0.0

    for i, seg in enumerate(segments):
        orig_start = seg["start"]
        orig_end = seg["end"]
        orig_dur = orig_end - orig_start
        text = seg["text"]

        if i < n - 1:
            next_orig_start = segments[i+1]["start"]
        else:
            next_orig_start = total_video_dur

        source_gap = max(0.0, next_orig_start - orig_end)

        # Get raw TTS clip duration
        src_clip = src_tts_dir / f"segment_{i:04d}.wav"
        v4_clip = v4_tts_dir / f"segment_{i:04d}.wav"
        clip_path = src_clip if src_clip.exists() else (v4_clip if v4_clip.exists() else None)
        
        raw_tts_dur = get_wav_dur(clip_path) if clip_path else 0.0

        # Placement logic for V4.2:
        # 1. Start placement at orig_start, but ensure it doesn't start before previous segment's end + 0.05s
        placement_start = max(orig_start, current_time)
        
        # 2. Maximum available window before next segment's start boundary
        # If there's a genuine source gap after orig_end, max_allowed_end is next_orig_start - source_gap.
        # But max_allowed_end must never exceed next_orig_start.
        max_allowed_end = next_orig_start
        
        available_window = max(0.2, max_allowed_end - placement_start)
        
        # Determine speed adjustment
        if raw_tts_dur > available_window:
            # TTS is longer than available window -> speed up up to 1.35x
            speed_factor = min(1.35, raw_tts_dur / available_window)
        elif raw_tts_dur > orig_dur and orig_dur > 0.2:
            # TTS is longer than Whisper window -> speed up slightly to fit orig_dur if needed
            speed_factor = min(1.35, raw_tts_dur / orig_dur)
        else:
            # Natural speed
            speed_factor = 1.0
            
        played_dur = raw_tts_dur / speed_factor if speed_factor > 0 else 0.0
        placement_end = placement_start + played_dur

        # Ensure no overlap with next segment
        if placement_end > next_orig_start:
            # Clamp played_dur if possible or push next_orig_start
            actual_gap_to_next = 0.0
        else:
            actual_gap_to_next = next_orig_start - placement_end

        current_time = placement_end

        results.append({
            "index": i,
            "orig_start": orig_start,
            "orig_end": orig_end,
            "orig_dur": round(orig_dur, 2),
            "next_orig_start": round(next_orig_start, 2),
            "source_gap": round(source_gap, 2),
            "text": text,
            "raw_tts_dur": round(raw_tts_dur, 2),
            "speed_factor": round(speed_factor, 2),
            "played_dur": round(played_dur, 2),
            "placement_start": round(placement_start, 2),
            "placement_end": round(placement_end, 2),
            "gap_to_next": round(actual_gap_to_next, 2)
        })

    print(f"Processed {len(results)} segments.")
    with open(BASE_DIR / "scratch" / "v4_2_timing_sim.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

if __name__ == "__main__":
    main()
