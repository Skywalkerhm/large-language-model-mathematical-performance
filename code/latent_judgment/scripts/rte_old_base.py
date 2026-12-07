# -*- coding: utf-8 -*-
"""Run the existing 4B judgment base on the GLUE RTE dev 277 questions."""
from __future__ import annotations

import io
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEV = Path.home() / "AppData/Local/Temp/rte_dl/RTE/RTE/dev.tsv"
URL = "http://127.0.0.1:8791/evaluate"
LABELS = {"not_entailment": 0, "entailment": 1}


def read_tsv(path):
    rows = []
    with path.open(encoding="utf-8") as handle:
        header = handle.readline().rstrip("\n").split("\t")
        for line in handle:
            parts = line.rstrip("\n").split("\t")
            if len(parts) >= 4:
                rows.append(dict(zip(header, parts)))
    return rows


def call(context, question):
    payload = {"model": "4b_judgment", "review_mode": "standard", "context": context,
               "questions": [{"id": "q", "type": "binary", "question": question, "options": ["No", "Yes"]}]}
    req = urllib.request.Request(URL, data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))["results"][0]


def main():
    rows = read_tsv(DEV)
    correct = 0
    records = []
    started = time.perf_counter()
    for i, row in enumerate(rows, 1):
        q = f"Does the hypothesis follow from the context? Hypothesis: {row['sentence2']}"
        try:
            res = call(row["sentence1"], q)
            pred = int(res.get("answer_index", 0))
        except Exception as exc:  # noqa: BLE001
            pred = -1
            res = {"error": str(exc)}
        gold = LABELS[row["label"]]
        ok = pred == gold
        correct += int(ok)
        records.append({"i": i, "gold": gold, "pred": pred, "ok": ok, "res": res})
        if i % 50 == 0:
            print(json.dumps({"progress": i, "total": len(rows), "correct": correct,
                              "elapsed_s": round(time.perf_counter() - started, 1)}), flush=True)
    out = {"n": len(rows), "correct": correct, "accuracy_pct": round(correct / len(rows) * 100, 2),
           "elapsed_s": round(time.perf_counter() - started, 1), "records": records}
    (ROOT / "reports").mkdir(parents=True, exist_ok=True)
    (ROOT / "reports" / "rte_old_base.json").write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n",
                                                        encoding="utf-8")
    print(json.dumps({k: out[k] for k in ("n", "correct", "accuracy_pct", "elapsed_s")}, ensure_ascii=False))


if __name__ == "__main__":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8")
    main()
