
from __future__ import annotations
import html, json, math
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
R=ROOT/'reports'
SUMMARY=R/'THREE_MODEL_TEST_358_SUMMARY.json'
AUDIT=R/'READERPLUS_LEAKAGE_AUDIT.json'
OUT1=R/'READERPLUS_VS_NATIVE_VS_DEEPSEEK41_COST_ACCURACY.html'
OUT2=R/'READERPLUS_VS_NATIVE_COST_ACCURACY.html'

def pct(x): return f'{x*100:.2f}%'
def n(x,d=0): return f'{x:,.{d}f}'
def wilson(k,nn,z=1.96):
    p=k/nn; den=1+z*z/nn; c=(p+z*z/(2*nn))/den
    m=z*math.sqrt(p*(1-p)/nn+z*z/(4*nn*nn))/den
    return c-m,c+m

def main():
    d=json.loads(SUMMARY.read_text(encoding='utf-8'))
    audit=json.loads(AUDIT.read_text(encoding='utf-8'))
    rp=d['models']['readerplus']; nv=d['models']['native_4b']; ds=d['models']['deepseek_flash_41']
    nq=d['count']; pair=d['pairwise']
    rp_ci=wilson(rp['correct'],nq); nv_ci=wilson(nv['correct'],nq); ds_ci=wilson(ds['four_order_correct'],nq)
    rp_tpc=rp['total_tokens']/rp['correct']; nv_tpc=nv['total_tokens']/nv['correct']; ds_tpc=ds['total_tokens']/ds['four_order_correct']
    rp_energy=rp['seconds']/3600*.6*.6
    ds_peak=ds['input_tokens']/1e6*.30+ds['output_tokens']/1e6*1.20
    ds_off=ds['input_tokens']/1e6*.15+ds['output_tokens']/1e6*.60
    subject_rows=[]
    for s,v in d['subject'].items():
        c=v['count']; a=v['readerplus']; b=v['deepseek']; c4=v['native']
        subject_rows.append(f"<tr><td>{html.escape(s)}</td><td>{c}</td><td><b>{a}/{c}</b><br>{pct(a/c)}</td><td>{b}/{c}<br>{pct(b/c)}</td><td>{c4}/{c}<br>{pct(c4/c)}</td><td>{a-c4:+d}</td><td>{b-c4:+d}</td></tr>")
    page=f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>ReaderPlus vs 4B Native vs DeepSeek-Flash 4.1 · 358 题对比</title>
