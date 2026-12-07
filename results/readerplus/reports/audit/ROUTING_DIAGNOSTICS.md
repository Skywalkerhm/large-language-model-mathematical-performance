# ReaderPlus 路由诊断（P1-7）

总题数：1000

## fast / slow

| 路径 | 题数 | 正确 | 准确率 |
|---|---:|---:|---:|
| fast | 564 | 431 | 76.42% |
| slow | 436 | 350 | 80.28% |

- fast 中 Reader 错但 B-reason 对：**106**
- fast 中 Reader 对但 B-reason 错：**52**

## slow path 相对初始 Reader

| 初始→最终 | 题数 |
|---|---:|
| unchanged_right | 143 |
| corrected | 207 |
| worsened | 27 |
| unchanged_wrong | 59 |
| net_gain | 180 |

## fallback 与冲突

- fallback 调用 116，应用 80，其中正确 22
- 冲突 176，修正 176，修正后正确 170，修正后错误 6