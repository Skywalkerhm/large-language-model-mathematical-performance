import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\README.md")
t=p.read_text(encoding="utf-8")
section='''
## v1.1 进展：generated-rationale PRM pilot

为了对齐推理分布，又用 4B Native 在训练题上生成了 rationale：

- 生成 120 道题 × 3 条 rationale；
- 有效样本 365 条，其中 positive 90 条；
- PRM v2 在 generated-rationale validation 上：
  - accuracy：**77.61%**
  - AUC：**0.764**
  - positive mean：0.446
  - negative mean：0.247

16 题 pilot：

| 指标 | 结果 |
|---|---:|
| Reader 准确率 | 62.5% |
| ReaderPlus 最终准确率 | 56.25% |
| fast path | 6/7 = 85.7% |
| slow path | 3/9 = 33.3% |
| 生成 token | 1,024 |

结论：

- PRM v2 已经对齐到生成 rationale 分布，但判别力仍只有 AUC 0.764；
- slow path 仍然拉低结果；
- 当前“先自由生成、再 PRM 选候选”的方式不够可靠；
- 下一步应改成 **candidate-conditioned verification**：对每个候选分别生成“支持它的 rationale”，再用 PRM 比较哪条 rationale 更可信，而不是让 Native 自由选答案。

'''
anchor='## 路线图'
if anchor not in t: raise SystemExit('roadmap anchor missing')
t=t.replace(anchor, section+anchor,1)
p.write_text(t,encoding='utf-8')
print('README updated with v1.1')
