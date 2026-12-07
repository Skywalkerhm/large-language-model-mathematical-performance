from __future__ import annotations

import hashlib
import json
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT.parent.parent
SEMSTATE = WORKSPACE / "math" / "semstate_math_lab"
OUT = ROOT / "reports" / "audit"
OUT.mkdir(parents=True, exist_ok=True)


def digest(path: Path) -> str:
    return hashlib.file_digest(path.open("rb"), "sha256").hexdigest()


def lines(path: Path) -> int:
    return sum(1 for x in path.read_text(encoding="utf-8").splitlines() if x.strip())


def file_entry(path: Path) -> dict:
    return {
        "path": str(path),
        "exists": path.exists(),
        "bytes": path.stat().st_size if path.exists() else 0,
        "sha256": digest(path) if path.exists() and path.is_file() else None,
        "mtime": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(path.stat().st_mtime))
        if path.exists()
        else None,
    }


def main() -> None:
    data_dir = ROOT / "data" / "paired_math_v2"
    leak_dir = data_dir / "rq3_leakage"

    data_files = {}
    for p in [
        data_dir / "DEV200.jsonl",
        data_dir / "HOLDOUT800_SEALED.jsonl",
        data_dir / "PILOT20.jsonl",
        data_dir / "SPLIT_MANIFEST.json",
        data_dir / "PAIRED_ABC_PROTOCOL_V2.json",
        leak_dir / "DEV200_nearmiss.jsonl",
        leak_dir / "DEV200_leakage.jsonl",
        leak_dir / "HOLDOUT800_nearmiss.jsonl",
        leak_dir / "HOLDOUT800_leakage.jsonl",
    ]:
        e = file_entry(p)
        if p.suffix == ".jsonl" and p.exists():
            e["records"] = lines(p)
        data_files[p.name] = e

    model_dirs = [
        SEMSTATE / "models" / "4b",
        WORKSPACE / "multi_question_decision_v1_20261014" / "runtime" / "models" / "4b",
    ]
    model = None
    for d in model_dirs:
        if (d / "config.json").is_file():
            cfg = json.loads((d / "config.json").read_text(encoding="utf-8"))
            tc = cfg.get("text_config") or cfg
            model = {
                "path": str(d),
                "model_type": cfg.get("model_type"),
                "architectures": cfg.get("architectures"),
                "hidden_size": tc.get("hidden_size"),
                "num_hidden_layers": tc.get("num_hidden_layers"),
                "num_attention_heads": tc.get("num_attention_heads"),
                "num_key_value_heads": tc.get("num_key_value_heads"),
                "vocab_size": tc.get("vocab_size"),
                "index": file_entry(d / "model.safetensors.index.json"),
            }
            break

    reader_ckpt = SEMSTATE / "checkpoints" / "set_math_reader_v3_4b.pt"

    code_files = {}
    for p in [
        ROOT / "scripts" / "run_rq3_leakage_50.py",
        ROOT / "scripts" / "run_paired_abc_single.py",
        ROOT / "scripts" / "run_paired_readerplus_1024.py",
        ROOT / "scripts" / "build_final_1000_report.py",
        ROOT / "src" / "readerplus" / "open_math.py",
        ROOT / "src" / "readerplus" / "reader.py",
        ROOT / "src" / "readerplus" / "generator.py",
        ROOT / "src" / "readerplus" / "config.py",
    ]:
        code_files[p.name] = file_entry(p)

    results = {}
    for p in [
        ROOT / "reports" / "READERPLUS_RQ3_LEAKAGE_200.json",
        ROOT / "reports" / "READERPLUS_HOLDOUT800_RQ3.json",
        ROOT / "reports" / "READERPLUS_200_READERPLUS1024_BASE.json",
        ROOT / "reports" / "READERPLUS_200_READERPLUS1024_NEAR.json",
        ROOT / "reports" / "READERPLUS_HOLDOUT800_READERPLUS1024_BASE.json",
        ROOT / "reports" / "READERPLUS_HOLDOUT800_READERPLUS1024_NEAR.json",
        ROOT / "reports" / "FINAL_1000_MODEL_COMPARISON.json",
    ]:
        results[p.name] = file_entry(p)

    manifest = {
        "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "root": str(ROOT),
        "data": data_files,
        "model": model,
        "reader_checkpoint": file_entry(reader_ckpt),
        "code": code_files,
        "results": results,
        "protocol": {
            "A": {"max_new_tokens": 1024, "do_sample": False, "finalization_tokens": 32},
            "B_direct": {"max_new_tokens": 8, "do_sample": False, "finalization": None},
            "B_reason": {"max_new_tokens": 1024, "do_sample": False, "finalization_tokens": 8},
            "C_reader_v3": {"generated_tokens": 0, "orders": "single (main) / four (robustness)"},
            "C_readerplus_1024": {
                "fast_threshold": 0.40,
                "conflict_threshold": 0.70,
                "analysis_tokens": 96,
                "solution_tokens": 1024,
                "sampling": {"do_sample": True, "temperature": 0.7, "top_p": 0.95},
                "fallback_tokens": 8,
            },
        },
        "notes": [
            "No git repository in readerplus; code identified by SHA256 only.",
            "DEV200 participated in protocol/threshold selection; it is not an independent test set.",
            "HOLDOUT800 is the independent test set if the protocol was frozen before access.",
        ],
    }

    (OUT / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    md = ["# 数据与版本清单（P1-1）", "", f"生成时间：{manifest['generated_at']}", ""]
    md.append("## 数据文件")
    md.append("")
    md.append("| 文件 | 记录数 | 字节 | SHA256 |")
    md.append("|---|---:|---:|---|")
    for name, e in data_files.items():
        md.append(
            f"| {name} | {e.get('records', '-')} | {e['bytes']} | `{(e['sha256'] or '-')[:16]}` |"
        )
    md.append("")
    md.append("## 模型")
    md.append("")
    if model:
        md.append(f"- 路径：`{model['path']}`")
        md.append(f"- 类型：{model['model_type']} / {model['architectures']}")
        md.append(
            f"- hidden={model['hidden_size']}, layers={model['num_hidden_layers']}, "
            f"heads={model['num_attention_heads']}, kv_heads={model['num_key_value_heads']}"
        )
    md.append("")
    md.append("## Reader checkpoint")
    md.append("")
    rc = manifest["reader_checkpoint"]
    md.append(f"- 路径：`{rc['path']}`")
    md.append(f"- 存在：{rc['exists']}，SHA256：`{(rc['sha256'] or '-')[:16]}`")
    md.append("")
    md.append("## 代码文件")
    md.append("")
    md.append("| 文件 | SHA256 |")
    md.append("|---|---|")
    for name, e in code_files.items():
        md.append(f"| {name} | `{(e['sha256'] or '-')[:16]}` |")
    md.append("")
    md.append("## 解码与阈值")
    md.append("")
    md.append("```json")
    md.append(json.dumps(manifest["protocol"], ensure_ascii=False, indent=2))
    md.append("```")
    md.append("")
    md.append("## 备注")
    md.append("")
    for n in manifest["notes"]:
        md.append(f"- {n}")
    (OUT / "DATA_AND_VERSION_MANIFEST.md").write_text("\n".join(md), encoding="utf-8")

    print(json.dumps({"status": "ok", "manifest": str(OUT / "manifest.json")}, ensure_ascii=False))


if __name__ == "__main__":
    main()
