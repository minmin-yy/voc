"""销量指标（每千单客诉率）与大促活动复盘 API：
- GET/POST /api/metrics/sales
- GET      /api/metrics/complaint-rate
- GET/POST /api/metrics/campaigns
- GET      /api/metrics/campaigns/<id>/review
"""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime, timedelta

from flask import Blueprint, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from ..db import db
from ..models import AnalysisResult, DatasetInfo, MarketingCampaign, SalesMetric

bp = Blueprint("metrics", __name__, url_prefix="/api/metrics")


def _parse_date(value):
    if not value:
        return None
    text = str(value).strip()[:10]
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None


def _latest_analysis_map() -> dict[int, AnalysisResult]:
    rows = (
        AnalysisResult.query
        .order_by(AnalysisResult.dataset_info_id, AnalysisResult.id.desc())
        .all()
    )
    latest: dict[int, AnalysisResult] = {}
    for row in rows:
        latest.setdefault(row.dataset_info_id, row)
    return latest


@bp.get("/sales")
def list_sales():
    query = SalesMetric.query.order_by(SalesMetric.month.desc(), SalesMetric.id.desc())
    if request.args.get("month"):
        query = query.filter(SalesMetric.month == request.args["month"])
    if request.args.get("category_l3"):
        query = query.filter(SalesMetric.category_l3 == request.args["category_l3"])
    if request.args.get("platform"):
        query = query.filter(SalesMetric.platform == request.args["platform"])
    items = [row.to_dict() for row in query.all()]
    return jsonify({"items": items, "total": len(items)})


@bp.post("/sales")
def upsert_sales():
    body = request.get_json(silent=True) or {}
    records = body.get("items") if isinstance(body.get("items"), list) else [body]
    if not records:
        return jsonify({"error": "请提供至少一条销量记录"}), 400

    saved = []
    for idx, rec in enumerate(records, start=1):
        month = str(rec.get("month") or "").strip()[:7]
        category_l3 = str(rec.get("category_l3") or "").strip()
        platform = str(rec.get("platform") or "").strip() or None
        sku = str(rec.get("sku") or "").strip() or None
        try:
            order_count = int(rec.get("order_count", 0))
        except (TypeError, ValueError):
            return jsonify({"error": f"第 {idx} 条 order_count 必须是整数"}), 400
        if not month or not category_l3 or order_count < 0:
            return jsonify({"error": f"第 {idx} 条缺少有效 month / category_l3 / order_count"}), 400
        gmv = rec.get("gmv")
        existing = SalesMetric.query.filter_by(
            month=month,
            category_l3=category_l3,
            platform=platform,
            sku=sku,
        ).first()
        if existing is None:
            existing = SalesMetric(
                month=month,
                category_l3=category_l3,
                platform=platform,
                sku=sku,
                order_count=order_count,
                gmv=gmv,
            )
            db.session.add(existing)
        else:
            existing.order_count = order_count
            if gmv is not None:
                existing.gmv = gmv
        saved.append(existing)

    try:
        db.session.commit()
    except SQLAlchemyError as exc:
        db.session.rollback()
        return jsonify({"error": f"保存销量数据失败：{exc}"}), 500
    return jsonify({"saved": len(saved), "items": [row.to_dict() for row in saved]}), 201


@bp.get("/complaint-rate")
def complaint_rate():
    """按 月份 × 品类（× 平台）计算每千单客诉率与每千单负向客诉率。"""
    month_filter = request.args.get("month")
    cat_filter = request.args.get("category_l3")
    platform_filter = request.args.get("platform")

    sales_q = SalesMetric.query
    if month_filter:
        sales_q = sales_q.filter(SalesMetric.month == month_filter)
    if cat_filter:
        sales_q = sales_q.filter(SalesMetric.category_l3 == cat_filter)
    if platform_filter:
        sales_q = sales_q.filter(SalesMetric.platform == platform_filter)
    sales_rows = sales_q.all()

    latest = _latest_analysis_map()
    voc_counts: dict[tuple[str, str, str | None], dict[str, int]] = defaultdict(
        lambda: {"total": 0, "negative": 0, "safety": 0}
    )
    voc_cat_counts: dict[tuple[str, str], dict[str, int]] = defaultdict(
        lambda: {"total": 0, "negative": 0, "safety": 0}
    )

    for item in DatasetInfo.query.all():
        when = item.complaint_time or item.created_at
        if not when:
            continue
        m = when.strftime("%Y-%m")
        cat = item.category_l3 or "未分类"
        plat = item.platform or None
        ar = latest.get(item.id)
        is_neg = bool(ar and (ar.sentiment == "负向" or ar.evaluation_level == "差评" or ar.is_safety))
        is_safe = bool(ar and ar.is_safety)
        for bucket in (voc_counts[(m, cat, plat)], voc_cat_counts[(m, cat)]):
            bucket["total"] += 1
            if is_neg:
                bucket["negative"] += 1
            if is_safe:
                bucket["safety"] += 1

    items = []
    for s in sales_rows:
        stats = voc_counts[(s.month, s.category_l3, s.platform)] if s.platform else voc_cat_counts[(s.month, s.category_l3)]
        orders = s.order_count or 0
        rate = round(stats["total"] * 1000 / orders, 2) if orders > 0 else None
        neg_rate = round(stats["negative"] * 1000 / orders, 2) if orders > 0 else None
        items.append({
            "month": s.month,
            "category_l3": s.category_l3,
            "platform": s.platform or "全平台",
            "sku": s.sku,
            "order_count": orders,
            "gmv": float(s.gmv) if s.gmv is not None else None,
            "complaint_count": stats["total"],
            "negative_count": stats["negative"],
            "safety_count": stats["safety"],
            "complaints_per_1k_orders": rate,
            "negative_per_1k_orders": neg_rate,
        })
    items.sort(key=lambda x: (x["month"], -(x["complaints_per_1k_orders"] or 0)), reverse=False)
    items.reverse()
    return jsonify({
        "items": items,
        "total": len(items),
        "note": "每千单客诉率 = 原声数 / 订单数 × 1000；需先通过 POST /api/metrics/sales 录入对应月份与品类订单量。",
    })


