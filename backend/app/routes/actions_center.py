"""行动中心 v2 聚合接口（只读，不写库）。

- GET /api/actions/center        行动中心页所需的全部数据：行动卡（库内 3 张 + 按原声标签规则生成的扩展卡）、
                                 KPI、状态流转、部门/优先级分布、效果验证
- GET /api/actions/center/<id>   单张行动卡详情：预警 → 根因 → 建议 → 责任 → 同类原声走势 → 代表性原声 → 效果验证

数字口径：
- 基线原声数、风险分、月度走势、前后对比、代表性原声：全部由 dataset_info / analysis_result / action_card 实时计算。
- 风险分沿用库内行动卡的口径：基线原声数 + 优先级加权（P0 +1000，P1 +200，P2 +80），已用库内 3 张卡校验一致。
- 扩展卡的状态、负责人角色、截止日期/SLA、处理记录为演示设定（页面标注「演示」）；库内 3 张卡的状态取自数据库。
- 效果验证：以 2026-08-01 为前后切分点（前段 5–7 月，后段 8–10 月），统计同类原声条数与月均，
  并用双泊松速率检验给出 p 值。数据集截至 2026-10-31，切分点不是真实整改上线日。
"""
from __future__ import annotations

import threading
import time
from collections import Counter
from datetime import date, datetime, timedelta

from flask import Blueprint, jsonify
from sqlalchemy import text

from ..db import db
from ..services.stats_verify import evaluate_before_after

bp = Blueprint("actions_center", __name__, url_prefix="/api/actions/center")

STATUSES = ("待确认", "处理中", "待验证", "已关闭")
PRIORITY_WEIGHT = {"P0": 1000, "P1": 200, "P2": 80}
SPLIT = date(2026, 8, 1)
AS_OF = date(2026, 11, 20)  # 演示统计日：行动卡生成日 2026-11-17 之后
MONTHS = ["2026-05", "2026-06", "2026-07", "2026-08", "2026-09", "2026-10"]
SLA_DAYS = {"P0": 3, "P1": 7, "P2": 14}
ROLE = {"品质部": "品质工程师", "研发": "研发工程师", "客服中心": "客服主管", "仓储物流": "仓储物流主管", "电商运营": "电商运营专员", "品牌营销": "品牌营销专员"}
GEN_DATE = date(2026, 11, 17)

STORED = {
    17: {
        "match": {"cats": ["电热水壶"], "safety": True},
        "match_desc": "电热水壶中命中安全规则（漏电/烫伤）的原声",
        "role": "品质工程师", "due": "2026-11-20",
        "log": [("11-17", "系统根据安全规则生成行动卡，风险分触发 P0"), ("11-18", "品质部确认收到，待安排批次隔离与安规复核（演示）")],
    },
    18: {
        "match": {"ids_from_card": True},
        "match_desc": "行动卡证据原声（电饭煲内胆涂层脱落）",
        "role": "品质工程师", "due": "2026-11-24",
        "log": [("11-17", "系统生成行动卡"), ("11-18", "品质部确认涂层问题，启动供应商批次追溯（演示）"), ("11-19", "整改措施提交，进入效果验证（演示）")],
    },
    19: {
        "match": {"ids_from_card": True},
        "match_desc": "行动卡证据原声（破壁机到货破损/开裂/客服不回）",
        "role": "仓储物流主管", "due": "2026-11-30", "closed": "2026-11-19",
        "log": [("11-17", "系统生成行动卡"), ("11-17", "仓储物流确认包装防护不足，更换杯体防撞衬垫（演示）"), ("11-19", "客服补位破损来访回访，验证后关闭（演示）")],
    },
}

