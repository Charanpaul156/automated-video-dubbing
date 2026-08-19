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

    # Option A: Centered within Whisper window
    # Option C: Boundary-guided placement with genuine gap protection
    
    opts_summary = {}

    for mode in ["centered", "boundary_guided"]:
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

            src_clip = src_tts_dir / f"segment_{i:04d}.wav"
            v4_clip = v4_tts_dir / f"segment_{i:04d}.wav"
            clip_path = src_clip if src_clip.exists() else (v4_clip if v4_clip.exists() else None)
            
            raw_tts_dur = get_wav_dur(clip_path) if clip_path else 0.0

            if mode == "centered":
                # If raw_tts_dur < orig_dur, center it within orig_window
                if raw_tts_dur < orig_dur:
                    offset = (orig_dur - raw_tts_dur) / 2.0
                    speed_factor = 1.0
                    played_dur = raw_tts_dur
                else:
                    offset = 0.0
                    available = max(0.2, next_orig_start - orig_start)
                    speed_factor = min(1.35, raw_tts_dur / available) if raw_tts_dur > available else 1.0
                    played_dur = raw_tts_dur / speed_factor if speed_factor > 0 else 0.0

                placement_start = max(current_time, orig_start + offset)
                placement_end = placement_start + played_dur

            elif mode == "boundary_guided":
                # Boundary-guided: Use next valid speech boundary to determine available timing
                # If TTS is shorter than Whisper window, start at orig_start + small initial offset
                # so speech is positioned naturally across the visual window
                available_window = max(0.2, next_orig_start - source_gap - orig_start)
                
                if raw_tts_dur > available_window:
                    speed_factor = min(1.35, raw_tts_dur / available_window)
                    played_dur = raw_tts_dur / speed_factor
                    offset = 0.0
                else:
                    speed_factor = 1.0
                    played_dur = raw_tts_dur
                    # If orig_dur is oversized (e.g. > played_dur + 1.0s), shift start slightly forward
                    excess_silence = max(0.0, orig_dur - played_dur)
                    offset = min(1.0, excess_silence * 0.25)

                placement_start = max(current_time, orig_start + offset)
                placement_end = placement_start + played_dur

            current_time = placement_end
            gap_to_next = round(next_orig_start - placement_end, 2)
            artificial_extra = round(gap_to_next - source_gap, 2)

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
                "gap_to_next": gap_to_next,
                "artificial_extra": artificial_extra
            })

        opts_summary[mode] = results

    # Print comparison for top 5 problematic segments
    print("=== PLACEMENT STRATEGY COMPARISON FOR PROBLEMATIC SEGMENTS ===\n")
    top_problem_indices = [96, 32, 77, 29, 81]
    
    for idx in top_problem_indices:
        c = opts_summary["centered"][idx]
        b = opts_summary["boundary_guided"][idx]
        print(f"Segment #{idx:03d} | Orig: {c['orig_start']}s - {c['orig_end']}s (Dur {c['orig_dur']}s) | SourceGap: {c['source_gap']}s")
        print(f"  Text: \"{c['text']}\"")
        print(f"  CENTERED Mode:        Placement {c['placement_start']}s - {c['placement_end']}s | GapToNext: {c['gap_to_next']}s | ExtraSilence: {c['artificial_extra']}s")
        print(f"  BOUNDARY_GUIDED Mode: Placement {b['placement_start']}s - {b['placement_end']}s | GapToNext: {b['gap_to_next']}s | ExtraSilence: {b['artificial_extra']}s")
        print("-" * 85)

if __name__ == "__main__":
    main()
