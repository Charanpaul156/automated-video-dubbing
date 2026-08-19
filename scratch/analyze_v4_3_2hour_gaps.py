import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
BASE_DIR = Path(__file__).resolve().parent.parent

def main():
    v4_2h_path = BASE_DIR / ".cache" / "v4_hindi_normalization" / "2_hour" / "translated.json"
    v43_2h_diag = BASE_DIR / ".cache" / "v4_3_timing_fixed" / "2_hour" / "v4_3_timing_diagnostic.json"

    with open(v43_2h_diag, "r", encoding="utf-8") as f:
        v43_data = json.load(f)

    total_v43_artif = sum(x.get("artificial_gap", 0.0) for x in v43_data)
    total_raw_dur = sum(x["raw_tts_dur"] for x in v43_data)

    print("=== V4.3 2-HOUR TIMING & GAP DIAGNOSTIC SUMMARY ===")
    print(f"Total Merged Segments:                  {len(v43_data)}")
    print(f"Total TTS Speech Duration:              {total_raw_dur:.2f} seconds ({total_raw_dur/60:.2f} min)")
    print(f"Total Artificial Extra Gap in V4.3:     {total_v43_artif:.2f} seconds ({total_v43_artif/60:.2f} min)")

if __name__ == "__main__":
    main()
