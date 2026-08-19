import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding='utf-8')
BASE_DIR = Path(__file__).resolve().parent.parent

def main():
    with open(BASE_DIR / ".cache" / "v4_hindi_normalization" / "30_min" / "translated.json", "r", encoding="utf-8") as f:
        data = json.load(f)

    for i in range(25):
        s = data["segments"][i]
        next_s = data["segments"][i+1]["start"] if i < len(data["segments"])-1 else 1653.76
        gap = next_s - s["end"]
        print(f"Seg #{i:02d} | Start: {s['start']:6.2f}s | End: {s['end']:6.2f}s | Next: {next_s:6.2f}s | SourceGap: {gap:5.2f}s | Text: {s['text'][:55]}")

if __name__ == "__main__":
    main()
