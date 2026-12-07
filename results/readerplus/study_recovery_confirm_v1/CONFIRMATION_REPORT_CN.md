# 固定草稿恢复确认研究最终报告

> **审查修订（2026-11-03）**：本报告的 198 题确认结果保留。后续 `mechanism_audit_v2` 更正了两项旧解释：A−B 是“有草稿时的选项收益”，A−C 是“有选项时的草稿收益”；主队列只排除“已有完整明确结论”的直接提取，不能排除中间数值、候选匹配或隐性线索。最终审计见 `mechanism_audit_v2/RESULTS_CN.md`。

日期：2026-11-03  
研究版本：`study_recovery_confirm_v1`  
状态：已完成

## 0. 结论摘要

本轮把 `study_recovery_core_v2` 的 65 道开发触发题冻结为开发证据，在另一组未参与本轮草稿恢复开发的触发题上，按预先锁定的两项假设进行确认。

主确认队列为 198 道“只有中间推导、未形成明确最终结论且达到 1024-token 上限”的草稿。结果显示：

- **草稿收益被确认**：`A−C = +13.13pp`，95%CI [6.06, 20.20]，精确 McNemar p=0.000410，Holm p=0.000410。
- **选项收益被确认**：`A−B = +25.76pp`，95%CI [19.19, 32.32]，精确 McNemar p=5.65e-12，Holm p=1.13e-11。
- 次要交互分析显示两项收益不是简单可加的：`(A−B)−(C−D) = −11.62pp`，p=0.00301。该项为预注册次要分析，不作为主确认结论。

主确认队列排除了 3 道“草稿已有明确最终结论，只是格式无法解析”的题，因此本轮草稿收益不能直接解释为简单的答案提取。

本轮没有运行局部错误草稿、等义改写或普通文本对照，因此不能主张“收益来自具体数学内容机制”。若要提出机制性结论，需要另做后续实验。

## 1. 研究问题与预注册

### 1.1 两个主假设

在主队列上，双侧检验，alpha=0.05，Holm 校正两项：

1. **草稿收益**：`A−C`，有候选时保留原草稿是否优于空草稿。
2. **选项收益**：`A−B`，有原草稿时提供候选是否优于无候选。

只有 Holm 校正后的两项检验用于确认性主张。

### 1.2 四个核心条件

| 条件 | 材料 | 候选 | 输出上限 |
|---|---|---|---:|
| A = DRAFT_OPT_32 | 原草稿 | 有 | 32 |
| B = DRAFT_NOOPT_32 | 原草稿 | 无 | 32 |
| C = EMPTY_OPT_32 | 空 | 有 | 32 |
| D = EMPTY_NOOPT_32 | 空 | 无 | 32 |

按用户要求，本轮不扩展 512 档，也不把普通等长文本控制混入确认性检验。

预注册原文：

`study_recovery_confirm_v1/PREREGISTRATION_CN.md`

## 2. 数据来源与开发集隔离

### 2.1 数据来源

- 确认题来源：`data/paired_math_v2/HOLDOUT800_SEALED.jsonl`
- 初始无选项草稿来源：`reports/READERPLUS_HOLDOUT800_RQ3.jsonl`
- 初始草稿、题目和候选均来自该确认 split。

### 2.2 与开发集隔离

- `study_recovery_core_v2` 开发触发题：65。
- 确认题与开发 65 题题目 ID 重叠：**0**。
- 开发 65 题保留为开发证据，不并入确认统计。

边界说明：HOLDOUT800 在本项目其他研究中已使用过，因此“全新”指未参与本轮草稿恢复开发和阈值/问题发现，不是“项目历史上从未接触过的数据”。

## 3. 原草稿结论审计

以初始无选项输出中 `parse_math_answer` 返回 `None` 为严格触发，共 201 题。

### 3.1 已有明确结论但格式不合格：3 题

| question_id | 草稿中的明确结论 | 处理 |
|---|---|---|
| paired_math_v2/number_theory/451.json | `100100_b` | 有结论，但严格解析器不接受进制下标 |
| paired_math_v2/number_theory/247.json | `144_{62}` | 有结论，但严格解析器不接受进制下标 |
| paired_math_v2/prealgebra/528.json | `1:1` | 有结论，但严格解析器不接受比值格式 |

这 3 题不进入主确认队列，只进入 201 题敏感性分析。

### 3.2 只有中间推导：198 题

- 198/198 均达到 1024-token 上限；
- 没有明确最终结论；
- 作为预注册主确认队列。

