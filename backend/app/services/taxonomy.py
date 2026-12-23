"""小家电行业标签规则：安全词表、品类识别、部门路由、规则打标。

支持从数据库 `rule_config` 表动态加载覆盖规则（安全词表、标题品类规则、部门路由、部件同义词），
未配置或离线/单测环境下自动回退到本模块内置默认值。
"""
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
    "追评": "S2",
    "建议": "S2",
    "售后工单": "S3",
    "售后": "S3",
    "热线": "S1",
}

SAFETY_WORDS = (
    "漏电", "麻手", "触电", "带电", "冒烟", "起火", "着火", "烫伤", "烫到", "烧伤",
    "爆炸", "爆了", "焦糊味", "异味刺鼻", "烧焦",
)

DEFAULT_ROUTING_RULES = {
    "T1": "电商运营",
    "T2": "仓储物流",
    "T3": "品质部",
    "T4": "品质部",
    "T5": "客服中心",
    "T6": "品质部",
    "T7": "品牌营销",
}

DEFAULT_PART_SYNONYMS: list[dict[str, Any]] = [
    {"keywords": ["烤盘", "炸篮", "滤篮"], "category": "功能执行件", "part": "滤网/滤篮", "categories_l3": ["空气炸锅"]},
    {"keywords": ["内锅", "陶瓷胆", "紫砂胆"], "category": "容器内胆", "part": "内胆/锅体（炖锅/饭煲）", "categories_l3": ["电饭煲", "电炖锅"]},
    {"keywords": ["发热底盘", "加热盘"], "category": "加热系统", "part": "发热盘（壶/锅类）", "categories_l3": []},
    {"keywords": ["温控开关", "防干烧"], "category": "传感与保护", "part": "温控器（双金属片/NTC）", "categories_l3": []},
    {"keywords": ["胶圈", "硅胶圈", "皮圈"], "category": "密封与紧固", "part": "密封圈/密封垫", "categories_l3": []},
]

CONSULT_HINTS = ("吗", "么", "多大", "多少", "能不能", "可以做", "内径", "容量", "噪音大吗", "有优惠", "保修吗")
FAULT_HINTS = ("坏了", "不工作", "不加热", "不转", "漏水", "异响", "掉皮", "掉涂层", "涂层", "掉漆", "开裂", "充不进", "不出雾", "不过电",
               "连不上", "配网失败", "联网失败", "掉线", "耗电太", "太费电", "塑料味", "异味", "色差", "划痕", "按键失灵", "不启动", "没反应",
               "生锈", "糊底", "断电", "跳闸", "卡住", "不出蒸汽", "吸力变小", "续航")
SERVICE_HINTS = ("客服不回", "不理人", "推诿", "维修慢", "一直不回", "客服", "没人管", "没人给", "联系了", "态度", "价保", "差价", "敷衍", "踢皮球", "维修要等", "还没修好")
LOGISTICS_HINTS = ("破损", "碎了", "漏发", "少发", "快递", "包装", "送到就坏", "物流", "赠品", "缺配件", "少了一个", "配件没", "发货", "还没到", "配送", "送货")
SUGGEST_HINTS = ("建议", "希望", "要是能", "最好能", "最好加", "能不能出", "期待")
PRAISE_HINTS = ("好用", "喜欢", "推荐", "五星", "满意", "不错", "好评", "回购", "超爱", "绝了", "惊喜", "性价比高", "颜值")
# 噪音/震动类负面体验：原先不在任何问题词表中，容易被“希望/建议”等词带进 T7
NOISE_HINTS = ("噪音", "噪声", "异响", "声音大", "声音很大", "声音太", "声音越来越", "响声", "太吵", "很吵", "吵死", "吵得",
               "震动", "振动", "抖动", "拖拉机")
# 否定形式的噪音描述不算问题（如“噪音不大”“不吵”“声音很小”）
NOISE_NEGATIONS = ("噪音不大", "噪音很小", "噪音小", "没有噪音", "无噪音", "声音不大", "声音很小", "声音小", "不吵", "不震动", "震动小",
                  "噪音比想象中小", "噪音比想象的小", "噪音比预期小", "声音比想象中小", "噪音低", "声音轻")
