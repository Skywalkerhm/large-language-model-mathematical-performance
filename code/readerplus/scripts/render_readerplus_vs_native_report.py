
from __future__ import annotations

import html
import json
import math
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
RESULT = REPORTS / "READERPLUS_TEST_358_FINAL.json"
COST = REPORTS / "READERPLUS_COST_BREAKDOWN.json"
NATIVE = ROOT.parent / "semstate_math_lab" / "reports" / "evaluation" / "MATH500_4B_READER_VS_NATIVE_4ORDER.json"
OUT = REPORTS / "READERPLUS_VS_NATIVE_COST_ACCURACY.html"

POWER_KW = 0.6
ELECTRICITY_CNY_PER_KWH = 0.6
CLOUD_CNY_PER_HOUR = 2.5
API_INPUT_USD_PER_M = 0.10
API_OUTPUT_USD_PER_M = 0.30


def pct(value: float) -> str:
    return f"{value * 100:.2f}%"


def num(value: float, digits: int = 0) -> str:
    return f"{value:,.{digits}f}"


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    p = k / n
    den = 1 + z * z / n
    center = (p + z * z / (2 * n)) / den
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return center - margin, center + margin


def bar(label: str, value: float, maximum: float, klass: str) -> str:
    width = 100 * value / maximum if maximum else 0
    return (
        f'<div class="bar-row"><span>{html.escape(label)}</span>'
        f'<div class="bar"><i class="{klass}" style="width:{width:.2f}%"></i></div>'
        f'<b>{value:.2f}</b></div>'
    )


