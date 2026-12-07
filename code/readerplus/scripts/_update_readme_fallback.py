import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\README.md")
t=p.read_text(encoding="utf-8")
section='''
### 减少 slow path 解析失败：partial-solution fallback

针对 169 个 slow path 中 84 个解析不到 `Final answer` 的题，增加了 fallback：

```text
如果 solution 中没有 Final answer:
  把题目 + 选项 + 部分推导交给同一个 4B Native
  要求它只返回最受支持的选项号（max 8 tokens, greedy）
```

结果：

| 数据 | 原解析失败 | fallback 解析成功 | fallback 正确 | 最终准确率 |
|---|---:|---:|---:|---:|
| 32 题 validation | 11 | 11/11 | 4/11 | 22/32 = 68.75%（不变） |
| 358 题 test | 84 | **84/84** | 42/84 | **263/358 = 73.46%** |

358 题协议对比：

| 版本 | 准确率 |
|---|---:|
| 纯 Reader | 215/358 = 60.06% |
| N-R-N 固定协议（无 fallback） | 243/358 = 67.88% |
| **N-R-N + partial-solution fallback** | **263/358 = 73.46%** |

提升：

- 相对纯 Reader：**+48 题，+13.40pp**
- 相对无 fallback 版本：**+20 题，+5.59pp**
- slow path 解析失败：**84 → 0**

fallback 的 84 个答案中 42 个正确（50%），显著高于随机 25%，但仍低于显式 `Final answer` 的可靠性。  
因此 fallback 采用与主协议一致的 gated 规则：只在 Reader 置信度 < 0.70 且 fallback 与 Reader 冲突时替换。

注意：73.46% 只在当前 358 题上得到，仍需第二批独立数据复验；不能据此宣称稳定超过 DeepSeek-Flash。

'''
anchor='## 路线图'
if anchor not in t: raise SystemExit('roadmap anchor missing')
t=t.replace(anchor, section+anchor,1)
p.write_text(t,encoding='utf-8')
print('README updated with fallback')
