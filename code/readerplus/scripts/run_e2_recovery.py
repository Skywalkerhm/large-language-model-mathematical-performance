from __future__ import annotations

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


AUDIT = ROOT / "reports" / "audit"
OUT_JSONL = AUDIT / "E2_RECOVERY.jsonl"
OUT_JSON = AUDIT / "E2_RECOVERY.json"
MAX_TOKENS = 32


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def build_inputs() -> list[dict]:
    dev_ab = read_jsonl(AUDIT / "MATCHED_AB_DEV200.jsonl")
    p3_ab = read_jsonl(AUDIT / "MATCHED_AB_P3_200.jsonl")
    dev_base = {r["id"]: r for r in read_jsonl(ROOT / "data" / "paired_math_v2" / "DEV200.jsonl")}
    p3_base = {
        r["id"]: r
        for r in read_jsonl(ROOT / "data" / "paired_math_v3" / "HOLDOUT200_SEALED.jsonl")
    }
    rows = []
    for split, ab, base in (("DEV200", dev_ab, dev_base), ("HOLDOUT200", p3_ab, p3_base)):
        for r in ab:
            b = base.get(r["id"])
            if b is None:
                continue
            d0 = r["A_no_options"]["text"]
            rows.append(
                {
                    "id": r["id"],
                    "split": split,
                    "subject": r["subject"],
                    "question": b["question"],
                    "candidates": b["candidates"],
                    "gold_index": b["gold_index"],
                    "d0": d0,
                    "d0_has_final": parse_math_answer(d0) is not None,
                }
            )
    return rows


def generate(system: str, user: str) -> dict:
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
            max_new_tokens=MAX_TOKENS,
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
    }


def r0_prompt(q: str, d0: str) -> tuple[str, str]:
    system = (
        "You are finalizing a partial solution. Infer the single most defensible "
        "final mathematical answer. Write no explanation."
    )
    user = (
        f"Problem:\n{q}\n\nPartial solution:\n{d0}\n\n"
        "Return exactly `Final answer: <answer>`."
    )
    return system, user


def r1_prompt(q: str, d0: str, candidates: list[str]) -> tuple[str, str]:
    lines = "\n".join(f"{i + 1}. ${c}$" for i, c in enumerate(candidates))
    system = (
        "You are finalizing a partial solution. Infer the single most defensible "
        "final mathematical answer. Write no explanation."
    )
    user = (
        f"Problem:\n{q}\nOptions:\n{lines}\n\nPartial solution:\n{d0}\n\n"
        "Return exactly `Final answer: <the mathematical value of the best-supported option>`."
    )
    return system, user


def main() -> None:
    rows = build_inputs()
    triggered = [r for r in rows if not r["d0_has_final"]]
    print(json.dumps({"total": len(rows), "triggered": len(triggered),
                      "by_split": {s: sum(1 for r in triggered if r["split"] == s)
                                   for s in ("DEV200", "HOLDOUT200")}}, ensure_ascii=False), flush=True)

    done = {}
    if OUT_JSONL.exists():
        for r in read_jsonl(OUT_JSONL):
            done[r["id"]] = r
    pending = [r for r in triggered if r["id"] not in done]

    NATIVE.load()
    sink = OUT_JSONL.open("a", encoding="utf-8")
    started = time.perf_counter()
    for i, r in enumerate(pending, 1):
        gold = parse_math_answer(f"Final answer: \\boxed{{{r['candidates'][r['gold_index']]}}}")
        s0, u0 = r0_prompt(r["question"], r["d0"])
        res0 = generate(s0, u0)
        p0 = parse_math_answer(res0["text"])
        r0_ok = bool(p0 is not None and gold is not None and answers_equivalent(p0, gold))

        s1, u1 = r1_prompt(r["question"], r["d0"], r["candidates"])
        res1 = generate(s1, u1)
        p1 = parse_math_answer(res1["text"])
        r1_ok = bool(p1 is not None and gold is not None and answers_equivalent(p1, gold))

        rec = {
            "id": r["id"], "split": r["split"], "subject": r["subject"],
            "gold_index": r["gold_index"],
            "R0": {**res0, "correct": r0_ok},
            "R1": {**res1, "correct": r1_ok},
        }
        sink.write(json.dumps(rec, ensure_ascii=False) + "\n")
        sink.flush()
        done[r["id"]] = rec
        print(json.dumps({"progress": i, "total": len(pending), "id": r["id"],
                          "R0": r0_ok, "R1": r1_ok,
                          "elapsed_s": round(time.perf_counter() - started, 1)}), flush=True)
    sink.close()

    records = [done[r["id"]] for r in triggered if r["id"] in done]
    n = len(records)
    r0 = sum(int(x["R0"]["correct"]) for x in records)
    r1 = sum(int(x["R1"]["correct"]) for x in records)
    only0 = sum(1 for x in records if x["R0"]["correct"] and not x["R1"]["correct"])
    only1 = sum(1 for x in records if x["R1"]["correct"] and not x["R0"]["correct"])
    both = sum(1 for x in records if x["R0"]["correct"] and x["R1"]["correct"])
    neither = n - only0 - only1 - both
    from scipy.stats import binomtest
    p = binomtest(only1, only0 + only1, 0.5).pvalue if only0 + only1 else 1.0

    summary = {
        "triggered_n": n,
        "R0_correct": r0, "R0_accuracy": round(r0 / n * 100, 2),
        "R1_correct": r1, "R1_accuracy": round(r1 / n * 100, 2),
        "both": both, "only_R0": only0, "only_R1": only1, "neither": neither,
        "mcnemar_p": round(float(p), 6),
        "max_tokens": MAX_TOKENS,
        "by_split": {
            s: {
                "n": sum(1 for x in records if x["split"] == s),
                "R0": sum(int(x["R0"]["correct"]) for x in records if x["split"] == s),
                "R1": sum(int(x["R1"]["correct"]) for x in records if x["split"] == s),
            }
            for s in ("DEV200", "HOLDOUT200")
        },
    }
    OUT_JSON.write_text(json.dumps({"summary": summary, "records": records}, ensure_ascii=False, indent=2),
                        encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
