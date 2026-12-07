from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEM = ROOT / "semstate_math_lab"
REPORTS = ROOT / "readerplus" / "reports"
TEST = SEM / "data/normalized/math_test_strict_1000_numeric.jsonl"
TRAIN = SEM / "data/normalized/math_answer_reader_v1.jsonl"
AUDIT = REPORTS / "MATH_TEST_STRICT_1000_LEAKAGE_AUDIT.json"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_strict_1000_dataset_contract() -> None:
    test = rows(TEST)
    train = rows(TRAIN)
    audit = json.loads(AUDIT.read_text(encoding="utf-8"))

    assert len(test) == 1000
    assert len({r["id"] for r in test}) == 1000
    assert len({r["question"] for r in test}) == 1000
    assert audit["count"] == 1000
    assert audit["verdict"]["pass"] is True
    assert audit["integrity"]["id_overlap_with_train"] == 0
    assert audit["integrity"]["exact_question_overlap_with_train"] == 0
    assert audit["near_duplicate"]["ge_080_count"] == 0
    assert audit["near_duplicate"]["max_jaccard"] < 0.80

    train_ids = {r["id"] for r in train}
    assert {r["id"] for r in test}.isdisjoint(train_ids)
    assert all(len(r["candidates"]) == 4 for r in test)
    assert all(len(set(r["candidate_canonical"])) == 4 for r in test)
    assert all(0 <= r["gold_index"] < 4 for r in test)
