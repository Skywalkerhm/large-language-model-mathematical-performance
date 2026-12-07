import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\README.md")
t=p.read_text(encoding="utf-8")
section='''
## v1 进展：Rationale-level PRM pilot

已经训练了第一版 rationale-level PRM：

- 训练数据：1,500 道 MATH train + 64 validation；
- 正例：gold candidate + 官方 solution；
- 负例：hard wrong candidate + 官方 solution，或 gold candidate + 错误题目的 rationale；
- 共 4,692 个三元组；
- 验证集：192 个样本。

验证结果：

- accuracy：**99.48%**
- AUC：**1.00**
- positive mean：0.994
- negative mean：0.007

但在 16 道测试题上的 pilot：

| 指标 | 结果 |
|---|---:|
| Reader 准确率 | 62.5% |
| ReaderPlus 最终准确率 | 62.5% |
| fast path | 5/5 = 100% |
| slow path | 5/11 = 45.5% |
| 生成 token | 1,024 |

结论：

- PRM 能完美区分“官方 solution + 正确候选”与“错误候选/错误 rationale”；
- 但它没有迁移到 4B Native 生成的 rationale；
- slow path 反而拉低了 Reader 的结果；
- 说明当前 PRM 过拟合官方 solution 的写法，训练分布与推理分布不一致。

下一步 v1.1：

1. **用 4B Native 在训练题上生成 rationale**，用“最终答案是否正确”或“与官方答案是否一致”做标签；
2. 用生成 rationale 重新训练 PRM；
3. 把 alpha 提高到 0.9–0.95，让 PRM 只做加成，不直接覆盖 Reader；
4. controller 只在 Reader 置信度非常低时才走 slow path；
5. 在更多测试题上验证，而不是只看 16 题。

'''
anchor='## 路线图'
if anchor not in t: raise SystemExit('roadmap anchor missing')
t=t.replace(anchor, section+anchor,1)
p.write_text(t,encoding='utf-8')
print('README updated with PRM pilot')
