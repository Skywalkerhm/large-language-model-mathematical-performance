# 评分回归样例（P1-3）

| 用例 | 期望 | 实际 | 结果 |
|---|---|---|---|
| fraction vs decimal | True | True | PASS |
| percent vs decimal | True | True | PASS |
| exact fraction vs decimal | True | True | PASS |
| different integers | False | False | PASS |
| tiny non-zero not zero | False | False | PASS |
| float noise equal | True | True | PASS |
| large integer real diff | False | False | PASS |
| B-direct bare label | 3 | 3 | PASS |
| B-direct prose label | None | None | PASS |
| B-direct arithmetic text | None | None | PASS |
| B-reason single | 2 | 2 | PASS |
| B-reason repeated same | 2 | 2 | PASS |
| B-reason conflicting | None | None | PASS |

通过 13/13，失败 0。