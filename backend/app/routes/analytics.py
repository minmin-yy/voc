"""Read-only analytics APIs consumed by the complaint-analysis dashboard."""
from __future__ import annotations

from collections import Counter, defaultdict
from datetime import datetime
from decimal import Decimal
from uuid import uuid4

from flask import Blueprint, jsonify, request
from sqlalchemy import func

from ..models import AnalysisResult, DatasetInfo
from ..schemas.complaint_analysis import FUNCTION_TAGS, PART_TO_CATEGORY

bp = Blueprint("analytics", __name__, url_prefix="/api/v1")

DIMENSION_TITLES = {
    "production": "生产环节分析",
    "parts": "产品部件分析",
    "function": "功能分析",
    "customer": "客户画像",
    "lifecycle": "生命周期分析",
    "orders": "订单交易分析",
    "semantic": "语义内容分析",
    "brand": "渠道与营销分析",
}

FUNCTION_LABELS = {
    "C1": "功能缺陷", "C2": "性能不达标", "C3": "质量故障",
    "C4": "安全隐患", "C5": "外观做工", "C6": "使用体验",
    "C7": "售后服务", "C8": "物流包装", "C9": "虚假宣传",
    "C10": "咨询建议",
}

SOURCE_TYPES = {
    "京东": ["商品评价", "客服聊天记录", "退货原因", "售后工单", "问大家"],
    "淘宝": ["商品评价", "客服聊天记录", "退货原因", "售后工单", "问大家"],
    "天猫": ["商品评价", "客服聊天记录", "退货原因", "售后工单", "问大家"],
    "小红书": ["种草笔记", "评论", "私信客服"],
    "企业客服电话": ["通话录音", "通话记录", "工单登记"],
}


TOUCHPOINT_LABELS = {"S1": "客服对话", "S2": "商品评价", "S3": "退货/售后", "S4": "咨询/问大家", "S5": "物流反馈"}


def _meta(endpoint: str, query: dict | None = None) -> dict:
    return {
        "contractVersion": "1.0.0",
        "endpoint": endpoint,
        "method": "GET",
        "contentType": "application/json",
        "generatedAt": datetime.now().astimezone().isoformat(timespec="seconds"),
        "requestId": f"req_{uuid4().hex[:12]}",
        "query": query or {},
    }


def _response(endpoint: str, data: dict, query: dict | None = None):
    return jsonify({"meta": _meta(endpoint, query), "data": data})


def _month_key(value) -> str | None:
    if value is None:
        return None
    return value.strftime("%Y-%m")


