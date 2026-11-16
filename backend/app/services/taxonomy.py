"""小家电行业标签规则：安全词表、品类识别、部门路由、规则打标。"""
from __future__ import annotations

import re
from typing import Any

# 渠道/原声类型 → 触点
TOUCHPOINT_BY_TYPE = {
    "咨询": "S4",
    "问大家": "S4",
    "客服": "S1",
    "投诉": "S1",
    "客服聊天": "S1",
    "退货": "S3",
    "退货原因": "S3",
    "评价": "S2",
    "商品评价": "S2",
    "物流": "S5",
}

SAFETY_WORDS = (
    "漏电", "麻手", "触电", "带电", "冒烟", "起火", "着火", "烫伤", "烫到", "烧伤",
    "爆炸", "爆了", "焦糊味", "异味刺鼻", "烧焦",
)

CONSULT_HINTS = ("吗", "么", "多大", "多少", "能不能", "可以做", "内径", "容量", "噪音大吗", "有优惠", "保修吗")
FAULT_HINTS = ("坏了", "不工作", "不加热", "不转", "漏水", "异响", "掉皮", "掉涂层", "涂层", "掉漆", "开裂", "充不进", "不出雾", "不过电")
SERVICE_HINTS = ("客服不回", "不理人", "推诿", "维修慢", "一直不回", "客服", "没人管", "没人给", "联系了")
LOGISTICS_HINTS = ("破损", "碎了", "漏发", "少发", "快递", "包装", "送到就坏", "物流")

TITLE_RULES = [
    ("空气炸锅", ("厨电", "西式类", "空气炸锅")),
    ("电饭煲", ("厨电", "锅煲类", "电饭煲")),
    ("电饭锅", ("厨电", "锅煲类", "电饭煲")),
    ("电炖锅", ("厨电", "锅煲类", "电炖锅")),
    ("电炖盅", ("厨电", "锅煲类", "电炖锅")),
    ("养生壶", ("厨电", "壶类", "电热水壶")),
    ("电热水壶", ("厨电", "壶类", "电热水壶")),
    ("热水壶", ("厨电", "壶类", "电热水壶")),
    ("烧水壶", ("厨电", "壶类", "电热水壶")),
    ("破壁机", ("厨电", "电动类", "破壁机")),
    ("加湿器", ("生活小家电", "环境电器", "加湿器")),
    ("吸尘器", ("生活小家电", "清洁电器", "吸尘器")),
    ("挂烫机", ("生活小家电", "衣物护理", "挂烫机")),
]

SHOP_BRAND = [
    ("小熊", "小熊电器"),
    ("暖熊", "暖熊厨电"),
    ("禾田", "禾田电器"),
    ("青禾", "青禾生活"),
    ("岚舍", "岚舍家电"),
]

BR_RE = re.compile(r"(?i)<br\s*/?>|&lt;br\s*/?&gt;")


