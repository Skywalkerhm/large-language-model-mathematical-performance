import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\README.md")
t=p.read_text(encoding="utf-8")
section='''
### 固定协议在独立 358 题上的结果

协议固定后，在独立 358 道 MATH-500 数值四选一上测试：

| 指标 | 结果 |
|---|---:|
| Reader（不用 analysis，4 顺序） | **215/358 = 60.06%** |
| ReaderPlus N-R-N 固定协议 | **243/358 = 67.88%** |
| 提升 | **+28 题，+7.82pp** |
| fast path | 189 题，146 正确 = **77.25%** |
| slow path | 169 题，最终 97 正确 = **57.40%** |
| slow 中 Reader 不用 analysis | 69/169 = 40.83% |
| slow 中 Reader 用 analysis | 72/169 = 42.60% |
| Native final 解析成功 | 85/358 |
| Native final 正确 | 74/85 |
| Reader/Native 冲突 | 25 |
| 修正后正确 | **25/25** |
| 生成 token | 84,635 |
| 总耗时 | 3,711.9s ≈ 62 分钟 |

关键观察：

- 高置信度题走 fast path，准确率 77.25%，不生成；
- 低置信度题走 slow path，Reader 只有 40.8%，但 Native 推导 + 冲突修正把它拉到 57.4%；
- 25 个冲突全部被修正正确，说明“Native 推导的最终答案”是有效的修正信号；
- 但 169 个 slow path 题中只有 85 个解析出 Native final，84 个因截断/格式问题回退到 Reader；
- 这套阈值来自 32 题 validation，358 题没有参与阈值调参。

重要限制：

- 25/25 冲突修正非常小，不能当作稳定泛化结果；
- 84 个 slow path 题没有解析到 Native final，说明 6 步 + 512 token 仍然不够稳定；
- analysis 在整体 validation 上是轻微负收益（56.25% → 53.13%），它的价值主要体现在低置信度 slow path；
- 需要在更多独立数据上重复，避免把 25 个冲突案例当成确定结论。

'''
anchor='## 路线图'
if anchor not in t: raise SystemExit('roadmap anchor missing')
t=t.replace(anchor, section+anchor,1)
p.write_text(t,encoding='utf-8')
print('README updated with 358 test')
