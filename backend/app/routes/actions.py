"""行动卡 API：
- GET/POST /api/actions
- GET/PATCH /api/actions/<id>
- POST /api/actions/<id>/notify（钉钉 / 飞书 / 通用 Webhook 待办推送）
"""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timedelta

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from ..db import db
from ..models import ActionCard, AnalysisResult, DatasetInfo
from ..services.stats_verify import evaluate_before_after
from .auth import can_manage_department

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
    overdue_count = sum(1 for item in items if item.get("is_overdue"))
    due_soon_count = sum(1 for item in items if item.get("reminder_status") == "即将到期")
    return jsonify({
        "items": items,
        "total": len(items),
        "overdue_count": overdue_count,
        "due_soon_count": due_soon_count,
        "statuses": list(STATUSES),
    })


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
    """同类原声按周统计 + 改进前后显著性统计检验。只反映真实发生量，不人工下调。"""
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
        return {
            "weeks": [],
            "similar_count": 0,
            "stats": evaluate_before_after([]),
            "note": "暂无同类原声可对照",
        }
    start, end = min(weeks), max(weeks)
    series = []
    cursor = start
    while cursor <= end:
        series.append({"week": cursor.isoformat(), "label": cursor.strftime("%m/%d"), "count": int(weeks.get(cursor, 0))})
        cursor += timedelta(days=7)
    series = series[-16:]
    split_date = card.created_at.date().isoformat() if card.created_at else None
    stats = evaluate_before_after(series, split_date=split_date)
    return {
        "weeks": series,
        "similar_count": sum(item["count"] for item in series),
        "stats": stats,
        "note": "按周统计与本卡同类的原声（同品类/同品牌，并结合问题关键词）。曲线为真实发生量，未人工下调。",
    }


@bp.get("/<int:card_id>")
def get_action(card_id: int):
    card = db.session.get(ActionCard, card_id)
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
    card = db.session.get(ActionCard, card_id)
    if card is None:
        return jsonify({"error": "行动卡不存在"}), 404
    if not can_manage_department(card.owner_dept):
        return jsonify({"error": f"当前账号无权操作「{card.owner_dept or '该部门'}」的行动卡"}), 403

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


def _build_webhook_payload(card: ActionCard, webhook_type: str) -> dict:
    data = card.to_dict()
    lines = [
        f"【凌玑AI-VOC 行动卡提醒】#{data['id']} {data['title']}",
        f"- 优先级：{data['priority'] or 'P1'}｜状态：{data['status']}｜提醒：{data['reminder_status']}",
        f"- 责任部门：{data['owner_dept'] or '待分派'}｜品类：{data['category_l3'] or '综合'}",
        f"- 截止日期：{data['due_date'] or '未设置'}｜证据原声：{len(data['evidence_ids'])} 条",
    ]
    if data["root_cause_hypothesis"]:
        lines.append(f"- 根因假设：{data['root_cause_hypothesis']}")
    text_body = "\n".join(lines)

    wtype = (webhook_type or "feishu").lower()
    if wtype == "dingtalk":
        return {
            "msgtype": "markdown",
            "markdown": {
                "title": f"行动卡提醒：{data['title']}",
                "text": text_body,
            },
        }
    if wtype == "feishu":
        return {
            "msg_type": "text",
            "content": {"text": text_body},
        }
    return {"event": "action_card.notify", "card": data, "text": text_body}


@bp.post("/<int:card_id>/notify")
def notify_action(card_id: int):
    """推送行动卡待办到钉钉 / 飞书 / 通用 Webhook。"""
    card = db.session.get(ActionCard, card_id)
    if card is None:
        return jsonify({"error": "行动卡不存在"}), 404
    body = request.get_json(silent=True) or {}
    webhook_url = str(body.get("webhook_url") or current_app.config.get("WEBHOOK_URL") or "").strip()
    webhook_type = str(body.get("webhook_type") or current_app.config.get("WEBHOOK_TYPE") or "feishu").strip()
    dry_run = bool(body.get("dry_run", False))
    payload = _build_webhook_payload(card, webhook_type)

    if dry_run or not webhook_url:
        return jsonify({
            "sent": False,
            "dry_run": True,
            "webhook_type": webhook_type,
            "message": "未配置 WEBHOOK_URL，已返回推送消息预览（可在 .env 配置 WEBHOOK_URL 或请求体传入 webhook_url）",
            "payload": payload,
        })

    req = urllib.request.Request(
        webhook_url,
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            resp_body = resp.read().decode("utf-8", errors="replace")[:300]
            return jsonify({
                "sent": True,
                "status_code": resp.status,
                "webhook_type": webhook_type,
                "response": resp_body,
            })
    except urllib.error.URLError as exc:
        return jsonify({"sent": False, "error": f"Webhook 推送失败：{exc}"}), 502