GENERATED = [
    {"id": 101, "title": "空气炸锅 · 首次使用冒烟", "cats": ["空气炸锅"], "tags": ["冒烟"], "dept": "品质部", "priority": "P0",
     "status": "处理中", "due": "2026-11-21",
     "root": "首次使用或炸制时冒烟并伴焦糊味，数量少但属安全风险，疑似发热管附近残留物或温控异常，待拆机确认。",
     "suggestions": ["抽取同批次样机复现冒烟场景并检查温控与发热管", "说明书与详情页补充首次使用前清洁与空烧说明", "客服对冒烟来访统一升级品质部"]},
    {"id": 102, "title": "加热类产品 · 不加热/加热慢", "cats": None, "tags": ["不加热"], "dept": "品质部", "priority": "P1",
     "status": "待确认", "due": "2026-11-24",
     "root": "电热水壶、电饭煲、电饼铛等出现不加热或加热慢，疑似发热盘/温控器一致性或装配问题，需按品类拆分复测。",
     "suggestions": ["按品类抽样检测发热盘功率与温控器动作温度", "售后对「用了不到一个月就不加热」建立快速换新通道", "汇总失效件批次反馈供应商"]},
    {"id": 103, "title": "挂烫机 · 不出蒸汽/蒸汽断续", "cats": ["挂烫机"], "tags": ["不出蒸汽"], "dept": "品质部", "priority": "P1",
     "status": "处理中", "due": "2026-11-24",
     "root": "喷嘴堵塞、蒸汽断断续续，9–10 月原声增多，疑似水路水垢或喷嘴孔径设计对水质敏感。",
     "suggestions": ["评估喷嘴孔径与防堵结构，增加除垢提醒", "说明书补充水质要求与除垢步骤", "对不出蒸汽的返修件做拆解统计"]},
    {"id": 104, "title": "加湿器 · 不出雾/雾量变小", "cats": ["加湿器"], "tags": ["不出雾"], "dept": "品质部", "priority": "P1",
     "status": "待确认", "due": "2026-11-18",
     "root": "雾量逐渐变小直至不出雾，疑似雾化片结垢或寿命衰减，也可能与水质有关。",
     "suggestions": ["对雾化片做寿命与结垢测试", "增加缺水/结垢提示与清洁提醒", "客服提供雾化片更换指引"]},
    {"id": 105, "title": "多品类 · App 配网失败/掉线", "cats": None, "tags": ["联网失败"], "dept": "研发", "priority": "P1",
     "status": "处理中", "due": "2026-11-26",
     "root": "吸尘器、电饭煲、空气炸锅等智能款出现配网失败、用两天就掉线，疑似配网流程或固件连接稳定性问题。",
     "suggestions": ["复现 2.4G/5G 混合网络下的配网流程并优化引导", "排查固件断线重连逻辑并推送 OTA", "App 内增加配网失败的分步排查"]},
    {"id": 106, "title": "多品类 · 客服不理人/态度差", "cats": None, "tags": ["不理人", "态度差", "推诿"], "dept": "客服中心", "priority": "P1",
     "status": "待验证", "due": "2026-11-23",
     "root": "退货、售后咨询留言多日无人回复，部分伴随态度差，9–10 月明显增多，疑似售后高峰期人力与响应时限不足。",
     "suggestions": ["设定留言/售后首次响应时限并纳入考核", "高峰期增加售后客服排班", "对超 24 小时未回复的会话自动升级主管"]},
    {"id": 107, "title": "多品类 · 赠品缺失/漏发", "cats": None, "tags": ["赠品缺失"], "dept": "电商运营", "priority": "P2",
     "status": "处理中", "due": "2026-12-01",
     "root": "直播间、下单页承诺的赠品未随单发出，部分答复为活动结束后统一补发，疑似赠品规则与仓储发货清单未同步。",
     "suggestions": ["活动赠品规则同步到仓储发货清单并做出库校验", "详情页写清赠品内容与发放时间", "缺赠品订单自动登记补发"]},
    {"id": 108, "title": "多品类 · 难清洗/清洁死角", "cats": None, "tags": ["难清洗"], "dept": "研发", "priority": "P2",
     "status": "已关闭", "due": "2026-11-30", "closed": "2026-11-20",
     "root": "刀头、边角等位置刷不到，用户反映清洗比做饭还累，属于结构设计带来的使用体验问题。",
     "suggestions": ["评估可拆洗刀头与圆角内腔设计", "附赠专用清洁刷并在说明书中给出清洁步骤", "详情页展示可拆洗结构"]},
    {"id": 109, "title": "多品类 · 发货慢/漏发配件", "cats": None, "tags": ["送货慢", "漏发"], "dept": "仓储物流", "priority": "P2",
     "status": "待确认", "due": "2026-12-01",
     "root": "承诺 48 小时发货但实际延迟，物流信息不更新，部分订单缺少配件，疑似大促期间出库与配件齐套校验不足。",
     "suggestions": ["大促前预打包并与快递约定揽收时效", "出库增加配件齐套扫码校验", "超时未发货订单主动通知并补偿"]},
]
GEN_LOG = {
    "待确认": [("11-17", "系统按原声标签聚合生成行动卡，等待责任部门确认")],
    "处理中": [("11-17", "系统按原声标签聚合生成行动卡"), ("11-18", "责任部门确认问题并开始处理（演示）")],
    "待验证": [("11-17", "系统按原声标签聚合生成行动卡"), ("11-18", "责任部门确认并处理（演示）"), ("11-19", "改进措施上线，进入效果验证（演示）")],
    "已关闭": [("11-17", "系统按原声标签聚合生成行动卡"), ("11-18", "责任部门确认并处理（演示）"), ("11-19", "提交改进措施，进入效果验证（演示）"), ("11-20", "效果验证完成，关闭行动卡（演示）")],
}

