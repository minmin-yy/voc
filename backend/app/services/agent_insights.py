"""Agent tools that expose the pre-computed dashboard analysis (read-only).

问答页定位：数据导入后看板会自动生成分析，问答是对这些自动分析结果的讨论与追问。
因此这里直接复用看板的同一套计算（管理驾驶舱 / 咨询与购买阻力 / 行动卡），
让宽泛问题一次工具调用就能拿到口径一致的数字。
"""
from __future__ import annotations

from collections import Counter, defaultdict

from flask import current_app
from pydantic import ConfigDict, Field

VOC_LABELS = {"T1": "售前咨询", "T2": "物流与交付", "T3": "产品故障", "T4": "使用体验", "T5": "售后服务", "T6": "安全风险", "T7": "表扬与建议"}
DEPT_ROLE = {
    "品质部": "定位部件/批次与工艺根因，决定是否返工、召回或改设计",
    "研发": "评估设计与材料改进",
    "客服中心": "统一话术、优先回访、处理退换与安抚",
    "电商运营": "补充详情页/FAQ，调整卖点与营销话术，降低咨询与购买阻力",
    "品牌营销": "评估口碑与舆情风险，调整宣传口径",
    "仓储物流": "改进包装与配送，处理破损补发",
    "管理层": "看风险优先级、跨部门协同与闭环进度",
}


def _month(value):
    return value.strftime("%Y-%m") if value else None


def _rows():
    from ..routes.analytics import _query_rows
    return _query_rows()


def _cards():
    from ..models import ActionCard
    out = []
    for card in ActionCard.query.order_by(ActionCard.id).all():
        d = card.to_dict()
        out.append({k: d.get(k) for k in ("id", "title", "brand", "category_l3", "owner_dept", "priority", "status", "baseline_count", "risk_score", "root_cause_hypothesis", "suggestions", "due_date")})
    return out


def _top(counter, n=8):
    return [{"label": k, "count": v} for k, v in counter.most_common(n)]


