# 统一成本口径（DEV200 / HOLDOUT200）

## DEV200

| 条件 | 调用数 | 生成 token | 输入 token | 耗时(s) |
|---|---:|---:|---:|---:|
| A | 251 | 124242 | 97878 | 5266.8 |
| B_direct_base | 200 | 800 | 32071 | 65.8 |
| B_reason_base | 236 | 99025 | 82076 | 4194.9 |
| C-ReaderV3（单顺序 forward） | 200 | 0 | 38071 | 36.8 |
| ReaderPlus t=0.40 | 4×200 forward + 83 analysis + 83 solution + 21 fallback | 57120 | 65832 | 2644.386 |

## HOLDOUT200

| 条件 | 调用数 | 生成 token | 输入 token | 耗时(s) |
|---|---:|---:|---:|---:|
| A | 240 | 120401 | 79712 | 4870.6 |
| B_direct_base | 200 | 800 | 28738 | 64.7 |
| B_reason_base | 227 | 88359 | 66498 | 3580.4 |
| C-ReaderV3（单顺序 forward） | 200 | 0 | 34738 | 34.1 |
| ReaderPlus t=0.40 | 4×200 forward + 84 analysis + 84 solution + 17 fallback | 54902 | 59558 | 2486.826 |

## 固定比例 vs 固定成本

- 固定调用比例（E3）：各策略升级相同 q 的题数，比较路由信息效用；不保证实际 token/时间相同。
- 固定成本（阈值/预算）：按实际执行分支计成本，报告准确率—成本点；不得用测试题完整 slow 时长事后挑最优子集。
- C-ReaderV3 的 forward pass 有输入 token 但零生成；不能把零生成当成零计算。