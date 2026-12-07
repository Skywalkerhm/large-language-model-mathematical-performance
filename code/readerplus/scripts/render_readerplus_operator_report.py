from __future__ import annotations

import html
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPORTS = ROOT / "reports"
SUMMARY_PATH = REPORTS / "READERPLUS_OPERATOR_SUMMARY.json"
OUT = REPORTS / "READERPLUS_OPERATOR_VS_1024_NATIVE_DEEPSEEK.html"


def pct(value: float, digits: int = 2) -> str:
    return f"{value * 100:.{digits}f}%"


def number(value: float | int, digits: int = 0) -> str:
    return f"{value:,.{digits}f}"


def main() -> None:
    data = json.loads(SUMMARY_PATH.read_text(encoding="utf-8"))
    result = data["result"]
    funnel = data["operator_funnel"]
    extra = data["incremental_operator_cost"]
    comparison = data["comparison"]
    pairwise = data["pairwise"]
    rp = comparison["readerplus_1024"]
    plus = comparison["readerplus_operator"]
    native = comparison["native_4b"]
    deepseek = comparison["deepseek_flash_41_four_order"]

    subject_rows = []
    for subject, values in data["subject"].items():
        count = values["count"]
        subject_rows.append(
            "<tr>"
            f"<td>{html.escape(subject)}</td>"
            f"<td>{count}</td>"
            f"<td><b>{values['operator']}/{count}</b><br>{pct(values['operator'] / count)}</td>"
            f"<td>{values['readerplus']}/{count}<br>{pct(values['readerplus'] / count)}</td>"
            f"<td>{values['deepseek4']}/{count}<br>{pct(values['deepseek4'] / count)}</td>"
            f"<td>{values['native']}/{count}<br>{pct(values['native'] / count)}</td>"
            f"<td>{values['operator'] - values['readerplus']:+d}</td>"
            "</tr>"
        )

    case_rows = [
        (
            "test/algebra/1338.json",
            "方程求解",
            "solution set {-62, 66}",
            "66 → 选项 1",
            "选项 3",
            "覆盖：改为正确答案",
            "ok",
        ),
        (
            "math_test/intermediate_algebra/529.json",
            "无穷求和",
            "保留为未求值的 Sum(f(k), ...)",
            "无唯一选项",
            "选项 3",
            "未完成：回退",
            "warn",
        ),
        (
            "math_test/algebra/536.json",
            "二次方程",
            "仅提出 d/dx x、∫x dx，未提出方程目标",
            "无唯一选项",
            "选项 1",
            "目标缺失：回退",
            "muted",
        ),
        (
            "math_test/algebra/200.json",
            "面积不等式",
            "把局部公式误提为 ∫x dx、∫k dk",
            "无唯一选项",
            "选项 3",
            "意图不符：回退",
            "muted",
        ),
        (
            "math_test/geometry/281.json",
            "三角形边长",
            "把局部 x 误提为 ∫x dx",
            "无唯一选项",
            "选项 3",
            "意图不符：回退",
            "muted",
        ),
        (
            "math_test/intermediate_algebra/397.json",
            "多项式次数",
            "求和式只是定义的一部分，不是待求目标",
            "无唯一选项",
            "选项 1",
            "不是题目动作：回退",
            "muted",
        ),
        (
            "math_test/number_theory/215.json",
            "整数取值",
            "“integral value” 被误识别为积分对象",
            "无唯一选项",
            "选项 3",
            "词义误报：回退",
            "muted",
        ),
    ]
    case_html = "".join(
        "<tr>"
        f"<td><code>{html.escape(case_id)}</code></td>"
        f"<td>{html.escape(kind)}</td>"
        f"<td>{html.escape(operator_result)}</td>"
        f"<td>{html.escape(mapped)}</td>"
        f"<td>{html.escape(independent)}</td>"
        f"<td class=\"{status}\">{html.escape(outcome)}</td>"
        "</tr>"
        for case_id, kind, operator_result, mapped, independent, outcome, status in case_rows
    )

    token_per_correct_plus = plus["total_tokens"] / plus["correct"]
    token_per_correct_rp = rp["total_tokens"] / rp["correct"]
    token_per_correct_native = native["total_tokens"] / native["correct"]
    token_per_correct_deepseek = deepseek["total_tokens"] / deepseek["correct"]

    page = f"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>ReaderPlus Independent-1024 + Operator · 1,000 题补充实验</title>