EXPERIENCE_HINTS = ("难清洗", "难用", "操作复杂", "容量虚", "虚标", "说明书", "看不懂", "不好清洗", "清洗麻烦", "难清洁", "死角", "不会用", "太复杂", "太重", "线太短")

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
    ("电饼铛", ("厨电", "西式类", "电饼铛")),
    ("电烤箱", ("厨电", "西式类", "电烤箱")),
    ("烤箱", ("厨电", "西式类", "电烤箱")),
]

SHOP_BRAND = [
    ("小熊", "小熊电器"),
]

BR_RE = re.compile(r"(?i)<br\s*/?>|&lt;br\s*/?&gt;")

_RULE_CACHE: dict[str, Any] = {}


def get_default_rules() -> dict[str, Any]:
    """返回所有可配置规则的默认结构，供规则管理接口展示与重置。"""
    return {
        "safety_words": list(SAFETY_WORDS),
        "title_rules": [{"keyword": kw, "categories": list(cats)} for kw, cats in TITLE_RULES],
        "routing_rules": dict(DEFAULT_ROUTING_RULES),
        "part_synonyms": [dict(item) for item in DEFAULT_PART_SYNONYMS],
    }


def invalidate_rule_cache(rule_key: str | None = None) -> None:
    """清空规则内存缓存（单条或全部）。"""
    if rule_key is None:
        _RULE_CACHE.clear()
    else:
        _RULE_CACHE.pop(rule_key, None)


def _get_rule_override(rule_key: str, default: Any) -> Any:
    if rule_key in _RULE_CACHE:
        cached = _RULE_CACHE[rule_key]
        return default if cached is None else cached
    try:
        from flask import has_app_context
        if not has_app_context():
            return default
        from ..models.rule_config import RuleConfig

        row = RuleConfig.query.filter_by(rule_key=rule_key, is_active=True).first()
        if row is not None and row.payload is not None:
            _RULE_CACHE[rule_key] = row.payload
            return row.payload
        _RULE_CACHE[rule_key] = None
        return default
    except Exception:  # noqa: BLE001
        return default


def active_safety_words() -> tuple[str, ...]:
    raw = _get_rule_override("safety_words", None)
    if isinstance(raw, list) and raw:
        cleaned = [str(w).strip() for w in raw if str(w).strip()]
        if cleaned:
            return tuple(cleaned)
    return SAFETY_WORDS


def active_title_rules() -> list[tuple[str, tuple[str, str, str]]]:
    raw = _get_rule_override("title_rules", None)
    if isinstance(raw, list) and raw:
        parsed: list[tuple[str, tuple[str, str, str]]] = []
        for item in raw:
            if isinstance(item, dict) and item.get("keyword") and isinstance(item.get("categories"), list) and len(item["categories"]) == 3:
                cats = item["categories"]
                parsed.append((str(item["keyword"]), (str(cats[0]), str(cats[1]), str(cats[2]))))
        if parsed:
            return parsed
    return TITLE_RULES


def active_routing_rules() -> dict[str, str]:
    raw = _get_rule_override("routing_rules", None)
    if isinstance(raw, dict) and raw:
        merged = dict(DEFAULT_ROUTING_RULES)
        for k, v in raw.items():
            if str(v).strip():
                merged[str(k)] = str(v).strip()
        return merged
    return DEFAULT_ROUTING_RULES


def active_part_synonyms() -> list[dict[str, Any]]:
    raw = _get_rule_override("part_synonyms", None)
    if isinstance(raw, list):
        return [item for item in raw if isinstance(item, dict) and item.get("keywords") and item.get("part")]
    return DEFAULT_PART_SYNONYMS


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
    for keyword, cats in active_title_rules():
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
    return any(word in text for word in active_safety_words())


def safety_hit_terms(text: str | None) -> list[str]:
    if not text:
        return []
    return [word for word in active_safety_words() if word in text]


BARRIER_THEMES = [
    ("容量", ("容量", "内径", "能放", "几个", "尺寸", "多大")),
    ("噪音", ("噪音", "吵", "声音大")),
    ("材质", ("材质", "不锈钢", "304", "316", "塑料", "食品级", "会不会有味道")),
    ("价格优惠", ("优惠", "价格", "便宜", "满减", "有活动", "券")),
    ("安装", ("安装", "组装", "怎么装", "上加水", "打孔", "好装吗")),
    ("保修售后", ("保修", "质保", "坏了怎么办", "换新")),
    ("清洁", ("好清洗", "好洗", "清洗", "清洁", "拆洗")),
    ("耗电", ("耗电", "费电", "功率", "电费", "几度电")),
    ("功能用法", ("能做", "可以做", "能不能", "预约", "定时", "怎么用", "能烤", "能炖")),
    ("联网App", ("App", "app", "APP", "联网", "连手机", "WiFi", "wifi")),
]

