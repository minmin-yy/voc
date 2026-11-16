"""行动卡 API：POST/GET /api/actions，PATCH /api/actions/<id>。"""
from datetime import datetime

from flask import Blueprint, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from ..db import db
from ..models import ActionCard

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
