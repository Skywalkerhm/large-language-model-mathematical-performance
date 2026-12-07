from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path

import sympy as sp
import torch


os.environ["SEMSTATE_MATH_IDLE_SECONDS"] = "0"
ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent
SEMSTATE = WORKSPACE / "semstate_math_lab"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(SEMSTATE))
sys.path.insert(0, str(ROOT / "scripts"))

from demo.semstate_reader import solve as solve_operator  # noqa: E402
from readerplus import ReaderV3  # noqa: E402
from readerplus.open_math import (  # noqa: E402
    OPEN_SYSTEM_PROMPT,
    ParsedMathAnswer,
    answers_equivalent,
    parse_math_answer,
    select_plurality,
)
from run_readerplus_operator_1000 import task_has_explicit_intent  # noqa: E402
from src.problem_state import propose_problem  # noqa: E402


QUESTIONS = (
    ROOT / "data" / "independent" / "olympiadbench" / "ACTIVE_100_NUMERIC.jsonl"
)
REPORTS = ROOT / "reports"
OUT_JSONL = REPORTS / "OLYMPIADBENCH_ACTIVE_100_NATIVE_READER.jsonl"
OUT_JSON = REPORTS / "OLYMPIADBENCH_ACTIVE_100_NATIVE_READER.json"
SAMPLES = 4
MAX_NEW_TOKENS = 512
SEED = "20261024-active-open-native-reader"


