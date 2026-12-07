from __future__ import annotations

import argparse
import json
import re
import sys
import time
from pathlib import Path

import torch


ROOT = Path(__file__).resolve().parents[1]
SEMSTATE = ROOT.parent / "semstate_math_lab"
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(SEMSTATE))

from demo.native_qwen import NATIVE  # noqa: E402


DATA = ROOT / "data" / "paired_math_v2" / "DEV200.jsonl"
OUT_DIR = ROOT / "reports" / "audit"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def generate(question: str, candidates: list[str], max_new_tokens: int = 1024) -> dict:
    lines = "\n".join(f"{i + 1}. ${c}$" for i, c in enumerate(candidates))
    system = "You are a careful mathematical solver. Solve independently and choose exactly one option."
    user = (
        f"Problem: {question}\nOptions:\n{lines}\n"
        "Solve the problem independently. Do not assume any option is correct. "
        "Write at most 6 concise derivation steps, then choose exactly one option. "
        "Your last line must be exactly 'Final answer: N' where N is 1, 2, 3, or 4. "
        "Do not write anything after that line."
    )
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
            do_sample=True,
            temperature=0.7,
            top_p=0.95,
            pad_token_id=NATIVE.tokenizer.eos_token_id,
        )
        torch.cuda.synchronize()
        output_ids = generated[0, encoded.shape[-1] :]
        text = NATIVE.tokenizer.decode(output_ids, skip_special_tokens=True).strip()
    match = re.search(r"Final answer:\s*([1-4])", text, re.I)
    pred = int(match.group(1)) - 1 if match else None
    return {
        "text": text,
        "prediction": pred,
        "input_tokens": int(encoded.shape[-1]),
        "generated_tokens": int(output_ids.shape[-1]),
        "seconds": round(time.perf_counter() - started, 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tag", default="MATCHED_NATIVE_DEV200")
    parser.add_argument("--limit", type=int, default=0)
    args = parser.parse_args()
    out_jsonl = OUT_DIR / f"{args.tag}.jsonl"
    out_json = OUT_DIR / f"{args.tag}.json"
    rows = read_jsonl(DATA)
    if args.limit:
        rows = rows[: args.limit]
    done = {}
    if out_jsonl.exists():
        for r in read_jsonl(out_jsonl):
            done[r["id"]] = r
    pending = [r for r in rows if r["id"] not in done]
    NATIVE.load()
    sink = out_jsonl.open("a", encoding="utf-8")
    started = time.perf_counter()
    for i, row in enumerate(pending, 1):
        res = generate(row["question"], row["candidates"])
        rec = {
            "id": row["id"],
            "subject": row["subject"],
            "gold_index": row["gold_index"],
            "correct": res["prediction"] == row["gold_index"],
            **res,
        }
        sink.write(json.dumps(rec, ensure_ascii=False) + "\n")
        sink.flush()
        done[row["id"]] = rec
        print(json.dumps({"progress": i, "total": len(pending), "id": row["id"],
                          "correct": rec["correct"],
                          "elapsed_s": round(time.perf_counter() - started, 1)}), flush=True)
    sink.close()
    records = [done[r["id"]] for r in rows if r["id"] in done]
    n = len(records)
    summary = {
        "count": n,
        "correct": sum(int(r["correct"]) for r in records),
        "accuracy": round(sum(int(r["correct"]) for r in records) / n * 100, 2),
        "sampling": {"do_sample": True, "temperature": 0.7, "top_p": 0.95},
        "note": "Same prompt/sampling/budget as ReaderPlus slow-path solution, but without Reader analysis.",
    }
    out_json.write_text(json.dumps({"summary": summary, "records": records}, ensure_ascii=False, indent=2),
                        encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