<style>
:root{{--ink:#102033;--muted:#637286;--line:#dbe5ef;--bg:#f2f6fa;--blue:#1d4ed8;--teal:#0f766e;--orange:#c2410c;--green:#15803d;--red:#b91c1c;--shadow:0 12px 30px rgba(15,35,60,.08)}}*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font-family:"Segoe UI","Microsoft YaHei",system-ui,sans-serif;line-height:1.65}}.page{{max-width:1180px;margin:auto;padding:26px}}.hero{{border-radius:28px;padding:44px;color:#fff;background:linear-gradient(130deg,#071b33,#0d3b66 58%,#0f766e);box-shadow:var(--shadow)}}.eyebrow{{font-size:12px;letter-spacing:.13em;text-transform:uppercase;color:#a5f3fc;font-weight:800}}.hero h1{{margin:10px 0;font-size:clamp(30px,4.4vw,50px);line-height:1.12;letter-spacing:-.03em}}.hero h1 span{{color:#99f6e4}}.hero p{{max-width:900px;margin:0;color:#dbeafe}}.pills{{display:flex;flex-wrap:wrap;gap:9px;margin-top:20px}}.pill{{padding:6px 12px;border-radius:99px;background:rgba(255,255,255,.11);border:1px solid rgba(255,255,255,.22);font-size:12px;font-weight:700}}.summary{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-top:22px}}.card,.panel,.table-wrap,.verdict{{background:#fff;border:1px solid var(--line);border-radius:18px;box-shadow:var(--shadow)}}.card{{padding:18px}}.card small{{display:block;color:var(--muted);font-weight:700}}.big{{font-size:31px;line-height:1.2;font-weight:850;letter-spacing:-.035em;margin-top:4px}}.sub{{font-size:12px;color:var(--muted)}}.blue{{color:var(--blue)}}.orange{{color:var(--orange)}}.teal{{color:var(--teal)}}.green{{color:var(--green)}}.verdict{{display:grid;grid-template-columns:repeat(3,1fr);gap:0;margin-top:18px;overflow:hidden}}.verdict>div{{padding:20px;border-right:1px solid var(--line)}}.verdict>div:last-child{{border-right:0}}.verdict strong{{font-size:17px}}.verdict p{{font-size:13px;color:var(--muted);margin:6px 0 0}}.section{{margin-top:30px}}.section-head{{display:flex;justify-content:space-between;align-items:end;gap:16px;margin-bottom:13px}}.section-index{{font-size:12px;letter-spacing:.12em;font-weight:800;color:var(--blue)}}.section h2{{margin:2px 0 0;font-size:28px;letter-spacing:-.025em;line-height:1.25}}.section-head p{{margin:0;max-width:580px;text-align:right;color:var(--muted);font-size:14px}}.table-wrap{{overflow:auto}}table{{border-collapse:collapse;width:100%;font-size:13px}}th,td{{padding:12px 14px;text-align:left;border-bottom:1px solid #edf1f6;white-space:nowrap;vertical-align:top}}th{{background:#f8fafc;color:#475569;font-size:11px;letter-spacing:.06em;text-transform:uppercase}}tr:last-child td{{border-bottom:0}}.pos{{color:var(--green);font-weight:750}}.two{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}.panel{{padding:21px}}.panel h3{{margin:0 0 10px;font-size:17px}}.bar{{margin:10px 0}}.bar label{{display:flex;justify-content:space-between;font-size:12px;margin-bottom:4px}}.track{{height:12px;background:#eaf0f7;border-radius:99px;overflow:hidden}}.fill{{height:100%;border-radius:99px}}.f1{{background:linear-gradient(90deg,#1d4ed8,#60a5fa)}}.f2{{background:linear-gradient(90deg,#c2410c,#fb923c)}}.f3{{background:linear-gradient(90deg,#0f766e,#2dd4bf)}}.callout{{margin-top:14px;padding:16px 18px;border-radius:15px;background:#eff6ff;border:1px solid #bfdbfe;color:#1e3a8a;font-size:14px}}.callout.warn{{background:#fff7ed;border-color:#fed7aa;color:#7c2d12}}.callout.ok{{background:#f0fdf4;border-color:#bbf7d0;color:#14532d}}.kv{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}}.kv>div{{background:#f8fafc;border:1px solid var(--line);border-radius:13px;padding:12px}}.kv small{{display:block;color:var(--muted)}}.kv b{{font-size:18px}}.code{{font-family:Consolas,monospace;background:#0b1727;color:#dbeafe;padding:18px;border-radius:16px;font-size:13px;white-space:pre-wrap;line-height:1.6}}.tag{{display:inline-block;padding:2px 8px;border-radius:99px;background:#eff6ff;color:#1d4ed8;font-size:11px;font-weight:800}}.footer{{margin:30px 0 10px;text-align:center;color:var(--muted);font-size:12px}}@media(max-width:900px){{.summary{{grid-template-columns:1fr 1fr}}.verdict,.two{{grid-template-columns:1fr}}.verdict>div{{border-right:0;border-bottom:1px solid var(--line)}}.section-head{{display:block}}.section-head p{{text-align:left;margin-top:6px}}}}@media(max-width:560px){{.page{{padding:12px}}.hero{{padding:28px 22px}}.summary,.kv{{grid-template-columns:1fr}}}}
</style></head><body><div class="page">
<header class="hero"><div class="eyebrow">SemState Math · Three-model comparison</div><h1>ReaderPlus vs 4B Native<br><span>vs DeepSeek-V4.1-Flash</span></h1><p>同一 358 道 MATH-500 数值四选一、同一四个选项、四种循环顺序、无外部工具。DeepSeek 使用官方 API 直调；ReaderPlus 与 Native 使用本地 4B。</p><div class="pills"><span class="pill">2026-10-21</span><span class="pill">358 题</span><span class="pill">四顺序协议</span><span class="pill">DeepSeek-Flash-4.1</span><span class="pill">DeepSeek-V4.1-Flash-1017</span><span class="pill">无工具</span></div></header>
<div class="summary">
<div class="card"><small>ReaderPlus</small><div class="big blue">{pct(rp['accuracy'])}</div><div class="sub">{rp['correct']}/{nq} · {pct(rp_ci[0])}–{pct(rp_ci[1])}</div></div>
<div class="card"><small>4B Native</small><div class="big orange">{pct(nv['accuracy'])}</div><div class="sub">{nv['correct']}/{nq} · {pct(nv_ci[0])}–{pct(nv_ci[1])}</div></div>
<div class="card"><small>DeepSeek-Flash 4.1 · 四顺序</small><div class="big teal">{pct(ds['four_order_accuracy'])}</div><div class="sub">{ds['four_order_correct']}/{nq} · {pct(ds_ci[0])}–{pct(ds_ci[1])}</div></div>
<div class="card"><small>DeepSeek-Flash 4.1 · 单顺序</small><div class="big teal">{pct(ds['single_order_accuracy'])}</div><div class="sub">{ds['single_order_correct']}/{nq} · 只调用一次</div></div>
</div>
<div class="verdict">
<div><strong class="blue">ReaderPlus ≈ DeepSeek</strong><p>四顺序都是 263/358，整体完全同分；ReaderPlus 没有落后官方 Flash 直调。</p></div>
<div><strong class="teal">误差互补</strong><p>两者共同答对 208 题，各自独有答对 55 题。Oracle 上限 318/358，但这不是任何单一系统的实际成绩。</p></div>
<div><strong class="orange">Native 明显落后</strong><p>ReaderPlus 和 DeepSeek 都比 Native 高 40.22 个百分点；Native 仅 119/358。</p></div>
</div>
</section>

<section class="section"><div class="section-head"><div><div class="section-index">01 / 三组总表</div><h2>准确率、Token、时间</h2></div><p>DeepSeek 时间为 8 并发 API 调用；不与本地单设备延迟直接等同。</p></div>
<div class="table-wrap"><table><thead><tr><th>模型 / 路径</th><th>准确率</th><th>输入 Token</th><th>输出 Token</th><th>总 Token</th><th>Token / 正确题</th><th>时间</th><th>执行方式</th></tr></thead><tbody>
<tr><td><strong>ReaderPlus</strong><br><small>4B Reader + 4B Native</small></td><td><strong class="blue">{pct(rp['accuracy'])}</strong><br>{rp['correct']}/{nq}</td><td>{n(rp['input_tokens'])}</td><td>{n(rp['output_tokens'])}</td><td>{n(rp['total_tokens'])}</td><td>{n(rp_tpc,1)}</td><td>{rp['seconds']:,.1f}s</td><td>本地，无工具</td></tr>
<tr><td><strong>4B Native</strong><br><small>直接选择</small></td><td><strong class="orange">{pct(nv['accuracy'])}</strong><br>{nv['correct']}/{nq}</td><td>{n(nv['input_tokens'])}</td><td>{n(nv['output_tokens'])}</td><td>{n(nv['total_tokens'])}</td><td>{n(nv_tpc,1)}</td><td>{nv['seconds']:,.1f}s</td><td>本地，无工具</td></tr>
<tr><td><strong>DeepSeek-V4.1-Flash</strong><br><small>API 直调，四顺序投票</small></td><td><strong class="teal">{pct(ds['four_order_accuracy'])}</strong><br>{ds['four_order_correct']}/{nq}</td><td>{n(ds['input_tokens'])}</td><td>{n(ds['output_tokens'])}</td><td>{n(ds['total_tokens'])}</td><td>{n(ds_tpc,1)}</td><td>{ds['seconds']:,.1f}s</td><td>API，8 workers</td></tr>
</tbody></table></div>
<div class="callout"><strong>结论：</strong>四顺序协议下，ReaderPlus 与 DeepSeek-Flash 4.1 都是 <strong>73.46%</strong>，ReaderPlus 没有落后；DeepSeek 使用更少 Token，并在 8 并发下更快。若只允许 DeepSeek 单次直调，成绩为 <strong>67.32%</strong>，低于 ReaderPlus 的四顺序结果。</div>
</section>

<section class="section"><div class="section-head"><div><div class="section-index">02 / 配对差异</div><h2>同分不等于同错</h2></div><p>同一批题逐题配对检验。</p></div>
<div class="two">
<div class="panel"><h3>ReaderPlus vs DeepSeek</h3><div class="kv"><div><small>共同答对</small><b>{pair['readerplus_vs_deepseek']['both']}</b></div><div><small>仅 ReaderPlus 对</small><b>{pair['readerplus_vs_deepseek']['only_a']}</b></div><div><small>仅 DeepSeek 对</small><b>{pair['readerplus_vs_deepseek']['only_b']}</b></div></div><div class="callout ok"><strong>McNemar p = {pair['readerplus_vs_deepseek']['mcnemar_exact_p']:.2f}</strong>：没有可检测的总体准确率差异，但误差集合明显不同。</div></div>
<div class="panel"><h3>相对 4B Native</h3><div class="table-wrap"><table><thead><tr><th>比较</th><th>独有答对</th><th>Native 独有答对</th><th>p 值</th></tr></thead><tbody><tr><td>ReaderPlus</td><td>{pair['readerplus_vs_native']['only_a']}</td><td>{pair['readerplus_vs_native']['only_b']}</td><td>{pair['readerplus_vs_native']['mcnemar_exact_p']:.2e}</td></tr><tr><td>DeepSeek</td><td>{pair['deepseek_vs_native']['only_a']}</td><td>{pair['deepseek_vs_native']['only_b']}</td><td>{pair['deepseek_vs_native']['mcnemar_exact_p']:.2e}</td></tr></tbody></table></div></div>
</div>
<div class="callout warn"><strong>Oracle 上限：</strong>把 ReaderPlus 和 DeepSeek 的答案做“事后二选一”最多可覆盖 <strong>{d['oracle_union']['readerplus_or_deepseek_correct']}/358 = {pct(d['oracle_union']['accuracy'])}</strong>。这只是误差互补空间，不代表可直接部署的模型成绩，也不能用来宣称已经达到该准确率。</div>
</section>

<section class="section"><div class="section-head"><div><div class="section-index">03 / 分学科</div><h2>谁在哪些学科更强</h2></div><p>ReaderPlus 在 algebra、prealgebra 略高；DeepSeek 在其余学科更高。</p></div>
<div class="table-wrap"><table><thead><tr><th>学科</th><th>题数</th><th>ReaderPlus</th><th>DeepSeek</th><th>Native</th><th>RP−Native</th><th>DS−Native</th></tr></thead><tbody>{''.join(subject_rows)}</tbody></table></div>
</section>

<section class="section"><div class="section-head"><div><div class="section-index">04 / 速度与成本</div><h2>DeepSeek 的 Token 效率最高</h2></div><p>本地模型按假设电费；DeepSeek 按官方 API 价格估算。</p></div>
<div class="two">
<div class="panel"><h3>Token / 正确题</h3>
<div class="bar"><label><span>ReaderPlus</span><b>{n(rp_tpc,1)}</b></label><div class="track"><div class="fill f1" style="width:{rp_tpc/max(rp_tpc,nv_tpc,ds_tpc)*100:.1f}%"></div></div></div>
<div class="bar"><label><span>4B Native</span><b>{n(nv_tpc,1)}</b></label><div class="track"><div class="fill f2" style="width:{nv_tpc/max(rp_tpc,nv_tpc,ds_tpc)*100:.1f}%"></div></div></div>
<div class="bar"><label><span>DeepSeek-Flash 4.1</span><b>{n(ds_tpc,1)}</b></label><div class="track"><div class="fill f3" style="width:{ds_tpc/max(rp_tpc,nv_tpc,ds_tpc)*100:.1f}%"></div></div></div>
<div class="callout ok">DeepSeek 每正确题只需约 {n(ds_tpc,1)} tokens，是 ReaderPlus 的约 {rp_tpc/ds_tpc:.1f}× 更低。</div></div>
<div class="panel"><h3>DeepSeek API 估算</h3><div class="kv"><div><small>峰时 cache-miss</small><b>${ds_peak:.5f}</b></div><div><small>非峰时 cache-miss</small><b>${ds_off:.5f}</b></div><div><small>每正确题（峰时）</small><b>${ds_peak/ds['four_order_correct']:.7f}</b></div></div><div class="callout">按官方当前价格：input cache-miss 峰时 $0.30 / 1M、非峰时 $0.15 / 1M；output 峰时 $1.20 / 1M、非峰时 $0.60 / 1M。实际缓存命中未知，因此这里按较高的 cache-miss 口径估算。</div></div>
</div>
<div class="callout warn"><strong>时间口径：</strong>DeepSeek 的 {ds['seconds']:.1f}s 来自 8 个 API worker 并发；ReaderPlus 的 {rp['seconds']:.1f}s 和 Native 的 {nv['seconds']:.1f}s 是本地 4B 执行时间。它们可以说明工作量，但不能把 API wall time 直接当作单请求延迟比较。</div>
</section>

<section class="section"><div class="section-head"><div><div class="section-index">05 / DeepSeek 直调细节</div><h2>四顺序投票优于单次调用</h2></div><p>模型 ID：deepseek-flash；官方名称：DeepSeek-V4.1-Flash-1017。</p></div>
<div class="two"><div class="panel"><div class="kv"><div><small>单顺序</small><b>{ds['single_order_correct']}/358 = {pct(ds['single_order_accuracy'])}</b></div><div><small>四顺序投票</small><b>{ds['four_order_correct']}/358 = {pct(ds['four_order_accuracy'])}</b></div><div><small>完全一致票</small><b>{ds['unanimous']}</b></div></div></div><div class="panel"><h3>四个顺序分别正确</h3><div class="table-wrap"><table><thead><tr><th>顺序</th><th>正确</th><th>准确率</th></tr></thead><tbody>{''.join(f"<tr><td>顺序 {i}</td><td>{v}/358</td><td>{pct(v/358)}</td></tr>" for i,v in ds['per_order_correct'].items())}</tbody></table></div></div></div>
<div class="callout ok"><strong>可复现性：</strong>请求使用兼容 OpenAI 的 Chat Completions，temperature=0，max_tokens=8，返回模型字段为 <code>deepseek-flash</code>；四次调用分别对应四个循环选项顺序，最终按多数票合并。</div>
</section>

<section class="section"><div class="section-head"><div><div class="section-index">06 / 限制</div><h2>这个结论能说到哪里</h2></div><p>避免把 358 题结果外推成通用数学能力。</p></div>
<div class="two"><div class="panel"><h3>可以成立</h3><p>在相同 358 道数值四选一题、四顺序和无工具条件下，ReaderPlus 与 DeepSeek-Flash 4.1 总体准确率相同，且都显著高于 4B Native。ReaderPlus 的误差与 DeepSeek 有较强互补性。</p></div><div class="panel"><h3>不能成立</h3><p>不能说 ReaderPlus 是通用证明模型，不能把 Oracle 88.83% 当实际成绩；ReaderPlus 仍是单轮固定协议，fallback 为首轮后新增；DeepSeek 数据也来自单次评测，未见 10 轮均值。DeepSeek 的 8 worker 时间不等于单请求延迟。</p></div></div>
</section>

<section class="section"><div class="section-head"><div><div class="section-index">07 / 复核文件</div><h2>数据入口</h2></div><p>统计口径与逐题记录均已保存。</p></div>
<div class="table-wrap"><table><thead><tr><th>数据</th><th>文件</th></tr></thead><tbody>
<tr><td>三模型汇总</td><td>reports/THREE_MODEL_TEST_358_SUMMARY.json</td></tr>
<tr><td>ReaderPlus 逐题结果</td><td>reports/READERPLUS_TEST_358_FINAL.jsonl</td></tr>
<tr><td>DeepSeek 逐题结果</td><td>reports/DEEPSEEK_FLASH_41_TEST_358_FINAL.json</td></tr>
<tr><td>DeepSeek 原始 API 结果</td><td>math/semstate_math_lab/reports/evaluation/MATH500_DEEPSEEK_CHAT_4ORDER.json</td></tr>
<tr><td>4B Native 基线</td><td>math/semstate_math_lab/reports/evaluation/MATH500_4B_READER_VS_NATIVE_4ORDER.json</td></tr>
</tbody></table></div></section>
<div class="footer">ReaderPlus vs 4B Native vs DeepSeek-Flash 4.1 · 358 题 · 无外部工具 · 2026-10-21</div>
</div></body></html>'''
    audit_section=f"""<section class="section"><div class="section-head"><div><div class="section-index">07 / 数据泄漏审计</div><h2>训练与评测隔离：PASS WITH CAVEATS</h2></div><p>完整审计见 <a href="READERPLUS_LEAKAGE_AUDIT.html">READERPLUS_LEAKAGE_AUDIT.html</a></p></div>
<div class="summary"><div class="card"><small>测试 ID 重合</small><div class="big green">0</div><div class="sub">358 题 vs 5,600 条 Reader 训练/选择池</div></div><div class="card"><small>原始题目重合</small><div class="big green">0</div><div class="sub">与全部 train/validation 及完整 MATH train</div></div><div class="card"><small>checkpoint 哈希</small><div class="big green">PASS</div><div class="sub">与冻结清单一致</div></div><div class="card"><small>模板近邻 ≥0.80</small><div class="big orange">29</div><div class="sub">其中 9 题 Jaccard ≥0.90</div></div></div>
<div class="two" style="margin-top:16px"><div class="panel"><h3>剔除近邻后仍然稳定</h3><div class="table-wrap"><table><thead><tr><th>子集</th><th>题数</th><th>ReaderPlus</th><th>Native</th><th>DeepSeek</th></tr></thead><tbody><tr><td>完整</td><td>358</td><td><b>{pct(audit['strict_clean_metrics']['full_358']['readerplus_accuracy'])}</b></td><td>{pct(audit['strict_clean_metrics']['full_358']['native_accuracy'])}</td><td>{pct(audit['strict_clean_metrics']['full_358']['deepseek_accuracy'])}</td></tr><tr><td>剔除 ≥0.90</td><td>{audit['strict_clean_metrics']['excluding_jaccard_ge_090']['count']}</td><td><b>{pct(audit['strict_clean_metrics']['excluding_jaccard_ge_090']['readerplus_accuracy'])}</b></td><td>{pct(audit['strict_clean_metrics']['excluding_jaccard_ge_090']['native_accuracy'])}</td><td>{pct(audit['strict_clean_metrics']['excluding_jaccard_ge_090']['deepseek_accuracy'])}</td></tr><tr><td>剔除 ≥0.80</td><td>{audit['strict_clean_metrics']['excluding_jaccard_ge_080']['count']}</td><td><b>{pct(audit['strict_clean_metrics']['excluding_jaccard_ge_080']['readerplus_accuracy'])}</b></td><td>{pct(audit['strict_clean_metrics']['excluding_jaccard_ge_080']['native_accuracy'])}</td><td>{pct(audit['strict_clean_metrics']['excluding_jaccard_ge_080']['deepseek_accuracy'])}</td></tr></tbody></table></div></div><div class="panel"><h3>必须披露</h3><p>没有原题、ID 或题目-gold 配对泄漏；但存在 29 道同模板变体。fallback 是在看到 358 题结果后加入，不是训练泄漏，但属于测试后验策略调整，仍需新测试集复验。测试干扰项数值来自 MATH train，这是候选生成协议，不是题目-答案配对泄漏。</p></div></div></section>"""
    anchor='<section class="section"><div class="section-head"><div><div class="section-index">07 / 复核文件'
    page=page.replace(anchor,audit_section+anchor.replace('07 / 复核文件','08 / 复核文件'))
    page=page.replace('<tr><td>三模型汇总</td>', '<tr><td>数据泄漏审计</td><td>reports/READERPLUS_LEAKAGE_AUDIT.html</td></tr>\n<tr><td>三模型汇总</td>')
    OUT1.write_text(page,encoding='utf-8')
    OUT2.write_text(page,encoding='utf-8')
    print('wrote',OUT1)
    print('wrote',OUT2)
    print(json.dumps({'readerplus':rp['accuracy'],'native':nv['accuracy'],'deepseek_single':ds['single_order_accuracy'],'deepseek_4order':ds['four_order_accuracy'],'rp_vs_ds_p':pair['readerplus_vs_deepseek']['mcnemar_exact_p'],'oracle':d['oracle_union']['accuracy']},indent=2))
if __name__=='__main__':main()
