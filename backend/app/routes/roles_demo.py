"""演示视角（模拟登录）只读接口。

- GET /api/roles/voices                 全部原声的精简字段（含 owner_depts、生产环节、部件、功能大类、生命周期等），供部门视角过滤分析页
- GET /api/roles/voice/<id>             单条原声详情：原文、渠道、时间、品类、标签、AI 分析，以及关联行动卡的 问题→根因→改动建议
- GET /api/roles/dept/<dept>            部门首页：本部门行动卡、状态统计、本部门相关原声
- GET /api/roles/overview               管理层驾驶舱补充：按责任部门 / 生产环节分布、部门×环节交叉、部门月度趋势与环比
- GET /api/roles/dispatch               派发记录与部门通知（演示示意，未接入真实消息）

全部只读，不写库；不改变 /api/actions 的任何行为。数字均由 dataset_info / analysis_result 与行动中心实时计算。
"""
from __future__ import annotations

from collections import Counter, defaultdict

from flask import Blueprint, jsonify, request
from sqlalchemy import text

from ..db import db
from . import actions_center as ac

bp = Blueprint("roles_demo", __name__, url_prefix="/api/roles")

UNLABELED = "未标注"
VOC = {"T1": "售前咨询", "T2": "物流与交付", "T3": "产品故障", "T4": "使用体验", "T5": "售后服务", "T6": "安全风险", "T7": "表扬与建议"}
MONTHS = ac.MONTHS
# 演示账号（只列用户名，不含密码）
ACCOUNTS = [
    {"key": "admin", "username": "admin", "role": "admin", "dept": None, "label": "系统管理员"},
    {"key": "manager", "username": "manager", "role": "manager", "dept": None, "label": "管理层"},
    {"key": "quality", "username": "quality", "role": "dept", "dept": "品质部", "label": "品质部负责人"},
    {"key": "rd", "username": "rd", "role": "dept", "dept": "研发", "label": "研发负责人"},
    {"key": "logistics", "username": "logistics", "role": "dept", "dept": "仓储物流", "label": "仓储物流负责人"},
    {"key": "service", "username": "service", "role": "dept", "dept": "客服中心", "label": "客服中心负责人"},
    {"key": "ecom", "username": "ecom", "role": "dept", "dept": "电商运营", "label": "电商运营负责人"},
]
DEPTS = [a["dept"] for a in ACCOUNTS if a["dept"]]


def _lst(v):
    return [x for x in (v or []) if x]


def _load():
    rows = db.session.execute(text(
        "SELECT d.id, d.category_l1, d.category_l2, d.category_l3, d.platform, d.touchpoint, d.item_title, "
        "coalesce(d.complaint_time, d.created_at) AS t, d.customer_transcript, d.lifecycle_stage, d.user_type, d.region, "
        "a.voc_type, a.sentiment, a.severity, coalesce(a.is_safety,false) OR coalesce(a.safety_rule_hit,false) AS safety, "
        "a.owner_dept, a.owner_depts, a.function_tag_l1, a.function_tag_l2, a.production_stage, a.production_substage, "
        "a.part_category, a.part_name, a.evaluation_level, a.emotion_dimension, a.problem_nature, a.appeal_intent, "
        "a.safety_rule_terms, a.attribution_confidence "
        "FROM dataset_info d LEFT JOIN analysis_result a ON a.dataset_info_id = d.id ORDER BY d.id"
    )).mappings().all()
    out = []
    for r in rows:
        depts = _lst(r["owner_depts"]) or ([r["owner_dept"]] if r["owner_dept"] else [])
        out.append({
            "id": int(r["id"]), "text": r["customer_transcript"] or "", "source": r["platform"],
            "time": r["t"].strftime("%Y-%m-%d %H:%M") if r["t"] else None,
            "month": r["t"].strftime("%Y-%m") if r["t"] else None,
            "category_l1": r["category_l1"], "category_l3": r["category_l3"], "item_title": r["item_title"],
            "voc_type": r["voc_type"], "voc_label": VOC.get(r["voc_type"], r["voc_type"]),
            "sentiment": r["sentiment"], "severity": r["severity"], "is_safety": bool(r["safety"]),
            "owner_dept": r["owner_dept"], "owner_depts": depts,
            "function_tag_l2": _lst(r["function_tag_l2"]), "function_l1": r["function_tag_l1"],
            "stage": r["production_stage"] or None, "substage": r["production_substage"] or None,
            "part_category": _lst(r["part_category"]), "part_name": _lst(r["part_name"]),
            "evaluation_level": r["evaluation_level"], "emotion": r["emotion_dimension"],
            "problem_nature": r["problem_nature"], "appeal_intent": r["appeal_intent"],
            "safety_rule_terms": _lst(r["safety_rule_terms"]), "lifecycle": r["lifecycle_stage"],
            "user_type": r["user_type"], "region": r["region"],
        })
    return out