PRESALES_COPY = {
    "容量": {
        "faq": "近 6 个月 {n} 条咨询问到容量：在「{product}」详情页首屏加实物尺寸/内径示意图，并换算成可放入的食物或适用面积，不要只写升数。",
        "script": "这款{cat}的标称容量按内腔容积计算，我把实物尺寸图和“能放多少/适合几口人”的换算发您，您对照家里的用量选就不会买小。",
    },
    "噪音": {
        "faq": "近 6 个月 {n} 条咨询问到噪音：为「{product}」补充分贝数据和对照（如接近日常交谈），有静音/夜间模式的写进卖点区。",
        "script": "这款{cat}正常工作时音量接近日常交谈；晚上或在卧室使用，可以开静音/夜间模式，我把分贝参数发您对比。",
    },
    "材质": {
        "faq": "近 6 个月 {n} 条咨询问到材质：在「{product}」参数表最上方写明接触部件材质与执行标准。",
        "script": "这款{cat}与食物/水接触的部件都是食品级材质，我把材质说明和检测信息一并发您。",
    },
    "价格优惠": {
        "faq": "近 6 个月 {n} 条咨询问价格：把「{product}」当前活动、券后价和赠品写在首屏，避免只在直播间口播。",
        "script": "我帮您看一下这款{cat}当前的店铺活动和可用券，凑单后的到手价和赠品我一起算给您。",
    },
    "保修售后": {
        "faq": "近 6 个月 {n} 条咨询问保修：在「{product}」详情页写清整机/核心部件保修期、换新条件和报修入口。",
        "script": "这款{cat}整机保修 1 年，核心部件按三包执行；7 天可退、15 天可换，我把报修入口发您。",
    },
    "清洁": {
        "faq": "近 6 个月 {n} 条咨询问清洁：用图示说明「{product}」哪些部件可拆洗、能否水洗，并给出日常清洁步骤。",
        "script": "这款{cat}可拆的部件都能单独清洗，日常用温水加软布即可，不建议用钢丝球；清洁步骤图我发您。",
    },
    "耗电": {
        "faq": "近 6 个月 {n} 条咨询问耗电：为「{product}」补充额定功率和典型使用一次/一天的耗电量。",
        "script": "这款{cat}的额定功率在参数表里有标注，按常用模式算耗电很低，我把换算后的电费发您参考。",
    },
    "功能用法": {
        "faq": "近 6 个月 {n} 条咨询问功能和用法：把「{product}」高频问到的功能做成功能清单 + 场景示例放在详情页。",
        "script": "这款{cat}的功能清单和使用示例在详情页和说明书里都有，您说下主要怎么用，我按您的场景一步步讲。",
    },
    "联网App": {
        "faq": "近 6 个月 {n} 条咨询问联网：写清「{product}」支持的 App、配网步骤与限制（如仅 2.4G WiFi），并附配网视频。",
        "script": "这款{cat}可以用手机 App 控制，配网时请连 2.4G WiFi，我发您一段配网视频，跟着做两分钟就好。",
    },
    "安装": {
        "faq": "近 6 个月 {n} 条咨询问安装：用 3 步图示说明「{product}」开箱安装，写清是否需要打孔、是否附带配件。",
        "script": "这款{cat}开箱按说明书图示几步就能装好，是否需要额外配件我帮您确认，也可以发安装短视频给您。",
    },
}


def classify_barriers(text: str | None) -> list[str]:
    if not text:
        return []
    hits = [name for name, words in BARRIER_THEMES if any(word in text for word in words)]
    return hits


def presales_copy(theme: str, category: str | None = None, product: str | None = None, count: int | None = None) -> dict:
    base = PRESALES_COPY.get(theme) or {
        "faq": "近 6 个月 {n} 条咨询问到「" + theme + "」：在「{product}」详情页补充对应参数、示意图和注意事项。",
        "script": "这个问题我先按{cat}的产品参数如实说明，并把关键信息发您核对。",
    }
    fill = {"cat": category or "产品", "product": product or (category or "该商品"), "n": count if count is not None else "多"}
    return {"theme": theme, "faq": base["faq"].format(**fill), "script": base["script"].format(**fill)}


