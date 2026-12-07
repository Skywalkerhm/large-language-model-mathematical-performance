# E2 独立 HOLDOUT 配对统计

- 总题数：200，触发：29（14.50%）
- 四格：both 4、only R0 1、only R1 8、neither 16
- R0：5/29 = 17.24%
- R1：12/29 = 41.38%
- 差值：24.14pp，95%CI [0.66, 44.46]，McNemar p=0.039062

## 全 200 题流程收益

- 非触发题 171 题，A' strict 正确 162
- R0 全流程：167/200 = 83.50%
- R1 全流程：174/200 = 87.00%
- 收益：3.5pp

## 提示与判分一致性

- 原 e2e finalize_open：要求 `Final answer: \boxed{...}`
- E2 R0：要求 `Final answer: <answer>`
- 判分：同为 parse_math_answer
- **判定：提示不同（输出格式不同），判分相同。E2 R0 是新恢复协议，不等同于原 A finalization。**