def _month_shift(month: str, delta: int) -> str:
    year, number = map(int, month.split("-"))
    index = year * 12 + number - 1 + delta
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def _query_rows():
    """Return one flattened record per dataset row (latest analysis result wins)."""
    analysis = (
        AnalysisResult.query
        .order_by(AnalysisResult.dataset_info_id, AnalysisResult.id.desc())
        .all()
    )
    latest = {}
    for item in analysis:
        latest.setdefault(item.dataset_info_id, item)
    rows = []
    for item in DatasetInfo.query.order_by(DatasetInfo.id).all():
        analyzed = latest.get(item.id)
        rows.append({
            "id": item.id,
            "text": item.customer_transcript,
            "time": item.complaint_time or item.created_at,
            "touchpoint": item.touchpoint,
            "touchpoint_label": TOUCHPOINT_LABELS.get(item.touchpoint, item.touchpoint),
            "source_form": item.source_form,
            "category_l1": item.category_l1,
            "category_l2": item.category_l2,
            "category_l3": item.category_l3,
            "sku": item.sku,
            "region": item.region,
            "province": item.province,
            "city_tier": item.city_tier,
            "gender": item.gender,
            "age": item.age,
            "use_scene": item.use_scene,
            "user_type": item.user_type,
            "member_level": item.member_level,
            "price_band": item.price_band,
            "paid_amount": item.paid_amount,
            "original_amount": item.original_amount,
            "platform": item.platform,
            "promo_type": item.promo_type,
            "warranty_status": item.warranty_status,
            "is_gift": item.is_gift,
            "duration_to_complaint": item.duration_to_complaint,
            "product_season": item.product_season,
            "complaint_season": item.complaint_season,
            "lifecycle_stage": item.lifecycle_stage,
            "function_tag_l1": analyzed.function_tag_l1 if analyzed else None,
            "function_tag_l2": analyzed.function_tag_l2 or [] if analyzed else [],
            "production_stage": analyzed.production_stage if analyzed else None,
            "production_substage": analyzed.production_substage if analyzed else None,
            "part_category": analyzed.part_category or [] if analyzed else [],
            "part_name": analyzed.part_name or [] if analyzed else [],
            "evaluation_level": analyzed.evaluation_level if analyzed else None,
            "emotion_dimension": analyzed.emotion_dimension if analyzed else None,
            "problem_nature": analyzed.problem_nature if analyzed else None,
            "keyword_cluster": analyzed.keyword_cluster or [] if analyzed else [],
            "appeal_intent": analyzed.appeal_intent if analyzed else None,
            "qa_answers": item.qa_answers or [],
            "source_product_id": item.source_product_id,
            "brand": getattr(item, "brand", None),
            "shop_name": getattr(item, "shop_name", None),
            "item_title": getattr(item, "item_title", None),
            "source_voc_type": getattr(item, "source_voc_type", None),
            "source_sentiment": getattr(item, "source_sentiment", None),
            "voc_type": getattr(analyzed, "voc_type", None) if analyzed else None,
            "sentiment": getattr(analyzed, "sentiment", None) if analyzed else None,
            "severity": getattr(analyzed, "severity", None) if analyzed else None,
            "is_safety": bool(getattr(analyzed, "is_safety", False)) if analyzed else False,
            "safety_rule_hit": bool(getattr(analyzed, "safety_rule_hit", False)) if analyzed else False,
            "safety_rule_terms": getattr(analyzed, "safety_rule_terms", None) or [] if analyzed else [],
            "owner_dept": getattr(analyzed, "owner_dept", None) if analyzed else None,
            "owner_depts": getattr(analyzed, "owner_depts", None) or ([getattr(analyzed, "owner_dept", None)] if analyzed and getattr(analyzed, "owner_dept", None) else []) if analyzed else [],
            "insights": getattr(analyzed, "insights", None) or [] if analyzed else [],
            "purchase_barrier": getattr(analyzed, "purchase_barrier", None) or [] if analyzed else [],
        })
    return rows


def _filtered_rows(rows, months: int = 6, end_month: str | None = None):
    available = sorted({_month_key(row["time"]) for row in rows if row["time"]})
    end = end_month if end_month in available else (available[-1] if available else datetime.now().strftime("%Y-%m"))
    start = _month_shift(end, -(months - 1))
    return [row for row in rows if (key := _month_key(row["time"])) and start <= key <= end], end


def _top(rows, field: str, limit: int = 6) -> list[tuple[str, int]]:
    counter = Counter()
    for row in rows:
        value = row.get(field)
        values = value if isinstance(value, list) else [value]
        for entry in values:
            if entry is not None and str(entry).strip():
                counter[str(entry)] += 1
    return counter.most_common(limit)


def _shares(items: list[tuple[str, int]]) -> list[int]:
    total = sum(count for _, count in items)
    return [round(count * 100 / total) if total else 0 for _, count in items]