_cache: dict = {"key": None, "data": None, "at": 0.0}
_lock = threading.Lock()


def _fingerprint():
    row = db.session.execute(text(
        "SELECT (SELECT count(*) FROM dataset_info), (SELECT coalesce(max(id),0) FROM dataset_info), "
        "(SELECT count(*) FROM analysis_result), (SELECT coalesce(max(id),0) FROM analysis_result), "
        "(SELECT count(*) FROM action_card), (SELECT coalesce(max(extract(epoch from updated_at)),0) FROM action_card)"
    )).first()
    return tuple(float(x or 0) for x in row)


def _load_rows():
    rows = db.session.execute(text(
        "SELECT d.id, d.category_l3, d.platform, coalesce(d.complaint_time, d.created_at) AS t, d.customer_transcript, "
        "a.voc_type, a.sentiment, a.severity, coalesce(a.is_safety,false) OR coalesce(a.safety_rule_hit,false) AS safety, "
        "a.owner_dept, a.function_tag_l2, a.safety_rule_terms "
        "FROM dataset_info d LEFT JOIN analysis_result a ON a.dataset_info_id = d.id ORDER BY d.id"
    )).mappings().all()
    out = []
    for r in rows:
        out.append({
            "id": int(r["id"]), "cat": r["category_l3"], "platform": r["platform"], "t": r["t"],
            "text": r["customer_transcript"] or "", "voc_type": r["voc_type"], "sentiment": r["sentiment"],
            "severity": r["severity"], "safety": bool(r["safety"]), "dept": r["owner_dept"],
            "tags": list(r["function_tag_l2"] or []), "safety_terms": list(r["safety_rule_terms"] or []),
        })
    return out


def _load_cards():
    rows = db.session.execute(text(
        "SELECT id, title, issue_key, brand, category_l3, owner_dept, priority, risk_score, evidence_ids, "
        "root_cause_hypothesis, suggestions, status, due_date, baseline_count, created_at FROM action_card ORDER BY id"
    )).mappings().all()
    return [dict(r) for r in rows]


def _month(t):
    return t.strftime("%Y-%m") if t else None


def _monday(t):
    d = t.date()
    return d - timedelta(days=d.weekday())


def _match(rows, spec, evidence_ids=None):
    if spec.get("ids_from_card"):
        ids = set(int(x) for x in (evidence_ids or []))
        return [r for r in rows if r["id"] in ids]
    res = []
    for r in rows:
        if spec.get("cats") and r["cat"] not in spec["cats"]:
            continue
        if spec.get("safety"):
            if r["safety"]:
                res.append(r)
            continue
        tags = spec.get("tags") or []
        if tags and not any(t in r["tags"] for t in tags):
            continue
        res.append(r)
    return res


def _series(matched):
    mc = Counter(_month(r["t"]) for r in matched if r["t"])
    monthly = [{"month": m, "label": str(int(m[5:])) + " 月", "count": int(mc.get(m, 0))} for m in MONTHS]
    wc = Counter(_monday(r["t"]) for r in matched if r["t"])
    weeks = []
    if wc:
        cur, end = min(wc), max(wc)
        while cur <= end:
            weeks.append({"week": cur.isoformat(), "label": cur.strftime("%m/%d"), "count": int(wc.get(cur, 0))})
            cur += timedelta(days=7)
    return monthly, weeks


def _verification(matched, monthly):
    before = [r for r in matched if r["t"] and r["t"].date() < SPLIT]
    after = [r for r in matched if r["t"] and r["t"].date() >= SPLIT]
    b_avg = round(len(before) / 3, 1)
    a_avg = round(len(after) / 3, 1)
    change = round((a_avg - b_avg) * 100 / b_avg, 1) if b_avg else None
    stats = evaluate_before_after([{"week": m["month"] + "-01", "count": m["count"]} for m in monthly], split_date=SPLIT.isoformat())
    if not matched:
        verdict = "暂无同类原声"
    elif change is None:
        verdict = "前段无同类原声，后段 " + str(len(after)) + " 条"
    elif change <= -20:
        verdict = "后段月均下降 " + str(abs(change)) + "%"
    elif change >= 20:
        verdict = "后段月均上升 " + str(change) + "%"
    else:
        verdict = "前后基本持平（" + ("+" if change > 0 else "") + str(change) + "%）"
    return {
        "split": SPLIT.isoformat(),
        "before_label": "5–7 月", "after_label": "8–10 月",
        "before_count": len(before), "after_count": len(after),
        "before_monthly_avg": b_avg, "after_monthly_avg": a_avg,
        "change_pct": change,
        "p_value": round(stats["p_value"], 4) if stats.get("p_value") is not None else None,
        "significant": bool(stats.get("significant")),
        "verdict": verdict,
    }