def _cards():
    payload, details = ac._get()
    return payload, details


def _card_index(details):
    idx = defaultdict(list)
    for cid, d in details.items():
        for vid in d.get("evidence_ids") or []:
            idx[int(vid)].append(cid)
    return idx


def _in_dept(v, dept):
    return dept in (v["owner_depts"] or [])


def _card_brief(c):
    keys = ("id", "title", "priority", "status", "owner_dept", "owner_role", "baseline_count", "risk_score", "negative_count",
            "safety_count", "root_cause_hypothesis", "suggestions", "match_desc", "due_date", "due_label", "overdue", "sla_days",
            "source_label", "monthly", "top_categories")
    return {k: c.get(k) for k in keys}


@bp.get("/accounts")
def accounts():
    return jsonify({"accounts": ACCOUNTS, "note": "演示视角，模拟登录，不校验密码"})


@bp.get("/voices")
def voices():
    rows = _load()
    dept = request.args.get("dept")
    if dept:
        rows = [r for r in rows if _in_dept(r, dept)]
    return jsonify({"total": len(rows), "dept": dept, "rows": rows})


@bp.get("/voice/<int:vid>")
def voice(vid: int):
    rows = _load()
    v = next((r for r in rows if r["id"] == vid), None)
    if v is None:
        return jsonify({"error": "原声不存在"}), 404
    _, details = _cards()
    idx = _card_index(details)
    linked = []
    for cid in idx.get(vid, []):
        d = details[cid]
        linked.append({"id": cid, "title": d["title"], "priority": d["priority"], "status": d["status"], "owner_dept": d["owner_dept"],
                       "root_cause_hypothesis": d["root_cause_hypothesis"], "suggestions": d["suggestions"], "match_desc": d["match_desc"]})
    return jsonify(dict(v, linked_cards=linked))


@bp.get("/dept/<dept>")
def dept_home(dept: str):
    if dept not in DEPTS:
        return jsonify({"error": "未知部门"}), 404
    rows = _load()
    payload, details = _cards()
    cards = [c for c in payload["items"] if c["owner_dept"] == dept]
    mine = [r for r in rows if _in_dept(r, dept)]
    by_status = {s: sum(1 for c in cards if c["status"] == s) for s in ac.STATUSES}
    by_priority = {p: sum(1 for c in cards if c["priority"] == p) for p in ("P0", "P1", "P2")}
    idx = _card_index(details)
    voices_out = []
    for r in mine:
        voices_out.append(dict(r, card_ids=idx.get(r["id"], [])))
    voices_out.sort(key=lambda r: (r["time"] or ""), reverse=True)
    monthly = [{"month": m, "label": str(int(m[5:])) + " 月", "count": sum(1 for r in mine if r["month"] == m)} for m in MONTHS]
    return jsonify({
        "dept": dept,
        "cards": [_card_brief(c) for c in cards],
        "kpis": {"cards": len(cards), "by_status": by_status, "by_priority": by_priority,
                  "voices": len(mine), "voices_primary": sum(1 for r in rows if r["owner_dept"] == dept),
                  "voices_shared": sum(1 for r in mine if len(r["owner_depts"]) > 1),
                  "negative": sum(1 for r in mine if r["sentiment"] == "负向"),
                  "safety": sum(1 for r in mine if r["is_safety"]),
                  "all_voices": len(rows)},
        "monthly": monthly,
        "voices": voices_out,
        "top_tags": [{"label": k, "value": v} for k, v in Counter(t for r in mine for t in r["function_tag_l2"]).most_common(6)],
        "top_categories": [{"label": k, "value": v} for k, v in Counter(r["category_l3"] for r in mine).most_common(6)],
    })


def _mom(series):
    if len(series) < 2 or not series[-2]:
        return None
    return round((series[-1] - series[-2]) * 100 / series[-2], 1)


