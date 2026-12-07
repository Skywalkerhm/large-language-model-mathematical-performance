# 数据与版本清单（P1-1）

生成时间：2026-10-30 14:10:36

## 数据文件

| 文件 | 记录数 | 字节 | SHA256 |
|---|---:|---:|---|
| DEV200.jsonl | 200 | 147225 | `4cec22fcf6b3ab79` |
| HOLDOUT800_SEALED.jsonl | 800 | 571359 | `17f5777aa6645d1f` |
| PILOT20.jsonl | 20 | 13764 | `676082414ff646d4` |
| SPLIT_MANIFEST.json | - | 1989 | `fa05c764582ab4e8` |
| PAIRED_ABC_PROTOCOL_V2.json | - | 1601 | `d3696261ee839635` |
| DEV200_nearmiss.jsonl | 200 | 149447 | `284c095c00fa869a` |
| DEV200_leakage.jsonl | 200 | 260605 | `ade18a34091e238c` |
| HOLDOUT800_nearmiss.jsonl | 800 | 588399 | `78a2a3d8b19038d0` |
| HOLDOUT800_leakage.jsonl | 800 | 992073 | `5a4e688da02449d1` |

## 模型

- 路径：`C:\Users\Admin\OneDrive\app\4bapi\multi_question_decision_v1_20261014\runtime\models\4b`
- 类型：qwen3_5 / ['Qwen3_5ForConditionalGeneration']
- hidden=2560, layers=32, heads=16, kv_heads=4

## Reader checkpoint

- 路径：`C:\Users\Admin\OneDrive\app\4bapi\math\semstate_math_lab\checkpoints\set_math_reader_v3_4b.pt`
- 存在：True，SHA256：`dd9ce01d60824c06`

## 代码文件

| 文件 | SHA256 |
|---|---|
| run_rq3_leakage_50.py | `31e43f51b3f27062` |
| run_paired_abc_single.py | `8e004596bed803fc` |
| run_paired_readerplus_1024.py | `95a37be8cd2ec90d` |
| build_final_1000_report.py | `9f64f39d9ce61c2f` |
| open_math.py | `88754a1db4e62e92` |
| reader.py | `e8a428cc187c89f8` |
| generator.py | `0ecbe076cf33ccc6` |
| config.py | `6e37c201c8776bf7` |

## 解码与阈值

```json
{
  "A": {
    "max_new_tokens": 1024,
    "do_sample": false,
    "finalization_tokens": 32
  },
  "B_direct": {
    "max_new_tokens": 8,
    "do_sample": false,
    "finalization": null
  },
  "B_reason": {
    "max_new_tokens": 1024,
    "do_sample": false,
    "finalization_tokens": 8
  },
  "C_reader_v3": {
    "generated_tokens": 0,
    "orders": "single (main) / four (robustness)"
  },
  "C_readerplus_1024": {
    "fast_threshold": 0.4,
    "conflict_threshold": 0.7,
    "analysis_tokens": 96,
    "solution_tokens": 1024,
    "sampling": {
      "do_sample": true,
      "temperature": 0.7,
      "top_p": 0.95
    },
    "fallback_tokens": 8
  }
}
```

## 备注

- No git repository in readerplus; code identified by SHA256 only.
- DEV200 participated in protocol/threshold selection; it is not an independent test set.
- HOLDOUT800 is the independent test set if the protocol was frozen before access.