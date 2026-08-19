import json
import wave
import sys
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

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
    print(f"Total V4 30-min segments: {n}")

    diagnostics = []

    for i, seg in enumerate(segments):
        start = seg["start"]
        end = seg["end"]
        orig_dur = round(end - start, 3)
        text = seg["text"]
        
        if i < n - 1:
            next_start = segments[i+1]["start"]
        else:
            next_start = 1653.76 # Video end
            
        source_gap = round(next_start - end, 3)
        
        src_clip = src_tts_dir / f"segment_{i:04d}.wav"
        v4_clip = v4_tts_dir / f"segment_{i:04d}.wav"
        
        if src_clip.exists():
            clip_path = src_clip
        elif v4_clip.exists():
            clip_path = v4_clip
        else:
            clip_path = None
            
        if clip_path and clip_path.exists():
            tts_dur = get_wav_dur(clip_path)
            speed_clip = clip_path.with_suffix(".speed.wav")
            v4_speed_clip = v4_clip.with_suffix(".speed.wav")
            
            if speed_clip.exists():
                final_clip = speed_clip
            elif v4_speed_clip.exists():
                final_clip = v4_speed_clip
            else:
                final_clip = clip_path
                
            played_dur = get_wav_dur(final_clip)
        else:
            tts_dur = 0.0
            played_dur = 0.0
            
        placement_start = start
        placement_end = round(start + played_dur, 3)
        
        if i < n - 1:
            next_placement_start = segments[i+1]["start"]
        else:
            next_placement_start = 1653.76
            
        actual_tts_gap = round(next_placement_start - placement_end, 3)
        artificial_extra_silence = round(actual_tts_gap - max(0.0, source_gap), 3)
        
        diagnostics.append({
            "index": i,
            "start": start,
            "end": end,
            "whisper_start_end": f"{start:.2f}s - {end:.2f}s",
            "orig_dur": orig_dur,
            "next_start": round(next_start, 2),
            "source_gap": source_gap,
            "text": text,
            "tts_dur": round(tts_dur, 2),
            "played_dur": round(played_dur, 2),
            "placement_start": placement_start,
            "placement_end": placement_end,
            "placement_start_end": f"{placement_start:.2f}s - {placement_end:.2f}s",
            "actual_tts_gap": actual_tts_gap,
            "artificial_extra_silence": artificial_extra_silence
        })

    # Save full diagnosis JSON
    diag_out = BASE_DIR / "scratch" / "v4_timing_diagnosis.json"
    with open(diag_out, "w", encoding="utf-8") as f:
        json.dump(diagnostics, f, indent=2)
        
    print(f"Saved full timing diagnosis to: {diag_out}")

if __name__ == "__main__":
    main()
