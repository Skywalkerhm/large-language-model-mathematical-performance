import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\README.md")
t=p.read_text(encoding="utf-8")
section='''
## v3 进展：Native → Reader → Native

已实现用户提出的三段式流程：

```text
Native 生成判断基础
  → Reader 做 4 选 1 判断
  → Native 根据 Reader 的选择生成多步推导/证明文字
```

新增模块：

- `NativeGenerator.generate_analysis()`：生成 3–5 条判断基础，不直接选答案；
- `ReaderV3.score(..., analysis=...)`：把判断基础作为 Reader 上下文；
- `NativeGenerator.generate_solution()`：根据 Reader 选择生成推导；
- `NativeReaderNativePipeline`：基础三段式流程；
- `ConflictAwareNRNPipeline`：如果 Native 推导的最终答案与 Reader 冲突，按 Reader 置信度决定是否采纳 Native 的修正。

### 8 题基础 pilot

| 指标 | 结果 |
|---|---:|
| Reader 不用 analysis | 87.5% |
| Reader 用 analysis | 75.0% |
| analysis 帮助 | 0 |
| analysis 拖累 | 1 |
| 推导含 Final answer | 6/8 |
| 推导含步骤标记 | 2/8 |

结论：Native 的分析文本不一定会帮助 Reader，反而可能引入噪声。

### 16 题 conflict-aware pilot

| 指标 | 结果 |
|---|---:|
| Reader（带 analysis） | **11/16 = 68.75%** |
| Native 推导解析出最终答案 | 10/16 |
| Native 最终答案正确 | **10/10** |
| Reader/Native 冲突 | 2 |
| 低置信度修正后最终正确 | 11/16 = 68.75% |

关键发现：

- Native 的推导经常不服从 Reader 的选择，而是自己重新求解；
- 但在解析出最终答案的 10 题上，Native 最终答案全部正确；
- 两个冲突案例中，Native 都是正确的，Reader 都是错误的；
- 当前阈值 0.40 没有触发修正，因为这两个冲突的 Reader 置信度分别是 0.509 和 0.422；
- 如果阈值改为 0.55，在这 16 题上会把最终准确率提高到 **13/16 = 81.25%**。

但这只是 16 题 pilot 的事后阈值观察，不能当作已验证结论。下一步应在 32–64 题 validation 上校准阈值，并固定后再测。

### 当前判断

- 三段式流程已经跑通；
- Native 的“判断基础”目前对 Reader 有噪声，需要改成更短、更结构化或可选；
- Native 的“推导修正”信号很有潜力，但必须用验证集校准冲突采纳规则；
- 推导长度需要控制，否则容易截断，解析不到最终答案。

'''
anchor='## 路线图'
if anchor not in t: raise SystemExit('roadmap anchor missing')
t=t.replace(anchor, section+anchor,1)
p.write_text(t,encoding='utf-8')
print('README updated with v3 N-R-N')