def dashboard_overview(args):
    if current_app.config.get("AGENT_DEMO_MODE"):
        return {"error": "演示模式下无看板数据"}
    from ..routes.analytics import cockpit, presales_insights
    rows = _rows()
    cockpit_data = cockpit().get_json()["data"]
    latest = cockpit_data["month"]
    months = sorted({m for m in (_month(r["time"]) for r in rows) if m})
    window = months[-6:]

    safety = [r for r in rows if r.get("is_safety")]
    safety_events = [{
        "id": r["id"], "month": _month(r["time"]), "category_l3": r.get("category_l3"), "shop": r.get("shop_name"),
        "sku": r.get("sku"), "platform": r.get("platform"), "rule_terms": r.get("safety_rule_terms") or [],
        "text": (r.get("text") or "")[:60],
    } for r in safety]
    safety_groups = Counter((r.get("brand") or "未知品牌", r.get("category_l3") or "未分类") for r in safety)

    presales = presales_insights().get_json()["data"]
    presales_summary = {
        "consult_count": presales["consult_count"],
        "consult_share_percent": presales["consult_share"],
        "top_themes": presales["top_themes"][:8],
        "by_category": [{"category_l3": c["category_l3"], "count": c["count"], "top_themes": [{"theme": t["theme"], "count": t["count"]} for t in c["themes"][:3]]} for c in presales["categories"]],
    }

    brand_category = Counter((r.get("platform") or "未知渠道", r.get("category_l3") or "未分类") for r in rows)
    shop_counter = Counter(r.get("shop_name") or "未知店铺" for r in rows)
    dept_counter = Counter(d for r in rows for d in (r.get("owner_depts") or []))
    type_counter = Counter(VOC_LABELS.get(r.get("voc_type"), r.get("voc_type") or "未标注") for r in rows)
    current_type = Counter(VOC_LABELS.get(r.get("voc_type"), r.get("voc_type") or "未标注") for r in rows if _month(r["time"]) == latest)

    return {
        "scope": {
            "latest_month": latest,
            "note": f"“本月”= 数据中最新月份 {latest}；看板统计窗口为最近 6 个月 {window[0] if window else ''}~{window[-1] if window else ''}，共 {len(rows)} 条原声。安全事件由规则词表（漏电/起火/烫伤/爆炸/麻手/带电等）一票判定，独立于模型。",
        },
        "kpis": {
            "本月原声数": cockpit_data["kpis"]["monthVolume"],
            "本月原声环比%": cockpit_data["kpis"]["monthVolumeMom"],
            "本月负向占比%": cockpit_data["kpis"]["negativeShare"],
            "安全事件_6个月合计": cockpit_data["kpis"]["safetyCountAll"],
            "安全事件_本月": sum(1 for r in safety if _month(r["time"]) == latest),
            "安全事件_本月占本月原声%": round(sum(1 for r in safety if _month(r["time"]) == latest) * 100 / cockpit_data["kpis"]["monthVolume"], 2) if cockpit_data["kpis"]["monthVolume"] else 0,
            "安全事件_6个月占全部原声%": round(len(safety) * 100 / len(rows), 2) if rows else 0,
            "行动卡总数": cockpit_data["kpis"]["actionTotal"],
            "行动卡已关闭": cockpit_data["kpis"]["actionClosed"],
            "行动卡关闭率%": cockpit_data["kpis"]["actionCloseRate"],
        },
        "safety": {
            "total_6_months": len(safety),
            "by_month": dict(sorted(Counter(_month(r["time"]) for r in safety).items())),
            "by_category": [{"category_l3": c, "count": n} for (b, c), n in safety_groups.most_common()],
            "by_channel": dict(Counter(r.get("platform") or "未知" for r in safety).most_common()),
            "dashboard_alerts(看板P0预警口径, 按品类+部件+品牌聚合, 6个月)": cockpit_data["alerts"],
            "main_issue_summary": "；".join(f"{a['brand']}·{a['category_l3']}·{a['part']}{a['issue']} {a['count']} 条" for a in cockpit_data["alerts"]),
            "events": safety_events,
        },
        "top_risks(风险分=数量×严重度×(1+增速), 安全置顶, 6个月)": cockpit_data["topRisks"],
        "voc_type_6_months": dict(type_counter.most_common()),
        "voc_type_latest_month": dict(current_type.most_common()),
        "type_trend_by_month": cockpit_data["typeTrend"],
        "presales_consult(咨询与购买阻力)": presales_summary,
        "brand": "小熊电器（单品牌，多渠道多店铺）",
        "volume_by_channel_category": [{"channel": b, "category_l3": c, "count": n} for (b, c), n in brand_category.most_common(40)],
        "volume_by_shop": [{"shop": k, "count": v} for k, v in shop_counter.most_common()],
        "volume_by_category": [{"category_l3": k, "count": v} for k, v in Counter(r.get("category_l3") or "未分类" for r in rows).most_common()],
        "owner_dept_routing(一条原声可拆给多个部门)": dict(dept_counter.most_common()),
        "action_cards": _cards(),
    }


