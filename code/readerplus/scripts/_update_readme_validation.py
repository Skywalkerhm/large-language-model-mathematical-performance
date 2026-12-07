import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\README.md")
t=p.read_text(encoding="utf-8")
section='''
### 32 题 validation：固定协议

使用 32 道 MATH train validation 题（排除 Reader checkpoint 用过的 64 条），固定分析 prompt 和冲突阈值：

| 指标 | 结果 |
|---|---:|
| Reader 不用 analysis | 18/32 = 56.25% |
| Reader 用 analysis | 17/32 = 53.13% |
| Native final 解析成功 | 21/32 |
| Native final 正确 | 18/32 |
| Reader/Native 冲突 | 5 |
| 固定协议最终正确 | **22/32 = 68.75%** |
| slow path 数量 | 16/32 |
| 修正正确 | 3 |

固定协议：

- `fast_threshold = 0.40`：Reader 置信度 ≥ 0.40 时走 fast path，不生成；
- 否则调用 Native analysis（3–5 条 bullet，max 96 tokens）；
- Reader 用 analysis 重新判断；
- Native 生成最多 6 步推导（max 512 tokens），要求 `Final answer: N`；
- 若 Native 最终答案与 Reader 冲突，且 Reader 置信度 < 0.70，则采纳 Native 最终答案。

在 32 题 validation 上，conflict threshold 0.50–0.70 的结果相同；选择 0.70 是更保守的设置。  
这套阈值只在 validation 上选定，358 题测试不使用测试集调参。

'''
anchor='## 路线图'
if anchor not in t: raise SystemExit('roadmap anchor missing')
t=t.replace(anchor, section+anchor,1)
p.write_text(t,encoding='utf-8')
print('README updated with 32q validation')
