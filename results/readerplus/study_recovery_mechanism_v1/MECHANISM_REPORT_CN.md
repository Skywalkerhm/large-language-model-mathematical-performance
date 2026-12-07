# 固定草稿数学内容机制实验最终报告

> **审查修订（2026-11-03）**：本报告保留为原始事后诊断记录。后续 `mechanism_audit_v2` 发现 600-token 摘录相对空材料没有行为收益，而完整草稿有 +16.67pp 收益；因此本报告的“未检出数学内容机制”不能作为机制阴性结论，只能视为材料背景不成立下的探索性结果。另，保护条件应写成 `P−O ≥ −10pp`；本报告中的“55题答案完全相同”应改为“55题正确性标签相同”。原句由 `mechanism_audit_v2/correction_log.md` 更正。最终解释见 `mechanism_audit_v2/RESULTS_CN.md`。

日期：2026-11-03  
研究版本：`study_recovery_mechanism_v1`  
状态：已完成

## 0. 结论摘要

本轮固定题目和候选，只比较三种草稿材料：

- O：原草稿；
- P：保持全部数学内容的等义措辞改写；
- M：只改变一个关键数学关系的局部错误草稿。

60 道配对题的结果：

| 条件 | 正确/60 | 准确率 |
|---|---:|---:|
| 原草稿 O | 30 | 50.00% |
| 等义改写 P | 32 | 53.33% |
| 局部改错 M | 29 | 48.33% |

预注册主检验：

`P−M = +5.00pp`，95%CI [−1.67, 11.67]，精确 McNemar p=0.375。

等义改写保护条件通过：`O−P = −3.33pp`，没有低于预设的 −10pp 门槛。

但主检验不显著。因此：

> 在当前 60 题、当前改错强度和 32-token 提交协议下，未检出“改变一个关键数学关系会系统性改变最终答案”的证据。

本轮**不支持**草稿数学内容机制主张。不能写成“模型没有使用数学内容”，只能写成“未检出该机制”。

## 1. 研究目标

确认轮已经证明：

- 保留中间推导草稿提高最终答案正确率；
- 提供候选答案提高最终答案正确率。

本轮进一步检验：这些收益是否依赖草稿里的具体数学关系，而不只是措辞、上下文或候选匹配。

## 2. 样本

- 来源：`study_recovery_confirm_v1` 的 198 道主确认题。
- 抽样：按学科分层，固定种子 `2026110303`，抽取 60 题。
- 学科分布：

| 学科 | 题数 |
|---|---:|
| algebra | 5 |
| counting_and_probability | 7 |
| geometry | 8 |
| intermediate_algebra | 22 |
| number_theory | 5 |
| prealgebra | 4 |
| precalculus | 9 |

每道题使用原始草稿的一个约 600-token 摘录，范围 532–599 token，平均 584。

## 3. 三种材料

### O：原草稿

来自 4B 初始无选项生成，截断到约 600 token。该草稿仍没有明确最终答案。

### P：等义改写

使用受保护数学改写：

- 所有 LaTeX 数学片段保持不变；
- 所有题外数值保持不变；
- 只替换自然语言词句；
- 改写长度比例 1.000–1.013；
- 每条至少发生一次自然语言替换。

这是为了严格避免改写过程修改公式。它比自由语义改写更窄，因此不能代表最强的等义改写。

### M：局部关系改错

- 每条只替换原草稿中的一个精确 substring；
- 改动必须改变一个数学关系；
- 不修改 gold 和候选；
- 不包含 `Final answer`；
- 55 条来自 DeepSeek 候选，5 条经人工复核后替换为更清晰的手工单点改错。

逐条 before/after 和改动原因：

`development/variant_validation.csv`

## 4. 构造成本与评测分离

- DeepSeek 只帮助构造局部改错候选；
- DeepSeek 不参与 4B 评测；
- 等义改写最终由确定性受保护数学改写完成；
- 所有 DeepSeek 原始调用保存在 `development/variant_api_calls.jsonl`；
- 没有把 DeepSeek 的数学答案作为 4B 输出。

构造协议修订：

`PROTOCOL_AMENDMENT_CN.md`

## 5. 执行完整性

| 范围 | 目标 | 完成 | 技术重试 |
|---|---:|---:|---:|
| 烟测 | 30 | 30 | 0 |
| 正式机制评测 | 180 | 180 | 0 |

- 正式评测全部首次技术调用成功；
- 180/180 格式有效提交；
- 180/180 可解析；
- 180/180 正常 EOS；
- 0 次长度截断。

模型和 tokenizer 哈希：

- model：`cf3f798ee02ba45f9622aa8892a47369ab667d0afbf154ee7c2212de42e6302d`
- tokenizer：`5f9e4d4901a92b997e463c1f46055088b6cca5ca61a6522d1b9f64c4bb81cb42`

## 6. 条件结果

| 条件 | 正确/60 | 准确率 | 提交 | 解析 | 平均输出 token | 平均耗时(s) |
|---|---:|---:|---:|---:|---:|---:|
| O：原草稿 | 30 | 50.00% | 60/60 | 60/60 | 10.52 | 0.712 |
| P：等义改写 | 32 | 53.33% | 60/60 | 60/60 | 10.53 | 0.713 |
| M：局部改错 | 29 | 48.33% | 60/60 | 60/60 | 10.52 | 0.718 |

