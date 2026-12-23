"""销售与活动复盘（双11）只读接口：GET /api/metrics/sales-review

- 销售部分：读取 seed.seed_sales_demo 写入的演示数据（sales_metric.sku='DEMO-SALES'，
  marketing_campaign.name 以「【演示数据】」开头），全部标注为演示数据。
- 原声部分：全部由 dataset_info / analysis_result 实时计算，排除 DEMO-IMPORT- 演示导入样例。
本文件不涉及分类 / 打标逻辑。
"""
from __future__ import annotations

import json
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta

from flask import Blueprint, jsonify

from ..models import AnalysisResult, DatasetInfo, MarketingCampaign, SalesMetric

bp = Blueprint("sales_review", __name__, url_prefix="/api/metrics")

SKU_TAG = "DEMO-SALES"
CAMPAIGN_PREFIX = "【演示数据】"
PROBLEM_TYPES = {"T2", "T3", "T4", "T5", "T6"}
DATA_END = date(2026, 10, 31)


def _d(value):
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    try:
        return datetime.strptime(str(value)[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def _voc_rows():
    latest: dict[int, AnalysisResult] = {}
    for ar in AnalysisResult.query.order_by(AnalysisResult.dataset_info_id, AnalysisResult.id.desc()).all():
        latest.setdefault(ar.dataset_info_id, ar)
    out = []
    for item in DatasetInfo.query.all():
        if (item.source_voc_id or "").startswith("DEMO-IMPORT-"):
            continue
        day = _d(item.complaint_time or item.created_at)
        if not day:
            continue
        ar = latest.get(item.id)
        out.append({
            "id": item.id,
            "day": day,
            "category": item.category_l3 or "未分类",
            "platform": item.platform or "未知",
            "voc_type": ar.voc_type if ar else None,
            "problem": bool(ar and ar.voc_type in PROBLEM_TYPES),
            "negative": bool(ar and (ar.sentiment == "负向" or ar.evaluation_level == "差评" or ar.is_safety)),
            "safety": bool(ar and ar.is_safety),
            "leak": bool(ar and ar.is_safety and item.category_l3 == "电热水壶" and "漏电" in (ar.function_tag_l2 or [])),
            "tags": list(ar.function_tag_l2 or []) if ar else [],
            "text": item.customer_transcript or "",
            "source_type": item.source_voc_type or "",
        })
    return out


def _summary(rows):
    n = len(rows)
    return {
        "total": n,
        "problem": sum(r["problem"] for r in rows),
        "problem_rate": round(sum(r["problem"] for r in rows) * 100 / n, 1) if n else 0.0,
        "negative": sum(r["negative"] for r in rows),
        "safety": sum(r["safety"] for r in rows),
        "leak": sum(r["leak"] for r in rows),
        "presale": sum(1 for r in rows if r["voc_type"] == "T1"),
        "aftersale": sum(1 for r in rows if r["source_type"] in ("退货原因", "售后工单")),
    }


def _pct(a, b):
    return round((a - b) * 100 / b, 1) if b else None


@bp.get("/sales-review")
def sales_review():
    campaign = (
        MarketingCampaign.query.filter(MarketingCampaign.name.like(CAMPAIGN_PREFIX + "%"))
        .order_by(MarketingCampaign.id.desc())
        .first()
    )
    sales_rows = SalesMetric.query.filter(SalesMetric.sku == SKU_TAG).all()
    if campaign is None or not sales_rows:
        return jsonify({"available": False, "reason": "尚未生成销售演示数据（seed.seed_sales_demo）"})
    try:
        meta = json.loads(campaign.notes or "{}")
    except ValueError:
        meta = {}

    start, end = campaign.start_date, campaign.end_date
    sale_start = _d(meta.get("period", {}).get("sale_start")) or start
    voc_end = min(end, DATA_END)
    span = (voc_end - sale_start).days + 1
    before_start = sale_start - timedelta(days=span)
    before_end = sale_start - timedelta(days=1)

    # ---------- 销售（演示数据） ----------
    daily_src = meta.get("daily") or []
    phases = {p["date"]: p["phase"] for p in meta.get("phases", [])}
    by_day: dict[str, dict] = defaultdict(lambda: {"gmv": 0.0, "orders": 0})
    cat_gmv: dict[str, dict] = defaultdict(lambda: {"gmv": 0.0, "orders": 0})
    plat_gmv: dict[str, dict] = defaultdict(lambda: {"gmv": 0.0, "orders": 0})
    kettle_day: dict[str, float] = defaultdict(float)
    for d, c, p, g, o in daily_src:
        by_day[d]["gmv"] += g
        by_day[d]["orders"] += o
        cat_gmv[c]["gmv"] += g
        cat_gmv[c]["orders"] += o
        plat_gmv[p]["gmv"] += g
        plat_gmv[p]["orders"] += o
        if c == "电热水壶":
            kettle_day[d] += g
    total_gmv = sum(v["gmv"] for v in by_day.values())
    total_orders = sum(v["orders"] for v in by_day.values())
    sale_days = [d for d in sorted(by_day) if d >= sale_start.isoformat()]
    peak_day = max(by_day, key=lambda d: by_day[d]["gmv"]) if by_day else None

    # ---------- 原声（库内实时计算） ----------
    voc = _voc_rows()
    in_win = lambda r, a, b: a <= r["day"] <= b
    before_rows = [r for r in voc if in_win(r, before_start, before_end)]
    during_rows = [r for r in voc if in_win(r, sale_start, voc_end)]
    before, during = _summary(before_rows), _summary(during_rows)
    before["daily_avg"] = round(before["total"] / span, 2)
    during["daily_avg"] = round(during["total"] / span, 2)

    voc_day = Counter(r["day"].isoformat() for r in voc)
    voc_day_problem = Counter(r["day"].isoformat() for r in voc if r["problem"])
    voc_day_safety = Counter(r["day"].isoformat() for r in voc if r["safety"])
    daily = []
    for d in sorted(by_day):
        dd = _d(d)
        has_voc = dd <= DATA_END
        daily.append({
            "date": d,
            "label": d[5:].replace("-", "/"),
            "phase": phases.get(d, ""),
            "gmv": round(by_day[d]["gmv"]),
            "gmv_wan": round(by_day[d]["gmv"] / 10000, 1),
            "orders": by_day[d]["orders"],
            "kettle_gmv_wan": round(kettle_day.get(d, 0.0) / 10000, 1),
            "voc": voc_day.get(d, 0) if has_voc else None,
            "voc_problem": voc_day_problem.get(d, 0) if has_voc else None,
            "voc_safety": voc_day_safety.get(d, 0) if has_voc else None,
        })

    def _group(rows, key):
        g: dict[str, list] = defaultdict(list)
        for r in rows:
            g[r[key]].append(r)
        return g

    categories = []
    cb, cd = _group(before_rows, "category"), _group(during_rows, "category")
    all_cats = set(cat_gmv) | set(cb) | set(cd)
    for c in all_cats:
        b, dd = _summary(cb.get(c, [])), _summary(cd.get(c, []))
        g = cat_gmv.get(c, {"gmv": 0.0, "orders": 0})
        categories.append({
            "category": c,
            "gmv": round(g["gmv"]),
            "gmv_wan": round(g["gmv"] / 10000, 1),
            "orders": g["orders"],
            "share": round(g["gmv"] * 100 / total_gmv, 1) if total_gmv else 0,
            "voc_before": b["total"],
            "voc_during": dd["total"],
            "problem_during": dd["problem"],
            "safety_during": dd["safety"],
            "safety_before": b["safety"],
        })
    categories.sort(key=lambda x: -x["gmv"])

    platforms = []
    pb, pd = _group(before_rows, "platform"), _group(during_rows, "platform")
    for p in set(plat_gmv) | set(pb) | set(pd):
        g = plat_gmv.get(p)
        b, dd = _summary(pb.get(p, [])), _summary(pd.get(p, []))
        platforms.append({
            "platform": p,
            "sales_platform": g is not None,
            "gmv": round(g["gmv"]) if g else None,
            "gmv_wan": round(g["gmv"] / 10000, 1) if g else None,
            "orders": g["orders"] if g else None,
            "share": round(g["gmv"] * 100 / total_gmv, 1) if g and total_gmv else None,
            "voc_before": b["total"],
            "voc_during": dd["total"],
            "problem_rate_during": dd["problem_rate"],
        })
    platforms.sort(key=lambda x: (x["gmv"] is None, -(x["gmv"] or 0), -(x["voc_during"])))

    tb, td = Counter(), Counter()
    for r in before_rows:
        tb.update(set(r["tags"]))
    for r in during_rows:
        td.update(set(r["tags"]))
    issues = [{"issue": k, "before": tb.get(k, 0), "during": v} for k, v in td.most_common(8)]

    kettle_leak = [
        {"id": r["id"], "date": r["day"].isoformat(), "platform": r["platform"], "text": r["text"][:80]}
        for r in sorted(voc, key=lambda r: r["day"]) if r["leak"]
    ]
    kettle_leak_before = sum(1 for r in before_rows if r["leak"])
    kettle_leak_during = sum(1 for r in during_rows if r["leak"])
    kettle_all = [r for r in voc if r["category"] == "电热水壶"]

    monthly = defaultdict(lambda: {"gmv": 0.0, "orders": 0})
    for s in sales_rows:
        monthly[s.month]["gmv"] += float(s.gmv or 0)
        monthly[s.month]["orders"] += s.order_count or 0

    return jsonify({
        "available": True,
        "demo": True,
        "campaign": {
            "id": campaign.id,
            "name": campaign.name,
            "start": start.isoformat(),
            "end": end.isoformat(),
            "sale_start": sale_start.isoformat(),
            "voc_end": voc_end.isoformat(),
        },
        "kpi": {
            "gmv": round(total_gmv),
            "orders": total_orders,
            "avg_order_value": round(total_gmv / total_orders, 1) if total_orders else None,
            "sale_period_gmv": round(sum(by_day[d]["gmv"] for d in sale_days)),
            "peak_day": peak_day,
            "peak_day_gmv": round(by_day[peak_day]["gmv"]) if peak_day else None,
            "days": len(by_day),
        },
        "monthly": [{"month": m, "gmv": round(v["gmv"]), "orders": v["orders"]} for m, v in sorted(monthly.items())],
        "daily": daily,
        "categories": categories,
        "platforms": platforms,
        "voc": {
            "span_days": span,
            "before": {**before, "start": before_start.isoformat(), "end": before_end.isoformat()},
            "during": {**during, "start": sale_start.isoformat(), "end": voc_end.isoformat()},
            "change": {
                "total_pct": _pct(during["total"], before["total"]),
                "problem_pct": _pct(during["problem"], before["problem"]),
            },
            "issues": issues,
            "total_rows": len(voc),
        },
        "kettle": {
            "leak_total": len(kettle_leak),
            "leak_before": kettle_leak_before,
            "leak_during": kettle_leak_during,
            "first_date": kettle_leak[0]["date"] if kettle_leak else None,
            "voc_total": len(kettle_all),
            "evidence": kettle_leak,
            "gmv": round(cat_gmv.get("电热水壶", {"gmv": 0})["gmv"]),
        },
        "method": meta.get("method", []),
        "anchor": meta.get("anchor"),
        "public_sources": meta.get("public_sources", []),
        "sales_metric_rows": len(sales_rows),
    })
