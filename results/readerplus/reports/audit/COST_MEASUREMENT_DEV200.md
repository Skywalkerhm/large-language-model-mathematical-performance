# DEV200 成本快照（P2-6）

> 说明：来自已记录运行，不是同预热微基准；ReaderPlus 行只含 Native 生成，Reader 打分单列。

| 条件 | n | 准确率 | 生成 token | 输入 token | 合计 token | 耗时(s) |
|---|---:|---:|---:|---:|---:|---:|
| A' matched no-options | 200 | 77.5% | 105555 | 29673 | 135228 | 4288.7 |
| B' matched with-options | 200 | 74.0% | 118598 | 37271 | 155869 | 4812.7 |
| Matched Native (sampled slow-path prompt) | 200 | 76.5% | 111861 | 42671 | 154532 | 4578.4 |
| B-reason (original, greedy) | 200 | 82.0% | 98737 | 36871 | 135608 | 4170.6 |
| C4 4-order pure Reader | 200 | 60.5% | 0 | 152284 | 152284 | 147.4 |
| ReaderPlus-1024 (t=0.40, native gen only) | 200 | 82.0% | 57120 | 65832 | 122952 | 2644.4 |
| ReaderPlus-1024 (force-slow, t=1.0) | 200 | 90.0% | 128375 | 143819 | 272194 | 5572.3 |