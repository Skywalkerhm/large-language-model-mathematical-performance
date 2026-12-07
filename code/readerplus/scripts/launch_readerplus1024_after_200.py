from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
TRIGGER = REPORTS / "READERPLUS_RQ3_LEAKAGE_200.json"
TRIGGER_JSONL = REPORTS / "READERPLUS_RQ3_LEAKAGE_200.jsonl"

RUNS = [
    {
        "data": "data/paired_math_v2/DEV200.jsonl",
        "tag": "READERPLUS_200_READERPLUS1024_BASE",
    },
    {
        "data": "data/paired_math_v2/rq3_leakage/DEV200_nearmiss.jsonl",
        "tag": "READERPLUS_200_READERPLUS1024_NEAR",
    },
]


def trigger_ready() -> bool:
    if not TRIGGER.exists():
        return False
    # Also require the final summary to contain 200 records so we don't fire early.
    try:
        data = json.loads(TRIGGER.read_text(encoding="utf-8"))
        return int(data.get("summary", {}).get("count", 0)) >= 200
    except Exception:
        return False


def main() -> None:
    print(
        json.dumps(
            {"status": "waiting", "trigger": str(TRIGGER)},
            ensure_ascii=False,
        ),
        flush=True,
    )
    while not trigger_ready():
        time.sleep(60)
    print(
        json.dumps(
            {"status": "trigger_ready", "now": time.strftime("%Y-%m-%d %H:%M:%S")},
            ensure_ascii=False,
        ),
        flush=True,
    )
    # Let the just-finished 200-question process fully release GPU memory.
    time.sleep(30)
    for spec in RUNS:
        cmd = [
            sys.executable,
            str(ROOT / "scripts" / "run_paired_readerplus_1024.py"),
            "--data",
            str(ROOT / spec["data"]),
            "--tag",
            spec["tag"],
        ]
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
                    {"status": "aborted", "reason": "nonzero return code", "tag": spec["tag"]},
                    ensure_ascii=False,
                ),
                flush=True,
            )
            return
    print(
        json.dumps({"status": "all_done"}, ensure_ascii=False),
        flush=True,
    )


if __name__ == "__main__":
    main()
