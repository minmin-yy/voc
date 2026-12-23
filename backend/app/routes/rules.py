"""规则配置后台管理 API：
- GET  /api/rules
- GET  /api/rules/<rule_key>
- PUT  /api/rules/<rule_key>      （仅 admin / manager）
- POST /api/rules/<rule_key>/reset（仅 admin / manager）
"""
from __future__ import annotations

from flask import Blueprint, g, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from ..db import db
from ..models import RuleConfig
from ..services.taxonomy import get_default_rules, invalidate_rule_cache
from .auth import require_roles

bp = Blueprint("rules", __name__, url_prefix="/api/rules")

RULE_META = {
    "safety_words": {"name": "安全词表（P0 强制命中）", "description": "命中任意词条即判定为安全风险（T6/P0），独立于大模型输出。"},
    "title_rules": {"name": "商品标题品类识别规则", "description": "按关键字将商品标题映射到 [一级分类, 二级分类, 三级分类]。"},
    "routing_rules": {"name": "原声类型→责任部门路由", "description": "配置 T1–T7 原声类型默认分派的责任部门。"},
    "part_synonyms": {"name": "产品部件同义词字典", "description": "将口语化部件表述映射为标准部件大类与具体部件名称。"},
}


def _validate_rule_payload(rule_key: str, payload) -> str | None:
    if rule_key == "safety_words":
        if not isinstance(payload, list) or not payload or not all(isinstance(x, str) and x.strip() for x in payload):
            return "safety_words 必须是非空字符串数组"
    elif rule_key == "title_rules":
        if not isinstance(payload, list) or not payload:
            return "title_rules 必须是非空数组"
        for item in payload:
            if not isinstance(item, dict) or not str(item.get("keyword") or "").strip():
                return "title_rules 每项必须包含非空 keyword"
            cats = item.get("categories")
            if not isinstance(cats, list) or len(cats) != 3:
                return "title_rules 每项必须包含 3 级 categories 数组"
    elif rule_key == "routing_rules":
        if not isinstance(payload, dict) or not payload:
            return "routing_rules 必须是非空字典（如 {\"T1\": \"电商运营\"}）"
    elif rule_key == "part_synonyms":
        if not isinstance(payload, list):
            return "part_synonyms 必须是数组"
        for item in payload:
            if not isinstance(item, dict) or not item.get("keywords") or not item.get("part"):
                return "part_synonyms 每项必须包含 keywords 和 part"
    else:
        return "未知规则键"
    return None


def _serialize_rule(rule_key: str, defaults: dict, row: RuleConfig | None) -> dict:
    meta = RULE_META[rule_key]
    is_custom = bool(row is not None and row.is_active and row.payload is not None)
    return {
        "rule_key": rule_key,
        "name": meta["name"],
        "description": meta["description"],
        "is_custom": is_custom,
        "payload": row.payload if is_custom else defaults[rule_key],
        "default_payload": defaults[rule_key],
        "updated_by": row.updated_by if is_custom else "system-default",
        "updated_at": row.updated_at.isoformat(sep=" ", timespec="seconds") if (is_custom and row.updated_at) else None,
    }


@bp.get("")
@bp.get("/")
def list_rules():
    defaults = get_default_rules()
    rows = {row.rule_key: row for row in RuleConfig.query.all()}
    items = [_serialize_rule(key, defaults, rows.get(key)) for key in RULE_META]
    return jsonify({"items": items, "total": len(items)})


@bp.get("/<rule_key>")
def get_rule(rule_key: str):
    if rule_key not in RULE_META:
        return jsonify({"error": f"不支持的规则键：{rule_key}"}), 404
    defaults = get_default_rules()
    row = RuleConfig.query.filter_by(rule_key=rule_key).first()
    return jsonify(_serialize_rule(rule_key, defaults, row))


@bp.put("/<rule_key>")
@require_roles("admin", "manager")
def update_rule(rule_key: str):
    if rule_key not in RULE_META:
        return jsonify({"error": f"不支持的规则键：{rule_key}"}), 404
    body = request.get_json(silent=True) or {}
    payload = body.get("payload")
    err = _validate_rule_payload(rule_key, payload)
    if err:
        return jsonify({"error": err}), 400

    user = getattr(g, "current_user", None)
    operator = user.username if user else "anonymous"
    row = RuleConfig.query.filter_by(rule_key=rule_key).first()
    if row is None:
        row = RuleConfig(
            rule_key=rule_key,
            name=RULE_META[rule_key]["name"],
            description=body.get("description") or RULE_META[rule_key]["description"],
            payload=payload,
            is_active=True,
            updated_by=operator,
        )
        db.session.add(row)
    else:
        row.payload = payload
        row.is_active = True
        row.updated_by = operator
        if body.get("description"):
            row.description = str(body["description"])
    try:
        db.session.commit()
    except SQLAlchemyError as exc:
        db.session.rollback()
        return jsonify({"error": f"保存规则失败：{exc}"}), 500

    invalidate_rule_cache(rule_key)
    return jsonify(_serialize_rule(rule_key, get_default_rules(), row))


@bp.post("/<rule_key>/reset")
@require_roles("admin", "manager")
def reset_rule(rule_key: str):
    if rule_key not in RULE_META:
        return jsonify({"error": f"不支持的规则键：{rule_key}"}), 404
    row = RuleConfig.query.filter_by(rule_key=rule_key).first()
    if row is not None:
        row.is_active = False
        try:
            db.session.commit()
        except SQLAlchemyError as exc:
            db.session.rollback()
            return jsonify({"error": f"重置规则失败：{exc}"}), 500
    invalidate_rule_cache(rule_key)
    return jsonify(_serialize_rule(rule_key, get_default_rules(), None))