def _complaint(row: dict) -> dict:
    profile = row.get("use_scene") or row.get("user_type") or row.get("region") or "未分类用户"
    return {
        "id": row["id"],
        "source": row.get("platform") or row.get("touchpoint") or "未知来源",
        "text": row.get("text") or "",
        "time": row["time"].isoformat(sep=" ", timespec="minutes") if row.get("time") else None,
        "profile": profile,
        "qa_answers": row.get("qa_answers") or [],
        "voc_type": row.get("voc_type"),
        "is_safety": bool(row.get("is_safety")),
        "safety_rule_hit": bool(row.get("safety_rule_hit") or row.get("is_safety")),
        "safety_rule_terms": row.get("safety_rule_terms") or [],
        "severity": row.get("severity"),
        "brand": row.get("brand"),
        "part_name": row.get("part_name") or [],
        "owner_dept": row.get("owner_dept"),
        "owner_depts": row.get("owner_depts") or ([row.get("owner_dept")] if row.get("owner_dept") else []),
        "insights": row.get("insights") or [],
        "function_tag_l2": row.get("function_tag_l2") or [],
        "item_title": row.get("item_title"),
    }


def _leaf(label: str, rows: list[dict], meta: str | None = None) -> dict:
    node = {"label": label, "complaints": [_complaint(row) for row in rows]}
    if meta:
        node["meta"] = meta
    return node


def _group(rows: list[dict], field: str) -> dict[str, list[dict]]:
    result = defaultdict(list)
    for row in rows:
        value = row.get(field)
        values = value if isinstance(value, list) else [value]
        for entry in values:
            if entry is not None and str(entry).strip():
                result[str(entry)].append(row)
    return result


def _sectioned_tree(rows: list[dict], sections: list[tuple[str, str]]) -> list[dict]:
    tree = []
    for label, field in sections:
        groups = _group(rows, field)
        children = [_leaf(value, grouped) for value, grouped in sorted(groups.items(), key=lambda item: (-len(item[1]), item[0]))]
        tree.append({"label": label, "children": children})
    return tree


def _category_tree(rows: list[dict]) -> list[dict]:
    level1 = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for row in rows:
        level1[row.get("category_l1") or "未分类"][row.get("category_l2") or "未分类"][row.get("category_l3") or "未分类"].append(row)
    tree = []
    for l1, l2s in sorted(level1.items()):
        l2_nodes = []
        for l2, l3s in sorted(l2s.items()):
            leaves = []
            for l3, grouped in sorted(l3s.items()):
                skus = sorted({row.get("sku") for row in grouped if row.get("sku")})
                meta = "SKU: " + "、".join(skus[:5]) if skus else None
                leaves.append(_leaf(l3, grouped, meta))
            l2_nodes.append({"label": l2, "children": leaves})
        tree.append({"label": l1, "children": l2_nodes})
    return tree


