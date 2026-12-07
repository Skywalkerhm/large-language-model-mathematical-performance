# P1-3 评分审计与复算

日期：2026-10-30
范围：1000 题（DEV200 + HOLDOUT800）的 A / A_masked / B-direct / B-reason 复算

## 1. 发现的问题

### 1.1 原始 gold 无法解析（8/1000）

原始评分用 `parse_math_answer(f"\\boxed{{{row['boxed_answer']}}}")` 构造 gold。以下 8 题的 `boxed_answer` 无法解析：

| 题号 | boxed_answer | 规范化 gold |
|---|---|---|
| counting_and_probability/90 | `771,\!400` | `771400` |
| counting_and_probability/356 | `58,500` | `58500` |
| geometry/275 | `1:2` | `1 \cdot \frac{1}{2}` |
| prealgebra/262 | `111, \! 111, \! 111` | `111111111` |
| prealgebra/528 | `1:1` | `1 \cdot 1^{-1}` |
| prealgebra/813 | `362,\!880` | `362880` |
| prealgebra/417 | `50,\!625` | `50625` |
| precalculus/469 | `3^{2007}` | `3^{2007}` |

**影响**：gold 为 None 时，A 与 A_masked 的所有回答一律计错，即使模型答对。这 8 题系统性压低了 A。

**修复**：改用 `candidates_base[gold_index]` 作为 gold（该字段是规范化 LaTeX）。7 题可解析，仅 `3^{2007}` 仍无法数值解析，标记为 **undecided**，从 A 的分母中剔除（n=999）。

### 1.2 误差容限过松（已确认）

旧实现 `_is_zero` 用固定绝对容差 `1e-9`，把 `1e-10` 判为 0。

**修复**：改为 scale-aware 比较

```
d <= 1e-12 * max(1, |left|, |right|) + 1e-12
```

- `1e-6`、`1e-10` vs 0 → False（正确）
- `1e-12` 及以下 vs 0 → True（浮点噪声下限）
- `1e10 + 1` vs `1e10` → False（真实差异）
- `0.1 + 0.2` vs `0.3` → True（浮点噪声）

### 1.3 标签抽取过宽（已确认）

旧 B-direct 用 `re.search(r"\b([1-4])\b")` 抓**第一个** 1-4：

- `"4"` → 4（正确）
- `"2+2=4"` → 2（**错误**）

**修复**：只接受完整合法标签（`^[1-4]$` 或 `Final answer: N`），否则判无效。

B-reason 原用第一个 `Final answer:`；修复为取最后一个，若多行冲突则判 None。

## 2. 复算结果

| 条件 | 旧正确 | 新正确 | 变化 | 有效分母 |
|---|---:|---:|---:|---:|
| A strict | 716 | 719 | +3 | 999 |
| A e2e | 802 | 805 | +3 | 999 |
| A_masked strict | 72 | 73 | +1 | 999 |
| A_masked e2e | 107 | 109 | +2 | 999 |
| B-direct base | 402 | 402 | 0 | 1000 |
| B-direct near | 364 | 364 | 0 | 1000 |
| B-reason base strict | 803 | 803 | 0 | 1000 |
| B-reason base e2e | 876 | 876 | 0 | 1000 |
| B-reason near strict | 815 | 815 | 0 | 1000 |
| B-reason near e2e | 874 | 874 | 0 | 1000 |

发生变化的题目：**5 题**（4 题由错转对，1 题因 gold 不可解析转为 undecided）。

## 3. 对主结论的影响

- A strict 从 71.60% 变为 **71.97%**（719/999）。
- B-reason strict 仍为 80.30%（803/1000）。
- RQ1 差值从 +8.70pp 变为 **+8.33pp**，方向与显著性不变。
- B-direct / B-reason / C-Reader / ReaderPlus 的结论不受影响。

## 4. 回归样例

`scripts/audit_p1_3_regression.py` 覆盖 13 个用例（分数、百分号、微小值、浮点噪声、大整数、标签抽取、重复/冲突 Final answer），当前 **13/13 通过**。

## 5. 产出文件

| 文件 | 内容 |
|---|---|
| `SCORER_DIFF.jsonl` | 5 道变化题的逐题旧/新记录 |
| `RESCORED_1000.json` | 全部 1000 题的旧/新判定 |
| `SCORER_REGRESSION.md` | 复算汇总表 |
| `SCORER_REGRESSION_CASES.md` | 13 个回归用例 |

## 6. 待办

- 用复算后的 A 结果重跑 P1-2（A 失败六类分类）与 P1-5/P1-6（分表与统计）。
- `3^{2007}` 这 1 题建议在正式表中显式标注「gold 不可解析，undecided」。
