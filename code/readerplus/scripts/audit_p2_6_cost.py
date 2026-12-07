from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
AUDIT = REPORTS / "audit"


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def records_from(path: Path) -> list[dict]:
    if path.suffix == ".jsonl":
        return read_jsonl(path)
    return json.loads(path.read_text(encoding="utf-8"))["records"]


def main() -> None:
    rows = []

    # Matched A/B
    ab = read_jsonl(AUDIT / "MATCHED_AB_DEV200.jsonl")
    for key, label in (("A_no_options", "A' matched no-options"), ("B_with_options", "B' matched with-options")):
        n = len(ab)
        corr = sum(int(r[key]["strict_correct"]) for r in ab)
        gen = sum(int(r[key]["generated_tokens"]) for r in ab)
        inp = sum(int(r[key]["input_tokens"]) for r in ab)
        sec = sum(float(r[key]["seconds"]) for r in ab)
        rows.append({"condition": label, "n": n, "accuracy": round(corr / n * 100, 2),
                     "gen_tokens": gen, "input_tokens": inp, "total_tokens": gen + inp,
                     "seconds": round(sec, 1)})

    # Matched Native
    mn = read_jsonl(AUDIT / "MATCHED_NATIVE_DEV200.jsonl")
    n = len(mn)
    rows.append({
        "condition": "Matched Native (sampled slow-path prompt)",
        "n": n,
        "accuracy": round(sum(int(r["correct"]) for r in mn) / n * 100, 2),
        "gen_tokens": sum(int(r["generated_tokens"]) for r in mn),
        "input_tokens": sum(int(r["input_tokens"]) for r in mn),
        "total_tokens": sum(int(r["generated_tokens"]) + int(r["input_tokens"]) for r in mn),
        "seconds": round(sum(float(r["seconds"]) for r in mn), 1),
    })

    # B-reason original
    rq3 = records_from(REPORTS / "READERPLUS_RQ3_LEAKAGE_200.json")
    n = len(rq3)
    rows.append({
        "condition": "B-reason (original, greedy)",
        "n": n,
        "accuracy": round(sum(int(r["B_reason_base"]["strict_correct"]) for r in rq3) / n * 100, 2),
        "gen_tokens": sum(int(r["B_reason_base"].get("generated_tokens") or 0) for r in rq3),
        "input_tokens": sum(int(r["B_reason_base"].get("input_tokens") or 0) for r in rq3),
        "total_tokens": sum(int(r["B_reason_base"].get("generated_tokens") or 0)
                            + int(r["B_reason_base"].get("input_tokens") or 0) for r in rq3),
        "seconds": round(sum(float(r["B_reason_base"].get("seconds") or 0) for r in rq3), 1),
    })

    # C4 estimate: single-order reader cost is recorded; 4 orders ~= 4x
    single_in = sum(int(r["C_base"].get("input_tokens") or 0) for r in rq3)
    single_sec = sum(float(r["C_base"].get("seconds") or 0) for r in rq3)
    c4 = records_from(AUDIT / "C4_READER_DEV200.json")
    rows.append({
        "condition": "C4 4-order pure Reader",
        "n": len(c4),
        "accuracy": round(sum(int(r["correct"]) for r in c4) / len(c4) * 100, 2),
        "gen_tokens": 0,
        "input_tokens": single_in * 4,
        "total_tokens": single_in * 4,
        "seconds": round(single_sec * 4, 1),
        "note": "input/seconds estimated as 4x single-order Reader",
    })

    # ReaderPlus full at current threshold (native path only; reader scoring separate)
    base = json.loads((REPORTS / "READERPLUS_200_READERPLUS1024_BASE.json").read_text(encoding="utf-8"))
    rows.append({
        "condition": "ReaderPlus-1024 (t=0.40, native gen only)",
        "n": base["count"],
        "accuracy": round(base["accuracy"] * 100, 2),
        "gen_tokens": base["native_generated_tokens"],
        "input_tokens": base["native_input_tokens"],
        "total_tokens": base["native_generated_tokens"] + base["native_input_tokens"],
        "seconds": round(base["seconds"], 1),
        "note": "Reader 4-order scoring cost not included (see C4 row)",
    })

    # Force slow
    force = json.loads((REPORTS / "READERPLUS_200_FORCE_SLOW.json").read_text(encoding="utf-8"))
    rows.append({
        "condition": "ReaderPlus-1024 (force-slow, t=1.0)",
        "n": force["count"],
        "accuracy": round(force["accuracy"] * 100, 2),
        "gen_tokens": force["native_generated_tokens"],
        "input_tokens": force["native_input_tokens"],
        "total_tokens": force["native_generated_tokens"] + force["native_input_tokens"],
        "seconds": round(force["seconds"], 1),
        "note": "Reader 4-order scoring cost not included",
    })

    out = {"note": "DEV200 cost snapshot from recorded runs; not a same-warmup microbenchmark.",
           "rows": rows}
    (AUDIT / "COST_MEASUREMENT_DEV200.json").write_text(
        json.dumps(out, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    lines = ["# DEV200 成本快照（P2-6）", "",
             "> 说明：来自已记录运行，不是同预热微基准；ReaderPlus 行只含 Native 生成，Reader 打分单列。", "",
             "| 条件 | n | 准确率 | 生成 token | 输入 token | 合计 token | 耗时(s) |",
             "|---|---:|---:|---:|---:|---:|---:|"]
    for r in rows:
        lines.append(
            f"| {r['condition']} | {r['n']} | {r['accuracy']}% | {r['gen_tokens']} | "
            f"{r['input_tokens']} | {r['total_tokens']} | {r['seconds']} |"
        )
    (AUDIT / "COST_MEASUREMENT_DEV200.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
