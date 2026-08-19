import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
BASE_DIR = Path(__file__).resolve().parent.parent

def main():
    with open(BASE_DIR / "scratch" / "v4_timing_diagnosis.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    # Sort by artificial_extra_silence descending to see the biggest artificial timing problems
    sorted_by_extra = sorted(data, key=lambda x: x["artificial_extra_silence"], reverse=True)

    print("=== TOP 10 LARGEST ARTIFICIAL SILENCE GAPS (EXTRA UNNATURAL SILENCE) IN V4 ===\n")
    for rank, d in enumerate(sorted_by_extra[:10], 1):
        print(f"Rank {rank}: Segment #{d['index']:03d}")
        print(f"  1. Whisper Start/End:               {d['whisper_start_end']}")
        print(f"  2. Original Segment Duration:       {d['orig_dur']:.2f}s")
        print(f"  3. Next Segment Start:              {d['next_start']:.2f}s")
        print(f"  4. Genuine Source Gap:              {d['source_gap']:.2f}s")
        print(f"  5. English Translated Text:         \"{d['text']}\"")
        print(f"  6. TTS WAV Duration:                {d['tts_dur']:.2f}s (Played: {d['played_dur']:.2f}s)")
        print(f"  7. Actual TTS Placement Start/End:  {d['placement_start_end']}")
        print(f"  8. Gap to Next TTS Start:           {d['actual_tts_gap']:.2f}s")
        print(f"  --> Artificial Extra Silence:      +{d['artificial_extra_silence']:.2f}s")
        print("-" * 75)

    print("\n=== TOP 10 LARGEST TOTAL SILENCE GAPS BETWEEN TTS CLIPS IN V4 ===\n")
    sorted_by_gap = sorted(data, key=lambda x: x["actual_tts_gap"], reverse=True)
    for rank, d in enumerate(sorted_by_gap[:10], 1):
        print(f"Rank {rank}: Segment #{d['index']:03d}")
        print(f"  1. Whisper Start/End:               {d['whisper_start_end']}")
        print(f"  2. Original Segment Duration:       {d['orig_dur']:.2f}s")
        print(f"  3. Next Segment Start:              {d['next_start']:.2f}s")
        print(f"  4. Genuine Source Gap:              {d['source_gap']:.2f}s")
        print(f"  5. English Translated Text:         \"{d['text']}\"")
        print(f"  6. TTS WAV Duration:                {d['tts_dur']:.2f}s (Played: {d['played_dur']:.2f}s)")
        print(f"  7. Actual TTS Placement Start/End:  {d['placement_start_end']}")
        print(f"  8. Gap to Next TTS Start:           {d['actual_tts_gap']:.2f}s")
        print(f"  --> Artificial Extra Silence:      +{d['artificial_extra_silence']:.2f}s")
        print("-" * 75)

if __name__ == "__main__":
    main()