def _dimension_tree(dimension: str, rows: list[dict]) -> list[dict]:
    if dimension == "category":
        return _category_tree(rows)
    if dimension == "production":
        stages = _group(rows, "production_stage")
        return [{"label": stage, "children": [_leaf(name, values) for name, values in sorted(_group(grouped, "production_substage").items())]} for stage, grouped in sorted(stages.items())]
    if dimension == "parts":
        categories = _group(rows, "part_category")
        result = []
        for category, grouped in sorted(categories.items()):
            names = defaultdict(list)
            for row in grouped:
                for name in row.get("part_name", []):
                    if PART_TO_CATEGORY.get(name) == category:
                        names[name].append(row)
            result.append({"label": category, "children": [_leaf(name, values) for name, values in sorted(names.items())]})
        return result
    if dimension == "function":
        codes = _group(rows, "function_tag_l1")
        return [{"label": FUNCTION_LABELS.get(code, code), "meta": code, "children": [_leaf(name, values) for name, values in sorted(_group(grouped, "function_tag_l2").items())]} for code, grouped in sorted(codes.items())]
    if dimension == "customer":
        return _sectioned_tree(rows, [("大区", "region"), ("省份", "province"), ("城市线级", "city_tier"), ("性别", "gender"), ("年龄", "age"), ("使用场景", "use_scene"), ("用户类型", "user_type"), ("会员等级", "member_level")])
    if dimension == "lifecycle":
        return [_leaf(value, grouped) for value, grouped in sorted(_group(rows, "lifecycle_stage").items())]
    if dimension == "orders":
        normalized = []
        for row in rows:
            copy = dict(row)
            copy["is_gift_label"] = "是" if row.get("is_gift") is True else "否" if row.get("is_gift") is False else None
            copy["complaint_month"] = _month_key(row.get("time"))
            copy["paid_amount_label"] = str(row["paid_amount"]) if isinstance(row.get("paid_amount"), Decimal) else row.get("paid_amount")
            copy["original_amount_label"] = str(row["original_amount"]) if isinstance(row.get("original_amount"), Decimal) else row.get("original_amount")
            normalized.append(copy)
        return _sectioned_tree(normalized, [("购买价格带", "price_band"), ("实付金额", "paid_amount_label"), ("原价金额", "original_amount_label"), ("购买平台", "platform"), ("促销类型", "promo_type"), ("在保状态", "warranty_status"), ("是否赠品", "is_gift_label"), ("投诉月份", "complaint_month"), ("购买到投诉时长", "duration_to_complaint"), ("产品季节性", "product_season"), ("投诉季节", "complaint_season")])
    if dimension == "semantic":
        return _sectioned_tree(rows, [("评价等级", "evaluation_level"), ("情绪维度", "emotion_dimension"), ("问题性质", "problem_nature"), ("高频关键词簇", "keyword_cluster"), ("诉求意图", "appeal_intent")])
    if dimension == "brand":
        normalized = []
        for row in rows:
            copy = dict(row)
            copy["is_gift_label"] = "是" if row.get("is_gift") is True else "否" if row.get("is_gift") is False else None
            normalized.append(copy)
        return _sectioned_tree(normalized, [("购买平台", "platform"), ("触点渠道", "touchpoint_label"), ("促销类型", "promo_type"), ("是否赠品", "is_gift_label")])
    return []


def _dimension_fields(dimension: str) -> list[str]:
    return {
        "production": ["production_stage", "production_substage"],
        "parts": ["part_category", "part_name"],
        "function": ["function_tag_l1", "function_tag_l2"],
        "customer": ["region", "province", "city_tier", "gender", "age", "use_scene", "user_type", "member_level"],
        "lifecycle": ["lifecycle_stage"],
        "orders": ["price_band", "platform", "promo_type", "warranty_status", "duration_to_complaint", "product_season", "complaint_season"],
        "semantic": ["evaluation_level", "emotion_dimension", "problem_nature", "keyword_cluster", "appeal_intent"],
        "brand": ["platform", "touchpoint_label", "promo_type"],
    }.get(dimension, [])


@bp.get("/dashboard/home")
def home_dashboard():
    rows = _query_rows()
    month_counts = Counter(_month_key(row["time"]) for row in rows if row["time"])
    available = sorted(month_counts)
    end = request.args.get("month")
    if end not in available:
        end = available[-1] if available else datetime.now().strftime("%Y-%m")
    series_months = [_month_shift(end, offset) for offset in range(-11, 1)]
    months = {}
    for month in series_months:
        selected = [row for row in rows if _month_key(row["time"]) == month]
        def values(field):
            items = _top(selected, field, 5)
            return [name for name, _ in items], [count for _, count in items]
        category_labels, category = values("category_l2")
        production_labels, production = values("production_stage")
        profile_labels, profile = values("use_scene")
        platform_labels, platform = values("platform")
        months[month] = {
            "total": len(selected), "previous": month_counts.get(_month_shift(month, -1), 0),
            "category": category, "categoryLabels": category_labels,
            "production": production, "productionLabels": production_labels,
            "profile": profile, "profileLabels": profile_labels,
            "platform": platform, "platformLabels": platform_labels,
        }
    return _response("/api/v1/dashboard/home", {"months": months, "monthSeries": {month: month_counts.get(month, 0) for month in series_months}}, {"month": end})


