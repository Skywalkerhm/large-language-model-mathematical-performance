# study_recovery_core_v2 结果摘要

日期：2026-11-03

完整报告：`RECOVERY_V2_FINAL_REPORT_CN.md`

## 协议

- 65 道开发触发题 × 10 个核心条件。
- 32/512 两档使用完全相同的简短输出提示，只改变 `max_new_tokens`。
- 补全提示：只输出一行 `Final answer: <数学值>`，不解释、不推导。
- 烟测 100 次与正式 650 次分开；烟测不计入主统计。

## 完成与质量

- 烟测：100/100 单行提交，100/100 EOS，0 截断。
- 核心：650/650 调用完成，全部首次调用成功，无技术重试。
- 诊断：65/65 调用完成，全部首次调用成功。
- 核心格式有效提交：650/650。
- 核心可解析：649/650。
- 核心长度截断：2/650（均为同一道多答案题）。

## 条件准确率

| 条件 | 准确率 |
|---|---:|
| DRAFT_OPT_32 | 53.85% |
| DRAFT_NOOPT_32 | 29.23% |
| EMPTY_OPT_32 | 40.00% |
| EMPTY_NOOPT_32 | 10.77% |
| TEXT_OPT_32 | 44.62% |
| TEXT_NOOPT_32 | 10.77% |
| DRAFT_OPT_512 | 53.85% |
| DRAFT_NOOPT_512 | 29.23% |
| EMPTY_OPT_512 | 40.00% |
| EMPTY_NOOPT_512 | 10.77% |
| DIAG_OPTIONS_ONLY_32 | 21.54% |

## 核心结论

1. 简短输出提示修复了 v1 的协议退化：v1 六个 32-token 条件为 0/390 有效最终答案；v2 为 390/390 格式有效提交、389/390 可解析。
2. 有选项时，保留草稿优于去掉草稿：`Δ32 = +24.62pp`，Holm p=0.0012。
3. 无选项时，草稿的 `+13.85pp` 点估计未通过 Holm 校正：`G32` Holm p=0.1863，不能写成已确认收益。
4. 未检出草稿与选项的交互：`I32 = −4.62pp`，p=0.5169。
5. 32/512 四个核心组逐题正确性完全相同，三项预算差异均为 0。只能写“本协议下未检出输出上限敏感性”，不能写“短推理与长推理等效”。
6. 相对等长控制文本，未检出数学草稿的特异性差异。

## 文件

- 主结果：`development/tables/results.md`
- 机器可读结果：`development/tables/results.json`
- 条件表：`development/tables/condition_table.csv`
- 核心检验：`development/tables/core_tests.csv`
- 长度检验：`development/tables/length_tests.csv`
- 预算检验：`development/tables/budget_tests.csv`
- 烟测：`checks/smoke_check.md`
- 评分回归：`checks/scoring_regression.md`
- 最终核验：`checks/final_verification.json`

## 边界

- 65 道开发触发题，样本量有限。
- 不显著只能表述为“未检出差异”，不能表述为“无差异”或“等效”。
- v1 与 v2 不合并主统计。