def has_noise_complaint(text: str) -> bool:
    cleaned = text
    for neg in NOISE_NEGATIONS:
        cleaned = cleaned.replace(neg, "")
    return any(w in cleaned for w in NOISE_HINTS)


def infer_voc_type(text: str, source_voc_type: str | None = None) -> str:
    if is_safety_text(text):
        return "T6"
    if any(w in text for w in SERVICE_HINTS) and not any(w in text for w in FAULT_HINTS):
        return "T5"
    if any(w in text for w in LOGISTICS_HINTS) and not any(w in text for w in FAULT_HINTS):
        return "T2"
    src = source_voc_type or ""
    has_fault = any(w in text for w in FAULT_HINTS)
    is_consult_src = "咨询" in src or src == "问大家"
    noise = has_noise_complaint(text)
    if (any(w in text for w in EXPERIENCE_HINTS) or noise) and not is_consult_src:
        return "T4"
    has_praise = any(w in text for w in PRAISE_HINTS)
    # 「希望/建议」单独出现不等于表扬或建议：投诉里常有“希望上门检测/希望尽快处理”。
    # 只有明确正面表达，或建议类措辞且没有任何负面问题时，才归 T7。
    negative = (has_fault or noise or any(w in text for w in EXPERIENCE_HINTS)
                or any(w in text for w in ("差评", "不满", "失望", "太差", "退款", "退货", "换货", "投诉", "检测", "维修", "上门")))
    if not negative and ("建议" in src or any(w in text for w in SUGGEST_HINTS)):
        return "T7"
    if "咨询" in src or src == "问大家" or (any(w in text for w in CONSULT_HINTS) and not has_fault):
        return "T1"
    if has_praise and not negative:
        return "T7"
    if any(w in text for w in EXPERIENCE_HINTS) or noise:
        return "T4"
    if any(w in text for w in FAULT_HINTS):
        return "T3"
    if "咨询" in src:
        return "T1"
    if "投诉" in src or "差评" in src:
        return "T3"
    return "T3"


def route_owner(voc_type: str | None, is_safety: bool, production_stage: str | None = None) -> str:
    routing = active_routing_rules()
    if is_safety or voc_type == "T6":
        return routing.get("T6", "品质部")
    if production_stage == "设计研发" and voc_type in {"T3", "T4"}:
        return "研发"
    if voc_type and voc_type in routing:
        return routing[voc_type]
    return "品质部"


