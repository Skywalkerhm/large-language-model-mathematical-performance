from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
AUDIT = ROOT / "reports" / "audit"
TRIGGER = AUDIT / "MATCHED_AB_DEV200.json"

COMMANDS = [
    {
        "tag": "C4_READER_DEV200",
        "argv": [str(ROOT / "scripts" / "run_c4_dev200.py")],
    },
    {
        "tag": "MATCHED_NATIVE_DEV200",
        "argv": [
            str(ROOT / "scripts" / "run_matched_native_dev200.py"),
            "--tag", "MATCHED_NATIVE_DEV200",
        ],
    },
    {
        "tag": "READERPLUS_200_FORCE_SLOW",
        "argv": [
            str(ROOT / "scripts" / "run_paired_readerplus_1024.py"),
            "--data", "data/paired_math_v2/DEV200.jsonl",
            "--fast", "2.0",
            "--tag", "READERPLUS_200_FORCE_SLOW",
        ],
    },
]


def main() -> None:
    print(json.dumps({"status": "waiting", "trigger": str(TRIGGER)}, ensure_ascii=False), flush=True)
    while not TRIGGER.exists():
        time.sleep(60)
    print(json.dumps({"status": "trigger_ready", "now": time.strftime("%Y-%m-%d %H:%M:%S")},
                     ensure_ascii=False), flush=True)
    time.sleep(30)
    for spec in COMMANDS:
        cmd = [sys.executable, *spec["argv"]]
        print(json.dumps({"status": "launching", "tag": spec["tag"]}, ensure_ascii=False), flush=True)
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
