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


def gen_calls(rec: dict, field: str) -> int:
    return 1 + (1 if rec[field].get("finalization") else 0)


def summarize_rq3(records: list[dict]) -> dict:
    n = len(records)
    out = {}
    for key in ("A", "B_direct_base", "B_reason_base"):
        calls = sum(gen_calls(r, key) for r in records)
        gen = sum(int(r[key].get("generated_tokens") or 0) for r in records)
        inp = sum(int(r[key].get("input_tokens") or 0) for r in records)
        for r in records:
            if r[key].get("finalization"):
                gen += int(r[key]["finalization"].get("generated_tokens") or 0)
                inp += int(r[key]["finalization"].get("input_tokens") or 0)
        sec = sum(float(r[key].get("seconds") or 0) for r in records)
        for r in records:
            if r[key].get("finalization"):
                sec += float(r[key]["finalization"].get("seconds") or 0)
        out[key] = {"calls": calls, "gen_tokens": gen, "input_tokens": inp,
                    "seconds": round(sec, 1)}
    # C-Reader single-order forward passes
    out["C_reader"] = {
        "forward_passes": n,
        "gen_tokens": 0,
        "reader_input_tokens": sum(int(r["C_base"].get("input_tokens") or 0) for r in records),
        "seconds": round(sum(float(r["C_base"].get("seconds") or 0) for r in records), 1),
    }
    return out


def main() -> None:
    dev = records_from(REPORTS / "READERPLUS_RQ3_LEAKAGE_200.json")
    p3 = records_from(REPORTS / "READERPLUS_P3_RQ3_200.json")

    rp_dev = json.loads((REPORTS / "READERPLUS_200_READERPLUS1024_BASE.json").read_text(encoding="utf-8"))
    rp_p3 = json.loads((REPORTS / "READERPLUS_P3_1024_T40.json").read_text(encoding="utf-8"))

    def rp_entry(d: dict) -> dict:
        slow = d["slow_count"]
        return {
            "reader_forward_passes": 4 * d["count"],
            "analysis_calls": slow,
            "solution_calls": slow,
            "fallback_calls": d["fallback_called"],
            "gen_tokens": d["native_generated_tokens"],
            "gen_input_tokens": d["native_input_tokens"],
            "seconds": d["seconds"],
            "accuracy": d["accuracy"],
        }

    result = {
        "DEV200": {
            "rq3": summarize_rq3(dev),
            "readerplus_t40": rp_entry(rp_dev),
        },
        "HOLDOUT200": {
            "rq3": summarize_rq3(p3),
            "readerplus_t40": rp_entry(rp_p3),
        },
        "note": "Generation calls include finalization. Reader forward passes are counted separately (0 generated tokens). Fixed-ratio = E3; fixed-cost = threshold/routing with actual branch execution.",
    }
    (AUDIT / "COST_ACCOUNTING_FULL.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")

    lines = ["# 统一成本口径（DEV200 / HOLDOUT200）", ""]
    for split in ("DEV200", "HOLDOUT200"):
        r = result[split]
        lines += [f"## {split}", "", "| 条件 | 调用数 | 生成 token | 输入 token | 耗时(s) |", "|---|---:|---:|---:|---:|"]
        for k in ("A", "B_direct_base", "B_reason_base"):
            v = r["rq3"][k]
            lines.append(f"| {k} | {v['calls']} | {v['gen_tokens']} | {v['input_tokens']} | {v['seconds']} |")
        c = r["rq3"]["C_reader"]
        lines.append(f"| C-ReaderV3（单顺序 forward） | {c['forward_passes']} | 0 | {c['reader_input_tokens']} | {c['seconds']} |")
        p = r["readerplus_t40"]
        lines.append(
            f"| ReaderPlus t=0.40 | 4×{p['reader_forward_passes']//4} forward + {p['analysis_calls']} analysis + "
            f"{p['solution_calls']} solution + {p['fallback_calls']} fallback | {p['gen_tokens']} | "
            f"{p['gen_input_tokens']} | {p['seconds']} |"
        )
        lines.append("")
    lines += ["## 固定比例 vs 固定成本", "",
              "- 固定调用比例（E3）：各策略升级相同 q 的题数，比较路由信息效用；不保证实际 token/时间相同。",
              "- 固定成本（阈值/预算）：按实际执行分支计成本，报告准确率—成本点；不得用测试题完整 slow 时长事后挑最优子集。",
              "- C-ReaderV3 的 forward pass 有输入 token 但零生成；不能把零生成当成零计算。"]
    (AUDIT / "COST_ACCOUNTING_FULL.md").write_text("\n".join(lines), encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