@bp.get("/analysis/category/dashboard")
def category_dashboard():
    rows = _query_rows()
    filtered, end = _filtered_rows(rows, 6, request.args.get("endMonth"))
    month_series = Counter(_month_key(row["time"]) for row in rows if row["time"])
    products = _top(filtered, "category_l3", 10)
    previous_rows, _ = _filtered_rows(rows, 6, _month_shift(end, -1))
    previous = dict(_top(previous_rows, "category_l3", 1000))
    top_products = []
    for name, count in products:
        old = previous.get(name, 0)
        trend = ((count - old) * 100 / old) if old else (100.0 if count else 0.0)
        top_products.append({"name": name, "count": count, "trend": f"{trend:+.1f}%", "down": trend < 0})
    series_keys = [_month_shift(end, offset) for offset in range(-11, 1)]
    level1 = _top(filtered, "category_l1", 8)
    level2 = _top(filtered, "category_l2", 10)
    six_keys = [_month_shift(end, offset) for offset in range(-5, 1)]
    negative_series = {}
    safety_series = {}
    for key in series_keys:
        month_rows = [row for row in rows if _month_key(row["time"]) == key]
        negative_series[key] = sum(1 for row in month_rows if row.get("sentiment") == "负向" or row.get("evaluation_level") == "差评")
        safety_series[key] = sum(1 for row in month_rows if row.get("is_safety"))
    six_values = [month_series.get(key, 0) for key in six_keys]
    prev_month = six_values[-2] if len(six_values) >= 2 else 0
    last_month = six_values[-1] if six_values else 0
    mom = ((last_month - prev_month) * 100 / prev_month) if prev_month else (100.0 if last_month else 0.0)
    total = sum(six_values)
    top10_count = sum(item["count"] for item in top_products)
    # 摘要：高风险 / 增长最快 / 改善最明显
    current_counts = dict(_top(filtered, "category_l3", 1000))
    risk_names = []
    for name, count in _top(filtered, "category_l3", 5):
        safety_c = sum(1 for row in filtered if row.get("category_l3") == name and row.get("is_safety"))
        risk_names.append((name, count, safety_c))
    high_risk = "、".join(name for name, _, _ in risk_names[:3]) or "暂无"
    high_risk_count = sum(count for _, count, _ in risk_names[:3])
    growth = []
    improve = []
    for name, count in current_counts.items():
        old = previous.get(name, 0)
        delta = count - old
        if old:
            growth.append((name, (delta * 100 / old), count))
        if delta < 0:
            improve.append((name, (delta * 100 / old) if old else 0, count))
    growth.sort(key=lambda item: -item[1])
    improve.sort(key=lambda item: item[1])
    fastest = f"{growth[0][0]}环比{growth[0][1]:+.1f}%，共 {growth[0][2]} 条。" if growth else "本窗口暂无明显增长品类。"
    improved = f"{improve[0][0]}客诉环比{improve[0][1]:.1f}%。" if improve else "本窗口暂无明显下降品类。"
    high_risk_text = f"{high_risk}合计 {high_risk_count} 条，占全部原声 {high_risk_count * 100 / total:.1f}%。" if total else "暂无数据。"
    return _response("/api/v1/analysis/category/dashboard", {
        "monthSeries": {key: month_series.get(key, 0) for key in series_keys},
        "negativeSeries": negative_series,
        "safetySeries": safety_series,
        "topProducts": top_products,
        "level1": [{"name": name, "count": count} for name, count in level1],
        "level2": [{"name": name, "count": count} for name, count in level2],
        "momChange": f"{int(six_keys[-1].split('-')[1])} 月较 {int(six_keys[-2].split('-')[1]) if len(six_keys)>1 else '-'} 月{'下降' if mom<0 else '上升'} {abs(mom):.1f}%",
        "top10Share": f"TOP10 占总量 {top10_count * 100 / total:.1f}%" if total else "暂无数据",
        "summary": {
            "highRisk": high_risk_text,
            "fastestGrowth": fastest,
            "improved": improved,
        },
    }, {"endMonth": end, "months": 6})


