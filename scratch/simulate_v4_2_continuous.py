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
    
    current_end = 0.0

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
        if i == 0:
            placement_start = orig_start
        else:
            prev_source_gap = max(0.0, orig_start - segments[i-1]["end"])
            if prev_source_gap >= 0.5:
                # Genuine pause in source -> preserve genuine pause
                placement_start = max(orig_start, current_end + prev_source_gap)
            else:
                # Continuous speech -> natural 0.25s pause
                placement_start = current_end + 0.25
                
        # Check if placement_start + raw_tts_dur exceeds next_orig_start when a genuine gap is coming up
        available_window = max(0.2, next_orig_start - placement_start)
        
        if raw_tts_dur > available_window and available_window > 0.2:
            speed_factor = min(1.35, raw_tts_dur / available_window)
        else:
            speed_factor = 1.0
            
        played_dur = raw_tts_dur / speed_factor if speed_factor > 0 else 0.0
        placement_end = placement_start + played_dur
        
        current_end = placement_end
        
        if i < n - 1:
            gap_to_next_start = segments[i+1]["start"] - placement_end
        else:
            gap_to_next_start = total_video_dur - placement_end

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
            "gap_to_next_start": round(gap_to_next_start, 2)
        })

    print(f"Processed {len(results)} segments.")
    
    # Print sample timeline for first 15 segments
    print("\n=== FIRST 15 SEGMENTS V4.2 PLACEMENT TIMELINE ===")
    for r in results[:15]:
        print(f"Seg #{r['index']:02d} | Orig: {r['orig_start']:6.2f}s - {r['orig_end']:6.2f}s | V4.2 Placement: {r['placement_start']:6.2f}s - {r['placement_end']:6.2f}s | Speed: {r['speed_factor']:.2f}x | Text: '{r['text'][:45]}'")
        
    with open(BASE_DIR / "scratch" / "v4_2_timing_sim_continuous.json", "w", encoding="utf-8") as f:
        json.dump(results, f, indent=2)

if __name__ == "__main__":
    main()
