# mechanism_audit_v2

日期：2026-11-03  
依据：`草稿恢复与数学内容机制_审查修正及必做实验任务单_20261103.md`

## 当前范围

- P0 文档、队列、评分和材料审计：已完成可自动核验部分；人工双审仍标记 pending。
- P1 现有 180 条机制输出重分析：已完成。
- P2 同 60 题材料有效性补充：已完成 180 次同批真实 4B 调用。
- P3 同源 P/PM 单变量机制补充：不启动。

P3 不启动的原因：论文主线不再保留“已证实数学内容机制”主张。现有机制结果只能作为事后诊断，而且 P2 显示 600-token 摘录相对空材料没有行为收益，因此原机制对照不足以支持内容机制。

## P2 关键结果

| 条件 | 正确/60 | 准确率 |
|---|---:|---:|
| O600 原摘录 | 30 | 50.00% |
| EMPTY 无草稿 | 30 | 50.00% |
| OFULL 完整草稿 | 40 | 66.67% |

- O600−EMPTY = 0.00pp，p=1.0。
- OFULL−O600 = +16.67pp，Holm p=0.0388。
- OFULL−EMPTY = +16.67pp，Holm p=0.0425。

这说明当前机制实验使用的 600-token 摘录没有表现出相对空材料的草稿收益，截取本身改变了材料效果。原 O/P/M 机制比较不能解释为“数学内容机制阴性”。

## 人工复核状态

任务单要求两名数学复核人员。本次环境只能完成规则双遍和双 API 盲审：

- 201 题队列人工双审：pending。
- 60 题材料语义人工复核：pending。
- 错误目标双 API 盲审：46 题双方均判无明确目标，14 题未达成一致，尚无共同明确目标。

因此不得把自动审计冒充人工双审。

错误目标盲审最初尝试 `deepseek-reasoner`，但其返回内容未形成可解析 JSON；失败记录保留在原始日志中。最终第二审改用同模型、不同系统提示的独立 chat 复核。这仍是自动复核，不是两名人类数学复核者。

## 文件

- `correction_log.md`
- `freeze_timeline.md`
- `RESULTS_CN.md`
- `audits/cohort_audit.csv`
- `audits/scorer_diff.csv`
- `audits/scorer_regression.md`
- `audits/material_audit.csv`
- `audits/protection_rule_audit.md`
- `analysis/confirm_reanalysis.csv`
- `analysis/answer_transitions.csv`
- `analysis/error_targets_blinded.csv`
- `raw/p2_smoke_runs.jsonl`
- `raw/p2_completion_runs.jsonl`
- `tables/condition_results.csv`
- `tables/paired_tests.csv`
- `tables/transition_summary.csv`
- `checks/final_verification.json`