@bp.get("/analysis/<dimension>/dashboard")
def dimension_dashboard(dimension: str):
    if dimension not in DIMENSION_TITLES:
        return jsonify({"error": "未知分析维度"}), 404
    rows = _query_rows()
    filtered, end = _filtered_rows(rows, 6, request.args.get("endMonth"))
    fields = _dimension_fields(dimension)
    primary = fields[0]
    secondary_items = _top(filtered, primary, 6)
    tag_counter = Counter()
    for field in fields[1:] or fields:
        tag_counter.update(dict(_top(filtered, field, 1000)))
    tags = [name for name, _ in tag_counter.most_common(10)]
    overall = len(filtered)
    dimension_total = sum(1 for row in filtered if any(row.get(field) for field in fields))
    series_keys = [_month_shift(end, offset) for offset in range(-11, 1)]
    dimension_months = Counter(
        _month_key(row["time"])
        for row in rows
        if row["time"] and any(row.get(field) for field in fields)
    )
    return _response(f"/api/v1/analysis/{dimension}/dashboard", {
        "title": DIMENSION_TITLES[dimension],
        "secondary": [name for name, _ in secondary_items],
        "shares": _shares(secondary_items),
        "tags": tags,
        "topTags": [{"name": name, "count": count} for name, count in tag_counter.most_common(10)],
        "factor": dimension_total / overall if overall else 0,
        "monthSeries": {key: dimension_months.get(key, 0) for key in series_keys},
        "summary": {"total": dimension_total, "peakSecondary": secondary_items[0][0] if secondary_items else "暂无数据", "riskTagCount": min(3, len(tags))},
    }, {"endMonth": end, "months": 6})


@bp.get("/analysis/<dimension>/complaints")
def dimension_complaints(dimension: str):
    if dimension not in {*DIMENSION_TITLES, "category"}:
        return jsonify({"error": "未知分析维度"}), 404
    try:
        months = max(1, min(24, int(request.args.get("months", 6))))
    except (TypeError, ValueError):
        return jsonify({"error": "months 必须是 1 到 24 的整数"}), 400
    rows = _query_rows()
    filtered, end = _filtered_rows(rows, months, request.args.get("endMonth"))
    return _response(f"/api/v1/analysis/{dimension}/complaints", {"dimension": dimension, "tree": _dimension_tree(dimension, filtered)}, {"endMonth": end, "months": request.args.get("months", 6)})


@bp.get("/qa/questions")
def qa_questions():
    """返回问大家（S4）真实问答数据：问题、商品、品类、来源、回答列表。"""
    rows = _query_rows()
    items = []
    for row in rows:
        if row.get("touchpoint") != "S4":
            continue
        answers = row.get("qa_answers") or []
        items.append({
            "id": row["id"],
            "question": row.get("text") or "",
            "source_product_id": row.get("source_product_id"),
            "category_l1": row.get("category_l1"),
            "category_l2": row.get("category_l2"),
            "category_l3": row.get("category_l3"),
            "sku": row.get("sku"),
            "platform": row.get("platform"),
            "answer_count": len(answers),
            "answers": answers,
        })
    return _response("/api/v1/qa/questions", {"items": items, "total": len(items)})