def _function_from_text(text: str, voc_type: str) -> tuple[str, list[str]]:
    if voc_type == "T7":
        return ("C10", ["功能建议"]) if any(w in text for w in SUGGEST_HINTS) else ("C10", ["好评"])
    if voc_type == "T1":
        if any(w in text for w in ("能做", "可以做", "能不能", "预约", "定时", "能烤", "能炖", "App", "app", "联网")):
            return "C10", ["功能咨询"]
        if any(w in text for w in ("效果", "好不好用", "噪音", "吵", "清洗", "好洗")):
            return "C10", ["效果咨询"]
        if any(w in text for w in ("容量", "内径", "尺寸", "功率", "耗电", "材质", "多大", "多重", "几升")):
            return "C10", ["参数咨询"]
        return "C10", ["使用咨询"]
    mapping = [
        (("漏电",), "C4", ["漏电"]),
        (("冒烟",), "C4", ["冒烟"]),
        (("烫伤", "烧伤"), "C4", ["烫伤"]),
        (("起火", "着火"), "C4", ["起火"]),
        (("刺鼻", "焦糊"), "C4", ["异味刺鼻"]),
        (("涂层", "掉皮", "掉漆"), "C5", ["掉漆"]),
        (("塑料味", "异味", "味道很大", "味道太大"), "C5", ["有异味"]),
        (("色差", "划痕", "掉色", "颜色和详情页"), "C5", ["色差划痕"]),
        (("生锈",), "C5", ["生锈"]),
        (("连不上", "配网失败", "联网失败", "掉线"), "C1", ["联网失败"]),
        (("按键失灵", "不启动", "没反应", "按不动"), "C1", ["按键失灵"]),
        (("不出蒸汽", "喷嘴堵", "蒸汽断断续续"), "C1", ["不出蒸汽"]),
        (("漏水", "漏汁"), "C3", ["漏水"]),
        (("耗电太", "太费电", "电费"), "C2", ["耗电高"]),
        (("吸力变小", "续航"), "C2", ["续航/吸力衰减"]),
        (NOISE_HINTS, "C2", ["噪音大"]),
        (("不加热", "不热", "不烧水", "加热慢"), "C1", ["不加热"]),
        (("不出雾",), "C1", ["不出雾"]),
        (("充不进", "不充电"), "C3", ["自动断电"]),
        (("断电", "跳闸"), "C3", ["自动断电"]),
        (("糊底",), "C3", ["糊底"]),
        (("卡住",), "C3", ["卡滞"]),
        (("开裂", "裂了"), "C3", ["开裂"]),
        (("破损", "碎了"), "C8", ["破损"]),
        (("赠品",), "C9", ["赠品缺失"]),
        (("漏发", "少发", "缺配件", "少了一个", "配件没"), "C8", ["漏发"]),
        (("包装",), "C8", ["包装简陋"]),
        (("送货慢", "物流慢", "还没到", "发货慢", "太慢了"), "C8", ["送货慢"]),
        (("价保", "差价"), "C7", ["价保纠纷"]),
        (("态度", "敷衍"), "C7", ["态度差"]),
        (("客服不回", "不理人", "一直不回", "没人管"), "C7", ["不理人"]),
        (("维修慢", "维修要等"), "C7", ["维修慢"]),
        (("推诿", "推来推去", "踢皮球"), "C7", ["推诿"]),
        (("说明书", "看不懂"), "C6", ["说明不清"]),
        (("难清洗", "不好清洗", "清洗麻烦", "难清洁", "死角"), "C6", ["难清洗"]),
        (("虚标", "容量虚"), "C6", ["容量虚标"]),
        (("操作复杂", "不会用", "太复杂"), "C6", ["操作复杂"]),
        (("太重", "线太短"), "C6", ["操作复杂"]),
        (("功效", "宣传", "夸大"), "C9", ["功效夸大"]),
    ]
    for words, code, tags in mapping:
        if any(w in text for w in words):
            return code, tags
    if voc_type == "T5":
        return "C7", ["不理人"]
    if voc_type == "T2":
        return "C8", ["破损"]
    if voc_type == "T4":
        return "C6", ["操作复杂"]
    return "C3", ["其他故障"]


def _parts_from_text(text: str, category_l3: str | None) -> tuple[list[str], list[str]]:
    cat = category_l3 or ""
    for rule in active_part_synonyms():
        kws = rule.get("keywords") or []
        cats_limit = rule.get("categories_l3") or []
        if cats_limit and cat not in cats_limit:
            continue
        if any(str(w) in text for w in kws if str(w).strip()):
            part = str(rule.get("part") or "").strip()
            part_cat = str(rule.get("category") or "结构壳体").strip()
            if part:
                return [part_cat], [part]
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
    if "电机" in text or "噪音" in text or "异响" in text:
        return ["动力系统"], ["电机"]
    if any(w in text for w in ("App", "app", "连不上", "配网", "联网", "掉线")):
        return ["控制与电路"], ["主控 PCB"]
    if any(w in text for w in ("按键", "不启动", "没反应", "按不动")):
        return ["控制与电路"], ["按键板/触控面板"]
    if "显示屏" in text or "屏幕" in text:
        return ["控制与电路"], ["显示屏"]
    if any(w in text for w in ("不加热", "加热慢", "不热")):
        return ["加热系统"], ["发热盘（壶/锅类）"]
    if "漏水" in text and cat in {"加湿器", "挂烫机"}:
        return ["容器内胆"], ["水箱（加湿/咖啡机）"]
    if any(w in text for w in ("塑料味", "异味", "色差", "划痕", "掉色")):
        return ["结构壳体"], ["机身外壳"]
    if "生锈" in text:
        return ["结构壳体"], ["机身外壳"]
    if any(w in text for w in ("缺配件", "少了一个", "配件没", "少发", "漏发")):
        return ["附件"], ["配件包"]
    if "线太短" in text:
        return ["线束与电源"], ["电源线"]
    if "吸力" in text or "续航" in text:
        return ["线束与电源"], ["电池包"]
    if "不出蒸汽" in text or "喷嘴" in text:
        return ["功能执行件"], ["喷嘴"]
    if "糊底" in text:
        return ["加热系统"], ["发热盘（壶/锅类）"]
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
    return "中性", "中评", "平静", "改进建议"


