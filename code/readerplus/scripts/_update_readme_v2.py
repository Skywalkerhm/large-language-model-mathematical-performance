import pathlib
p=pathlib.Path(r"C:\Users\Admin\OneDrive\app\4bapi\math\readerplus\README.md")
t=p.read_text(encoding="utf-8")
section='''
## v2 进展：candidate-conditioned verification

按“每个候选分别生成 rationale，再比较哪条更可信”的方式做了 v2：

- 训练：60 道题 × 4 个候选 × 1 条 candidate-conditioned rationale；
- 共 240 个样本，其中 positive 60 个；
- PRM v3 validation：
  - sample accuracy：**79.55%**
  - AUC：**0.777**
  - group selection accuracy：**63.6%**（11 道 validation 题）
  - verdict-only selection：**63.6%**（与 PRM 相同）

16 题 test pilot：

| 方法 | 准确率 |
|---|---:|
| Reader | **62.5%** |
| PRM-only selection | 56.25% |
| verdict-only selection | 56.25% |
| Reader + PRM（alpha 0.9） | 62.5% |
| Reader + PRM（alpha 0.7） | 62.5% |

结论：

- candidate-conditioned verification 没有超过 Reader；
- PRM 与 verdict-only 完全同分，说明 PRM 没有提供额外判别信号；
- 4B Native 生成的 candidate-specific rationale 仍然不足以让 4B PRM 可靠验证；
- 继续只改 PRM/controller，收益会非常有限。

'''
anchor='## 路线图'
if anchor not in t: raise SystemExit('roadmap anchor missing')
t=t.replace(anchor, section+anchor,1)
p.write_text(t,encoding='utf-8')
print('README updated with v2')
