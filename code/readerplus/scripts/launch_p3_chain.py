from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
V3 = ROOT / "data" / "paired_math_v3"
BASE = V3 / "HOLDOUT200_SEALED.jsonl"
NEAR = V3 / "HOLDOUT200_nearmiss.jsonl"
LEAK = V3 / "HOLDOUT200_leakage.jsonl"

COMMANDS = [
    {
        "tag": "MATCHED_AB_P3_200",
        "argv": [
            str(ROOT / "scripts" / "run_matched_ab_dev200.py"),
            "--data", str(BASE),
            "--tag", "MATCHED_AB_P3_200",
        ],
    },
    {
        "tag": "READERPLUS_P3_RQ3_200",
        "argv": [
            str(ROOT / "scripts" / "run_rq3_leakage_50.py"),
            "--base", str(BASE),
            "--nearmiss", str(NEAR),
            "--leakage", str(LEAK),
            "--tag", "READERPLUS_P3_RQ3_200",
        ],
    },
    {
        "tag": "READERPLUS_P3_1024_T40",
        "argv": [
            str(ROOT / "scripts" / "run_paired_readerplus_1024.py"),
            "--data", str(BASE),
            "--fast", "0.4",
            "--tag", "READERPLUS_P3_1024_T40",
        ],
    },
    {
        "tag": "READERPLUS_P3_1024_FORCE_SLOW",
        "argv": [
            str(ROOT / "scripts" / "run_paired_readerplus_1024.py"),
            "--data", str(BASE),
            "--fast", "2.0",
            "--tag", "READERPLUS_P3_1024_FORCE_SLOW",
        ],
    },
]


def main() -> None:
    for spec in COMMANDS:
        cmd = [sys.executable, *spec["argv"]]
        print(json.dumps({"status": "launching", "tag": spec["tag"],
                          "now": time.strftime("%Y-%m-%d %H:%M:%S")}, ensure_ascii=False), flush=True)
        proc = subprocess.Popen(cmd, cwd=str(ROOT))
        code = proc.wait()
        print(json.dumps({"status": "finished", "tag": spec["tag"], "returncode": code},
                         ensure_ascii=False), flush=True)
        if code != 0:
            print(json.dumps({"status": "aborted", "tag": spec["tag"]}, ensure_ascii=False), flush=True)
            return
    print(json.dumps({"status": "all_done"}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
