import json
import time
from pathlib import Path

from versions.run_v1_original import run_version as run_v1
from versions.run_v2_segment_merging import run_version as run_v2
from versions.run_v3_transcription_validation import run_version as run_v3
from versions.run_v4_hindi_normalization import run_version as run_v4
from versions.run_v4_1_validated import run_version as run_v4_1

def main():
    start_all = time.time()
    all_reports = {}
    
    versions = [
        ("v1_original", run_v1),
        ("v2_segment_merging", run_v2),
        ("v3_transcription_validation", run_v3),
        ("v4_hindi_normalization", run_v4),
        ("v4_1_validated", run_v4_1)
    ]
    
    for v_id, runner in versions:
        print(f"\n==================================================", flush=True)
        print(f"   STARTING RUNS FOR VERSION: {v_id}", flush=True)
        print(f"==================================================\n", flush=True)
        
        rep_30 = runner("30_min")
        rep_2h = runner("2_hour")
        
        all_reports[v_id] = {
            "30_min": rep_30,
            "2_hour": rep_2h
        }
        
    total_time = time.time() - start_all
    print(f"\nALL 10 OUTPUTS GENERATED SUCCESSFULLY IN {total_time:.2f} seconds!\n", flush=True)
    
    # Save JSON results
    res_path = Path("output/all_versions_benchmark.json")
    with open(res_path, "w", encoding="utf-8") as f:
        json.dump(all_reports, f, indent=2)
    print(f"Benchmark metrics saved to: {res_path.resolve()}", flush=True)

if __name__ == "__main__":
    main()
