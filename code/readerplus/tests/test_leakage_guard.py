from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SEM = ROOT / "semstate_math_lab"
REPORTS = ROOT / "readerplus" / "reports"
TRAIN = SEM / "data/normalized/math_answer_reader_v1.jsonl"
TEST = SEM / "data/normalized/math500_five_head_numeric.jsonl"
FULL_TRAIN = SEM / "data/normalized/hendrycks_math_train.jsonl"
CHECKPOINT = SEM / "checkpoints/set_math_reader_v3_4b.pt"
FROZEN = SEM / "checkpoints/frozen/reader_best_v3_20261019_191616/FROZEN_READER_BEST.json"
TRAIN_FEATURES = SEM / "data/features/math_answer_reader_v1_4b.pt"
RP = REPORTS / "READERPLUS_TEST_358_FINAL.json"
VALIDATION32 = REPORTS / "NRN_VALIDATION_32.json"


def rows(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def normalized_question(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower()
    return re.sub(r"\s+", " ", text).strip()


def sha256(path: Path) -> str:
    return hashlib.file_digest(path.open("rb"), "sha256").hexdigest()


def test_test_set_has_no_id_or_exact_question_overlap_with_reader_training() -> None:
    train = rows(TRAIN)
    test = rows(TEST)
    full_train = rows(FULL_TRAIN)

    assert len(test) == 358
    assert {r["id"] for r in train}.isdisjoint({r["id"] for r in test})

    train_questions = {normalized_question(r["question"]) for r in train}
    test_questions = {normalized_question(r["question"]) for r in test}
    assert train_questions.isdisjoint(test_questions)

    full_questions = {normalized_question(r["problem"]) for r in full_train}
    assert full_questions.isdisjoint(test_questions)


def test_checkpoint_and_normalized_data_match_frozen_hashes() -> None:
    frozen = json.loads(FROZEN.read_text(encoding="utf-8"))
    train_manifest = json.loads((SEM / "data/manifests/math_answer_reader_v1.json").read_text(encoding="utf-8"))
    test_manifest = json.loads((SEM / "data/manifests/math500_five_head_numeric.json").read_text(encoding="utf-8"))

    assert sha256(CHECKPOINT) == frozen["canonical_pure_reader"]["checkpoint_sha256"]
    assert sha256(TRAIN) == train_manifest["output_sha256"]
    assert sha256(TEST) == test_manifest["output_sha256"]


def test_readerplus_results_and_validation_are_isolated_from_test() -> None:
    test = rows(TEST)
    rp = json.loads(RP.read_text(encoding="utf-8"))
    validation = json.loads(VALIDATION32.read_text(encoding="utf-8"))
    test_by_id = {r["id"]: r for r in test}

    assert {r["id"] for r in rp["records"]} == set(test_by_id)
    assert all(r["question"] == test_by_id[r["id"]]["question"] for r in rp["records"])
    assert all(r["candidates"] == test_by_id[r["id"]]["candidates"] for r in rp["records"])
    assert all(r["gold_index"] == test_by_id[r["id"]]["gold_index"] for r in rp["records"])

    validation_ids = {r["id"] for r in validation["records"]}
    assert len(validation_ids) == 32
    assert validation_ids.isdisjoint(test_by_id)

    # The audit JSON records the strict verified set: 5,536 train + 64 validation.
    import torch

    state = torch.load(TRAIN_FEATURES, map_location="cpu", weights_only=False)
    selected_ids = set(state["selected_ids"])
    assert len(selected_ids) == 5600
    assert selected_ids.isdisjoint(test_by_id)
    assert validation_ids.isdisjoint(selected_ids)