def _samples(matched, n=3):
    freq = Counter(r["text"] for r in matched)
    picked, seen = [], set()
    for r in sorted(matched, key=lambda r: (-freq[r["text"]], r["id"])):
        if r["text"] in seen:
            continue
        seen.add(r["text"])
        picked.append(r)
        if len(picked) >= n:
            break
    return [{
        "id": r["id"], "text": r["text"], "platform": r["platform"], "category_l3": r["cat"],
        "time": r["t"].strftime("%Y-%m-%d %H:%M") if r["t"] else None,
        "same_text_count": freq[r["text"]], "safety_rule_terms": r["safety_terms"],
    } for r in picked]


def _due_fields(status, due):
    if not due:
        return {"due_date": None, "days_remaining": None, "overdue": False, "due_label": "未设截止日"}
    d = datetime.strptime(due, "%Y-%m-%d").date()
    if status == "已关闭":
        return {"due_date": due, "days_remaining": None, "overdue": False, "due_label": "已关闭"}
    delta = (d - AS_OF).days
    if delta < 0:
        return {"due_date": due, "days_remaining": delta, "overdue": True, "due_label": "超期 " + str(-delta) + " 天"}
    if delta == 0:
        return {"due_date": due, "days_remaining": 0, "overdue": False, "due_label": "今日到期"}
    return {"due_date": due, "days_remaining": delta, "overdue": False, "due_label": "剩 " + str(delta) + " 天"}


def _top(counter, n=3):
    return [{"label": k, "value": v} for k, v in counter.most_common(n) if k]


