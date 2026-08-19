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
    prev_placement_end = 0.0

    for i, seg in enumerate(segments):
        orig_start = seg["start"]
        orig_end = seg["end"]
        orig_dur = max(0.1, orig_end - orig_start)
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

        # V4.3 Placement Algorithm
        if i == 0:
            placement_start = orig_start
        else:
            prev_orig_end = segments[i-1]["end"]
            prev_source_gap = max(0.0, orig_start - prev_orig_end)
            
            if prev_source_gap < 0.5:
                # Consecutive speech with little/no genuine source pause
                # Place immediately after previous TTS + small natural gap (~0.10s)
                placement_start = prev_placement_end + 0.10
            else:
                # Genuine large pause between separate speech blocks
                # Keep original first speech onset anchored to Whisper start
                placement_start = max(prev_placement_end + 0.05, orig_start)

        # Ensure no overlap
        placement_start = max(prev_placement_end + 0.05, placement_start)

        # Speed adjustment if clip would overrun next genuine speech block
        if i < n - 1 and (next_orig_start - orig_end) >= 0.5:
            available_window = max(0.2, next_orig_start - placement_start)
            if raw_tts_dur > available_window and available_window > 0.2:
                speed_factor = min(1.35, raw_tts_dur / available_window)
            else:
                speed_factor = 1.0
        else:
            speed_factor = 1.0

        played_dur = raw_tts_dur / speed_factor if speed_factor > 0 else 0.0
        placement_end = placement_start + played_dur
        prev_placement_end = placement_end

        if i < n - 1:
            next_start_target = segments[i+1]["start"]
        else:
            next_start_target = total_video_dur

        results.append({
            "index": i,
            "orig_start": round(orig_start, 2),
            "orig_end": round(orig_end, 2),
            "orig_dur": round(orig_dur, 2),
            "next_orig_start": round(next_orig_start, 2),
            "source_gap": round(source_gap, 2),
            "text": text,
            "raw_tts_dur": round(raw_tts_dur, 2),
            "speed_factor": round(speed_factor, 2),
            "played_dur": round(played_dur, 2),
            "placement_start": round(placement_start, 2),
            "placement_end": round(placement_end, 2)
        })

    # Compute final_gap and artificial_gap
    for i in range(n):
        rec = results[i]
        if i < n - 1:
            rec["final_gap"] = round(results[i+1]["placement_start"] - rec["placement_end"], 2)
        else:
            rec["final_gap"] = round(total_video_dur - rec["placement_end"], 2)
        rec["artificial_gap"] = max(0.0, round(rec["final_gap"] - rec["source_gap"], 2))

    total_art_gap = sum(r["artificial_gap"] for r in results)
    print(f"V4.3 Total Artificial Gap Estimate across 102 segments: {total_art_gap:.2f} seconds")

    print("\n=== SAMPLE V4.3 TIMELINE (FIRST 20 SEGMENTS) ===")
    for r in results[:20]:
        print(f"Seg #{r['index']:02d} | Orig: {r['orig_start']:6.2f}s-{r['orig_end']:6.2f}s | V4.3 Placement: {r['placement_start']:6.2f}s-{r['placement_end']:6.2f}s | FinalGap: {r['final_gap']:5.2f}s | ArtifGap: {r['artificial_gap']:5.2f}s | Text: '{r['text'][:40]}'")

if __name__ == "__main__":
    main()
