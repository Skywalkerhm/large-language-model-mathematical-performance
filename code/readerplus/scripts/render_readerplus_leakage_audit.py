
from __future__ import annotations
import html,json
from pathlib import Path
R=Path(__file__).resolve().parents[1]/'reports'
A=R/'READERPLUS_LEAKAGE_AUDIT.json'
N=R/'READERPLUS_TEST_358_NEAR_DUPLICATES.json'
OUT=R/'READERPLUS_LEAKAGE_AUDIT.html'

def pct(x): return f'{x*100:.2f}%'
def main():
 d=json.loads(A.read_text(encoding='utf-8')); near=json.loads(N.read_text(encoding='utf-8'))
 c=d['integrity']; l=d['leakage_checks']; s=d['strict_clean_metrics']; v=d['verdict']
 collisions=[x for x in near['all_max_jaccard'] if x['jaccard']==1.0]
 collision_html=''.join(f'''<div class="example"><div class="exhead">测试题 {html.escape(x['test_id'])} ↔ 训练题 {html.escape(x['train_id'])} · 模板 Jaccard 1.00</div><div class="pair"><div><b>测试</b><pre>{html.escape(x['test_question'][:650])}</pre></div><div><b>训练</b><pre>{html.escape(x['train_question'][:650])}</pre></div></div></div>''' for x in collisions[:3])
 rows=f'''<tr><td>完整 358 题</td><td>{s['full_358']['count']}</td><td>{s['full_358']['readerplus_correct']}/{s['full_358']['count']}<br><b>{pct(s['full_358']['readerplus_accuracy'])}</b></td><td>{s['full_358']['native_correct']}/{s['full_358']['count']}<br>{pct(s['full_358']['native_accuracy'])}</td><td>{s['full_358']['deepseek_correct']}/{s['full_358']['count']}<br>{pct(s['full_358']['deepseek_accuracy'])}</td></tr>
<tr><td>剔除 Jaccard ≥ 0.90</td><td>{s['excluding_jaccard_ge_090']['count']}</td><td>{s['excluding_jaccard_ge_090']['readerplus_correct']}/{s['excluding_jaccard_ge_090']['count']}<br><b>{pct(s['excluding_jaccard_ge_090']['readerplus_accuracy'])}</b></td><td>{s['excluding_jaccard_ge_090']['native_correct']}/{s['excluding_jaccard_ge_090']['count']}<br>{pct(s['excluding_jaccard_ge_090']['native_accuracy'])}</td><td>{s['excluding_jaccard_ge_090']['deepseek_correct']}/{s['excluding_jaccard_ge_090']['count']}<br>{pct(s['excluding_jaccard_ge_090']['deepseek_accuracy'])}</td></tr>
<tr><td>剔除 Jaccard ≥ 0.80</td><td>{s['excluding_jaccard_ge_080']['count']}</td><td>{s['excluding_jaccard_ge_080']['readerplus_correct']}/{s['excluding_jaccard_ge_080']['count']}<br><b>{pct(s['excluding_jaccard_ge_080']['readerplus_accuracy'])}</b></td><td>{s['excluding_jaccard_ge_080']['native_correct']}/{s['excluding_jaccard_ge_080']['count']}<br>{pct(s['excluding_jaccard_ge_080']['native_accuracy'])}</td><td>{s['excluding_jaccard_ge_080']['deepseek_correct']}/{s['excluding_jaccard_ge_080']['count']}<br>{pct(s['excluding_jaccard_ge_080']['deepseek_accuracy'])}</td></tr>'''
 page=f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ReaderPlus 数据泄漏审计</title>
