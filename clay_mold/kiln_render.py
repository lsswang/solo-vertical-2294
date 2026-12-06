"""烧窑合格票、见证试片与同日调度的离线 HTML/SVG 渲染（无外部依赖）。"""

from __future__ import annotations

import html
from pathlib import Path
from typing import Any, Dict, List

from .render import CSS, _checks_html, _esc


def _badge(status: str) -> str:
    cls = "ready" if status in {"certified", "feasible", "intact", "issued"} else "blocked"
    return f'<span class="badge {cls}">{_esc(status)}</span>'


def _kv(items: List[tuple[str, Any]]) -> str:
    return "".join(
        f"<dt>{_esc(k)}</dt><dd>{_esc(v) if not isinstance(v, (dict, list)) else _esc(v)}</dd>"
        for k, v in items if v not in (None, "", [])
    )


def _table(headers: List[str], rows: List[List[Any]]) -> str:
    head = "".join(f"<th>{_esc(h)}</th>" for h in headers)
    body = ""
    for row in rows:
        body += "<tr>" + "".join(f"<td>{_esc(cell)}</td>" for cell in row) + "</tr>"
    return f'<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>'


def render_certificate_html(result: Dict[str, Any], title: str, subtitle: str = "") -> str:
    measurements = _table(
        ["实物", "重点应力方向", "入柜实测强度(MPa)", "合格基线(MPa)", "入柜时刻"],
        [[m["artifact_id"], m["stress_direction"], m["measured_strength_mpa"],
          m["min_pass_strength_mpa"], m.get("measured_at")] for m in result.get("measurements", [])],
    )
    meta = _kv([
        ("烧窑订单", result.get("order_id")),
        ("窑号", result.get("kiln_id")),
        ("试验模式", "同窑整批验" if result.get("mode") == "batch" else "独立见证逐件验"),
        ("耗用见证试片", result.get("coupon_id")),
        ("试验完成时刻", result.get("tested_at")),
        ("合格票", ", ".join(result.get("certificate_ids", [])) or "未签发（阻断）"),
        ("实际放出实物", ", ".join(result.get("released_artifact_ids", [])) or "无"),
    ])
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(title)}</title><style>{CSS}</style></head>
<body>
<header><h1>{_esc(title)}</h1><p>{_esc(subtitle)}</p></header>
<main>
  <section class="card">
    <h2>办理结论 {_badge(result.get('status', 'blocked'))}</h2>
    <dl class="kv">{meta}</dl>
    <h2 style="margin-top:18px">采纳入柜实测值（原值不修改）</h2>
    {measurements}
    <p class="muted">一次实际破坏性试验恰好折断销减一片登记见证试片；试片不可交给第二个班再折。</p>
  </section>
  <aside><section class="card"><h2>质量房闸门记录</h2>{_checks_html(result.get('checks', []))}</section></aside>
</main>
<footer>由 clay_mold 烧后合格票引擎生成；可离线打开。</footer>
</body></html>"""


def render_desk_html(desk: Dict[str, Any], title: str) -> str:
    artifacts = _table(
        ["实物", "窑", "真实层次", "格位", "应力方向", "链上覆盖", "可发货", "同外形组"],
        [[a["artifact_id"], a["kiln_id"], a["layer_id"], a["cell"], a["stress_direction"],
          "是" if a["chain_covered"] else "否",
          "是" if a.get("shippable", True) else "否（库存件）",
          a.get("look_alike_group")] for a in desk.get("chain_covered_artifacts", [])],
    )
    coupons = _table(
        ["见证试片", "窑", "用途", "取出层次", "格位", "覆盖实物", "链登记", "状态"],
        [[c["coupon_id"], c["kiln_id"],
          "整批" if c.get("scope") == "batch" else "单件",
          c["source_layer_id"], c["source_cell"], ", ".join(c["covers_artifact_ids"]),
          "有效" if c["chain_registered"] else "无效", c["state"]]
         for c in desk.get("witness_coupons", [])],
    )
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(title)}</title><style>{CSS}</style></head>
<body>
<header><h1>{_esc(title)}</h1><p>材料台只交出被真实模拟链登记覆盖的件与试片。</p></header>
<main>
  <section class="card">
    <h2>链上覆盖实物清单</h2>{artifacts}
    <p class="muted">{_esc(desk.get('look_alike_boundary', ''))}</p>
  </section>
  <aside><section class="card"><h2>可折断见证试片台账</h2>{coupons}</section></aside>
</main>
<footer>由 clay_mold 烧后合格票引擎生成；可离线打开。</footer>
</body></html>"""


def render_inspection_html(day: Dict[str, Any], title: str) -> str:
    plan_blocks = []
    for plan in day.get("plans", []):
        rows = _table(
            ["订单", "模式", "试片", "起", "止", "时限", "按时", "dry-run 结论", "错误码"],
            [[j["order_id"], j["mode"], j["coupon_id"], j["start_at"], j["end_at"],
              j["deadline"], "是" if j["meets_deadline"] else "否",
              j["dry_run_status"], ", ".join(j["error_codes"]) or "—"]
             for j in plan["jobs"]],
        )
        plan_blocks.append(
            f'<section class="card"><h2>{_esc(plan["plan_id"])} {_badge("feasible" if plan["feasible"] else "blocked")}</h2>'
            f'<p>{_esc(plan["description"])}</p>{rows}'
            f'<p class="muted">检测员能力内：{plan["within_inspector_capacity"]}；'
            f'闸门全过：{plan["jobs_feasible"]}</p></section>'
        )
    released = _esc(", ".join(day.get("released_artifact_ids", [])) or "无")
    pending = _table(
        ["订单", "实物", "合格票", "状态"],
        [[p["order_id"], p["artifact_id"], p.get("ticket") or "—", p["status"]]
         for p in day.get("pending_certificates", [])],
    )
    remaining = _table(
        ["见证试片", "窑", "用途", "状态", "取出层次", "格位", "覆盖实物"],
        [[c["coupon_id"], c["kiln_id"],
          "整批" if c.get("scope") == "batch" else "单件", c["state"],
          c["source_layer_id"], c["source_cell"], ", ".join(c["covers_artifact_ids"])]
         for c in day.get("remaining_coupons", [])],
    )
    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{_esc(title)}</title><style>{CSS}</style></head>
<body>
<header><h1>{_esc(title)}</h1>
<p>检测员 {day.get('inspector_start')} 起：一次整批完整试验 {day['capability']['one_full_batch_test_minutes']} 分钟，
或一次单件试验 {day['capability']['one_single_test_minutes']} 分钟。推荐排法：
<code>{_esc(day.get('recommended_plan_id'))}</code></p></header>
<main>
  <section>{"".join(plan_blocks)}
    <section class="card"><h2>实际放出实物</h2><p>{released}</p>
      <h2>待办合格票</h2>{pending}
      <h2>剩余见证试片</h2>{remaining}</section>
  </section>
  <aside><section class="card"><h2>结论说明</h2>
  <p class="muted">先做甲整批会错过乙 13:40 时限；先乙单件再甲整批超出检测员一次窗口能力。
  唯一可行：先乙单件（13:30 完），再逐件验甲一件（13:50 完）。甲的另一件留下待办票。</p>
  </section></aside>
</main>
<footer>由 clay_mold 烧后合格票引擎生成；可离线打开。</footer>
</body></html>"""


def write_html(path: str | Path, content: str) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path