@bp.get("/campaigns")
def list_campaigns():
    rows = MarketingCampaign.query.order_by(MarketingCampaign.start_date.desc(), MarketingCampaign.id.desc()).all()
    return jsonify({"items": [r.to_dict() for r in rows], "total": len(rows)})


@bp.post("/campaigns")
def create_campaign():
    body = request.get_json(silent=True) or {}
    name = str(body.get("name") or "").strip()
    start_date = _parse_date(body.get("start_date"))
    end_date = _parse_date(body.get("end_date"))
    if not name or not start_date or not end_date:
        return jsonify({"error": "name、start_date、end_date（YYYY-MM-DD）为必填项"}), 400
    if end_date < start_date:
        return jsonify({"error": "end_date 不能早于 start_date"}), 400

    campaign = MarketingCampaign(
        name=name,
        platform=str(body.get("platform") or "").strip() or None,
        category_l3=str(body.get("category_l3") or "").strip() or None,
        start_date=start_date,
        end_date=end_date,
        notes=str(body.get("notes") or "").strip() or None,
    )
    try:
        db.session.add(campaign)
        db.session.commit()
    except SQLAlchemyError as exc:
        db.session.rollback()
        return jsonify({"error": f"创建活动失败：{exc}"}), 500
    return jsonify(campaign.to_dict()), 201


@bp.get("/campaigns/<int:campaign_id>/review")
def campaign_review(campaign_id: int):
    """大促活动复盘：对比活动前 / 活动中 / 活动后同长度窗口的日均原声、负向占比与高频问题。"""
    campaign = db.session.get(MarketingCampaign, campaign_id)
    if campaign is None:
        return jsonify({"error": "活动不存在"}), 404

    span_days = max((campaign.end_date - campaign.start_date).days + 1, 1)
    before_start = campaign.start_date - timedelta(days=span_days)
    before_end = campaign.start_date - timedelta(days=1)
    after_start = campaign.end_date + timedelta(days=1)
    after_end = campaign.end_date + timedelta(days=span_days)

    query = DatasetInfo.query
    if campaign.platform:
        query = query.filter(DatasetInfo.platform == campaign.platform)
    if campaign.category_l3:
        query = query.filter(DatasetInfo.category_l3 == campaign.category_l3)
    rows = query.all()
    latest = _latest_analysis_map()

    def _window_stats(w_start, w_end):
        matched = []
        for item in rows:
            when = item.complaint_time or item.created_at
            if not when:
                continue
            d = when.date() if hasattr(when, "date") else when
            if w_start <= d <= w_end:
                matched.append((item, latest.get(item.id)))
        neg = sum(1 for _, ar in matched if ar and (ar.sentiment == "负向" or ar.evaluation_level == "差评" or ar.is_safety))
        safe = sum(1 for _, ar in matched if ar and ar.is_safety)
        issues = Counter()
        for _, ar in matched:
            if ar and ar.function_tag_l2:
                for tag in ar.function_tag_l2:
                    issues[tag] += 1
        return {
            "start_date": w_start.isoformat(),
            "end_date": w_end.isoformat(),
            "days": (w_end - w_start).days + 1,
            "total": len(matched),
            "daily_avg": round(len(matched) / max((w_end - w_start).days + 1, 1), 2),
            "negative": neg,
            "negative_share": round(neg * 100 / len(matched), 1) if matched else 0.0,
            "safety": safe,
            "top_issues": [{"issue": k, "count": v} for k, v in issues.most_common(5)],
        }

    before = _window_stats(before_start, before_end)
    during = _window_stats(campaign.start_date, campaign.end_date)
    after = _window_stats(after_start, after_end)

    during_vs_before_pct = (
        round((during["daily_avg"] - before["daily_avg"]) * 100 / before["daily_avg"], 1)
        if before["daily_avg"] > 0
        else None
    )
    after_vs_during_pct = (
        round((after["daily_avg"] - during["daily_avg"]) * 100 / during["daily_avg"], 1)
        if during["daily_avg"] > 0
        else None
    )

    return jsonify({
        "campaign": campaign.to_dict(),
        "windows": {"before": before, "during": during, "after": after},
        "comparison": {
            "during_vs_before_daily_pct": during_vs_before_pct,
            "after_vs_during_daily_pct": after_vs_during_pct,
        },
    })


# ---- 销售与活动复盘（双11）：只读演示接口，见 seed/seed_sales_demo.py ----
from .sales_review import sales_review as _sales_review  # noqa: E402

bp.add_url_rule("/sales-review", endpoint="sales_review", view_func=_sales_review, methods=["GET"])
