# 原草稿结论审计

严格触发共 201 题。

## 已有明确结论但格式不合格（3 题）

| question_id | 原因 |
|---|---|
| paired_math_v2/number_theory/451.json | 已输出 `100100_b`，但严格解析器不接受进制下标 |
| paired_math_v2/number_theory/247.json | 已输出 `144_{62}`，但严格解析器不接受进制下标 |
| paired_math_v2/prealgebra/528.json | 已输出 `1:1`，但严格解析器不接受比值答案 |

## 只有中间推导（198 题）

- 198/198 均在 1024-token 上限处停止；
- 没有抽取出明确最终结论；
- 与开发 65 题无重叠。

## 备注

`paired_math_v2/geometry/135.json` 的文本里出现“the answer is”式措辞，但生成在 1024 token 处截断且没有完成结论，因此归入 `intermediate_only_truncated`，不归入“已有结论”。