@bp.get("/dashboard/cockpit")
def cockpit():
    """管理驾驶舱：安全预警、KPI、风险 TOP5，全部来自真实数据。"""
    from ..models import ActionCard

    rows = _query_rows()
    month_counts = Counter(_month_key(row["time"]) for row in rows if row["time"])
    available = sorted(month_counts)
    end = request.args.get("month")
    if end not in available:
        end = available[-1] if available else datetime.now().strftime("%Y-%m")
    prev = _month_shift(end, -1)
    current = [row for row in rows if _month_key(row["time"]) == end]
    previous = [row for row in rows if _month_key(row["time"]) == prev]
    current_n = len(current)
    prev_n = len(previous)
    mom = ((current_n - prev_n) * 100 / prev_n) if prev_n else (100.0 if current_n else 0.0)
    negative = sum(1 for row in current if row.get("sentiment") == "负向" or row.get("evaluation_level") == "差评")
    safety_all = [row for row in rows if row.get("is_safety")]
    safety_current = [row for row in current if row.get("is_safety")]
    cards = ActionCard.query.all()
    closed = [c for c in cards if c.status == "已关闭"]
    close_rate = (len(closed) * 100 / len(cards)) if cards else None

    # 安全预警：按 品类+问题 聚合
    alerts = []
    groups = defaultdict(list)
    for row in safety_all:
        key = (row.get("category_l3") or "未分类", (row.get("part_name") or ["安全部件"])[0], row.get("brand") or "小熊电器")
        groups[key].append(row)
    for (cat, part, brand), grouped in sorted(groups.items(), key=lambda item: -len(item[1])):
        sample = next((row["text"] for row in grouped if row.get("text")), "")
        issue = "漏电" if any("漏电" in (r.get("text") or "") or "麻手" in (r.get("text") or "") for r in grouped) else (
            "烫伤" if any("烫" in (r.get("text") or "") for r in grouped) else "安全风险"
        )
        alerts.append({
            "category_l3": cat,
            "part": part,
            "issue": issue,
            "brand": brand,
            "count": len(grouped),
            "sample": sample[:80],
            "evidence_ids": [row["id"] for row in grouped[:12]],
        })

    # 风险 TOP5：数量 × 严重度 × (1+增速)，安全置顶
    issue_groups = defaultdict(list)
    for row in rows:
        part = (row.get("part_name") or [None])[0] or "未标明部件"
        tag = (row.get("function_tag_l2") or [row.get("function_tag_l1") or "未分类"])[0]
        key = (row.get("category_l3") or "未分类", part, tag)
        issue_groups[key].append(row)
    scored = []
    for (cat, part, tag), grouped in issue_groups.items():
        count = len(grouped)
        sev = sum(int(row.get("severity") or (4 if row.get("is_safety") else 2)) for row in grouped) / count
        now = sum(1 for row in grouped if _month_key(row["time"]) == end)
        before = sum(1 for row in grouped if _month_key(row["time"]) == prev)
        growth = ((now - before) / before) if before else (1.0 if now else 0.0)
        safety = any(row.get("is_safety") for row in grouped)
        score = count * sev * (1 + max(growth, 0))
        if safety:
            score += 1000
        scored.append({
            "category_l3": cat,
            "part": part,
            "issue": tag,
            "count": count,
            "mom": f"{growth*100:+.1f}%",
            "risk_score": round(score, 1),
            "owner_dept": grouped[0].get("owner_dept") or ("品质部" if safety else "待分派"),
            "is_safety": safety,
            "brand": next((row.get("brand") for row in grouped if row.get("brand")), None),
        })
    scored.sort(key=lambda item: (-item["is_safety"], -item["risk_score"]))

    type_keys = [_month_shift(end, offset) for offset in range(-5, 1)]
    type_trend = []
    voc_labels = {"T1": "售前咨询", "T2": "物流与交付", "T3": "产品故障", "T4": "使用体验", "T5": "售后服务", "T6": "安全风险", "T7": "表扬与建议"}
    for key in type_keys:
        month_rows = [row for row in rows if _month_key(row["time"]) == key]
        bucket = Counter(row.get("voc_type") or "未标注" for row in month_rows)
        type_trend.append({"month": key, "counts": {voc_labels.get(k, k): v for k, v in bucket.items()}})

    return _response("/api/v1/dashboard/cockpit", {
        "month": end,
        "alerts": alerts,
        "kpis": {
            "monthVolume": current_n,
            "monthVolumeMom": round(mom, 1),
            "negativeShare": round(negative * 100 / current_n, 1) if current_n else 0,
            "safetyCount": len(safety_current) if safety_current else len(safety_all),
            "safetyCountAll": len(safety_all),
            "actionCloseRate": None if close_rate is None else round(close_rate, 1),
            "actionTotal": len(cards),
            "actionClosed": len(closed),
        },
        "topRisks": scored[:5],
        "typeTrend": type_trend,
        "totals": {"all": len(rows), "analyzed": sum(1 for row in rows if row.get("function_tag_l1"))},
    }, {"month": end})



