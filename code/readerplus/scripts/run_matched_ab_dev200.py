from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import torch


ROOT = Path(__file__).resolve().parents[1]
SEMSTATE = ROOT.parent / "semstate_math_lab"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(SEMSTATE))

from demo.native_qwen import NATIVE  # noqa: E402
from readerplus.open_math import answers_equivalent, parse_math_answer  # noqa: E402


DATA = ROOT / "data" / "paired_math_v2" / "DEV200.jsonl"
OUT = ROOT / "reports" / "audit" / "MATCHED_AB_DEV200.jsonl"
OUT_JSON = ROOT / "reports" / "audit" / "MATCHED_AB_DEV200.json"
MAX_TOKENS = 1024


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def generate(system: str, user: str, max_new_tokens: int = MAX_TOKENS) -> dict:
    started = time.perf_counter()
    with NATIVE.lock:
        batch = NATIVE.tokenizer.apply_chat_template(
            [{"role": "system", "content": system}, {"role": "user", "content": user}],
            tokenize=True,
            add_generation_prompt=True,
            return_tensors="pt",
            enable_thinking=False,
        )
        encoded = (batch["input_ids"] if hasattr(batch, "keys") else batch).to("cuda")
        generated = NATIVE.model.generate(
            input_ids=encoded,
            max_new_tokens=max_new_tokens,
            do_sample=False,
            pad_token_id=NATIVE.tokenizer.eos_token_id,
        )
        torch.cuda.synchronize()
        output_ids = generated[0, encoded.shape[-1] :]
        text = NATIVE.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
    return {
        "text": text,
        "input_tokens": int(encoded.shape[-1]),
        "generated_tokens": int(output_ids.shape[-1]),
        "seconds": round(time.perf_counter() - started, 4),
        "truncated": int(output_ids.shape[-1]) >= max_new_tokens,
    }


def prompt_no_options(question: str) -> tuple[str, str]:
    system = (
        "You are a careful mathematical solver. Solve the problem without "
        "assuming that answer choices exist."
    )
    user = (
        f"Problem: {question}\n"
        "Solve concisely using at most 6 steps. Do not assume answer choices exist. "
        "Your final line must be exactly `Final answer: <your answer>`."
    )
    return system, user


def prompt_with_options(question: str, candidates: list[str]) -> tuple[str, str]:
    lines = "\n".join(f"{i + 1}. ${c}$" for i, c in enumerate(candidates))
    system = (
        "You are a careful mathematical solver. Solve the problem and choose "
        "exactly one option."
    )
    user = (
        f"Problem: {question}\nOptions:\n{lines}\n"
        "Solve concisely using at most 6 steps. Choose exactly one option. "
        "Your final line must be exactly `Final answer: <the mathematical value "
        "of your chosen option>`."
    )
    return system, user


def finalize(question: str, partial: str, options: list[str] | None) -> dict:
    system = (
        "You are finalizing your own partial solution. Infer the single most "
        "defensible final mathematical answer. Write no explanation and return "
        "exactly `Final answer: <answer>`."
    )
    opts = ""
    if options:
        opts = "\nOptions:\n" + "\n".join(f"{i + 1}. ${c}$" for i, c in enumerate(options))
    user = f"Problem:\n{question}{opts}\n\nPartial solution:\n{partial}\n\nFinal answer only."
    return generate(system, user, max_new_tokens=32)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--tag", default="MATCHED_AB_DEV200")
    parser.add_argument("--data", default=str(DATA))
    args = parser.parse_args()

    global OUT, OUT_JSON
    OUT = ROOT / "reports" / "audit" / f"{args.tag}.jsonl"
    OUT_JSON = ROOT / "reports" / "audit" / f"{args.tag}.json"

    rows = read_jsonl(Path(args.data))
    if args.limit:
        rows = rows[: args.limit]
    done = {}
    if OUT.exists():
        for r in read_jsonl(OUT):
            done[r["id"]] = r
    pending = [r for r in rows if r["id"] not in done]

    NATIVE.load()
    sink = OUT.open("a", encoding="utf-8")
    started = time.perf_counter()
    for idx, row in enumerate(pending, 1):
        gold = parse_math_answer(f"Final answer: \\boxed{{{row['candidates'][row['gold_index']]}}}")

        system_a, user_a = prompt_no_options(row["question"])
        a = generate(system_a, user_a)
        pred_a = parse_math_answer(a["text"])
        a_strict = bool(pred_a is not None and gold is not None and answers_equivalent(pred_a, gold))
        a_final = None
        a_e2e = a_strict
        if not a_strict:
            a_final = finalize(row["question"], a["text"], None)
            pred = parse_math_answer(a_final["text"])
            a_e2e = bool(pred is not None and gold is not None and answers_equivalent(pred, gold))

        system_b, user_b = prompt_with_options(row["question"], row["candidates"])
        b = generate(system_b, user_b)
        pred_b = parse_math_answer(b["text"])
        b_strict = bool(pred_b is not None and gold is not None and answers_equivalent(pred_b, gold))
        b_final = None
        b_e2e = b_strict
        if not b_strict:
            b_final = finalize(row["question"], b["text"], row["candidates"])
            pred = parse_math_answer(b_final["text"])
            b_e2e = bool(pred is not None and gold is not None and answers_equivalent(pred, gold))

        record = {
            "id": row["id"],
            "subject": row["subject"],
            "gold_index": row["gold_index"],
            "A_no_options": {**a, "strict_correct": a_strict, "e2e_correct": a_e2e, "finalization": a_final},
            "B_with_options": {**b, "strict_correct": b_strict, "e2e_correct": b_e2e, "finalization": b_final},
        }
        sink.write(json.dumps(record, ensure_ascii=False) + "\n")
        sink.flush()
        done[row["id"]] = record
        print(json.dumps({
            "progress": idx, "total": len(pending), "id": row["id"],
            "A": a_strict, "B": b_strict,
            "elapsed_s": round(time.perf_counter() - started, 1),
        }), flush=True)
    sink.close()

    records = [done[r["id"]] for r in rows if r["id"] in done]
    n = len(records)
    summary = {
        "count": n,
        "A_strict": sum(int(r["A_no_options"]["strict_correct"]) for r in records),
        "A_e2e": sum(int(r["A_no_options"]["e2e_correct"]) for r in records),
        "B_strict": sum(int(r["B_with_options"]["strict_correct"]) for r in records),
        "B_e2e": sum(int(r["B_with_options"]["e2e_correct"]) for r in records),
        "note": "Matched control: same steps (<=6), same budget (1024), same output format (Final answer: <value>); only candidates differ.",
    }
    OUT_JSON.write_text(json.dumps({"summary": summary, "records": records}, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