因此，主分析没有把“草稿已给出答案、只做格式提取”的题混入“恢复未完成求解”。

审计文件：

- `development/draft_classification.csv`
- `checks/draft_classification_audit.md`

## 4. 执行完整性

### 4.1 烟测

- 10 道固定主队列题 × 4 条件 = 40 次真实调用；
- 40/40 单行 `Final answer:`；
- 40/40 正常 EOS；
- 0 次长度截断；
- 四个条件均通过 90% 有效提交门槛。

### 4.2 正式运行

| 范围 | 目标 | 完成 | 技术重试 |
|---|---:|---:|---:|
| 主确认 | 792 | 792 | 0 |
| 3 题敏感性 | 12 | 12 | 0 |
| 烟测 | 40 | 40 | 0 |

主确认停止原因：

- `eos = 790`
- `length = 2`

两次长度截断都来自 `paired_math_v2/precalculus/406.json` 的多答案枚举，不是持续解释性推导。

### 4.3 评分修正

在运行到 240/792 时，评分器发现确认集中存在 gold 比值 `1:2` 和分组整数 `50,\!625`，当前解析器未覆盖。

- 已完成的 240 条模型输出保留，不重跑；
- 只扩展评分器的比值对与分组整数解析；
- 模型题目、草稿、候选、prompt 和调度均未改变；
- 修正后 201/201 gold 均可解析；
- 从原断点续跑剩余请求。

记录：`checks/scoring_regression.md`

## 5. 主确认结果（198 题）

### 5.1 条件表现

| 条件 | 正确/198 | 准确率 | 格式提交 | 可解析 | length | 平均输出 token | 平均秒 |
|---|---:|---:|---:|---:|---:|---:|---:|
| A = DRAFT_OPT_32 | 118 | 59.60% | 198/198 | 198/198 | 0 | 10.45 | 0.778 |
| B = DRAFT_NOOPT_32 | 67 | 33.84% | 198/198 | 196/198 | 1 | 9.86 | 0.750 |
| C = EMPTY_OPT_32 | 92 | 46.46% | 198/198 | 198/198 | 0 | 10.60 | 0.625 |
| D = EMPTY_NOOPT_32 | 18 | 9.09% | 198/198 | 197/198 | 1 | 9.44 | 0.577 |

主确认共 792 次调用：

- 格式有效提交 792/792；
- 可解析 789/792；
- 总输出 7,992 token；
- 总生成耗时 540.532 秒。

### 5.2 预注册主检验

| 检验 | 差值 | 95%CI | n10 | n01 | 原始 p | Holm p |
|---|---:|---|---:|---:|---:|---:|
| 草稿收益 A−C | +13.13pp | [6.06, 20.20] | 39 | 13 | 0.000410 | 0.000410 |
| 选项收益 A−B | +25.76pp | [19.19, 32.32] | 56 | 5 | 5.65e-12 | 1.13e-11 |

两项主假设均通过预注册确认。

### 5.3 次要交互

| 指标 | 结果 |
|---|---:|
| I = (A−B)−(C−D) | −11.62pp |
| 95%CI | [−19.19, −4.04] |
| p | 0.00301 |

解释：

- 有草稿时，选项收益 `A−B` 为 +25.76pp；
- 无草稿时，选项收益 `C−D` 为 +37.37pp；
- 两项收益不是简单相加，同时提供草稿和选项时存在重叠。

该项为预注册次要分析，只作辅助解释，不替代两项主确认结论。

## 6. 敏感性分析（201 题）

把 3 道“已有结论但格式不合格”的题重新纳入后：

| 检验 | 差值 | 95%CI | n10 | n01 | 原始 p | Holm p |
|---|---:|---|---:|---:|---:|---:|
| 草稿收益 A−C | +13.43pp | [6.47, 20.40] | 40 | 13 | 0.000269 | 0.000269 |
| 选项收益 A−B | +26.37pp | [19.40, 33.33] | 58 | 5 | 1.66e-12 | 3.32e-12 |

201 题结果与主队列方向、量级和显著性一致。

但 3 题单独样本太小，不能单独用于确认性推断；它们只说明主结果对“已有结论但格式不合格”这一分层不敏感。

## 7. 与开发 65 题的对照

| 数据 | 草稿收益 A−C | 选项收益 A−B | 说明 |
|---|---:|---:|---|
| 开发 65 题 | +13.85pp，Holm p=0.1863 | +24.62pp，Holm p=0.0012 | 草稿方向一致但样本小，未检出显著 |
| 确认 198 题 | +13.13pp，Holm p=0.000410 | +25.76pp，Holm p=1.13e-11 | 两项均确认 |

