import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
BASE_DIR = Path(__file__).resolve().parent.parent

def main():
    with open(BASE_DIR / "scratch" / "v4_timing_diagnosis.json", "r", encoding="utf-8") as f:
        v4_data = json.load(f)

    with open(BASE_DIR / "scratch" / "v4_2_timing_sim.json", "r", encoding="utf-8") as f:
        v42_data = json.load(f)

    print("=== V4 vs V4.2 TIMING COMPARISON (TOP 10 SILENCE GAPS IN V4) ===\n")
    
    # Sort by V4 artificial_extra_silence descending
    v4_sorted = sorted(v4_data, key=lambda x: x["artificial_extra_silence"], reverse=True)

    for rank, d in enumerate(v4_sorted[:10], 1):
        idx = d["index"]
        d2 = v42_data[idx]
        print(f"Rank {rank}: Segment #{idx:03d}")
        print(f"  Whisper Start/End:            {d['whisper_start_end']} (Orig Dur: {d['orig_dur']:.2f}s)")
        print(f"  Next Seg Start:               {d['next_start']:.2f}s | Source Gap: {d['source_gap']:.2f}s")
        print(f"  Text:                         \"{d['text']}\"")
        print(f"  V4   Placement: {d['placement_start_end']} | TTS Gap: {d['actual_tts_gap']:.2f}s | Extra Silence: +{d['artificial_extra_silence']:.2f}s")
        print(f"  V4.2 Placement: {d2['placement_start']:.2f}s - {d2['placement_end']:.2f}s | Speed: {d2['speed_factor']:.2f}x | TTS Gap: {d2['gap_to_next']:.2f}s")
        print("-" * 80)

if __name__ == "__main__":
    main()
