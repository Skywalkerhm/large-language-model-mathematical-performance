"""List tasks whose latest full run had a 4B parse HTTP error."""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TRACE = ROOT / "reports" / "latch_tau2_binary_trace.jsonl"
OUT = ROOT / "data" / "tau2_parsefix_tasks.json"


def main() -> int:
    latest: dict[tuple[str, str], dict] = {}
    for line in TRACE.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        record = json.loads(line)
        if str(record.get("created_at", "")) < "2026-11-06T09:07:00":
            continue
        key = (str(record.get("domain")), str(record.get("task_id")))
        latest[key] = record
    grouped: dict[str, list[str]] = defaultdict(list)
    for (domain, task_id), record in latest.items():
        if record.get("error"):
            grouped[domain].append(task_id)
    output = {
        "source": str(TRACE),
        "rule": "latest c3 record with non-null error",
        "count": sum(len(ids) for ids in grouped.values()),
        "by_domain": {domain: len(ids) for domain, ids in grouped.items()},
        "task_ids": dict(grouped),
    }
    OUT.write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(output["by_domain"], ensure_ascii=False, indent=2))
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