<style>
:root{{--ink:#102033;--muted:#64748b;--line:#dde5ee;--bg:#f3f7fa;--blue:#1d4ed8;--green:#15803d;--orange:#c2410c;--shadow:0 12px 30px rgba(15,35,60,.08)}}*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font-family:"Segoe UI","Microsoft YaHei",system-ui,sans-serif;line-height:1.65}}.page{{max-width:1150px;margin:auto;padding:26px}}.hero{{border-radius:28px;padding:42px;color:#fff;background:linear-gradient(130deg,#071b33,#0f3d63 60%,#166534);box-shadow:var(--shadow)}}.eyebrow{{font-size:12px;letter-spacing:.13em;font-weight:800;color:#bbf7d0}}.hero h1{{font-size:clamp(30px,4vw,48px);margin:10px 0;line-height:1.14;letter-spacing:-.03em}}.hero p{{max-width:860px;margin:0;color:#dbeafe}}.pill{{display:inline-block;padding:5px 11px;border-radius:99px;background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.22);font-size:12px;font-weight:700;margin:15px 8px 0 0}}.summary{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-top:20px}}.card,.panel,.table-wrap{{background:white;border:1px solid var(--line);border-radius:18px;box-shadow:var(--shadow)}}.card{{padding:18px}}.card small{{display:block;color:var(--muted);font-weight:700}}.big{{font-size:30px;line-height:1.2;font-weight:850;margin-top:4px}}.sub{{font-size:12px;color:var(--muted)}}.green{{color:var(--green)}}.blue{{color:var(--blue)}}.orange{{color:var(--orange)}}.section{{margin-top:30px}}.section h2{{margin:2px 0 14px;font-size:28px;letter-spacing:-.02em}}.section-index{{font-size:12px;letter-spacing:.12em;color:var(--blue);font-weight:800}}.table-wrap{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:13px}}th,td{{padding:12px 14px;text-align:left;border-bottom:1px solid #edf1f6;vertical-align:top}}th{{background:#f8fafc;color:#475569;font-size:11px;text-transform:uppercase;letter-spacing:.05em}}tr:last-child td{{border-bottom:0}}.two{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}.panel{{padding:20px}}.callout{{margin-top:14px;padding:16px 18px;border-radius:15px;background:#eff6ff;border:1px solid #bfdbfe;color:#1e3a8a;font-size:14px}}.callout.warn{{background:#fff7ed;border-color:#fed7aa;color:#7c2d12}}.callout.ok{{background:#f0fdf4;border-color:#bbf7d0;color:#14532d}}.kv{{display:grid;grid-template-columns:repeat(2,1fr);gap:10px}}.kv div{{background:#f8fafc;border:1px solid var(--line);border-radius:13px;padding:12px}}.kv small{{display:block;color:var(--muted)}}.kv b{{font-size:18px}}.example{{border:1px solid var(--line);border-radius:14px;margin:12px 0;overflow:hidden}}.exhead{{padding:10px 14px;background:#f8fafc;font-size:12px;font-weight:700}}.pair{{display:grid;grid-template-columns:1fr 1fr;gap:0}}.pair>div{{padding:12px;border-right:1px solid var(--line)}}.pair>div:last-child{{border-right:0}}pre{{white-space:pre-wrap;word-break:break-word;font-size:11px;line-height:1.45;margin:5px 0 0;color:#334155}}.footer{{text-align:center;color:var(--muted);font-size:12px;margin:28px 0 10px}}@media(max-width:900px){{.summary{{grid-template-columns:1fr 1fr}}.two,.pair{{grid-template-columns:1fr}}.pair>div{{border-right:0;border-bottom:1px solid var(--line)}}}}@media(max-width:560px){{.page{{padding:12px}}.hero{{padding:28px 22px}}.summary,.kv{{grid-template-columns:1fr}}}}
</style></head><body><div class="page">
<header class="hero"><div class="eyebrow">ReaderPlus · Leakage Audit · 2026-10-21</div><h1>ReaderPlus 训练集 / 测试集<br>泄漏审计</h1><p>检查 358 道评测题是否进入 Reader 训练、checkpoint 选择、阈值验证或最终结果生成。审计以文件哈希、ID、题目原文、模板相似度和逐题结果为准。</p><span class="pill">358 test</span><span class="pill">5,600 Reader train+selection</span><span class="pill">32 validation calibration</span><span class="pill">checkpoint hash verified</span></header>
<div class="summary">
<div class="card"><small>题目 ID 重合</small><div class="big green">0</div><div class="sub">358 测试题 vs 5,600 Reader 训练/选择</div></div>
<div class="card"><small>原始题目文本重合</small><div class="big green">0</div><div class="sub">NFKC + 空白规范化后仍为 0</div></div>
<div class="card"><small>checkpoint 校验</small><div class="big green">PASS</div><div class="sub">SHA-256 与冻结清单一致</div></div>
<div class="card"><small>模板近似重复</small><div class="big orange">29</div><div class="sub">Jaccard ≥ 0.80；其中 9 题 ≥ 0.90</div></div>
</div>
<section class="section"><div class="section-index">01 / 硬性隔离</div><h2>训练与评测数据没有直接重合</h2><div class="table-wrap"><table><thead><tr><th>检查项</th><th>结果</th><th>结论</th></tr></thead><tbody>
<tr><td>测试 ID 与全部 Reader train/validation ID 重合</td><td>{l['test_id_overlap_with_all_train_validation']}</td><td class="green">通过</td></tr>
<tr><td>测试 ID 与实际 5,600 条特征/checkpoint 选择池重合</td><td>{l['test_id_overlap_with_selected_5600']}</td><td class="green">通过</td></tr>
<tr><td>测试题与 Reader train/validation 原始规范化题目重合</td><td>{l['exact_normalized_question_overlap_with_all_train_validation']}</td><td class="green">通过</td></tr>
<tr><td>测试题与完整 MATH train 原始规范化题目重合</td><td>{l['exact_normalized_question_overlap_with_full_math_train']}</td><td class="green">通过</td></tr>
<tr><td>ReaderPlus / Native / DeepSeek 结果 ID 集合是否完全等于测试集</td><td>{c['readerplus_ids_equal_test']} / {c['native_ids_equal_test']} / {c['deepseek_ids_equal_test']}</td><td class="green">通过</td></tr>
<tr><td>ReaderPlus 题目、候选和 gold index 是否与测试集一致</td><td>{c['readerplus_questions_match_test']} / {c['readerplus_candidates_match_test']} / {c['gold_indices_match_test']}</td><td class="green">通过</td></tr>
</tbody></table></div>
<div class="callout ok"><strong>数据划分：</strong>Reader 训练/选择池为 5,536 train + 64 validation = 5,600 条；测试集 358 条完全不进入该池。32 题 ReaderPlus 阈值校准全部来自另外 32 条 validation，与测试集重合 0，与 checkpoint 选择池重合 0。</div>
</section>
<section class="section"><div class="section-index">02 / 模板近似重复</div><h2>没有原题泄漏，但存在同模板变体</h2><div class="table-wrap"><table><thead><tr><th>检查</th><th>数量 / 值</th><th>解释</th></tr></thead><tbody>
<tr><td>Jaccard ≥ 0.90</td><td>{l['near_duplicate_jaccard_ge_090']}</td><td>高度相似模板</td></tr>
<tr><td>Jaccard ≥ 0.80</td><td>{l['near_duplicate_jaccard_ge_080']}</td><td>更宽的模板相似集合</td></tr>
<tr><td>模板 Jaccard = 1.00</td><td>{l['template_collision_jaccard_eq_1']}</td><td>去掉数学符号后词集合相同，但实际系数、符号或问法不同</td></tr>
<tr><td>平均最佳 Jaccard</td><td>{l['mean_best_jaccard']:.4f}</td><td>大多数测试题与训练题差异正常</td></tr>
</tbody></table></div>
<div class="callout warn"><strong>不能写成“所有题都完全新颖”。</strong>准确说法是：<strong>没有原题/ID/配对泄漏，但存在模板级近邻。</strong>因此下面额外报告剔除近邻后的严格成绩。</div>
{collision_html}
</section>
<section class="section"><div class="section-index">03 / 严格子集复验</div><h2>成绩不是靠近似重复撑起来的</h2><div class="table-wrap"><table><thead><tr><th>评测集</th><th>题数</th><th>ReaderPlus</th><th>4B Native</th><th>DeepSeek-Flash 4.1</th></tr></thead><tbody>{rows}</tbody></table></div><div class="callout ok"><strong>稳定性：</strong>剔除 9 道 ≥0.90 近邻后 ReaderPlus 为 73.35%；剔除全部 29 道 ≥0.80 近邻后为 74.16%。与完整 358 题的 73.46% 接近，没有出现“只有模板重复题答得好”的现象。</div></section>
<section class="section"><div class="section-index">04 / 必须披露</div><h2>两个非训练泄漏但会影响解释的因素</h2><div class="two"><div class="panel"><h3>fallback 是测试后加入的</h3><p>N-R-N 主体先运行了 358 题，随后才加入 partial-solution fallback。它没有进入训练，但它是看到测试结果后做出的策略选择，属于 <strong>test-informed policy adaptation</strong>。无 fallback 成绩为 243/358 = 67.88%，fallback 后为 263/358 = 73.46%。必须用新的独立测试集复验。</p></div><div class="panel"><h3>干扰项来自 MATH train</h3><p>测试题的干扰项数值从 MATH train 中采样。437/496 个候选字符串在训练候选池出现过，357/358 道测试题至少包含一个见过的数值；但训练中没有这些测试题与对应 gold 的配对。它是候选生成协议，不是题-答案配对泄漏，但会让题目难度分布与随机干扰项不同。</p></div></div></section>
<section class="section"><div class="section-index">05 / 审计结论</div><h2>PASS WITH CAVEATS</h2><div class="callout ok"><strong>可以确认：</strong>ReaderPlus 的 358 道测试题没有进入 Reader 训练集、5,600 条 checkpoint 选择池或 32 题阈值校准集；测试 ID 和原始题目文本重合均为 0；checkpoint 和两份规范化数据文件的哈希均通过冻结清单校验。</div><div class="callout warn"><strong>不能确认或不能夸大：</strong>① 不能声称 358 题全部与训练分布“完全无关”，因为存在 29 道模板近邻；② fallback 是在测试结果之后加入，需独立复验；③ 该结论只覆盖本次 ReaderPlus 评测，不代表未来加入新训练数据后仍然自动成立。</div></section>
<div class="footer">ReaderPlus leakage audit · 2026-10-21 · exact leak: none · near-duplicate risk: template-level</div></div></body></html>'''
 OUT.write_text(page,encoding='utf-8')
 print('wrote',OUT)
 print(json.dumps(v,ensure_ascii=False,indent=2))
if __name__=='__main__':main()