def _build():
    rows = _load_rows()
    cards_db = _load_cards()
    items = []
    details = {}

    def enrich(base, matched, demo):
        monthly, weeks = _series(matched)
        ver = _verification(matched, monthly)
        base.update({
            "negative_count": sum(1 for r in matched if r["sentiment"] == "负向"),
            "safety_count": sum(1 for r in matched if r["safety"]),
            "monthly": monthly,
            "top_categories": _top(Counter(r["cat"] for r in matched)),
            "top_platforms": _top(Counter(r["platform"] for r in matched)),
            "sla_days": SLA_DAYS.get(base["priority"]),
            "owner_role": demo["role"],
        })
        base.update(_due_fields(base["status"], demo.get("due")))
        closed = demo.get("closed")
        base["closed_date"] = closed
        base["handle_days"] = (datetime.strptime(closed, "%Y-%m-%d").date() - GEN_DATE).days if closed else None
        base["verification"] = ver
        details[base["id"]] = dict(base, weeks=weeks, samples=_samples(matched), evidence_ids=[r["id"] for r in matched],
                                   log=[{"date": a, "text": b} for a, b in demo.get("log", [])])

    for c in cards_db:
        cid = int(c["id"])
        cfg = STORED.get(cid, {"match": {"ids_from_card": True}, "match_desc": "行动卡证据原声", "role": ROLE.get(c["owner_dept"], "负责人"), "due": None, "log": []})
        matched = _match(rows, cfg["match"], c["evidence_ids"])
        sug = c["suggestions"] if isinstance(c["suggestions"], list) else []
        base = {
            "id": cid, "title": c["title"], "issue_key": c["issue_key"], "category_l3": c["category_l3"],
            "priority": c["priority"], "status": c["status"], "owner_dept": c["owner_dept"],
            "baseline_count": int(c["baseline_count"] or 0), "matched_count": len(matched),
            "risk_score": float(c["risk_score"]) if c["risk_score"] is not None else None,
            "root_cause_hypothesis": c["root_cause_hypothesis"], "suggestions": sug,
            "source": "stored", "source_label": "库内行动卡", "match_desc": cfg["match_desc"],
            "status_is_demo": False,
        }
        enrich(base, matched, cfg)
        items.append(base)

    for g in GENERATED:
        matched = _match(rows, {"cats": g["cats"], "tags": g["tags"]})
        n = len(matched)
        cats_desc = "、".join(g["cats"]) if g["cats"] else "全部品类"
        base = {
            "id": g["id"], "title": g["title"],
            "issue_key": (g["cats"][0] if g["cats"] else "多品类") + "|" + "|".join(g["tags"]),
            "category_l3": g["cats"][0] if g["cats"] else None,
            "priority": g["priority"], "status": g["status"], "owner_dept": g["dept"],
            "baseline_count": n, "matched_count": n,
            "risk_score": float(n + PRIORITY_WEIGHT[g["priority"]]),
            "root_cause_hypothesis": g["root"], "suggestions": g["suggestions"],
            "source": "generated", "source_label": "按标签生成",
            "match_desc": cats_desc + "中二级标签含「" + "」「".join(g["tags"]) + "」的原声",
            "status_is_demo": True,
        }
        demo = {"role": ROLE.get(g["dept"], "负责人"), "due": g["due"], "closed": g.get("closed"), "log": GEN_LOG[g["status"]]}
        enrich(base, matched, demo)
        items.append(base)

    order_p = {"P0": 0, "P1": 1, "P2": 2}
    items.sort(key=lambda x: (order_p.get(x["priority"], 9), -(x["risk_score"] or 0)))

    total = len(items)
    by_status = {s: sum(1 for x in items if x["status"] == s) for s in STATUSES}
    idx = {s: i for i, s in enumerate(STATUSES)}
    funnel = []
    for i, s in enumerate(STATUSES):
        reached = sum(1 for x in items if idx.get(x["status"], 0) >= i)
        funnel.append({"status": s, "current": by_status[s], "reached": reached, "rate": round(reached * 100 / total, 1) if total else 0})
    closed = [x for x in items if x["status"] == "已关闭"]
    dept_dist = []
    for d, n in Counter(x["owner_dept"] for x in items).most_common():
        sub = [x for x in items if x["owner_dept"] == d]
        dept_dist.append({"dept": d, "count": n, "baseline": sum(x["baseline_count"] for x in sub),
                          "closed": sum(1 for x in sub if x["status"] == "已关闭"),
                          "by_status": {s: sum(1 for x in sub if x["status"] == s) for s in STATUSES}})
    pri_dist = [{"priority": p, "count": sum(1 for x in items if x["priority"] == p),
                 "baseline": sum(x["baseline_count"] for x in items if x["priority"] == p)} for p in ("P0", "P1", "P2")]
    handle = [x["handle_days"] for x in closed if x["handle_days"] is not None]
    kpis = {
        "total": total,
        "stored": sum(1 for x in items if x["source"] == "stored"),
        "generated": sum(1 for x in items if x["source"] == "generated"),
        "by_status": by_status,
        "closed_rate": round(len(closed) * 100 / total, 1) if total else 0,
        "verified_or_closed": by_status["待验证"] + by_status["已关闭"],
        "avg_handle_days": round(sum(handle) / len(handle), 1) if handle else None,
        "closed_count": len(closed),
        "overdue": sum(1 for x in items if x["overdue"]),
        "due_today": sum(1 for x in items if x["days_remaining"] == 0),
        "baseline_total": sum(x["baseline_count"] for x in items),
        "p0_open": sum(1 for x in items if x["priority"] == "P0" and x["status"] != "已关闭"),
    }
    payload = {
        "as_of": AS_OF.isoformat(),
        "split": SPLIT.isoformat(),
        "data_total": len(rows),
        "kpis": kpis,
        "funnel": funnel,
        "dept_dist": dept_dist,
        "priority_dist": pri_dist,
        "items": items,
        "risk_formula": "风险分 = 基线原声数 + 优先级加权（P0 +1000，P1 +200，P2 +80）",
        "notes": {
            "real": "基线原声数、风险分、负向条数、月度走势、前后对比与代表性原声均由 " + str(len(rows)) + " 条演示原声实时计算。",
            "demo": "扩展行动卡的状态、负责人角色、截止日期/SLA、处理记录为演示设定；库内 3 张行动卡的状态取自数据库。演示统计日 " + AS_OF.isoformat() + "。",
        },
    }
    return payload, details


def _get():
    fp = _fingerprint()
    now = time.time()
    with _lock:
        if _cache["data"] is not None and _cache["key"] == fp and now - _cache["at"] < 300:
            return _cache["data"]
    data = _build()
    with _lock:
        _cache.update(key=fp, data=data, at=now)
    return data


@bp.get("")
@bp.get("/")
def center():
    payload, _ = _get()
    return jsonify(payload)


@bp.get("/<int:card_id>")
def center_detail(card_id: int):
    _, details = _get()
    d = details.get(card_id)
    if d is None:
        return jsonify({"error": "行动卡不存在"}), 404
    return jsonify(d)