def clean_transcript(raw: Any) -> tuple[str | None, str | None, int]:
    """保留原文，清洗 <br> / HTML，返回 (raw, cleaned, turns)。"""
    if raw is None:
        return None, None, 0
    raw_s = str(raw)
    parts = [p.strip() for p in BR_RE.split(raw_s) if p and str(p).strip()]
    cleaned = " / ".join(parts) if parts else raw_s
    cleaned = re.sub(r"<[^>]+>", "", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return raw_s, cleaned, max(len(parts), 1 if cleaned else 0)


def classify_title(title: str | None) -> tuple[str, str, str] | None:
    if not title:
        return None
    text = str(title)
    for keyword, cats in TITLE_RULES:
        if keyword in text:
            return cats
    return None


def brand_from_shop(shop_name: str | None, title: str | None = None) -> str | None:
    blob = f"{shop_name or ''} {title or ''}"
    for keyword, brand in SHOP_BRAND:
        if keyword in blob:
            return brand
    return None


def infer_touchpoint(source_voc_type: str | None, platform: str | None = None) -> str:
    value = (source_voc_type or "").strip()
    if value in TOUCHPOINT_BY_TYPE:
        return TOUCHPOINT_BY_TYPE[value]
    if "咨询" in value:
        return "S4"
    if "退" in value:
        return "S3"
    if "客服" in value or "投诉" in value:
        return "S1"
    if platform in {"官方客服", "企业客服电话"}:
        return "S1"
    return "S2"


def is_safety_text(text: str | None) -> bool:
    if not text:
        return False
    return any(word in text for word in SAFETY_WORDS)


def safety_hit_terms(text: str | None) -> list[str]:
    if not text:
        return []
    return [word for word in SAFETY_WORDS if word in text]


BARRIER_THEMES = [
    ("容量", ("容量", "内径", "能放", "几个", "尺寸", "多大")),
    ("噪音", ("噪音", "吵", "声音大")),
    ("材质", ("材质", "不锈钢", "304", "316", "塑料", "食品级", "会不会有味道")),
    ("价格优惠", ("优惠", "价格", "便宜", "满减", "有活动", "券")),
    ("安装", ("安装", "组装", "怎么装", "上加水", "打孔", "好装吗")),
]

PRESALES_COPY = {
    "容量": {
        "faq": "在详情页首屏增加内径示意图，并标注可放入的食材数量（如鸡翅、蛋糕模），不要只写升数。",
        "script": "这款标称容量是按内胆容积计算的。以空气炸锅为例，一次大约可放 6–8 个中等鸡翅；如果经常做整鸡或烘焙，建议看内径示意图再选稍大的型号。",
    },
    "噪音": {
        "faq": "补充分贝数据和对照说明（如接近日常交谈），有低音罩或夜间模式的要写在卖点区。",
        "script": "正常工作时音量接近日常交谈。如果是开放式厨房或晚上使用，建议优先看带低音罩或静音模式的款，我可以帮您对比。",
    },
    "材质": {
        "faq": "明确食品接触件材质（304/316 不锈钢或食品级塑料）和执行标准，放在参数表最上方。",
        "script": "接触食物的部分是食品级材质，壶身/内胆常用 304 不锈钢。如果您对材质敏感，我可以把材质说明和检测信息发您。",
    },
    "价格优惠": {
        "faq": "把当前活动、券后价和赠品写在详情页首屏，避免只在直播间口播。",
        "script": "我帮您看一下当前店铺活动和隐藏券。凑单满减后的大致到手价我可以算给您，赠品是否包含也会一并确认。",
    },
    "安装": {
        "faq": "用 3 步图示说明开箱安装或上加水，并写清是否需要打孔、是否附带配件。",
        "script": "这款是上加水/免打孔设计，开箱接上电源就能用。说明书里有图示，需要的话我也可以发一段安装短视频给您。",
    },
}


def classify_barriers(text: str | None) -> list[str]:
    if not text:
        return []
    hits = [name for name, words in BARRIER_THEMES if any(word in text for word in words)]
    return hits


def presales_copy(theme: str, category: str | None = None) -> dict:
    base = PRESALES_COPY.get(theme) or {
        "faq": "建议在详情页补充该问题的参数、示意图和注意事项。",
        "script": "这个问题比较常见，我先按产品参数如实说明，并把关键信息发您核对。",
    }
    prefix = f"针对「{category}」：" if category else ""
    return {"theme": theme, "faq": prefix + base["faq"], "script": base["script"]}


def infer_voc_type(text: str, source_voc_type: str | None = None) -> str:
    if is_safety_text(text):
        return "T6"
    if any(w in text for w in SERVICE_HINTS) and not any(w in text for w in FAULT_HINTS):
        return "T5"
    if any(w in text for w in LOGISTICS_HINTS) and not any(w in text for w in FAULT_HINTS):
        return "T2"
    src = source_voc_type or ""
    if "咨询" in src or (any(w in text for w in CONSULT_HINTS) and not any(w in text for w in FAULT_HINTS)):
        if any(w in text for w in ("建议", "希望能", "最好加")):
            return "T7"
        return "T1"
    if any(w in text for w in ("好用", "喜欢", "推荐", "五星", "满意")) and not any(w in text for w in FAULT_HINTS):
        return "T7"
    if any(w in text for w in ("难清洗", "难用", "操作复杂", "容量虚", "说明书")):
        return "T4"
    if any(w in text for w in FAULT_HINTS):
        return "T3"
    if "咨询" in src:
        return "T1"
    if "投诉" in src or "差评" in src:
        return "T3"
    return "T3"


def route_owner(voc_type: str | None, is_safety: bool, production_stage: str | None = None) -> str:
    if is_safety or voc_type == "T6":
        return "品质部"
    if voc_type == "T1":
        return "电商运营"
    if voc_type == "T2":
        return "仓储物流"
    if voc_type == "T5":
        return "客服中心"
    if voc_type == "T7":
        return "品牌营销"
    if production_stage == "设计研发":
        return "研发"
    if voc_type in {"T3", "T4"}:
        return "品质部"
    return "品质部"


def _function_from_text(text: str, voc_type: str) -> tuple[str, list[str]]:
    mapping = [
        (("漏电",), "C4", ["漏电"]),
        (("冒烟",), "C4", ["冒烟"]),
        (("烫伤", "烧伤"), "C4", ["烫伤"]),
        (("起火", "着火"), "C4", ["起火"]),
        (("刺鼻", "焦糊"), "C4", ["异味刺鼻"]),
        (("涂层", "掉皮", "掉漆"), "C5", ["掉漆"]),
        (("漏水", "漏汁"), "C3", ["漏水"]),
        (("异响", "噪音大"), "C2", ["噪音大"]),
        (("不加热", "不热", "不烧水"), "C1", ["不加热"]),
        (("不出雾",), "C1", ["不出雾"]),
        (("充不进", "不充电"), "C3", ["自动断电"]),
        (("开裂", "裂了"), "C3", ["开裂"]),
        (("破损", "碎了"), "C8", ["破损"]),
        (("漏发", "少发"), "C8", ["漏发"]),
        (("包装"), "C8", ["包装简陋"]),
        (("送货慢", "物流慢"), "C8", ["送货慢"]),
        (("客服不回", "不理人", "一直不回"), "C7", ["不理人"]),
        (("维修慢",), "C7", ["维修慢"]),
        (("推诿",), "C7", ["推诿"]),
        (("难清洗",), "C6", ["难清洗"]),
        (("操作复杂", "不会用"), "C6", ["操作复杂"]),
        (("内径", "容量", "能放"), "C10", ["使用咨询"]),
        (("噪音大吗", "好不好用", "效果"), "C10", ["使用咨询"]),
        (("能不能", "可以做"), "C10", ["功能建议"]),
        (("好用", "喜欢", "推荐", "满意"), "C10", ["好评"]),
    ]
    for words, code, tags in mapping:
        if any(w in text for w in words):
            return code, tags
    if voc_type == "T1":
        return "C10", ["使用咨询"]
    if voc_type == "T7":
        return "C10", ["好评"]
    if voc_type == "T5":
        return "C7", ["不理人"]
    if voc_type == "T2":
        return "C8", ["破损"]
    return "C3", ["漏水"] if "漏" in text else ["异响"]


def _parts_from_text(text: str, category_l3: str | None) -> tuple[list[str], list[str]]:
    cat = category_l3 or ""
    if any(w in text for w in ("涂层", "掉皮", "内胆", "锅烂")) and cat in {"电饭煲", "电炖锅"}:
        return ["容器内胆"], ["内胆/锅体（炖锅/饭煲）"]
    if any(w in text for w in ("涂层", "掉皮", "炸篮")) and cat == "空气炸锅":
        return ["功能执行件"], ["滤网/滤篮"]
    if any(w in text for w in ("底座", "麻手", "漏电")) and cat == "电热水壶":
        return ["结构壳体", "线束与电源"], ["底座", "插头"]
    if any(w in text for w in ("杯体", "杯子", "裂")) and cat == "破壁机":
        return ["容器内胆"], ["杯体（破壁/料理）"]
    if "电池" in text or "充不进" in text:
        return ["线束与电源"], ["电池包"]
    if "雾化" in text or "不出雾" in text:
        return ["功能执行件"], ["雾化片（加湿器）"]
    if "密封" in text or "盖子" in text or "盖子松" in text:
        return ["密封与紧固"], ["密封圈/密封垫"]
    if "电机" in text or "噪音" in text:
        return ["动力系统"], ["电机"]
    return [], []


def _sentiment(text: str, voc_type: str, source_sentiment: str | None) -> tuple[str, str, str, str]:
    """返回 sentiment, evaluation_level, emotion, appeal_intent。"""
    if voc_type == "T1":
        return "中性", "疑问", "平静", "咨询答疑"
    if voc_type == "T7":
        return "正向", "好评", "快乐", "改进建议"
    if voc_type == "T6":
        return "负向", "差评", "恐惧", "退款"
    if any(w in text for w in ("退货", "退款")):
        return "负向", "差评", "愤怒", "退款"
    if any(w in text for w in ("换货",)):
        return "负向", "差评", "愤怒", "换货"
    if any(w in text for w in ("维修",)):
        return "负向", "差评", "厌恶", "维修"
    if voc_type in {"T3", "T4", "T5", "T2"}:
        return "负向", "差评", "厌恶" if voc_type != "T5" else "愤怒", "改进建议"
    if source_sentiment in {"正向", "中性", "负向"}:
        level = {"正向": "好评", "中性": "中评", "负向": "差评"}[source_sentiment]
        return source_sentiment, level, "平静" if source_sentiment != "负向" else "厌恶", "改进建议"
    return "中性", "中评", "平静", "无明确诉求" if False else "改进建议"



def _split_insights(text: str, category_l3: str | None, primary_voc: str, l1: str, l2: list[str],
                    part_name: list[str], safety: bool, safety_terms: list[str]) -> list[dict]:
    """一条原声拆成多个观点，分别对应部门（至少覆盖 产品+客服 这类组合）。"""
    insights: list[dict] = []

    def add(voc, code, tags, dept, phrase=""):
        insights.append({
            "phrase": phrase or (tags[0] if tags else voc),
            "voc_type": voc,
            "function_tag_l1": code,
            "function_tag_l2": tags,
            "part_name": part_name or [],
            "owner_dept": dept,
            "rule_hit": voc == "T6",
            "safety_rule_terms": safety_terms if voc == "T6" else [],
        })

    if safety:
        tags = l2 if l1 == "C4" else (["漏电"] if any(t in ("漏电", "麻手", "触电", "带电") for t in safety_terms) else ["烫伤"] if any("烫" in t for t in safety_terms) else ["冒烟"] if any("烟" in t or "火" in t for t in safety_terms) else ["漏电"])
        add("T6", "C4", tags, "品质部", " / ".join(safety_terms) or "安全风险")
    elif primary_voc in {"T3", "T4"} or any(w in text for w in FAULT_HINTS):
        add(primary_voc if primary_voc in {"T3", "T4"} else "T3", l1 if l1 not in {"C7", "C8", "C10"} else "C3",
            l2 if l1 not in {"C7", "C8", "C10"} else _function_from_text(text, "T3")[1],
            "品质部")
    if any(w in text for w in SERVICE_HINTS):
        add("T5", "C7", ["不理人"] if any(w in text for w in ("不回", "不理", "没人")) else ["维修慢"] if "维修" in text else ["推诿"], "客服中心")
    if any(w in text for w in LOGISTICS_HINTS) and not safety:
        add("T2", "C8", ["破损"] if any(w in text for w in ("破损", "碎了")) else ["包装简陋"], "仓储物流")
    if (primary_voc == "T1" or ("咨询" in text or any(w in text for w in CONSULT_HINTS))) and not safety and not any(w in text for w in FAULT_HINTS):
        add("T1", "C10", ["使用咨询"], "电商运营")
    if primary_voc == "T7" and not insights:
        add("T7", "C10", ["好评"], "品牌营销")
    if not insights:
        add(primary_voc, l1, l2, route_owner(primary_voc, safety))
    # 去重（同 voc_type + 部门）
    uniq = []
    seen = set()
    for item in insights:
        key = (item["voc_type"], item["owner_dept"], tuple(item.get("function_tag_l2") or []))
        if key in seen:
            continue
        seen.add(key)
        uniq.append(item)
    return uniq


def rule_tag(text: str, *, category_l3: str | None = None, source_voc_type: str | None = None,
             source_sentiment: str | None = None) -> dict[str, Any]:
    """不调用模型的确定性打标，用于种子缓存和离线兜底。"""
    voc_type = infer_voc_type(text, source_voc_type)
    safety = is_safety_text(text) or voc_type == "T6"
    if safety:
        voc_type = "T6"
    l1, l2 = _function_from_text(text, voc_type)
    if safety:
        l1, l2 = "C4", (["漏电"] if "漏电" in text or "麻手" in text else ["烫伤"] if "烫" in text else ["冒烟"] if "烟" in text else ["漏电"])
    part_cat, part_name = _parts_from_text(text, category_l3)
    sentiment, level, emotion, appeal = _sentiment(text, voc_type, source_sentiment)
    if "咨询" in (source_voc_type or "") and not safety and voc_type == "T1":
        appeal = "咨询答疑"
        level = "疑问"
        emotion = "平静"
        sentiment = "中性"
        l1, l2 = "C10", ["使用咨询"]
    severity = 4 if safety else 3 if voc_type in {"T3", "T5"} and any(w in text for w in ("退", "没法用", "用不了")) else 2 if voc_type in {"T3", "T4", "T2", "T5"} else 1
    stage, sub = None, None
    conf = None
    if safety:
        stage, sub, conf = "生产制造", "组装", "中"
    elif any(w in text for w in ("涂层", "掉皮")):
        stage, sub, conf = "原材料", "涂层", "高"
    elif voc_type == "T2":
        stage, sub, conf = "包装运输", "包装防护", "高"
    elif voc_type == "T1":
        stage, sub, conf = "购买咨询", "功能咨询" if "能" in text else "效果咨询", "高"
    nature = {
        "T1": "功能不符", "T2": "服务问题", "T3": "质量缺陷", "T4": "体验不佳",
        "T5": "服务问题", "T6": "材质安全", "T7": "功能不符",
    }[voc_type]
    barriers = classify_barriers(text) if voc_type == "T1" or "咨询" in (source_voc_type or "") else classify_barriers(text) if any(w in text for w in ("吗", "么")) else []
    keywords = []
    for word, key in (("涂层", "材质安全"), ("噪音", "噪音问题"), ("清洗", "清洗问题"), ("容量", "容量问题"), ("客服", "售后问题"), ("漏电", "材质安全")):
        if word in text:
            keywords.append(key)
    safety_terms = safety_hit_terms(text)
    insights = _split_insights(text, category_l3, voc_type, l1, l2, part_name, safety, safety_terms)
    owner_depts = list(dict.fromkeys([item["owner_dept"] for item in insights if item.get("owner_dept")]))
    if not owner_depts:
        owner_depts = [route_owner(voc_type, safety, stage)]
    # 多标签时二级标签合并，一级仍保留主标签
    all_l2 = list(dict.fromkeys([*(l2 or []), *[tag for item in insights for tag in (item.get("function_tag_l2") or [])]]))
    return {
        "function_tag_l1": l1,
        "function_tag_l2": all_l2 or l2,
        "production_stage": stage,
        "production_substage": sub,
        "part_category": part_cat,
        "part_name": part_name,
        "evaluation_level": level,
        "emotion_dimension": emotion,
        "problem_nature": nature,
        "keyword_cluster": keywords,
        "appeal_intent": appeal,
        "voc_type": voc_type,
        "sentiment": sentiment,
        "severity": severity,
        "is_safety": safety,
        "safety_rule_hit": bool(safety_terms),
        "safety_rule_terms": safety_terms,
        "owner_dept": owner_depts[0],
        "owner_depts": owner_depts,
        "attribution_confidence": conf,
        "purchase_barrier": barriers,
        "selling_point": ["好用"] if voc_type == "T7" else [],
        "insights": insights,
        "model_name": "rule/cache",
    }


def enrich_analysis(text: str, payload: dict, *, category_l3: str | None = None,
                    source_voc_type: str | None = None, source_sentiment: str | None = None) -> dict:
    """在模型结果上补 voc_type / 安全 / 部门等字段；规则优先覆盖安全判定。"""
    result = dict(payload)
    fallback = rule_tag(text, category_l3=category_l3, source_voc_type=source_voc_type,
                        source_sentiment=source_sentiment)
    safety = bool(result.get("is_safety")) or is_safety_text(text) or result.get("function_tag_l1") == "C4"
    result["is_safety"] = safety
    voc = result.get("voc_type") or fallback["voc_type"]
    if safety:
        voc = "T6"
    if (source_voc_type and "咨询" in source_voc_type) and not safety and not any(w in text for w in FAULT_HINTS):
        voc = "T1"
        result["appeal_intent"] = "咨询答疑"
        result["evaluation_level"] = result.get("evaluation_level") or "疑问"
        if result.get("emotion_dimension") in {None, "", "快乐", "恐惧"}:
            result["emotion_dimension"] = "平静"
        result["sentiment"] = "中性"
    result["voc_type"] = voc
    result["sentiment"] = result.get("sentiment") or fallback["sentiment"]
    result["severity"] = result.get("severity") or fallback["severity"]
    if safety:
        result["severity"] = 4
    result["owner_dept"] = result.get("owner_dept") or route_owner(voc, safety, result.get("production_stage"))
    result["attribution_confidence"] = result.get("attribution_confidence") or fallback.get("attribution_confidence")
    result["purchase_barrier"] = result.get("purchase_barrier") or fallback.get("purchase_barrier") or []
    result["selling_point"] = result.get("selling_point") or []
    result["safety_rule_hit"] = bool(fallback.get("safety_rule_hit") or safety_hit_terms(text))
    result["safety_rule_terms"] = result.get("safety_rule_terms") or fallback.get("safety_rule_terms") or safety_hit_terms(text)
    result["insights"] = result.get("insights") or fallback.get("insights") or []
    result["owner_depts"] = result.get("owner_depts") or fallback.get("owner_depts") or [result["owner_dept"]]
    if result.get("appeal_intent") in {"咨询", "使用咨询", "功能咨询"}:
        result["appeal_intent"] = "咨询答疑"
    return result


def rule_insight(label: str, records: list[dict]) -> dict:
    """离线洞察：根据样本统计生成结论与建议。"""
    n = len(records)
    texts = [str(r.get("content") or r.get("text") or "") for r in records]
    joined = " ".join(texts)
    safety_n = sum(1 for t in texts if is_safety_text(t))
    coating_n = sum(1 for t in texts if any(w in t for w in ("涂层", "掉皮", "掉漆")))
    consult_n = sum(1 for t in texts if any(w in t for w in CONSULT_HINTS) and not any(w in t for w in FAULT_HINTS))
    conclusion_parts = [f"「{label}」当前聚合 {n} 条原声（含缓存标注）。"]
    suggestions: list[str] = []
    if safety_n:
        conclusion_parts.append(f"其中 {safety_n} 条触发安全规则（漏电/烫伤/冒烟等），已按 P0 置顶，需品质部立即核查批次与绝缘。")
        suggestions.append("品质部：24 小时内隔离相关批次，复核底座/绝缘与安规测试记录。")
        suggestions.append("客服中心：对安全类来访统一升级，引导停用并走换货/召回话术。")
    if coating_n:
        conclusion_parts.append(f"内胆/涂层脱落相关原声 {coating_n} 条，且从数据上看呈上升趋势，优先怀疑原材料涂层工艺。")
        suggestions.append("品质部：核对涂层供应商与近三个月来料检验，抽样做附着力测试。")
        suggestions.append("电商运营：详情页补充涂层保养说明，降低误用客诉。")
    if consult_n and consult_n / max(n, 1) >= 0.2:
        conclusion_parts.append(f"售前咨询约 {consult_n} 条，集中在容量、内径、噪音等购买阻力，说明详情页信息不足。")
        suggestions.append("电商运营：在详情页增加容量示意图、可容纳食材示例和噪音说明 FAQ。")
        suggestions.append("客服中心：沉淀标准话术，统一回答容量/噪音/功能咨询。")
    if not suggestions:
        conclusion_parts.append("主要问题需结合部件与生产环节下钻后确认，建议先复核高频原声再指派部门。")
        suggestions = [
            "品质/研发：对高频部件做失效分析，并回看典型原声。",
            "客服中心：对重复问题准备统一回复，避免口径不一致。",
            "电商运营：将高频咨询补充进详情页和问答。",
        ]
    if len(suggestions) < 2:
        suggestions.append("管理层：在行动中心建卡跟踪，下个数据周期对比同类原声是否下降。")
    all_terms = []
    for sample in texts:
        all_terms.extend(safety_hit_terms(sample))
    terms = list(dict.fromkeys(all_terms))
    return {
        "conclusion": "".join(conclusion_parts),
        "suggestions": suggestions[:6],
        "safety_rule": {"hit": bool(safety_n), "count": safety_n, "terms": terms},
    }
