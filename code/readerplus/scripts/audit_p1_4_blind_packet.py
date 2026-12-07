from __future__ import annotations

import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
OUT = REPORTS / "audit"
OUT.mkdir(parents=True, exist_ok=True)
SEED = "20261030-blind-review"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def records_from(path: Path) -> list[dict]:
    if path.suffix == ".jsonl":
        return read_jsonl(path)
    return json.loads(path.read_text(encoding="utf-8"))["records"]


def flip(record_id: str) -> bool:
    return int(hashlib.sha256(f"{SEED}:{record_id}".encode()).hexdigest()[:8], 16) % 2 == 1


def main() -> None:
    rq3 = {
        r["id"]: r
        for r in records_from(REPORTS / "READERPLUS_RQ3_LEAKAGE_200.json")
        + read_jsonl(REPORTS / "READERPLUS_HOLDOUT800_RQ3.jsonl")
    }
    rp = {
        r["id"]: r
        for r in records_from(REPORTS / "READERPLUS_200_READERPLUS1024_BASE.json")
        + records_from(REPORTS / "READERPLUS_HOLDOUT800_READERPLUS1024_BASE.json")
    }

    classes = {"native_correct_reader_wrong": [], "reader_correct_native_wrong": []}
    for i, r in rq3.items():
        if i not in rp:
            continue
        native_ok = bool(r["B_reason_base"]["strict_correct"])
        plus_ok = bool(rp[i]["correct"])
        if native_ok and not plus_ok:
            classes["native_correct_reader_wrong"].append(i)
        elif plus_ok and not native_ok:
            classes["reader_correct_native_wrong"].append(i)

    rows = []
    for label, ids in classes.items():
        for i in ids:
            r = rq3[i]
            native_text = r["B_reason_base"].get("text", "")
            plus_text = rp[i].get("solution") or ""
            if flip(i):
                a_text, b_text = plus_text, native_text
                a_source, b_source = "readerplus", "native"
            else:
                a_text, b_text = native_text, plus_text
                a_source, b_source = "native", "readerplus"
            rows.append(
                {
                    "id": i,
                    "class": label,
                    "subject": r["subject"],
                    "question": r.get("question") or "",
                    "candidates": r.get("candidates_base") or r.get("candidates"),
                    "system_X_answer": a_text,
                    "system_Y_answer": b_text,
                    "_hidden_mapping": {"X": a_source, "Y": b_source},
                    "_gold_index": r["gold_index"],
                    "reviewer_verdict": None,
                    "reviewer_notes": None,
                }
            )

    out = OUT / "BLIND_REVIEW_PACKET.jsonl"
    out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    summary = {
        "seed": SEED,
        "total": len(rows),
        "by_class": {k: len(v) for k, v in classes.items()},
        "note": "System names hidden per record via seeded flip; _hidden_mapping is for later unblinding only.",
    }
    (OUT / "BLIND_REVIEW_PACKET_MANIFEST.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
