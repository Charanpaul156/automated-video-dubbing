import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
BASE_DIR = Path(__file__).resolve().parent.parent

def main():
    v4_diag_path = BASE_DIR / "scratch" / "v4_timing_diagnosis.json"
    v42_diag_path = BASE_DIR / ".cache" / "v4_2_timing_fixed" / "30_min" / "v4_2_timing_diagnostic.json"

    with open(v4_diag_path, "r", encoding="utf-8") as f:
        v4_data = json.load(f)

    with open(v42_diag_path, "r", encoding="utf-8") as f:
        v42_data = json.load(f)

    print("=== V4.2 30-MIN GAP VERIFICATION & COMPARISON WITH V4 ===\n")
    
    # Sort V4 by artificial_extra_silence descending
    v4_sorted = sorted(v4_data, key=lambda x: x["artificial_extra_silence"], reverse=True)

    total_v4_extra = sum(x["artificial_extra_silence"] for x in v4_data if x["artificial_extra_silence"] > 0)
    
    v42_extra_list = []
    for d2 in v42_data:
        gap = d2.get("gap_to_next_tts", 0.0)
        src_gap = d2["source_gap"]
        extra = max(0.0, gap - src_gap)
        v42_extra_list.append(extra)
        
    total_v42_extra = sum(v42_extra_list)

    print(f"Total Artificial Extra Silence in V4:   {total_v4_extra:.2f} seconds")
    print(f"Total Artificial Extra Silence in V4.2: {total_v42_extra:.2f} seconds")
    print(f"Artificial Silence Reduction:           {total_v4_extra - total_v42_extra:.2f} seconds ({(1 - total_v42_extra/total_v4_extra)*100:.1f}% reduction!)\n")

    print("=== TOP 10 PROBLEMATIC V4 SEGMENTS - V4.2 IMPROVEMENT REPORT ===\n")
    for rank, d in enumerate(v4_sorted[:10], 1):
        idx = d["index"]
        d2 = v42_data[idx]
        gap2 = d2.get("gap_to_next_tts", 0.0)
        extra2 = max(0.0, gap2 - d2["source_gap"])
        
        print(f"Rank {rank}: Segment #{idx:03d}")
        print(f"  Whisper Start/End:            {d['whisper_start_end']} (Orig Dur: {d['orig_dur']:.2f}s)")
        print(f"  Next Seg Start:               {d['next_start']:.2f}s | Genuine Source Gap: {d['source_gap']:.2f}s")
        print(f"  Text:                         \"{d['text']}\"")
        print(f"  V4   Placement: {d['placement_start_end']} | TTS Gap: {d['actual_tts_gap']:.2f}s | Extra Silence: +{d['artificial_extra_silence']:.2f}s")
        print(f"  V4.2 Placement: {d2['placement_start']:.2f}s - {d2['placement_end']:.2f}s | Speed: {d2['speed_factor']:.2f}x | TTS Gap: {gap2:.2f}s | Extra Silence: +{extra2:.2f}s")
        print("-" * 85)

if __name__ == "__main__":
    main()