开发题与确认题保持分离，不做合并主统计。确认结果复现了开发集的效应方向和量级，并提高了草稿收益的统计精度。

## 8. 结果解释

### 8.1 可以主张

1. 对“只有中间推导、没有明确最终结论”的触发草稿，保留原草稿在有候选时显著提高最终答案正确率。
2. 在保留原草稿时，提供候选答案显著提高最终答案正确率。
3. 主队列排除了明确写有最终答案的 3 题，因此草稿收益不能仅由“把现成答案改成 Final answer 格式”解释。

### 8.2 仍不能主张

1. **不能主张收益来自具体数学内容机制。**
   - 本轮没有等义改写对照；
   - 没有局部数学关系改错对照；
   - 没有普通等长文本对照。

2. **不能排除所有答案提取或候选匹配解释。**
   - 主队列排除了显式最终结论；
   - 但草稿中仍可能存在接近答案的中间表达式、数值线索或对候选的间接提示。

3. **不能把次要交互写成已确认的机制。**
   - 交互项是预注册次要分析；
   - 方向上提示草稿和选项存在重叠，但机制仍需专门实验。

4. **不能把结果外推到所有数学题。**
   - 样本是触发题；
   - 不是所有 MATH/HOLDOUT800 题目的总体准确率。

## 9. 为什么暂不扩大 32/512 重复实验

本轮只使用 32 token，因为确认目标是草稿收益和选项收益，不是预算曲线。

现有 v2 结果显示：

- 简短提交协议下，32 与 512 的四个核心组逐题结果完全相同；
- 所有输出通常提前 EOS；
- 当前 32-token 已足以检验四项核心条件。

因此暂不优先扩大 32/512 重复实验。预算比较只适合作为提交完整性检查，不是当前核心贡献。

## 10. 后续机制实验（本轮未执行）

若要主张“关键数学关系被模型实际使用”，建议另建机制实验：

### 10.1 草稿条件

在题目和候选固定时，为同一道题构造：

1. 原始草稿；
2. 只改变一个关键数学关系的局部错误草稿；
3. 保持数学含义的等义改写草稿；
4. 必要时加入等长普通文本对照。

### 10.2 关键比较

- 原草稿 vs 局部错误草稿：改变关键关系后，最终答案是否系统性改变；
- 原草稿 vs 等义改写：保持数学含义后，最终答案是否保持；
- 关系改变效应是否显著大于等义改写扰动。

### 10.3 约束

- 必须预先锁定题目、候选、改动位置和判定规则；
- 改动后需确认数学关系确实改变；
- 等义改写需验证数学含义保持一致；
- 不把本轮确认结果与机制实验合并。

## 11. 可复核文件

### 预注册与状态

- `study_recovery_confirm_v1/PREREGISTRATION_CN.md`
- `study_recovery_confirm_v1/run_status.yaml`
- `study_recovery_confirm_v1/checks/final_verification.json`

### 草稿审计

- `study_recovery_confirm_v1/development/draft_classification.csv`
- `study_recovery_confirm_v1/checks/draft_classification_audit.md`

### 主结果

- `study_recovery_confirm_v1/development/tables/results.md`
- `study_recovery_confirm_v1/development/tables/results.json`
- `study_recovery_confirm_v1/development/tables/primary_condition_table.csv`
- `study_recovery_confirm_v1/development/tables/primary_tests.csv`
- `study_recovery_confirm_v1/development/tables/primary_interaction.csv`
- `study_recovery_confirm_v1/development/tables/primary_16_combinations.csv`

### 敏感性分析

- `study_recovery_confirm_v1/development/tables/sensitivity_all_strict_condition_table.csv`
- `study_recovery_confirm_v1/development/tables/sensitivity_all_strict_tests.csv`

### 原始日志

- `study_recovery_confirm_v1/development/primary_runs.jsonl`
- `study_recovery_confirm_v1/development/sensitivity_runs.jsonl`
- `study_recovery_confirm_v1/checks/smoke_runs.jsonl`

### 质量检查

- `study_recovery_confirm_v1/checks/preflight.json`
- `study_recovery_confirm_v1/checks/smoke_check.md`
- `study_recovery_confirm_v1/checks/scoring_regression.md`
- `study_recovery_confirm_v1/checks/hashes.json`
- `study_recovery_confirm_v1/checks/final_verification.json`