def topic_analysis(args):
    if current_app.config.get("AGENT_DEMO_MODE"):
        return {"error": "演示模式下无看板数据"}
    rows = _rows()
    keywords = [k for k in (args.keywords or []) if k]

    def match(r):
        if args.category_l3 and r.get("category_l3") != args.category_l3:
            return False
        if args.brand and args.brand not in (r.get("brand") or ""):
            return False
        if args.month and _month(r["time"]) != args.month:
            return False
        if args.safety_only and not r.get("is_safety"):
            return False
        if keywords:
            hay = " ".join([r.get("text") or ""] + list(r.get("function_tag_l2") or []) + list(r.get("keyword_cluster") or []) + list(r.get("part_name") or []))
            if not any(k in hay for k in keywords):
                return False
        return True

    hit = [r for r in rows if match(r)]
    text_hits = [r for r in hit if keywords and any(k in (r.get("text") or "") for k in keywords)]
    if not hit:
        return {"total": 0, "note": "没有匹配记录，可放宽品类/品牌/关键词（关键词为任一匹配，例如 涂层、掉漆、脱落）"}

    dept = defaultdict(lambda: {"count": 0, "voc_types": Counter(), "tags": Counter()})
    for r in hit:
        for ins in r.get("insights") or []:
            d = ins.get("owner_dept") or "待分派"
            dept[d]["count"] += 1
            dept[d]["voc_types"][VOC_LABELS.get(ins.get("voc_type"), ins.get("voc_type"))] += 1
            for t in ins.get("function_tag_l2") or []:
                dept[d]["tags"][t] += 1
        if not r.get("insights"):
            for d in r.get("owner_depts") or []:
                dept[d]["count"] += 1
    by_dept = [{"dept": d, "mentions": v["count"], "role": DEPT_ROLE.get(d, ""), "voc_types": dict(v["voc_types"]), "top_tags": _top(v["tags"], 5)} for d, v in sorted(dept.items(), key=lambda kv: -kv[1]["count"])]

    from ..routes.analytics import cockpit
    alerts = [a for a in cockpit().get_json()["data"]["alerts"] if (not args.category_l3 or a["category_l3"] == args.category_l3) and (not args.brand or args.brand in (a["brand"] or ""))]
    barriers = Counter(b for r in hit for b in (r.get("purchase_barrier") or []))
    cards = [c for c in _cards() if (not args.category_l3 or c["category_l3"] == args.category_l3) and (not args.brand or args.brand in (c["brand"] or ""))]
    samples = sorted(hit, key=lambda r: (-(r.get("severity") or 0), -(r["time"].timestamp() if r.get("time") else 0)))[:args.sample_size]

    return {
        "filters": {"category_l3": args.category_l3, "brand": args.brand, "keywords": keywords, "month": args.month, "safety_only": args.safety_only},
        "total": len(hit),
        "share_of_all_percent": round(len(hit) * 100 / len(rows), 2),
        "match_breakdown": ({"原文直接包含关键词": len(text_hits), "仅问题标签/部件匹配(原文用了同义说法)": len(hit) - len(text_hits), "说明": "两种口径都要告诉用户；看板P0预警按 品类+部件 聚合，见 get_dashboard_overview.safety"} if keywords else None),
        "by_part_combo(按第一部件, 与看板口径一致)": _top(Counter(((r.get("part_name") or ["未标明部件"])[0]) for r in hit)),
        "by_month": dict(sorted(Counter(_month(r["time"]) for r in hit).items())),
        "by_shop": _top(Counter(r.get("shop_name") or "未知店铺" for r in hit)),
        "by_category": _top(Counter(r.get("category_l3") or "未分类" for r in hit)),
        "by_sku": _top(Counter(r.get("sku") or "未知" for r in hit), 6),
        "by_platform": _top(Counter(r.get("platform") or "未知" for r in hit)),
        "by_voc_type": _top(Counter(VOC_LABELS.get(r.get("voc_type"), r.get("voc_type") or "未标注") for r in hit)),
        "by_part": _top(Counter(p for r in hit for p in (r.get("part_name") or []))),
        "by_issue_tag": _top(Counter(t for r in hit for t in (r.get("function_tag_l2") or []))),
        "by_appeal": _top(Counter(r.get("appeal_intent") or "未标注" for r in hit)),
        "negative_count": sum(1 for r in hit if r.get("sentiment") == "负向" or r.get("evaluation_level") == "差评"),
        "safety_count": sum(1 for r in hit if r.get("is_safety")),
        "purchase_barriers": _top(barriers),
        "by_department(按原声拆分后的部门观点)": by_dept,
        "dashboard_p0_alerts(看板P0预警口径，回答安全问题时先给这个数，再说明主题检索口径差异)": alerts,
        "related_action_cards": cards,
        "samples": [{"id": r["id"], "month": _month(r["time"]), "shop": r.get("shop_name"), "sku": r.get("sku"), "platform": r.get("platform"), "text": (r.get("text") or "")[:120]} for r in samples],
    }


def _schemas():
    from .agent_tools import Arguments

    class Overview(Arguments):
        pass

    class Topic(Arguments):
        model_config = ConfigDict(extra="forbid", strict=False)
        category_l3: str | None = Field(default=None, max_length=50, description="三级品类，如 电饭煲、电热水壶、空气炸锅、破壁机、加湿器、吸尘器")
        brand: str | None = Field(default=None, max_length=50, description="品牌（当前数据仅小熊电器，一般无需填写）")
        keywords: list[str] | None = Field(default=None, max_length=10, description="任一匹配原文/标签/部件，如 [\"涂层\",\"掉漆\",\"脱落\"]")
        month: str | None = Field(default=None, description="YYYY-MM，留空为全部 6 个月")
        safety_only: bool = False
        sample_size: int = Field(default=6, ge=1, le=20)

    return Overview, Topic