<style>
:root{{--ink:#132238;--muted:#66758a;--line:#dbe4ef;--bg:#f3f7fb;--blue:#1d4ed8;--teal:#0f766e;--orange:#c2410c;--green:#15803d;--red:#b91c1c;--shadow:0 14px 34px rgba(17,38,65,.08)}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font-family:"Segoe UI","Microsoft YaHei",system-ui,sans-serif;line-height:1.62}}
.page{{max-width:1220px;margin:auto;padding:26px}}.hero{{padding:44px;border-radius:28px;color:#fff;background:linear-gradient(130deg,#07192d,#123b63 58%,#0f766e);box-shadow:var(--shadow)}}
.eyebrow{{font-size:12px;letter-spacing:.14em;color:#a7f3d0;font-weight:800}}.hero h1{{font-size:clamp(30px,4.5vw,52px);line-height:1.12;letter-spacing:-.035em;margin:10px 0}}.hero h1 span{{color:#99f6e4}}.hero p{{max-width:940px;color:#dbeafe;margin:0}}
.pills{{display:flex;flex-wrap:wrap;gap:9px;margin-top:20px}}.pill{{padding:6px 12px;border-radius:99px;background:rgba(255,255,255,.11);border:1px solid rgba(255,255,255,.23);font-size:12px;font-weight:700}}
.summary{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-top:22px}}.card,.panel,.table-wrap{{background:#fff;border:1px solid var(--line);border-radius:18px;box-shadow:var(--shadow)}}.card{{padding:18px}}
.card small{{display:block;color:var(--muted);font-weight:750}}.big{{font-size:32px;font-weight:850;line-height:1.2;margin-top:4px}}.sub{{font-size:12px;color:var(--muted)}}.green{{color:var(--green)}}.blue{{color:var(--blue)}}.teal{{color:var(--teal)}}.orange{{color:var(--orange)}}.red{{color:var(--red)}}
.section{{margin-top:30px}}.section-head{{display:flex;justify-content:space-between;align-items:end;gap:16px;margin-bottom:13px}}.section-index{{font-size:12px;letter-spacing:.13em;color:var(--blue);font-weight:800}}.section h2{{font-size:28px;margin:2px 0 0;letter-spacing:-.025em}}.section-head p{{max-width:620px;text-align:right;color:var(--muted);font-size:14px;margin:0}}
.table-wrap{{overflow:auto}}table{{width:100%;border-collapse:collapse;font-size:13px}}th,td{{padding:12px 14px;text-align:left;border-bottom:1px solid #edf1f6;vertical-align:top}}th{{background:#f8fafc;color:#475569;font-size:11px;letter-spacing:.05em;text-transform:uppercase}}tr:last-child td{{border-bottom:0}}
.callout{{margin-top:14px;padding:16px 18px;border-radius:15px;background:#eff6ff;border:1px solid #bfdbfe;color:#1e3a8a;font-size:14px}}.callout.ok{{background:#f0fdf4;border-color:#bbf7d0;color:#14532d}}.callout.warn{{background:#fff7ed;border-color:#fed7aa;color:#7c2d12}}
.two{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}.panel{{padding:20px}}.panel h3{{margin:0 0 10px;font-size:17px}}.funnel{{display:grid;grid-template-columns:repeat(5,1fr);gap:10px;margin-top:14px}}.step{{position:relative;background:#f8fafc;border:1px solid var(--line);border-radius:14px;padding:14px}}.step:not(:last-child):after{{content:"→";position:absolute;right:-14px;top:50%;transform:translateY(-50%);font-weight:900;color:#94a3b8;z-index:2}}.step b{{display:block;font-size:26px;line-height:1.2}}.step small{{display:block;color:var(--muted);margin-top:4px}}
.kv{{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}}.kv>div{{background:#f8fafc;border:1px solid var(--line);border-radius:13px;padding:12px}}.kv small{{display:block;color:var(--muted)}}.kv b{{font-size:18px}}
.ok{{color:var(--green);font-weight:750}}.warn{{color:var(--orange);font-weight:750}}.muted{{color:var(--muted)}}code{{font-family:Consolas,monospace;font-size:12px}}
.bar{{margin:12px 0}}.bar label{{display:flex;justify-content:space-between;font-size:12px;margin-bottom:4px}}.track{{height:14px;background:#eaf0f7;border-radius:99px;overflow:hidden}}.fill{{height:100%;border-radius:99px;background:linear-gradient(90deg,#1d4ed8,#60a5fa)}}
.footer{{text-align:center;color:var(--muted);font-size:12px;margin:30px 0 10px}}@media(max-width:900px){{.summary{{grid-template-columns:1fr 1fr}}.two{{grid-template-columns:1fr}}.section-head{{display:block}}.section-head p{{text-align:left;margin-top:6px}}.funnel{{grid-template-columns:1fr}}.step:not(:last-child):after{{content:"↓";right:auto;left:50%;top:auto;bottom:-17px;transform:translateX(-50%)}}}}@media(max-width:560px){{.page{{padding:12px}}.hero{{padding:28px 22px}}.summary,.kv{{grid-template-columns:1fr}}}}
</style>
</head>
<body><div class="page">
<header class="hero">
<div class="eyebrow">READERPLUS INDEPENDENT-1024 · OPERATOR AUXILIARY · 2026-10-24</div>
<h1>ReaderPlus Independent-1024 + Operator<br><span>只补跑算子路径，其余三组沿用现有结果</span></h1>
<p>同一组 1,000 道 MATH test split 数值四选一题。Independent-1024、4B Native、DeepSeek-Flash 四顺序均未重跑；本次唯一新增实验是 4B SemState Operator。Operator 结果只有在题干明确要求该动作、符号执行通过、且唯一匹配一个选项时，才允许覆盖 ReaderPlus 答案。</p>
<div class="pills"><span class="pill">1,000 题</span><span class="pill">MATH test split</span><span class="pill">仅新增 Operator</span><span class="pill">gold-blind override</span><span class="pill">Qwen3.5-4B</span><span class="pill">工具增强，不是纯 Reader</span></div>
</header>

<div class="summary">
<div class="card"><small>ReaderPlus Independent-1024 + Operator</small><div class="big green">{pct(result['operator_accuracy'])}</div><div class="sub">{result['operator_correct']}/1000 · 比 Independent-1024 多 {result['delta_correct']} 题</div></div>
<div class="card"><small>ReaderPlus Independent-1024</small><div class="big blue">{pct(result['readerplus_accuracy'])}</div><div class="sub">{result['readerplus_correct']}/1000 · 现有结果</div></div>
<div class="card"><small>DeepSeek-Flash 4.1 · 四顺序</small><div class="big teal">{pct(deepseek['accuracy'])}</div><div class="sub">{deepseek['correct']}/1000 · 现有结果</div></div>
<div class="card"><small>4B Native · 四顺序</small><div class="big orange">{pct(native['accuracy'])}</div><div class="sub">{native['correct']}/1000 · 现有结果</div></div>
</div>

<section class="section"><div class="section-head"><div><div class="section-index">01 / 结论先行</div><h2>有提升，但只有 1 题</h2></div><p>准确率变化 +0.10 个百分点，应视为机制验证，而不是产品级提升。</p></div>
<div class="two">
<div class="panel"><h3>真正发生了什么</h3><p>1,000 题里只有 <b>{funnel['proposed_question_count']}</b> 题能生成结构化数学目标；严格意图过滤后只有 <b>{funnel['intent_accepted_question_count']}</b> 题实际调用 Operator；其中 <b>1</b> 题完成、验证并唯一映射到答案选项。</p><div class="callout ok">具体收益：<code>test/algebra/1338.json</code> 从 ReaderPlus 的错误选项 3 修正为选项 1，总体从 <b>{result['readerplus_correct']}</b> 增至 <b>{result['operator_correct']}</b>。</div></div>
<div class="panel"><h3>怎么解读</h3><p>这不是“4B Reader 突然多会了 1 题”，而是“ReaderPlus 加一个外部符号算子后多修对 1 题”。瓶颈不在 SymPy 算得快不快，而在能否把自然语言题意可靠地变成正确的数学对象。</p><div class="callout warn"><strong>证据边界：</strong>Operator 是工具增强路径；不能与无工具 Independent-1024、Native、DeepSeek 当成完全同条件模型。</div></div>
</div></section>

<section class="section"><div class="section-head"><div><div class="section-index">02 / 主对比</div><h2>准确率、Token、记录时间</h2></div><p>ReaderPlus 两行复用同一套 1,000 题结果，仅把 Operator 增量加到第二行。</p></div>
<div class="table-wrap"><table><thead><tr><th>路线</th><th>正确/总数</th><th>准确率</th><th>输入 Token</th><th>输出 Token</th><th>总 Token</th><th>Token / 正确题</th><th>记录时间</th></tr></thead><tbody>
<tr><td><b>ReaderPlus Independent-1024 + Operator</b><br><small>工具增强</small></td><td><b>{plus['correct']}/1000</b></td><td><b class="green">{pct(plus['accuracy'])}</b></td><td>{number(plus['input_tokens'])}</td><td>{number(plus['generated_tokens'])}</td><td>{number(plus['total_tokens'])}</td><td>{number(token_per_correct_plus, 1)}</td><td>{plus['seconds']:,.1f}s</td></tr>
<tr><td>ReaderPlus Independent-1024<br><small>无本次新增算子</small></td><td>{rp['correct']}/1000</td><td>{pct(rp['accuracy'])}</td><td>{number(rp['input_tokens'])}</td><td>{number(rp['generated_tokens'])}</td><td>{number(rp['total_tokens'])}</td><td>{number(token_per_correct_rp, 1)}</td><td>{rp['seconds']:,.1f}s</td></tr>
<tr><td>DeepSeek-Flash 4.1 · 四顺序</td><td>{deepseek['correct']}/1000</td><td>{pct(deepseek['accuracy'])}</td><td>{number(deepseek['input_tokens'])}</td><td>{number(deepseek['generated_tokens'])}</td><td>{number(deepseek['total_tokens'])}</td><td>{number(token_per_correct_deepseek, 1)}</td><td>{deepseek['seconds']:,.1f}s<br><small>8 workers</small></td></tr>
<tr><td>4B Native · 四顺序</td><td>{native['correct']}/1000</td><td>{pct(native['accuracy'])}</td><td>{number(native['input_tokens'])}</td><td>{number(native['generated_tokens'])}</td><td>{number(native['total_tokens'])}</td><td>{number(token_per_correct_native, 1)}</td><td>{native['seconds']:,.1f}s</td></tr>
</tbody></table></div>
<div class="callout warn"><strong>时间口径：</strong>ReaderPlus 的 {rp['seconds']:,.1f}s 是 Independent-1024 slow-path 生成/回退阶段记录，Reader 特征与路由复用了基线。Operator 增量仅 {extra['inference_seconds']:.3f}s，本次完整扫描实际 wall time 为 {extra['evaluation_wall_seconds']:.3f}s（含载入模型与 1,000 题结构审计）。DeepSeek 是 8 并发 API wall time，均不是单请求延迟。</div></section>

<section class="section"><div class="section-head"><div><div class="section-index">03 / 覆盖漏斗</div><h2>为什么只多对了 1 题</h2></div><p>从全部题目到最终覆盖，层层收窄。</p></div>
<div class="panel"><div class="funnel">
<div class="step"><b>1,000</b><small>全部测试题</small></div>
<div class="step"><b>{funnel['proposed_question_count']}</b><small>提出结构化目标<br>{pct(funnel['proposed_coverage'])}</small></div>
<div class="step"><b>{funnel['intent_accepted_question_count']}</b><small>通过题干动作门槛<br>{funnel['intent_accepted_target_count']} 个目标执行</small></div>
<div class="step"><b>{funnel['completed_target_count']}</b><small>完成并验证<br>另有 1 个无穷求和未完成</small></div>
<div class="step"><b>{funnel['override_question_count']}</b><small>唯一匹配选项<br>实际覆盖</small></div>
</div><div class="callout">共提出 {funnel['proposed_target_count']} 个候选目标，其中 {funnel['rejected_target_count']} 个因题干没有明确要求该动作而拒绝；最终只发生 1 次答案改写。</div></div></section>

<section class="section"><div class="section-head"><div><div class="section-index">04 / 逐题复核</div><h2>7 道结构候选的结局</h2></div><p>覆盖必须同时满足“目标对、算得出、选项唯一”，不能只看 SymPy 返回 completed。</p></div>
<div class="table-wrap"><table><thead><tr><th>题目 ID</th><th>题目类型</th><th>Operator 实际结果</th><th>选项映射</th><th>1024 原答案</th><th>最终处理</th></tr></thead><tbody>{case_html}</tbody></table></div></section>

<section class="section"><div class="section-head"><div><div class="section-index">05 / 分学科</div><h2>净增益只出现在 Algebra</h2></div><p>+1 来自方程求解题；其余六科不变。</p></div>
<div class="table-wrap"><table><thead><tr><th>学科</th><th>题数</th><th>ReaderPlus Independent-1024 + Operator</th><th>ReaderPlus Independent-1024</th><th>DeepSeek 四顺序</th><th>4B Native</th><th>相对 Independent-1024</th></tr></thead><tbody>{''.join(subject_rows)}</tbody></table></div></section>

<section class="section"><div class="section-head"><div><div class="section-index">06 / 机制判断</div><h2>ReaderPlus 与 Operator 各自负责什么</h2></div><p>这次结果更像“补充一个高精度计算器”，不是“Reader 学会了新推理”。</p></div>
<div class="two">
<div class="panel"><h3>Operator 的长处</h3><p>一旦题目被正确转成显式方程、积分、极限、求和或根对象，4B 动作 Reader 选择符号动作，SymPy 执行并检查步骤；本次生成 Token 为 <b>0</b>，增量输入 Token 仅 <b>{extra['input_tokens']}</b>。</p><div class="bar"><label><span>增量 Token</span><b>{extra['total_tokens']}</b></label><div class="track"><div class="fill" style="width:2%"></div></div></div></div>
<div class="panel"><h3>Operator 的短处</h3><p>其提出的目标高度依赖 `propose_problem`。本次 7 道结构候选里，多道只是抓住题干中的局部 <code>x</code> 或公式片段，误提成求导/积分；这类错误即使符号步骤 100% 正确，也不代表答对题。</p><div class="callout warn">下一阶段真正值得投入的是题意到公式的解析与候选选择，而不是继续堆更多符号算子。</div></div>
</div></section>

<section class="section"><div class="section-head"><div><div class="section-index">07 / 配对检验与限制</div><h2>+1 题没有统计显著性</h2></div><p>McNemar 精确检验与证据边界。</p></div>
<div class="table-wrap"><table><thead><tr><th>比较</th><th>Operator 独有答对</th><th>对照独有答对</th><th>共同答对</th><th>p 值</th></tr></thead><tbody>
<tr><td>Operator vs Independent-1024</td><td>{pairwise['operator_vs_readerplus_1024']['only_a']}</td><td>{pairwise['operator_vs_readerplus_1024']['only_b']}</td><td>{pairwise['operator_vs_readerplus_1024']['both']}</td><td>{pairwise['operator_vs_readerplus_1024']['mcnemar_exact_p']:.3f}</td></tr>
<tr><td>Operator vs DeepSeek 四顺序</td><td>{pairwise['operator_vs_deepseek4']['only_a']}</td><td>{pairwise['operator_vs_deepseek4']['only_b']}</td><td>{pairwise['operator_vs_deepseek4']['both']}</td><td>{pairwise['operator_vs_deepseek4']['mcnemar_exact_p']:.2e}</td></tr>
<tr><td>Operator vs 4B Native</td><td>{pairwise['operator_vs_native']['only_a']}</td><td>{pairwise['operator_vs_native']['only_b']}</td><td>{pairwise['operator_vs_native']['both']}</td><td>{pairwise['operator_vs_native']['mcnemar_exact_p']:.2e}</td></tr>
</tbody></table></div>
<div class="two" style="margin-top:16px">
<div class="panel"><h3>证据边界</h3><p>独立 1,000 题是严格 MATH test split；但 ReaderPlus Independent-1024 本身复用了 50 条 slow pilot 记录，且 prompt / 1024-token 预算在 pilot 后选择。此次只补 Operator，不改变该既有 caveat。</p></div>
<div class="panel"><h3>不可混淆的标签</h3><p><b>ReaderPlus Independent-1024 + Operator</b> 是工具增强系统；<b>ReaderPlus Independent-1024</b> 是本次比较中的无新增算子基线。上述 p 值和准确率差只能描述这套混合系统，不能宣称 Reader 能力提升了 0.10 个百分点。</p></div>
</div></section>

<section class="section"><div class="section-head"><div><div class="section-index">08 / 数据入口</div><h2>可复核文件</h2></div><p>全部为本地 JSON，可重新审计。</p></div>
<div class="table-wrap"><table><thead><tr><th>内容</th><th>路径</th></tr></thead><tbody>
<tr><td>混合结果汇总</td><td><code>math/readerplus/reports/READERPLUS_OPERATOR_SUMMARY.json</code></td></tr>
<tr><td>1,000 题完整记录</td><td><code>math/readerplus/reports/READERPLUS_OPERATOR_TEST_1000.json</code></td></tr>
<tr><td>逐行记录</td><td><code>math/readerplus/reports/READERPLUS_OPERATOR_TEST_1000.jsonl</code></td></tr>
<tr><td>复现脚本</td><td><code>math/readerplus/scripts/run_readerplus_operator_1000.py</code></td></tr>
<tr><td>既有 1024 基线</td><td><code>math/readerplus/reports/READERPLUS_INDEPENDENT_1024_TEST_1000.json</code></td></tr>
</tbody></table></div></section>
<div class="footer">ReaderPlus Independent-1024 + Operator auxiliary experiment · 1,000 MATH test questions · 2026-10-24</div>
</div></body></html>"""

    OUT.write_text(page, encoding="utf-8")
    print(f"wrote {OUT}")
    print(
        json.dumps(
            {
                "operator_accuracy": plus["accuracy"],
                "readerplus_accuracy": rp["accuracy"],
                "delta_correct": plus["correct"] - rp["correct"],
                "override_count": funnel["override_question_count"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