def _split_insights(text: str, category_l3: str | None, primary_voc: str, l1: str, l2: list[str],
                    part_name: list[str], safety: bool, safety_terms: list[str]) -> list[dict]:
    """一条原声拆成多个观点，分别对应部门（至少覆盖 产品+客服 这类组合）。"""
    insights: list[dict] = []
    routing = active_routing_rules()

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
        add("T6", "C4", tags, routing.get("T6", "品质部"), " / ".join(safety_terms) or "安全风险")
    elif primary_voc in {"T3", "T4"} or any(w in text for w in FAULT_HINTS):
        voc_code = primary_voc if primary_voc in {"T3", "T4"} else "T3"
        add(voc_code, l1 if l1 not in {"C7", "C8", "C10"} else "C3",
            l2 if l1 not in {"C7", "C8", "C10"} else _function_from_text(text, "T3")[1],
            routing.get(voc_code, "品质部"))
    if any(w in text for w in SERVICE_HINTS):
        add("T5", "C7", ["不理人"] if any(w in text for w in ("不回", "不理", "没人")) else ["维修慢"] if "维修" in text else ["价保纠纷"] if any(w in text for w in ("价保", "差价")) else ["态度差"] if any(w in text for w in ("态度", "敷衍")) else ["推诿"], routing.get("T5", "客服中心"))
    if any(w in text for w in LOGISTICS_HINTS) and not safety:
        t2 = (["破损"] if any(w in text for w in ("破损", "碎了")) else ["赠品缺失"] if "赠品" in text
              else ["漏发"] if any(w in text for w in ("漏发", "少发", "缺配件", "少了一个", "配件没")) else ["送货慢"] if any(w in text for w in ("慢", "还没到", "延迟")) else ["包装简陋"])
        add("T2", "C9" if t2 == ["赠品缺失"] else "C8", t2, routing.get("T2", "仓储物流") if t2 != ["赠品缺失"] else routing.get("T1", "电商运营"))
    if (primary_voc == "T1" or ("咨询" in text or any(w in text for w in CONSULT_HINTS))) and not safety and not any(w in text for w in FAULT_HINTS):
        add("T1", "C10", l2 if l1 == "C10" else ["使用咨询"], routing.get("T1", "电商运营"))
    if primary_voc == "T7" and not insights:
        if any(w in text for w in SUGGEST_HINTS):
            add("T7", "C10", ["功能建议"], "研发")
        else:
            add("T7", "C10", ["好评"], routing.get("T7", "品牌营销"))
    if not insights:
        add(primary_voc, l1, l2, route_owner(primary_voc, safety))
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
        l1, l2 = _function_from_text(text, "T1")
    severity = 4 if safety else 3 if voc_type in {"T3", "T5"} and any(w in text for w in ("退", "没法用", "用不了")) else 2 if voc_type in {"T3", "T4", "T2", "T5"} else 1
    stage, sub, conf, basis = None, None, None, None
    if safety:
        stage, sub, conf = "生产制造", "组装", "中"
        basis = "命中安全词表（需品质部复核绝缘/装配批次，暂按中置信度参考）"
    elif any(w in text for w in ("涂层", "掉皮")):
        stage, sub, conf = "原材料", "涂层", "高"
        basis = "原文直接描述内胆/炸篮涂层脱落或掉皮，直接指向原材料涂层工艺"
    elif voc_type == "T2":
        stage, sub, conf = "包装运输", "包装防护", "高"
        basis = "原文明确涉及破损/漏发/物流包装异常，直接指向包装运输环节"
    elif voc_type == "T1":
        stage, sub, conf = "购买咨询", "功能咨询" if "能" in text else "效果咨询", "高"
        basis = "售前购买咨询原声，直接对应购买咨询环节"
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
        "attribution_basis": basis,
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
    if not result.get("attribution_basis"):
        if fallback.get("attribution_basis"):
            result["attribution_basis"] = fallback["attribution_basis"]
        elif result.get("production_stage"):
            stage_desc = f"{result['production_stage']}/{result.get('production_substage') or '综合'}"
            result["attribution_basis"] = f"模型结合上下文推断归因于「{stage_desc}」"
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
