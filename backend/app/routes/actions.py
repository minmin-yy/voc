"""行动卡 API：POST/GET /api/actions，PATCH /api/actions/<id>。"""
from collections import Counter
from datetime import datetime, timedelta

from flask import Blueprint, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from ..db import db
from ..models import ActionCard, AnalysisResult, DatasetInfo

bp = Blueprint("actions", __name__, url_prefix="/api/actions")

STATUSES = ("待确认", "处理中", "待验证", "已关闭")


def _parse_due(value):
    if not value:
        return None
    if hasattr(value, "isoformat"):
        return value
    text = str(value)[:10]
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None


@bp.get("")
@bp.get("/")
def list_actions():
    status = request.args.get("status")
    query = ActionCard.query.order_by(ActionCard.id.desc())
    if status:
        query = query.filter(ActionCard.status == status)
    if request.args.get("dept"):
        query = query.filter(ActionCard.owner_dept == request.args["dept"])
    items = [row.to_dict() for row in query.all()]
    return jsonify({"items": items, "total": len(items), "statuses": list(STATUSES)})


@bp.post("")
@bp.post("/")
def create_action():
    body = request.get_json(silent=True) or {}
    title = str(body.get("title") or "").strip()
    if not title:
        return jsonify({"error": "title 不能为空"}), 400
    status = body.get("status") or "待确认"
    if status not in STATUSES:
        return jsonify({"error": f"status 必须是 {' / '.join(STATUSES)} 之一"}), 400
    evidence = body.get("evidence_ids") or []
    try:
        evidence_ids = [int(x) for x in evidence]
    except (TypeError, ValueError):
        return jsonify({"error": "evidence_ids 必须是整数数组"}), 400
    card = ActionCard(
        title=title,
        issue_key=body.get("issue_key"),
        brand=body.get("brand"),
        category_l3=body.get("category_l3"),
        owner_dept=body.get("owner_dept") or "品质部",
        priority=body.get("priority") or "P1",
        risk_score=body.get("risk_score"),
        evidence_ids=evidence_ids,
        root_cause_hypothesis=body.get("root_cause_hypothesis"),
        suggestions=body.get("suggestions") or [],
        status=status,
        due_date=_parse_due(body.get("due_date")),
        baseline_count=body.get("baseline_count") or len(evidence_ids),
    )
    try:
        db.session.add(card)
        db.session.commit()
    except SQLAlchemyError as exc:
        db.session.rollback()
        return jsonify({"error": f"写入失败：{exc}"}), 500
    return jsonify(card.to_dict()), 201


def _monday(value):
    day = value.date() if hasattr(value, "date") else value
    return day - timedelta(days=day.weekday())


def _verification_trend(card: ActionCard) -> dict:
    """同类原声按周统计。只反映真实发生量，不人工下调。"""
    query = (
        db.session.query(DatasetInfo, AnalysisResult)
        .outerjoin(AnalysisResult, AnalysisResult.dataset_info_id == DatasetInfo.id)
    )
    if card.category_l3:
        query = query.filter(DatasetInfo.category_l3 == card.category_l3)
    brand = card.brand or ""
    if brand and "、" not in brand:
        query = query.filter(DatasetInfo.brand == brand)

    title = (card.title or "") + "|" + (card.issue_key or "")
    safety_focus = card.priority == "P0" or any(w in title for w in ("漏电", "烫伤", "起火", "爆炸", "安全"))
    keys = [part for part in (card.issue_key or "").split("|") if part and part != card.category_l3]

    matched = []
    for item, analyzed in query.all():
        text = item.customer_transcript or ""
        if safety_focus:
            if analyzed and (analyzed.is_safety or analyzed.safety_rule_hit):
                matched.append(item)
            continue
        if keys and not any(key in text or key in (item.item_title or "") for key in keys):
            continue
        matched.append(item)

    weeks: Counter = Counter()
    for item in matched:
        when = item.complaint_time or item.created_at
        if not when:
            continue
        weeks[_monday(when)] += 1
    if not weeks:
        return {"weeks": [], "similar_count": 0, "note": "暂无同类原声可对照"}
    start, end = min(weeks), max(weeks)
    series = []
    cursor = start
    while cursor <= end:
        series.append({"week": cursor.isoformat(), "label": cursor.strftime("%m/%d"), "count": int(weeks.get(cursor, 0))})
        cursor += timedelta(days=7)
    series = series[-16:]
    return {
        "weeks": series,
        "similar_count": sum(item["count"] for item in series),
        "note": "按周统计与本卡同类的原声（同品类/同品牌，并结合问题关键词）。曲线为真实发生量，未人工下调。",
    }


@bp.get("/<int:card_id>")
def get_action(card_id: int):
    card = ActionCard.query.get(card_id)
    if card is None:
        return jsonify({"error": "行动卡不存在"}), 404
    payload = card.to_dict()
    evidence_ids = card.evidence_ids or []
    evidence = []
    if evidence_ids:
        rows = (
            db.session.query(DatasetInfo, AnalysisResult)
            .outerjoin(AnalysisResult, AnalysisResult.dataset_info_id == DatasetInfo.id)
            .filter(DatasetInfo.id.in_(evidence_ids))
            .all()
        )
        by_id = {}
        for item, analyzed in rows:
            when = item.complaint_time or item.created_at
            depts = []
            if analyzed:
                depts = list(analyzed.owner_depts or []) or ([analyzed.owner_dept] if analyzed.owner_dept else [])
            by_id[item.id] = {
                "id": item.id,
                "text": item.customer_transcript,
                "time": when.isoformat(sep=" ", timespec="minutes") if when else None,
                "brand": item.brand,
                "platform": item.platform,
                "item_title": item.item_title,
                "category_l3": item.category_l3,
                "is_safety": bool(analyzed.is_safety) if analyzed else False,
                "safety_rule_hit": bool(analyzed.safety_rule_hit or analyzed.is_safety) if analyzed else False,
                "safety_rule_terms": (analyzed.safety_rule_terms or []) if analyzed else [],
                "owner_depts": depts,
            }
        evidence = [by_id[item_id] for item_id in evidence_ids if item_id in by_id]
    payload["evidence"] = evidence
    payload["verification_trend"] = _verification_trend(card)
    return jsonify(payload)


@bp.patch("/<int:card_id>")
def update_action(card_id: int):
    card = ActionCard.query.get(card_id)
    if card is None:
        return jsonify({"error": "行动卡不存在"}), 404
    body = request.get_json(silent=True) or {}
    if "status" in body:
        if body["status"] not in STATUSES:
            return jsonify({"error": f"status 必须是 {' / '.join(STATUSES)} 之一"}), 400
        card.status = body["status"]
    for field in ("title", "owner_dept", "priority", "root_cause_hypothesis", "brand", "category_l3", "issue_key"):
        if field in body:
            setattr(card, field, body[field])
    if "suggestions" in body:
        card.suggestions = body["suggestions"]
    if "due_date" in body:
        card.due_date = _parse_due(body["due_date"])
    try:
        db.session.commit()
    except SQLAlchemyError as exc:
        db.session.rollback()
        return jsonify({"error": f"更新失败：{exc}"}), 500
    return jsonify(card.to_dict())