总输出 token：1,894。  
总生成耗时：128.543 秒。

## 7. 预注册主检验

主假设：`P−M > 0`。

| 指标 | 结果 |
|---|---:|
| P−M | +5.00pp |
| 95%CI | [−1.67, 11.67] |
| n10 | 4 |
| n01 | 1 |
| 精确 McNemar p | 0.375 |
| 结论 | 未检出差异 |

## 8. 次要检验

| 比较 | 差值 | 95%CI | n10 | n01 | p | Holm p |
|---|---:|---|---:|---:|---:|---:|
| O−M | +1.67pp | [0.00, 5.00] | 1 | 0 | 1.0 | 1.0 |
| O−P | −3.33pp | [−10.00, 3.33] | 1 | 3 | 0.625 | 1.0 |

等义改写没有明显破坏草稿表现，预注册保护条件通过。

## 9. 逐题稳定性

60 题中有 55 题在 O/P/M 三条件下正确性完全相同：

| O | P | M | 题数 |
|---:|---:|---:|---:|
| 0 | 0 | 0 | 27 |
| 0 | 1 | 0 | 3 |
| 1 | 0 | 1 | 1 |
| 1 | 1 | 0 | 1 |
| 1 | 1 | 1 | 28 |

只有 5 题出现条件间差异：

| question_id | O | P | M |
|---|---:|---:|---:|
| counting_and_probability/184 | 0 | 1 | 0 |
| geometry/201 | 1 | 0 | 1 |
| intermediate_algebra/407 | 0 | 1 | 0 |
| intermediate_algebra/458 | 1 | 1 | 0 |
| intermediate_algebra/836 | 0 | 1 | 0 |

其中只有 `intermediate_algebra/458` 出现“原草稿和等义改写正确，但局部改错错误”，与预期的机制方向一致。单题不能支持系统性机制。

完整逐题变化：

`development/tables/changed_cases.csv`

## 10. 结果解释

### 10.1 已支持

- 单个关键关系改错没有在本样本中造成显著的整体准确率下降；
- 等义改写基本保持了整体表现；
- 因此确认轮的草稿收益不能直接归因于一个容易改变的关键关系。

### 10.2 未支持

- “改变一个关键数学关系会系统性改变最终答案”；
- “4B 正在稳定执行草稿中的数学推导链”；
- “模型忽略了数学内容”这一反向主张也不能成立。本轮只说明未检出预期效应。

### 10.3 可能原因

1. 局部改错可能没有改变最终答案所依赖的关键分支；
2. 选项存在时，模型可能更多依赖候选匹配或先验；
3. 32-token 直接提交阶段可能压缩了草稿推理的影响；
4. 60 题中只有 5 题出现任何正确性变化，统计功效受不一致对数限制；
5. 草稿本身是截断的中间推导，局部错误可能被模型忽略或修正。

以上都是解释假设，不是已证实机制。

## 11. 与确认结果的关系

| 研究 | 发现 |
|---|---|
| 确认轮 198 题 | 草稿收益 +13.13pp，选项收益 +25.76pp，均显著 |
| 机制轮 60 题 | 关键关系改错相对等义改写仅 +5.00pp，不显著 |

两轮并不矛盾：

- 确认轮说明“有草稿 vs 无草稿”有显著差异；
- 机制轮说明“草稿内的一个局部关系改动”尚未造成可检测差异。

草稿收益可能来自上下文、候选匹配、结构提示或其他数学内容，而不能仅归因于单个被改动的关系。

## 12. 边界

1. 样本仅 60 题；
2. 等义改写是受保护的词句改写，不是最强的自由语义重写；
3. 每条只改变一个数学关系，改错强度有限；
4. 只使用 32-token 直接提交；
5. 只使用本地 Qwen3.5-4B；
6. 未检出不等于无效应；
7. 不能把本轮结果写成“数学内容没有作用”。

## 13. 可复核文件

### 预注册、修订与状态

- `study_recovery_mechanism_v1/PREREGISTRATION_CN.md`
- `study_recovery_mechanism_v1/PROTOCOL_AMENDMENT_CN.md`
- `study_recovery_mechanism_v1/run_status.yaml`
- `study_recovery_mechanism_v1/checks/final_verification.json`

### 变体

- `study_recovery_mechanism_v1/development/variants.jsonl`
- `study_recovery_mechanism_v1/development/variant_validation.csv`
- `study_recovery_mechanism_v1/development/variant_api_calls.jsonl`
- `study_recovery_mechanism_v1/checks/variant_assembly_summary.json`

### 结果

- `study_recovery_mechanism_v1/development/tables/results.md`
- `study_recovery_mechanism_v1/development/tables/results.json`
- `study_recovery_mechanism_v1/development/tables/condition_table.csv`
- `study_recovery_mechanism_v1/development/tables/tests.csv`
- `study_recovery_mechanism_v1/development/tables/combinations.csv`
- `study_recovery_mechanism_v1/development/tables/changed_cases.csv`

### 原始日志

- `study_recovery_mechanism_v1/development/mechanism_runs.jsonl`
- `study_recovery_mechanism_v1/checks/smoke_runs.jsonl`
