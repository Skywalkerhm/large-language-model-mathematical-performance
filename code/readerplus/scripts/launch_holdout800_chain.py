from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

COMMANDS = [
    # Priority 1: full ReaderPlus-1024 base (the headline system result)
    {
        "tag": "READERPLUS_HOLDOUT800_READERPLUS1024_BASE",
        "argv": [
            str(ROOT / "scripts" / "run_paired_readerplus_1024.py"),
            "--data", "data/paired_math_v2/HOLDOUT800_SEALED.jsonl",
            "--tag", "READERPLUS_HOLDOUT800_READERPLUS1024_BASE",
        ],
    },
    # Priority 2: full ReaderPlus-1024 near-wrong
    {
        "tag": "READERPLUS_HOLDOUT800_READERPLUS1024_NEAR",
        "argv": [
            str(ROOT / "scripts" / "run_paired_readerplus_1024.py"),
            "--data", "data/paired_math_v2/rq3_leakage/HOLDOUT800_nearmiss.jsonl",
            "--tag", "READERPLUS_HOLDOUT800_READERPLUS1024_NEAR",
        ],
    },
    # Priority 3: A / B-direct / B-reason / C-ReaderV3 (base + near) + masked probe
    # Resumes from the 225 records already saved.
    {
        "tag": "READERPLUS_HOLDOUT800_RQ3",
        "argv": [
            str(ROOT / "scripts" / "run_rq3_leakage_50.py"),
            "--base", "data/paired_math_v2/HOLDOUT800_SEALED.jsonl",
            "--nearmiss", "data/paired_math_v2/rq3_leakage/HOLDOUT800_nearmiss.jsonl",
            "--leakage", "data/paired_math_v2/rq3_leakage/HOLDOUT800_leakage.jsonl",
            "--tag", "READERPLUS_HOLDOUT800_RQ3",
        ],
    },
]


def main() -> None:
    for spec in COMMANDS:
        cmd = [sys.executable, *spec["argv"]]
        print(
            json.dumps(
                {"status": "launching", "tag": spec["tag"], "cmd": cmd},
                ensure_ascii=False,
            ),
            flush=True,
        )
        proc = subprocess.Popen(cmd, cwd=str(ROOT))
        code = proc.wait()
        print(
            json.dumps(
                {"status": "finished", "tag": spec["tag"], "returncode": code},
                ensure_ascii=False,
            ),
            flush=True,
        )
        if code != 0:
            print(
                json.dumps(
                    {"status": "aborted", "tag": spec["tag"], "returncode": code},
                    ensure_ascii=False,
                ),
                flush=True,
            )
            return
    print(json.dumps({"status": "all_done"}, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