@bp.get("/analysis/presales")
def presales_insights():
    """咨询与购买阻力：按品类聚合售前主题、关联商品，并给出缓存的详情页补充与客服话术。"""
    from ..services.taxonomy import classify_barriers, presales_copy

    rows = _query_rows()
    consults = []
    for row in rows:
        text = row.get("text") or ""
        barriers = row.get("purchase_barrier") or classify_barriers(text)
        is_consult = (row.get("voc_type") == "T1") or (row.get("source_voc_type") and "咨询" in (row.get("source_voc_type") or "")) or (barriers and row.get("evaluation_level") == "疑问")
        if not is_consult:
            # still keep if clearly a presale question theme and not a fault-heavy complaint
            if barriers and row.get("voc_type") not in {"T3", "T5", "T6", "T2"}:
                is_consult = True
        if not is_consult:
            continue
        themes = barriers or classify_barriers(text) or ["其他咨询"]
        consults.append({**row, "themes": themes})

    total = len(rows)
    theme_counter = Counter()
    by_category = defaultdict(lambda: {"themes": Counter(), "products": defaultdict(Counter), "samples": defaultdict(list)})
    for row in consults:
        bucket = by_category[row.get("category_l3") or "未分类"]
        product = row.get("item_title") or row.get("sku") or "未标明商品"
        for theme in row["themes"]:
            theme_counter[theme] += 1
            bucket["themes"][theme] += 1
            bucket["products"][theme][(product, row.get("brand") or "")] += 1
            if len(bucket["samples"][theme]) < 3:
                bucket["samples"][theme].append({
                    "id": row["id"],
                    "text": row.get("text") or "",
                    "brand": row.get("brand"),
                    "item_title": row.get("item_title"),
                    "platform": row.get("platform"),
                    "time": row["time"].isoformat(sep=" ", timespec="minutes") if row.get("time") else None,
                })

    # recount unique consults per category
    unique_by_cat = Counter(row.get("category_l3") or "未分类" for row in consults)
    categories = []
    for cat, _count in unique_by_cat.most_common():
        bucket = by_category[cat]
        themes = []
        for name, count in bucket["themes"].most_common():
            copy = presales_copy(name, cat)
            themes.append({
                "theme": name,
                "count": count,
                "products": [
                    {"item_title": title, "brand": brand, "count": n}
                    for (title, brand), n in bucket["products"][name].most_common(5)
                ],
                "samples": bucket["samples"].get(name) or [],
                "faq": copy["faq"],
                "script": copy["script"],
            })
        categories.append({"category_l3": cat, "count": unique_by_cat[cat], "themes": themes})

    return _response("/api/v1/analysis/presales", {
        "total_voc": total,
        "consult_count": len(consults),
        "consult_share": round(len(consults) * 100 / total, 1) if total else 0,
        "top_themes": [{"theme": name, "count": count} for name, count in theme_counter.most_common()],
        "categories": categories,
        "cached": True,
    })


@bp.get("/data-import/options")
def data_import_options():
    return _response("/api/v1/data-import/options", {"sourceTypes": SOURCE_TYPES})