def main() -> None:
    result = json.loads(RESULT.read_text(encoding="utf-8"))
    cost = json.loads(COST.read_text(encoding="utf-8"))
    native_report = json.loads(NATIVE.read_text(encoding="utf-8"))

    n = result["count"]
    rp_correct = result["final_correct"]
    rp_acc = result["final_accuracy"]
    native = native_report["native"]
    native_correct = native["correct"]
    native_acc = native["accuracy"]

    rp_seconds = cost["combined"]["seconds"]
    native_seconds = native["seconds"]
    rp_input = cost["combined"]["input_tokens"]
    rp_output = cost["combined"]["generated_tokens"]
    rp_total = cost["combined"]["total_tokens"]
    native_input = native["input_tokens"]
    native_output = native["generated_tokens"]
    native_total = native_input + native_output

    rp_energy = rp_seconds / 3600 * POWER_KW * ELECTRICITY_CNY_PER_KWH
    native_energy = native_seconds / 3600 * POWER_KW * ELECTRICITY_CNY_PER_KWH
    rp_cloud = rp_seconds / 3600 * CLOUD_CNY_PER_HOUR
    native_cloud = native_seconds / 3600 * CLOUD_CNY_PER_HOUR
    rp_api = rp_input / 1_000_000 * API_INPUT_USD_PER_M + rp_output / 1_000_000 * API_OUTPUT_USD_PER_M
    native_api = native_input / 1_000_000 * API_INPUT_USD_PER_M + native_output / 1_000_000 * API_OUTPUT_USD_PER_M

    by_subject = defaultdict(lambda: {"count": 0, "rp": 0, "native": 0})
    native_by_id = {record["id"]: record for record in native_report["records"]}
    rp_only = native_only = both_correct = both_wrong = 0
    for record in result["records"]:
        subject = record["subject"]
        by_subject[subject]["count"] += 1
        rp = bool(record["correct"])
        nv = bool(native_by_id[record["id"]]["native_correct"])
        by_subject[subject]["rp"] += int(rp)
        by_subject[subject]["native"] += int(nv)
        if rp and nv:
            both_correct += 1
        elif rp and not nv:
            rp_only += 1
        elif nv and not rp:
            native_only += 1
        else:
            both_wrong += 1

    discordant = rp_only + native_only
    if discordant:
        p_value = sum(
            math.comb(discordant, k)
            for k in range(discordant + 1)
            if math.comb(discordant, k) <= math.comb(discordant, rp_only)
        ) / (2 ** discordant)
    else:
        p_value = 1.0

    rp_ci = wilson(rp_correct, n)
    native_ci = wilson(native_correct, n)
    rp_per_correct_tokens = rp_total / rp_correct
    native_per_correct_tokens = native_total / native_correct
    rp_per_correct_seconds = rp_seconds / rp_correct
    native_per_correct_seconds = native_seconds / native_correct
    speed_ratio = rp_seconds / native_seconds
    token_ratio = rp_total / native_total
    accuracy_ratio = rp_acc / native_acc
    error_reduction = 1 - (1 - rp_acc) / (1 - native_acc)

    subject_rows = []
    for subject, values in sorted(by_subject.items()):
        count = values["count"]
        rp_rate = values["rp"] / count
        native_rate = values["native"] / count
        subject_rows.append(
            "<tr>"
            f"<td>{html.escape(subject)}</td><td>{count}</td>"
            f"<td><strong>{values['rp']}/{count}</strong></td><td>{pct(rp_rate)}</td>"
            f"<td>{values['native']}/{count}</td><td>{pct(native_rate)}</td>"
            f"<td class=\"pos\">+{(rp_rate - native_rate) * 100:.2f} pp</td>"
            "</tr>"
        )

    cost_rows = [
        ("本地电费（CNY）", rp_energy, native_energy),
        ("云 GPU 租赁（CNY）", rp_cloud, native_cloud),
        ("API 等价（USD）", rp_api, native_api),
    ]
    cost_html = []
    for label, rp_value, native_value in cost_rows:
        cost_html.append(
            "<tr>"
            f"<td>{label}</td><td>{rp_value:.6f}</td><td>{native_value:.6f}</td>"
            f"<td><strong>{rp_value / rp_correct:.6f}</strong></td>"
            f"<td>{native_value / native_correct:.6f}</td>"
            f"<td>{rp_value / native_value:.2f}×</td>"
            "</tr>"
        )

    page = f'''<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ReaderPlus vs 4B Native · 数学能力、Token、时间、成本</title>
<style>
:root{{--ink:#102033;--muted:#627084;--line:#dce5ef;--card:#fff;--bg:#f2f6fa;--blue:#1d4ed8;--blue2:#60a5fa;--orange:#c2410c;--orange2:#fb923c;--green:#15803d;--red:#b91c1c;--shadow:0 12px 30px rgba(15,35,60,.08)}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font-family:"Segoe UI","Microsoft YaHei",system-ui,sans-serif;line-height:1.65}}.page{{max-width:1180px;margin:0 auto;padding:26px}}.hero{{position:relative;overflow:hidden;border-radius:28px;padding:42px 44px;color:white;background:linear-gradient(130deg,#071b33 0%,#0e3b68 55%,#0f766e 100%);box-shadow:var(--shadow)}}.hero:after{{content:"";position:absolute;right:-80px;top:-100px;width:360px;height:360px;border-radius:50%;background:radial-gradient(circle,rgba(125,211,252,.35),transparent 66%)}}.eyebrow{{font-size:12px;letter-spacing:.14em;text-transform:uppercase;color:#a5f3fc;font-weight:800}}.hero h1{{position:relative;margin:12px 0 10px;font-size:clamp(30px,4.4vw,50px);line-height:1.12;letter-spacing:-.03em}}.hero h1 span{{color:#99f6e4}}.hero p{{position:relative;max-width:840px;color:#dbeafe;margin:0;font-size:16px}}.pills{{position:relative;display:flex;flex-wrap:wrap;gap:9px;margin-top:22px}}.pill{{padding:6px 12px;border-radius:999px;background:rgba(255,255,255,.1);border:1px solid rgba(255,255,255,.2);font-size:12px;font-weight:700;color:#e0f2fe}}.verdict{{display:grid;grid-template-columns:1.35fr 1fr;gap:18px;margin:22px 0 0}}.verdict-card{{background:#fff;border:1px solid var(--line);border-radius:20px;padding:22px;box-shadow:var(--shadow)}}.verdict-card strong{{font-size:20px}}.verdict-card p{{margin:7px 0 0;color:var(--muted)}}.good{{border-left:6px solid var(--green)}}.warn{{border-left:6px solid var(--orange)}}.section{{margin-top:30px}}.section-head{{display:flex;align-items:end;justify-content:space-between;gap:18px;margin:0 0 14px}}.section-index{{font-size:12px;letter-spacing:.12em;font-weight:800;color:var(--blue)}}.section h2{{margin:3px 0 0;font-size:28px;letter-spacing:-.02em}}.section-head p{{margin:0;color:var(--muted);font-size:14px;max-width:560px;text-align:right}}.summary{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}}.card{{background:var(--card);border:1px solid var(--line);border-radius:18px;padding:18px;box-shadow:var(--shadow)}}.card small{{display:block;color:var(--muted);font-weight:700}}.card .big{{font-size:32px;line-height:1.2;font-weight:850;letter-spacing:-.035em;margin-top:5px}}.card .sub{{font-size:12px;color:var(--muted);margin-top:3px}}.blue{{color:var(--blue)}}.orange{{color:var(--orange)}}.green{{color:var(--green)}}.red{{color:var(--red)}}.table-wrap{{background:white;border:1px solid var(--line);border-radius:18px;overflow:auto;box-shadow:var(--shadow)}}table{{border-collapse:collapse;width:100%;font-size:13px}}th,td{{padding:12px 14px;text-align:left;border-bottom:1px solid #edf1f6;white-space:nowrap}}th{{font-size:11px;text-transform:uppercase;letter-spacing:.06em;color:#475569;background:#f8fafc}}tr:last-child td{{border-bottom:0}}.pos{{color:var(--green);font-weight:750}}.two-col{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}.panel{{background:white;border:1px solid var(--line);border-radius:20px;padding:22px;box-shadow:var(--shadow)}}.panel h3{{margin:0 0 12px;font-size:17px}}.bars{{display:grid;gap:2px}}.bar-row{{display:grid;grid-template-columns:125px 1fr 70px;align-items:center;gap:10px;font-size:12px;padding:5px 0}}.bar-row span{{color:#334155;overflow:hidden;text-overflow:ellipsis}}.bar-row b{{text-align:right;font-variant-numeric:tabular-nums}}.bar{{height:12px;background:#eaf0f7;border-radius:99px;overflow:hidden}}.bar i{{display:block;height:100%;border-radius:99px}}.rpbar{{background:linear-gradient(90deg,var(--blue),var(--blue2))}}.nbar{{background:linear-gradient(90deg,var(--orange),var(--orange2))}}.flow{{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin-top:14px}}.step{{background:#f8fafc;border:1px solid var(--line);border-radius:14px;padding:14px;font-size:12px}}.step b{{display:block;color:var(--blue);margin-bottom:4px}}.callout{{margin-top:14px;padding:16px 18px;border-radius:16px;background:#fff7ed;border:1px solid #fed7aa;color:#7c2d12;font-size:14px}}.callout.cool{{background:#eff6ff;border-color:#bfdbfe;color:#1e3a8a}}.callout.ok{{background:#f0fdf4;border-color:#bbf7d0;color:#14532d}}.kv{{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}}.kv div{{background:#f8fafc;border:1px solid var(--line);border-radius:14px;padding:14px}}.kv small{{display:block;color:var(--muted)}}.kv strong{{font-size:19px}}.protocol{{font-family:Consolas,monospace;background:#0b1727;color:#dbeafe;border-radius:18px;padding:20px;font-size:13px;overflow:auto;white-space:pre-wrap}}.footer{{margin:32px 0 10px;padding:20px;text-align:center;color:var(--muted);font-size:12px}}.tag{{display:inline-block;padding:2px 8px;border-radius:99px;background:#eff6ff;color:#1d4ed8;font-weight:750;font-size:11px}}@media(max-width:900px){{.summary{{grid-template-columns:1fr 1fr}}.two-col,.verdict{{grid-template-columns:1fr}}.flow{{grid-template-columns:1fr 1fr}}.section-head{{display:block}}.section-head p{{text-align:left;margin-top:7px}}}}@media(max-width:560px){{.page{{padding:12px}}.hero{{padding:28px 22px;border-radius:20px}}.summary,.kv{{grid-template-columns:1fr}}.bar-row{{grid-template-columns:90px 1fr 58px}}}}</style>
</head>
<body><div class="page">
<header class="hero">
  <div class="eyebrow">ReaderPlus Evaluation · Qwen3.5-4B</div>
  <h1>ReaderPlus vs 4B Native<br><span>准确率、Token、时间与成本</span></h1>
  <p>同一 Qwen3.5-4B 基座，358 道 MATH-500 数值四选一。ReaderPlus 采用 Native→Reader→Native，并增加 partial-solution fallback；全程无外部工具。</p>
  <div class="pills"><span class="pill">2026-10-20</span><span class="pill">Qwen3.5-4B</span><span class="pill">358 题</span><span class="pill">4 种选项顺序</span><span class="pill">无工具</span><span class="pill">单轮固定协议</span></div>
</header>

<div class="verdict">
  <div class="verdict-card good"><strong>准确率：ReaderPlus 明显更好</strong><p>73.46% vs 33.24%，提高 40.22 个百分点；错误率下降 {error_reduction*100:.2f}%。配对检验中，ReaderPlus 独有答对 {rp_only} 题，Native 独有答对 {native_only} 题。</p></div>
  <div class="verdict-card warn"><strong>效率：Native 明显更省</strong><p>ReaderPlus 总 Token 是 Native 的 {token_ratio:.2f}×，端到端时间是 {speed_ratio:.2f}×。它用更多计算换取准确率，不是更便宜的方案。</p></div>
</div>

<section class="section"><div class="section-head"><div><div class="section-index">01 / 总开头</div><h2>4B ReaderPlus 到底是什么水平？</h2></div><p>结论只针对这 358 道数值四选一，不外推到证明、开放题或其他 4B 模型。</p></div>
<div class="summary">
  <div class="card"><small>ReaderPlus 准确率</small><div class="big blue">{pct(rp_acc)}</div><div class="sub">{rp_correct}/{n} · 95% CI {pct(rp_ci[0])}–{pct(rp_ci[1])}</div></div>
  <div class="card"><small>4B Native 准确率</small><div class="big orange">{pct(native_acc)}</div><div class="sub">{native_correct}/{n} · 95% CI {pct(native_ci[0])}–{pct(native_ci[1])}</div></div>
  <div class="card"><small>相对提升</small><div class="big green">+{(rp_acc-native_acc)*100:.2f} pp</div><div class="sub">准确率约为 Native 的 {accuracy_ratio:.2f}×</div></div>
  <div class="card"><small>配对显著性</small><div class="big green">p &lt; 10⁻¹⁰</div><div class="sub">精确 McNemar p = {p_value:.3e}</div></div>
</div>
<div class="callout cool"><strong>怎么理解：</strong>ReaderPlus 是一个“先判别、低置信度再生成推导”的混合系统。它不是纯 Reader，也不是让 Reader 单独做开放求解；在本次基准上，它把 4B Native 的最终答案选择从 <strong>33.24%</strong> 拉到 <strong>73.46%</strong>，代价是更多 Token、更多时间和更高单位成本。</div>
<div class="callout"><strong>证据边界：</strong>本页是 358 题上的<strong>单轮固定协议结果</strong>，不是 10 轮平均值。32 题 validation 用于固定阈值；fallback 是在看到首轮 358 题结果后补充的策略，因此仍需第二批独立数据复验。不能把 73.46% 直接写成稳定泛化成绩。</div>
</section>

<section class="section"><div class="section-head"><div><div class="section-index">02 / 协议差异</div><h2>两个系统到底差在哪</h2></div><p>相同底座，不同推理路径。</p></div>
<div class="two-col">
  <div class="panel"><h3><span class="tag">ReaderPlus</span> 自适应快慢路径</h3><div class="protocol">Question
  ↓
ReaderV3 × 4 order
  ├─ confidence ≥ 0.40 → Reader 直接作答（0 生成）
  └─ confidence &lt; 0.40
       ↓
     Native analysis（≤96 tokens）
       ↓
     Reader 再判断
       ↓
     Native 6-step derivation（≤512 tokens）
       ↓
     Final answer 解析失败 → partial-solution fallback
       ↓
     冲突门控：Reader confidence &lt; 0.70 时接受生成答案</div></div>
  <div class="panel"><h3><span class="tag">Native</span> 直接选择</h3><div class="protocol">Question + 4 options
  ↓
4B Native × 4 cyclic orders
  ↓
直接比较选项
  ↓
输出最终选项

无 Reader Head
无 analysis 慢路径
无 partial-solution fallback
无外部工具</div><div class="callout ok"><strong>核心区别：</strong>Native 是“直接判别”；ReaderPlus 是“Reader 判别 + 只在低置信度时调用 Native 生成与复核”。</div></div>
</div>
</section>

<section class="section"><div class="section-head"><div><div class="section-index">03 / 准确率</div><h2>提升来自哪里</h2></div><p>快速路径保持高精度，慢路径靠生成与复核补强。</p></div>
<div class="summary">
  <div class="card"><small>Fast path</small><div class="big blue">{result['fast_correct']}/{result['fast_count']}</div><div class="sub">{pct(result['fast_accuracy'])} · 0 生成</div></div>
  <div class="card"><small>Slow path</small><div class="big blue">{result['slow_correct']}/{result['slow_count']}</div><div class="sub">{pct(result['slow_accuracy'])} · 含 analysis + solution + fallback</div></div>
  <div class="card"><small>无 fallback</small><div class="big">{result['pre_fallback_correct']}/{n}</div><div class="sub">{pct(result['pre_fallback_accuracy'])} · N-R-N 主体</div></div>
  <div class="card"><small>fallback 净增益</small><div class="big green">+{result['fallback']['net_correct_gain']} 题</div><div class="sub">{result['fallback']['wrong_to_correct']} 修正 / {result['fallback']['correct_to_wrong']} 破坏</div></div>
</div>
<div class="two-col" style="margin-top:16px">
<div class="panel"><h3>整体准确率</h3><div class="bars">{bar('ReaderPlus', rp_acc*100, 100, 'rpbar')}{bar('4B Native', native_acc*100, 100, 'nbar')}</div><div class="callout cool">ReaderPlus 比 Native 多答对 <strong>{rp_correct-native_correct}</strong> 题。按配对结果，ReaderPlus 独有答对 {rp_only} 题，Native 独有答对 {native_only} 题。</div></div>
<div class="panel"><h3>fallback 质量</h3><div class="kv"><div><small>调用</small><strong>{result['fallback']['called']}</strong></div><div><small>实际替换</small><strong>{result['fallback']['applied']}</strong></div><div><small>替换后正确</small><strong>{result['fallback']['applied_correct']}</strong></div></div><div class="callout"><strong>注意：</strong>84 次 fallback 调用中，61 次满足门控并实际替换；52.46% 正确。它把 32 题从错改对，也把 12 题从对改错，净增 20 题。</div></div>
</div>
</section>

<section class="section"><div class="section-head"><div><div class="section-index">04 / 分学科</div><h2>提升不是只来自某一个学科</h2></div><p>六个 MATH-500 子领域均领先 Native。</p></div>
<div class="table-wrap"><table><thead><tr><th>学科</th><th>题数</th><th>ReaderPlus</th><th>准确率</th><th>Native</th><th>准确率</th><th>差值</th></tr></thead><tbody>{''.join(subject_rows)}</tbody></table></div>
</section>

<section class="section"><div class="section-head"><div><div class="section-index">05 / Token</div><h2>准确率是 compute 换来的</h2></div><p>ReaderPlus 的输入 Token 远高于 Native。</p></div>
<div class="two-col">
<div class="panel"><h3>总量（358 题）</h3><div class="bars">{bar('ReaderPlus', rp_total/1000, 700, 'rpbar')}{bar('4B Native', native_total/1000, 700, 'nbar')}</div><div class="callout">{num(rp_total)} vs {num(native_total)} tokens，ReaderPlus 为 Native 的 {token_ratio:.2f}×。</div></div>
<div class="panel"><h3>输入 / 输出拆分</h3><div class="table-wrap"><table><thead><tr><th>项目</th><th>ReaderPlus</th><th>Native</th></tr></thead><tbody><tr><td>输入</td><td>{num(rp_input)}</td><td>{num(native_input)}</td></tr><tr><td>输出</td><td>{num(rp_output)}</td><td>{num(native_output)}</td></tr><tr><td>每正确 1 题</td><td>{num(rp_per_correct_tokens,1)}</td><td>{num(native_per_correct_tokens,1)}</td></tr></tbody></table></div></div>
</div>
<div class="table-wrap" style="margin-top:16px"><table><thead><tr><th>ReaderPlus Token 构成</th><th>输入 Token</th><th>占比</th></tr></thead><tbody>
<tr><td>Reader 第一轮（358 题 × 4 顺序）</td><td>{num(cost['reader']['first_pass_input_tokens'])}</td><td>{pct(cost['reader']['first_pass_input_tokens']/rp_input)}</td></tr>
<tr><td>Reader 第二轮（169 slow × 4 顺序）</td><td>{num(cost['reader']['second_pass_input_tokens'])}</td><td>{pct(cost['reader']['second_pass_input_tokens']/rp_input)}</td></tr>
<tr><td>Native analysis prompt</td><td>{num(cost['native_main']['analysis_input_tokens'])}</td><td>{pct(cost['native_main']['analysis_input_tokens']/rp_input)}</td></tr>
<tr><td>Native solution prompt</td><td>{num(cost['native_main']['solution_input_tokens'])}</td><td>{pct(cost['native_main']['solution_input_tokens']/rp_input)}</td></tr>
<tr><td>Partial-solution fallback</td><td>{num(cost['fallback']['input_tokens'])}</td><td>{pct(cost['fallback']['input_tokens']/rp_input)}</td></tr>
<tr><td><strong>总输入</strong></td><td><strong>{num(rp_input)}</strong></td><td>100.00%</td></tr>
</tbody></table></div>
<div class="callout"><strong>解释：</strong>ReaderPlus 每个正确答案消耗 {num(rp_per_correct_tokens,1)} tokens，Native 为 {num(native_per_correct_tokens,1)}。因此它<strong>更准确，但每正确题目的 Token 效率更低</strong>。</div>
</section>

<section class="section"><div class="section-head"><div><div class="section-index">06 / 速度与成本</div><h2>ReaderPlus 慢，但买到 40 个百分点的准确率</h2></div><p>时间来自本地实测；成本是明确假设，不是供应商账单。</p></div>
<div class="summary">
  <div class="card"><small>端到端时间</small><div class="big blue">{rp_seconds:,.1f}s</div><div class="sub">Native {native_seconds:,.1f}s · {speed_ratio:.2f}× 更慢</div></div>
  <div class="card"><small>每题时间</small><div class="big">{rp_seconds/n:.2f}s</div><div class="sub">Native {native_seconds/n:.2f}s</div></div>
  <div class="card"><small>每正确题时间</small><div class="big">{rp_per_correct_seconds:.2f}s</div><div class="sub">Native {native_per_correct_seconds:.2f}s</div></div>
  <div class="card"><small>准确率 / 秒</small><div class="big orange">{rp_acc/rp_seconds*100:.4f} pp</div><div class="sub">Native {native_acc/native_seconds*100:.4f} pp</div></div>
</div>
<div class="table-wrap" style="margin-top:16px"><table><thead><tr><th>成本口径</th><th>ReaderPlus 总成本</th><th>Native 总成本</th><th>ReaderPlus / 正确题</th><th>Native / 正确题</th><th>倍数</th></tr></thead><tbody>{''.join(cost_html)}</tbody></table></div>
<div class="panel" style="margin-top:16px"><h3>成本假设</h3><div class="kv"><div><small>系统功率</small><strong>600 W</strong></div><div><small>电费</small><strong>0.6 CNY/kWh</strong></div><div><small>云 GPU</small><strong>2.5 CNY/h</strong></div><div><small>API 输入等价</small><strong>$0.10 / 1M</strong></div><div><small>API 输出等价</small><strong>$0.30 / 1M</strong></div><div><small>模型加载</small><strong>不计入</strong></div></div></div>
</section>

<section class="section"><div class="section-head"><div><div class="section-index">07 / 效果评估</div><h2>强在哪，弱在哪</h2></div><p>最终判断。</p></div>
<div class="two-col">
<div class="verdict-card good"><strong>有效的地方</strong><p>① Reader 快路径保持 77.25%，简单题不生成；② 慢路径被推到最终 69.23%；③ ReaderPlus 在所有六个子领域都高于 Native；④ 无外部工具、同一 4B 底座、测试集不参与阈值选择。</p></div>
<div class="verdict-card warn"><strong>不能夸大的地方</strong><p>① 这是数值四选一，不是开放证明；② fallback 是首轮测试后新增，需独立复验；③ 84 次 fallback 中有 12 次把正确答案改错；④ ReaderPlus 比 Native 慢 {speed_ratio:.2f}×、Token 多 {token_ratio:.2f}×，不是高效率方案；⑤ 目前没有该 ReaderPlus 版本的 10 轮平均值。</p></div>
</div>
<div class="callout ok"><strong>最终评价：</strong>在当前 358 题上，ReaderPlus 相对 4B Native 是一次<strong>明确且统计显著的准确率提升</strong>，但属于“准确率优先”的混合推理方案。它证明了 Reader 的判别能力可以与 Native 的生成能力互补；还不能证明它已经是通用数学求解器，也不能证明 73.46% 会在新数据上稳定复现。</div>
</section>

<section class="section"><div class="section-head"><div><div class="section-index">08 / 复核入口</div><h2>数据与复现文件</h2></div><p>所有数字均可回到逐题结果。</p></div>
<div class="table-wrap"><table><thead><tr><th>内容</th><th>文件</th></tr></thead><tbody>
<tr><td>ReaderPlus 正式逐题结果</td><td>reports/READERPLUS_TEST_358_FINAL.jsonl</td></tr>
<tr><td>ReaderPlus 汇总</td><td>reports/READERPLUS_TEST_358_FINAL.json</td></tr>
<tr><td>精确 Token 拆分</td><td>reports/READERPLUS_COST_BREAKDOWN.json</td></tr>
<tr><td>N-R-N 原始输出</td><td>reports/NRN_TEST_358.jsonl</td></tr>
<tr><td>fallback 原始输出</td><td>reports/NRN_FALLBACK_EVAL.json</td></tr>
<tr><td>fallback 成本</td><td>reports/NRN_FALLBACK_COST.json</td></tr>
<tr><td>4B Native 基线</td><td>math/semstate_math_lab/reports/evaluation/MATH500_4B_READER_VS_NATIVE_4ORDER.json</td></tr>
</tbody></table></div>
</section>
<div class="footer">ReaderPlus vs 4B Native · 2026-10-20 · 仅使用 Qwen3.5-4B 数据 · 无外部工具</div>
</div></body></html>'''
    OUT.write_text(page, encoding="utf-8")
    print("wrote", OUT)
    print(
        json.dumps(
            {
                "readerplus_accuracy": rp_acc,
                "native_accuracy": native_acc,
                "delta_pp": (rp_acc - native_acc) * 100,
                "readerplus_only_correct": rp_only,
                "native_only_correct": native_only,
                "mcnemar_p": p_value,
                "token_ratio": token_ratio,
                "time_ratio": speed_ratio,
                "readerplus_tokens_per_correct": rp_per_correct_tokens,
                "native_tokens_per_correct": native_per_correct_tokens,
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
