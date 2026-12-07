from __future__ import annotations

import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from assemble_recovery_mechanism_variants import (  # noqa: E402
    extract_math_spans,
    outside_numbers,
)

STUDY = ROOT / "study_recovery_mechanism_v1"
DEV = STUDY / "development"
CHECKS = STUDY / "checks"
CONDITIONS = {
    "ORIGINAL_OPT_32",
    "PARAPHRASE_OPT_32",
    "MUTATED_OPT_32",
}


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def main() -> None:
    variants = read_jsonl(DEV / "variants.jsonl")
    runs = read_jsonl(DEV / "mechanism_runs.jsonl")
    smoke = read_jsonl(CHECKS / "smoke_runs.jsonl")
    results = json.loads(
        (DEV / "tables" / "results.json").read_text(encoding="utf-8")
    )
    smoke_check = json.loads(
        (CHECKS / "smoke_check.json").read_text(encoding="utf-8")
    )
    by_q = defaultdict(set)
    for row in runs:
        by_q[row["question_id"]].add(row["condition_id"])
    keys = {(row["question_id"], row["condition_id"]) for row in runs}
    model_hashes = {row["model_revision_hash"] for row in runs}
    tokenizer_hashes = {row["tokenizer_revision_hash"] for row in runs}
    paraphrase_math_ok = all(
        extract_math_spans(row["original"]) == extract_math_spans(row["paraphrase"])
        and outside_numbers(row["original"]) == outside_numbers(row["paraphrase"])
        for row in variants
    )
    mutation_local_ok = all(
        row["mutation_before"] != row["mutation_after"]
        and row["mutation_before"] in row["original"]
        and row["mutated"]
        == row["original"].replace(row["mutation_before"], row["mutation_after"], 1)
        for row in variants
    )
    no_final = all(
        "final answer" not in row[kind].lower()
        for row in variants
        for kind in ("original", "paraphrase", "mutated")
    )
    checks = {
        "smoke_pass": smoke_check["status"] == "pass",
        "smoke_30": len(smoke) == 30,
        "variants_60": len(variants) == 60,
        "runs_180": len(runs) == 180,
        "run_keys_unique": len(keys) == 180,
        "each_question_three_conditions": len(by_q) == 60
        and all(conditions == CONDITIONS for conditions in by_q.values()),
        "all_first_attempt": Counter(
            row["technical_attempt"] for row in runs
        )
        == Counter({1: 180}),
        "no_technical_retries": all(
            not row["technical_attempts"] for row in runs
        ),
        "single_model_hash": len(model_hashes) == 1,
        "single_tokenizer_hash": len(tokenizer_hashes) == 1,
        "paraphrase_math_preserved": paraphrase_math_ok,
        "mutation_is_single_local_replacement": mutation_local_ok,
        "no_variant_final_answer": no_final,
        "results_n_60": results["n_questions"] == 60,
        "results_runs_180": results["n_runs"] == 180,
        "gold_parse_60": results["scoring"]["gold_parse_success"] == 60,
    }
    status = "pass" if all(checks.values()) else "fail"
    output = {
        "status": status,
        "checks": checks,
        "counts": {
            "variants": len(variants),
            "runs": len(runs),
            "smoke": len(smoke),
            "conditions": len(CONDITIONS),
            "mechanism_supported": results["mechanism_supported"],
        },
        "model_revision_hash": next(iter(model_hashes)),
        "tokenizer_revision_hash": next(iter(tokenizer_hashes)),
        "sha256": {
            str(path.relative_to(STUDY)): digest(path)
            for path in (
                DEV / "variants.jsonl",
                DEV / "mechanism_runs.jsonl",
                DEV / "tables" / "results.json",
                DEV / "tables" / "results.md",
                CHECKS / "smoke_check.json",
            )
        },
    }
    (CHECKS / "final_verification.json").write_text(
        json.dumps(output, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(output, ensure_ascii=False, indent=2))
    if status != "pass":
        raise SystemExit(1)


if __name__ == "__main__":
    main()
