import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
BASE_DIR = Path(__file__).resolve().parent.parent

def main():
    v4_diag_path = BASE_DIR / "scratch" / "v4_timing_diagnosis.json"
    v42_diag_path = BASE_DIR / ".cache" / "v4_2_timing_fixed" / "30_min" / "v4_2_timing_diagnostic.json"
    v43_diag_path = BASE_DIR / ".cache" / "v4_3_timing_fixed" / "30_min" / "v4_3_timing_diagnostic.json"

    with open(v4_diag_path, "r", encoding="utf-8") as f:
        v4_data = json.load(f)

    with open(v42_diag_path, "r", encoding="utf-8") as f:
        v42_data = json.load(f)

    with open(v43_diag_path, "r", encoding="utf-8") as f:
        v43_data = json.load(f)

    total_v4_artif = sum(x["artificial_extra_silence"] for x in v4_data if x["artificial_extra_silence"] > 0)
    
    total_v42_artif = 0.0
    for d2 in v42_data:
        gap = d2.get("gap_to_next_tts", 0.0)
        src_gap = d2["source_gap"]
        total_v42_artif += max(0.0, gap - src_gap)

    total_v43_artif = sum(x.get("artificial_gap", 0.0) for x in v43_data)

    print("=== V4 vs V4.2 vs V4.3 ARTIFICIAL GAP REDUCTION SUMMARY ===\n")
    print(f"Total Artificial Extra Silence in V4:   {total_v4_artif:6.2f} seconds")
    print(f"Total Artificial Extra Silence in V4.2: {total_v42_artif:6.2f} seconds")
    print(f"Total Artificial Extra Silence in V4.3: {total_v43_artif:6.2f} seconds")
    print(f"V4.3 Reduction vs V4:                   {total_v4_artif - total_v43_artif:6.2f} seconds ({(1 - total_v43_artif/total_v4_artif)*100:.1f}% reduction!)")
    print(f"V4.3 Reduction vs V4.2:                 {total_v42_artif - total_v43_artif:6.2f} seconds\n")

    print("=== TOP 10 PROBLEMATIC V4 SEGMENTS - V4.3 TIMING COMPARISON ===\n")
    v4_sorted = sorted(v4_data, key=lambda x: x["artificial_extra_silence"], reverse=True)
    
    for rank, d in enumerate(v4_sorted[:10], 1):
        idx = d["index"]
        d2 = v42_data[idx]
        d3 = v43_data[idx]
        gap2 = d2.get("gap_to_next_tts", 0.0)
        extra2 = max(0.0, gap2 - d2["source_gap"])
        
        print(f"Rank {rank}: Segment #{idx:03d}")
        print(f"  Whisper Start/End:            {d['whisper_start_end']} (Orig Dur: {d['orig_dur']:.2f}s)")
        print(f"  Next Seg Start:               {d['next_start']:.2f}s | Genuine Source Gap: {d['source_gap']:.2f}s")
        print(f"  Text:                         \"{d['text']}\"")
        print(f"  V4   Placement: {d['placement_start_end']} | TTS Gap: {d['actual_tts_gap']:.2f}s | Extra Silence: +{d['artificial_extra_silence']:.2f}s")
        print(f"  V4.2 Placement: {d2['placement_start']:.2f}s - {d2['placement_end']:.2f}s | TTS Gap: {gap2:.2f}s | Extra Silence: +{extra2:.2f}s")
        print(f"  V4.3 Placement: {d3['placement_start']:.2f}s - {d3['placement_end']:.2f}s | TTS Gap: {d3['final_gap']:.2f}s | Extra Silence: +{d3['artificial_gap']:.2f}s")
        print("-" * 90)

if __name__ == "__main__":
    main()