def read_jsonl(path: Path) -> list[dict]:
    return [
        json.loads(line)
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def answer_record(answer: ParsedMathAnswer | None) -> dict | None:
    if answer is None:
        return None
    return {
        "raw": answer.raw,
        "latex": answer.latex,
        "canonical": answer.canonical,
        "parse_method": answer.parse_method,
    }


def generate_native_drafts(
    native,
    question: str,
    samples: int,
    max_new_tokens: int,
) -> dict:
    messages = [
        {"role": "system", "content": OPEN_SYSTEM_PROMPT},
        {"role": "user", "content": question},
    ]
    token_lists = []
    for _ in range(samples):
        encoded = native.tokenizer.apply_chat_template(
            messages,
            tokenize=True,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        if hasattr(encoded, "keys"):
            encoded = encoded["input_ids"]
        if hasattr(encoded, "tolist"):
            encoded = encoded.tolist()
        token_lists.append(encoded)

    native.tokenizer.padding_side = "left"
    if native.tokenizer.pad_token_id is None:
        native.tokenizer.pad_token = native.tokenizer.eos_token
    batch = native.tokenizer.pad(
        {"input_ids": token_lists},
        padding=True,
        return_tensors="pt",
    )
    encoded = batch["input_ids"].to("cuda")
    attention_mask = batch["attention_mask"].to("cuda")
    if encoded.shape[-1] + max_new_tokens > native.model.config.text_config.max_position_embeddings:
        raise ValueError("question plus generation budget exceeds model context")

    seed_material = hashlib.sha256(f"{SEED}:{question}".encode("utf-8")).hexdigest()
    torch.manual_seed(int(seed_material[:16], 16) % (2**63 - 1))
    started = time.perf_counter()
    generated = native.model.generate(
        input_ids=encoded,
        attention_mask=attention_mask,
        max_new_tokens=max_new_tokens,
        do_sample=True,
        temperature=0.7,
        top_p=0.95,
        pad_token_id=native.tokenizer.eos_token_id,
    )
    torch.cuda.synchronize()
    seconds = time.perf_counter() - started
    output_ids = generated[:, encoded.shape[-1] :]
    texts = [
        native.tokenizer.decode(row, skip_special_tokens=True).strip()
        for row in output_ids
    ]
    input_tokens = [int(mask.sum().item()) for mask in attention_mask]
    generated_tokens = [
        int((row != native.tokenizer.pad_token_id).sum().item()) for row in output_ids
    ]
    return {
        "texts": texts,
        "input_tokens": input_tokens,
        "generated_tokens": generated_tokens,
        "seconds": round(seconds, 4),
        "max_new_tokens": max_new_tokens,
    }


@torch.inference_mode()
def score_with_reader(
    reader: ReaderV3,
    question: str,
    candidates: list[str],
    parsed_answers: list[ParsedMathAnswer | None],
) -> dict:
    if len(candidates) != 4:
        raise ValueError("Reader expects four candidate slots")
    probabilities = torch.zeros(4)
    input_tokens = 0
    started = time.perf_counter()
    for order in reader.orders:
        options = [candidates[index] for index in order]
        features = reader.encoder.encode(question, options, include_question=True)
        input_tokens += features.token_count
        query = features.question[None, :]
        encoded_candidates = features.candidates[None, :, :]
        valid = torch.ones(1, 4, dtype=torch.bool)
        local_probabilities = reader.model(
            query, query, encoded_candidates, valid, chunk_size=4
        ).probabilities[0]
        for local, original in enumerate(order):
            probabilities[original] += float(local_probabilities[local]) / len(reader.orders)
    torch.cuda.synchronize()
    seconds = time.perf_counter() - started

    clusters: list[ParsedMathAnswer] = []
    cluster_scores: list[float] = []
    for index, answer in enumerate(parsed_answers):
        if answer is None:
            continue
        for cluster_index, representative in enumerate(clusters):
            if answers_equivalent(answer, representative):
                cluster_scores[cluster_index] += float(probabilities[index])
                break
        else:
            clusters.append(answer)
            cluster_scores.append(float(probabilities[index]))
    chosen = None
    tie = False
    if clusters:
        best_score = max(cluster_scores)
        winners = [
            index for index, score in enumerate(cluster_scores) if abs(score - best_score) < 1e-12
        ]
        if len(winners) == 1:
            chosen = clusters[winners[0]]
        else:
            tie = bool(best_score > 0)
    return {
        "answer": chosen,
        "probabilities": [round(value, 6) for value in probabilities.tolist()],
        "clusters": [
            {"latex": answer.latex, "score": round(score, 6)}
            for answer, score in zip(clusters, cluster_scores)
        ],
        "tie": tie,
        "input_tokens": input_tokens,
        "seconds": round(seconds, 4),
    }


def extract_operator_answer(result: dict) -> ParsedMathAnswer | None:
    if not result.get("has_final_answer"):
        return None
    if result.get("route_source") == "native_full_fallback":
        return None
    if (result.get("verification") or {}).get("status") != "verified":
        return None
    canonical = result.get("result_canonical")
    if not canonical:
        return None
    try:
        value = sp.sympify(canonical)
    except (TypeError, ValueError, sp.SympifyError):
        return None
    if isinstance(value, sp.FiniteSet):
        if len(value) != 1:
            return None
        value = next(iter(value))
    if not isinstance(value, sp.Expr) or value.free_symbols:
        return None
    value = sp.simplify(value)
    raw = result.get("result_plain") or sp.sstr(value)
    return ParsedMathAnswer(
        raw=raw,
        latex=sp.latex(value),
        canonical=sp.srepr(value),
        value=value,
        parse_method="operator",
    )


def run_operator(question: str) -> dict:
    state = propose_problem(question)
    proposed = list(state.candidates)
    accepted = [
        candidate
        for candidate in proposed
        if task_has_explicit_intent(candidate.task, question)
    ]
    attempts = []
    answers: list[ParsedMathAnswer] = []
    input_tokens = 0
    generated_tokens = 0
    seconds = 0.0
    for candidate in accepted:
        attempt = {
            "task": candidate.task,
            "target_latex": candidate.target.latex,
        }
        try:
            result = solve_operator(
                candidate.target,
                max_steps=6,
                question_context=question,
                hybrid=False,
            )
            parsed = extract_operator_answer(result)
            attempt.update(
                {
                    "has_final_answer": result.get("has_final_answer"),
                    "stop_reason": result.get("stop_reason"),
                    "route_source": result.get("route_source"),
                    "verification_status": (result.get("verification") or {}).get("status"),
                    "result_plain": result.get("result_plain"),
                    "answer": answer_record(parsed),
                }
            )
            input_tokens += int(result.get("input_tokens", 0))
            generated_tokens += int(result.get("generated_tokens", 0))
            seconds += float(result.get("inference_seconds", 0.0))
            if parsed is not None:
                answers.append(parsed)
        except Exception as exc:
            attempt["error"] = f"{type(exc).__name__}: {exc}"
        attempts.append(attempt)

    chosen = None
    conflict = False
    if answers:
        first = answers[0]
        conflict = any(not answers_equivalent(first, answer) for answer in answers[1:])
        if len(answers) == 1 and not conflict:
            chosen = first
    return {
        "proposed_count": len(proposed),
        "accepted_target_count": len(accepted),
        "attempts": attempts,
        "answer": chosen,
        "conflict": conflict,
        "input_tokens": input_tokens,
        "generated_tokens": generated_tokens,
        "seconds": round(seconds, 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    rows = read_jsonl(QUESTIONS)
    if args.limit:
        rows = rows[: args.limit]

    done = {}
    if OUT_JSONL.exists():
        for record in read_jsonl(OUT_JSONL):
            done[record["id"]] = record
    pending = [row for row in rows if row["id"] not in done]
    if not pending:
        print(json.dumps({"status": "already_complete", "count": len(done)}))
        return

    from demo.native_qwen import NATIVE

    NATIVE.load()
    reader = ReaderV3()
    output = OUT_JSONL.open("a", encoding="utf-8")
    started = time.perf_counter()
    for position, row in enumerate(pending, 1):
        native_generation = generate_native_drafts(
            NATIVE,
            row["question"],
            samples=SAMPLES,
            max_new_tokens=MAX_NEW_TOKENS,
        )
        parsed = [
            parse_math_answer(text) for text in native_generation["texts"]
        ]
        candidate_slots = [
            answer.latex if answer is not None else "[NO VALID FINAL ANSWER]"
            for answer in parsed
        ]
        native_answer, native_clusters, native_resolved = select_plurality(parsed)
        reader_result = score_with_reader(
            reader,
            row["question"],
            candidate_slots,
            parsed,
        )
        operator_result = run_operator(row["question"])
        final_operator_answer = (
            operator_result["answer"]
            if operator_result["answer"] is not None
            else reader_result["answer"]
        )
        record = {
            "id": row["id"],
            "source_id": row["source_id"],
            "subject": row["subject"],
            "question": row["question"],
            "gold_answers": row["final_answers"],
            "drafts": [
                {
                    "text": text,
                    "answer": answer_record(answer),
                    "input_tokens": native_generation["input_tokens"][index],
                    "generated_tokens": native_generation["generated_tokens"][index],
                }
                for index, (text, answer) in enumerate(
                    zip(native_generation["texts"], parsed)
                )
            ],
            "native": {
                "answer": answer_record(native_answer),
                "clusters": native_clusters,
                "resolved": native_resolved,
                "input_tokens": sum(native_generation["input_tokens"]),
                "generated_tokens": sum(native_generation["generated_tokens"]),
                "seconds": native_generation["seconds"],
            },
            "readerplus": {
                "answer": answer_record(reader_result["answer"]),
                "probabilities": reader_result["probabilities"],
                "clusters": reader_result["clusters"],
                "tie": reader_result["tie"],
                "input_tokens": reader_result["input_tokens"],
                "seconds": reader_result["seconds"],
            },
            "operator": {
                **{key: value for key, value in operator_result.items() if key != "answer"},
                "answer": answer_record(operator_result["answer"]),
                "applied": operator_result["answer"] is not None,
            },
            "readerplus_operator": {
                "answer": answer_record(final_operator_answer),
                "applied": operator_result["answer"] is not None,
            },
            "config": {
                "samples": SAMPLES,
                "max_new_tokens": MAX_NEW_TOKENS,
                "temperature": 0.7,
                "top_p": 0.95,
                "seed": SEED,
                "reader": "ReaderV3 4-order",
            },
        }
        output.write(json.dumps(record, ensure_ascii=False) + "\n")
        output.flush()
        if position % 5 == 0 or position == len(pending):
            print(
                json.dumps(
                    {
                        "progress": position,
                        "pending": len(pending),
                        "elapsed_s": round(time.perf_counter() - started, 1),
                    }
                ),
                flush=True,
            )
    output.close()

    records = [done[row["id"]] for row in rows if row["id"] in done]
    records.extend(
        [
            record
            for record in read_jsonl(OUT_JSONL)
            if record["id"] in {row["id"] for row in rows}
        ]
    )
    unique = {record["id"]: record for record in records}
    records = [unique[row["id"]] for row in rows if row["id"] in unique]
    summary = {
        "task": "Open-answer active solve: 4B Native drafts + Reader selection + Operator",
        "count": len(records),
        "samples_per_question": SAMPLES,
        "max_new_tokens": MAX_NEW_TOKENS,
        "native_input_tokens": sum(record["native"]["input_tokens"] for record in records),
        "native_generated_tokens": sum(
            record["native"]["generated_tokens"] for record in records
        ),
        "native_seconds": round(sum(record["native"]["seconds"] for record in records), 3),
        "reader_input_tokens": sum(
            record["readerplus"]["input_tokens"] for record in records
        ),
        "reader_seconds": round(
            sum(record["readerplus"]["seconds"] for record in records), 3
        ),
        "operator_input_tokens": sum(
            record["operator"]["input_tokens"] for record in records
        ),
        "operator_generated_tokens": sum(
            record["operator"]["generated_tokens"] for record in records
        ),
        "operator_seconds": round(
            sum(record["operator"]["seconds"] for record in records), 3
        ),
        "operator_applied": sum(
            int(record["operator"]["applied"]) for record in records
        ),
        "records": records,
    }
    OUT_JSON.write_text(
        json.dumps(summary, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(
        json.dumps(
            {
                "count": summary["count"],
                "native_generated_tokens": summary["native_generated_tokens"],
                "native_seconds": summary["native_seconds"],
                "reader_seconds": summary["reader_seconds"],
                "operator_applied": summary["operator_applied"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    print(f"wrote {OUT_JSON}")


if __name__ == "__main__":
    main()
