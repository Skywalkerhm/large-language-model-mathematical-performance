# LatentReasoningJudgmentBase_v1

日期：2026-11-15
定位：参考 4B 判断基座（冻结 Qwen3.5-4B 末位 hidden → 线性候选头 → softmax），在 hidden 与判断头之间加入“隐空间结构体多轮推理”，训练一个新的判断基座。

## 它想验证什么

普通判断基座只读一次 hidden state 就直接给出候选概率（“第一次思考”）。本基座在 hidden 空间里做 k 轮结构体到结构体的推理，再输出候选概率，检验“多轮隐推理是否提升判断”。

## 架构

```text
冻结 Qwen3.5-4B（同 4B 判断基座）
  -> 最后位置 hidden h0 (2560)
  -> 隐空间推理器：h0 展开为 8 个 reasoning slots（d=256）
     -> 2 层 Transformer block（self-attention + FFN，残差）
     -> 重复 k 轮
     -> 均值池化 -> 回投到 2560
  -> 判断头 Linear(2560 -> 4) -> softmax
```

- k=0：跳过隐推理，等价于普通判断基座的直接读出（基线）。
- k=1/2/3/4/6：在 hidden 空间做对应轮数的结构体推理。

## 数据

- 来源：`math/readerplus/data/paired_math_v2/HOLDOUT800_SEALED.jsonl`（800 题，7 学科，4 候选，gold_index）。
- 每题 2 次候选重排（固定种子）→ 1,600 个判断样本；按题目切分 599 训练 / 201 验证（验证 402 样本），避免同题泄漏。
- Prompt 与 4B 判断基座一致：system + Context(题目) + Question + A/B/C/D 选项 + “Choose the correct option letter”。

## 训练

- 冻结主干，预抽 hidden state；只训练隐推理器与判断头。
- CrossEntropy，AdamW，lr 1e-3，weight decay 1e-4，batch 64，最多 200 epoch，early stopping（patience 25）。
- 每个 k 用 3 个种子（17/31/47），报告验证准确率均值与标准差。

## 结果

验证集 402 样本（随机基线 25%）：

| 轮数 k | 准确率 | 95% CI | 相对 k=0 | 差值 95% CI |
|---:|---:|---:|---:|---:|
| 0（直接读出） | 48.01% | [43.03, 52.74] | — | — |
| 1 | 47.51% | [42.54, 52.24] | −0.50pp | [−3.98, 2.99] |
| 2 | 47.26% | [42.29, 51.99] | −0.75pp | [−4.73, 3.23] |
| 3 | 47.76% | [42.79, 52.49] | −0.25pp | [−3.23, 2.74] |
| 4 | 49.00% | [44.28, 53.73] | +1.00pp | [−2.74, 4.73] |
| 6 | 48.76% | [44.03, 53.73] | +0.75pp | [−2.74, 4.23] |

**结论**：在这个“4 候选判断”任务上，隐空间多轮推理最多带来约 +1.0pp 的点估计提升（k=4），置信区间跨 0，尚不能宣称显著优于直接读出。k=1–3 与直接读出基本持平或略低。

这符合任务的直觉：4 候选题的答案信息已经在骨干末位 hidden 中，线性头就能读出较高准确率（48% 对 25% 随机），隐推理可加的边际空间不大。隐推理更可能在高计算量、答案不在单次 hidden 中的任务上体现价值。

## 文件

```text
data/
  hidden_states.pt        1,600 × 2,560 冻结 hidden
  index.jsonl             逐样本元数据（题目、学科、重排、标签）
  meta.json               数据与 prompt 说明
model/
  latent_k0.pt … latent_k6.pt   各轮数最佳模型
scripts/
  extract_hidden.py       构建判断样本并抽 hidden
  train.py                训练各轮数模型
  evaluate.py             验证集评估与 bootstrap CI
reports/
  train_results.json      训练结果（3 种子）
  evaluation.json         评估结果
```

## 复现

```powershell
cd C:\Users\Admin\OneDrive\app\4bapi\math\LatentReasoningJudgmentBase_v1
python scripts\extract_hidden.py --shuffles 2
python scripts\train.py
python scripts\evaluate.py
```

## 下一步

- 在 harder 数据（如首答失败触发题、near-miss 候选）上复测隐推理的增量。
- 扩大隐推理容量（slots/layers）或改成 recurrent 共享 block，检验“轮数—精度”曲线。
- 与 4B 判断基座的 256 行宽头对齐，扩展到 256 符号输出。

## RTE 277 同题对比（2026-11-15）

用 GLUE RTE dev.tsv（277 题）做同题对照：新基座在 RTE train（2,490 题）上训练 2 路判断头，旧 4B 判断基座用其原有宽头直接推理。

| 模型 | RTE dev 277 |
|---|---:|
| 原生 4B·自然语言（公开报告记录） | 244/277 · 88.09% |
| 旧 4B 判断基座（本次同题重跑） | 245/277 · **88.45%** |
| 新基座 k=0（直接读出） | 92.42%（3 种子均值 92.06%） |
| 新基座 k=1 | 92.42%（均值 92.06%） |
| 新基座 k=2 | 92.42%（均值 92.18%） |
| 新基座 k=4 | 92.06%（均值 92.06%） |

结论：新基座在 RTE 上比旧判断基座高约 4pp，但在 RTE 上隐推理轮数（k=1/2/4）没有带来增量，仍与直接读出持平。注意新基座的头是在 RTE train 上训练的，和旧基座的文档适配训练集不同，因此这一差距同时包含训练数据差异，不能单独归因于架构。

文件：`reports/rte_eval.json`（新基座）、`reports/rte_old_base.json`（旧基座同题重跑）。

## CFPB 936 的现状

公开报告中的 CFPB 936 题（product 544 + issue 392）是原流水线自建切分，原始题目与逐题预测未随包分发；当前工作区没有该切分的任何副本（已查 manifest、HF 缓存与全库搜索）。官方 CFPB 数据集是全量多百万行数据库，无法据此精确还原原来的 544/392 切分。若要跑这套 CFPB，需要原始切分文件或原采样代码/种子。