@bp.get("/overview")
def overview():
    rows = _load()
    payload, _ = _cards()
    items = payload["items"]
    total = len(rows)
    dept_names = [d for d, _ in Counter(x for r in rows for x in r["owner_depts"]).most_common()]
    for c in items:
        if c["owner_dept"] not in dept_names:
            dept_names.append(c["owner_dept"])
    depts = []
    for d in dept_names:
        mine = [r for r in rows if _in_dept(r, d)]
        cards = [c for c in items if c["owner_dept"] == d]
        series = [sum(1 for r in mine if r["month"] == m) for m in MONTHS]
        depts.append({
            "dept": d, "voices": len(mine), "primary": sum(1 for r in rows if r["owner_dept"] == d),
            "shared": sum(1 for r in mine if len(r["owner_depts"]) > 1),
            "negative": sum(1 for r in mine if r["sentiment"] == "负向"),
            "safety": sum(1 for r in mine if r["is_safety"]),
            "cards": len(cards), "p0": sum(1 for c in cards if c["priority"] == "P0"),
            "closed": sum(1 for c in cards if c["status"] == "已关闭"),
            "closed_rate": round(sum(1 for c in cards if c["status"] == "已关闭") * 100 / len(cards), 1) if cards else None,
            "by_status": {s: sum(1 for c in cards if c["status"] == s) for s in ac.STATUSES},
            "monthly": series, "mom": _mom(series),
            "has_account": d in DEPTS,
        })
    stage_names = [s for s, _ in Counter(r["stage"] or UNLABELED for r in rows).most_common()]
    stage_names = [s for s in stage_names if s != UNLABELED] + ([UNLABELED] if UNLABELED in stage_names else [])
    stages = []
    for s in stage_names:
        sub = [r for r in rows if (r["stage"] or UNLABELED) == s]
        series = [sum(1 for r in sub if r["month"] == m) for m in MONTHS]
        stages.append({"stage": s, "voices": len(sub), "negative": sum(1 for r in sub if r["sentiment"] == "负向"),
                       "safety": sum(1 for r in sub if r["is_safety"]),
                       "substages": [{"label": k, "value": v} for k, v in Counter(r["substage"] or UNLABELED for r in sub).most_common()],
                       "monthly": series, "mom": _mom(series)})
    cross = []
    for d in dept_names:
        vals = []
        for s in stage_names:
            vals.append(sum(1 for r in rows if _in_dept(r, d) and (r["stage"] or UNLABELED) == s))
        cross.append({"dept": d, "values": vals})
    totals_m = [sum(1 for r in rows if r["month"] == m) for m in MONTHS]
    multi = sum(1 for r in rows if len(r["owner_depts"]) > 1)
    stage_labeled = sum(1 for r in rows if r["stage"])
    dept_labeled = sum(1 for r in rows if r["owner_depts"])
    return jsonify({
        "total": total, "months": MONTHS, "month_labels": [str(int(m[5:])) + " 月" for m in MONTHS], "month_totals": totals_m,
        "depts": depts, "stages": stages, "stage_names": stage_names, "cross": cross,
        "coverage": {
            "dept_labeled": dept_labeled, "dept_pct": round(dept_labeled * 100 / total, 1) if total else 0,
            "stage_labeled": stage_labeled, "stage_pct": round(stage_labeled * 100 / total, 1) if total else 0,
            "multi_dept": multi, "dept_assignments": sum(len(r["owner_depts"]) for r in rows),
        },
        "cards_total": len(items),
    })


# 派发示意：日期与渠道为演示设定；行动卡编号、标题、优先级、部门取自行动中心实时数据
DISPATCH_DEMO = {
    17: {"date": "11-17 10:05", "channels": ["企业微信", "飞书"]},
    101: {"date": "11-17 10:06", "channels": ["企业微信"]},
    18: {"date": "11-17 10:08", "channels": ["企业微信", "钉钉"]},
}


@bp.get("/dispatch")
def dispatch():
    payload, _ = _cards()
    by_id = {c["id"]: c for c in payload["items"]}
    records = []
    for c in payload["items"]:
        demo = DISPATCH_DEMO.get(c["id"])
        records.append({
            "card_id": c["id"], "title": c["title"], "priority": c["priority"], "status": c["status"], "owner_dept": c["owner_dept"],
            "date": demo["date"] if demo else "11-17",
            "channels": demo["channels"] if demo else ["企业微信"],
            "baseline_count": c["baseline_count"],
        })
    order = {"P0": 0, "P1": 1, "P2": 2}
    records.sort(key=lambda r: (order.get(r["priority"], 9), r["card_id"]))
    notices = {}
    for d in DEPTS:
        mine = [r for r in records if r["owner_dept"] == d]
        mine.sort(key=lambda r: (order.get(r["priority"], 9), r["status"] == "已关闭"))
        notices[d] = mine
    _ = by_id
    return jsonify({"records": records, "notices": notices, "channels": ["企业微信", "飞书", "钉钉"],
                    "note": "演示 · 未接入真实消息。派发时间与推送渠道为演示设定，行动卡信息取自行动中心。"})
