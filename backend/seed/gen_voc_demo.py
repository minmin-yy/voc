"""生成赛题 A–J 列格式的小家电多品牌演示原声，以及规则预打标缓存。"""
from __future__ import annotations

import csv
import hashlib
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

from app.services.taxonomy import clean_transcript, rule_insight, rule_tag

SEED_DIR = Path(__file__).resolve().parent

BRANDS = [
    ("小熊电器", "小熊电器官方旗舰店", "小熊"),
    ("暖熊厨电", "暖熊厨电官方旗舰店", "暖熊"),
    ("禾田电器", "禾田电器京东自营", "禾田"),
    ("青禾生活", "青禾生活旗舰店", "青禾"),
    ("岚舍家电", "岚舍家电专卖店", "岚舍"),
]

CATEGORIES = [
    ("厨电", "锅煲类", "电饭煲", "3L 智能电饭煲 家用多功能", "DFB"),
    ("厨电", "西式类", "空气炸锅", "4.5L 空气炸锅 可视化", "KQZ"),
    ("厨电", "壶类", "电热水壶", "1.7L 电热水壶 304不锈钢", "SHM"),
    ("厨电", "电动类", "破壁机", "1.2L 破壁机 低音罩", "PBJ"),
    ("生活小家电", "环境电器", "加湿器", "4L 加湿器 上加水", "JSQ"),
    ("生活小家电", "清洁电器", "吸尘器", "无线吸尘器 家用", "XCQ"),
]

PLATFORMS = ["天猫", "淘宝", "京东", "抖音", "拼多多"]
SENTIMENTS = ["正向", "中性", "负向"]
REGIONS = ["华东", "华南", "华北", "西南", "华中"]
PRICE_BANDS = ["99-199", "199-299", "299-499", "499-799"]

TEMPLATES = {
    "T1": [
        "这个{spec}的内径多少？<br>能放几个鸡翅吗",
        "噪音大吗？晚上用会不会吵到家人",
        "请问容量是按熟食还是按米量算的",
        "有优惠吗？和官方店是不是同一款",
        "内胆是什么材质？304还是201不锈钢，会不会有味道",
        "上加水加湿器好装吗？要不要打孔，自己能安装吗",
        "现在有没有优惠券，和活动价差多少",
        "这个能做蛋糕吗？说明书里有没有食谱",
        "{brand}这款和另一款比哪个好用一些",
        "保修多久啊，配件坏了怎么换",
    ],
    "T3": [
        "用了两周内胆涂层就开始掉，饭都不敢吃了",
        "锅烂了<br>用不了<br>涂层掉皮掉到饭里",
        "加热到一半就跳了，米饭夹生",
        "机身有异响，声音越来越大",
        "按键失灵，怎么按都不启动",
        "不出雾了，加了水也没有效果",
        "吸尘器用了两周电池就充不进电了",
    ],
    "T4": [
        "死角太多，太难清洗了",
        "说明书看不懂，操作太复杂",
        "容量感觉有点虚标，装不了那么多",
        "一边焦一边生，火候不好掌握",
    ],
    "T2": [
        "收到外箱就瘪了，里面部件有裂痕",
        "物流太慢了，还少发了一个配件",
        "包装太简陋，杯体运送途中碎了",
        "到货破损，箱子都湿了",
    ],
    "T5": [
        "客服一直不回，问题都没人管",
        "售后推来推去，维修要等两周",
        "申请退货不理人，沟通成本太高",
    ],
    "T6": [
        "电热水壶底座摸上去麻手，是不是漏电？",
        "用的时候底座有点麻手，不敢再插电了<br>会不会漏电啊",
        "蒸汽喷出来把手烫到了，设计太危险",
        "开机有股焦糊味，还冒了一点烟，吓死了",
    ],
    "T7": [
        "用了两周，出雾很均匀，很满意，推荐家里买",
        "外观好看，容量也够，早餐完全够用",
        "噪音比想象中小，性价比不错",
    ],
}

COATING = [
    "用了没多久内胆涂层就开始掉，饭里都能看到皮",
    "锅底掉皮掉得好厉害，完全不敢给小孩用了",
    "3L电饭煲内胆不粘涂层脱落，越来越严重",
    "刚过一个月涂层就起泡掉了，质量不行",
    "内胆掉涂层，联系了也还没人给解决方案",
]

SAFETY = [
    "电热水壶底座摸着麻手，是不是漏电啊，不敢用了",
    "插上电底座会麻手，感觉漏电，请尽快处理",
    "烧水时外壳带电，手一碰就麻，太危险了",
    "底座耦合器那里有火花，会不会漏电烫伤",
    "蒸汽口设计不合理，倒水时差点烫伤手",
]

FRYER_CONSULT = [
    "这款空气炸锅内径多大，一次能放几个鸡翅？",
    "容量是4.5L，实际能放多少食物啊",
    "噪音大吗？开放式厨房会不会很吵",
    "能烤冻鸡翅吗，要不要提前解冻",
    "内壁尺寸能放进家用烤架吗",
    "锅体是什么材质，涂层是不是食品级的",
    "现在这款有优惠吗，满减能用吗",
]

BREAKAGE = [
    "京东发来的破壁机杯体都裂了，包装太简单",
    "收到玻璃/杯身破损，箱子里全是渣",
    "物流暴力，杯体碎了一块，客服还不回",
    "包装防护几乎没有，到货杯体破损",
]


def _voc_id(tag: str, idx: int) -> str:
    return hashlib.md5(f"lingji-demo|{tag}|{idx}".encode()).hexdigest()


def _url(pid: str) -> str:
    return f"https://detail.example.com/item.htm?id={pid}"


def build_catalog() -> list[dict]:
    catalog = []
    pid = 88001001
    for brand, shop, prefix in BRANDS:
        for l1, l2, l3, title, sku_pre in CATEGORIES:
            pid += 1
            item_title = f"{prefix}{title}"
            catalog.append({
                "source_product_id": str(pid),
                "brand": brand,
                "shop_name": shop,
                "item_title": item_title,
                "category_l1": l1,
                "category_l2": l2,
                "category_l3": l3,
                "sku": f"{sku_pre}-{prefix}-{l3}",
                "spec": title.split()[0],
                "price": random.choice([129, 169, 199, 259, 329, 399]),
                "monthly_sales": random.randint(800, 6000),
            })
    return catalog


def _pick_catalog(catalog, brand=None, category=None, platform=None):
    rows = catalog
    if brand:
        rows = [r for r in rows if r["brand"] == brand]
    if category:
        rows = [r for r in rows if r["category_l3"] == category]
    return random.choice(rows)


def _date_in(year, month, rnd):
    start = datetime(year, month, 1)
    if month == 12:
        end = datetime(year + 1, 1, 1)
    else:
        end = datetime(year, month + 1, 1)
    delta = int((end - start).total_seconds())
    return start + timedelta(seconds=rnd.randint(0, delta - 1))


def _row(catalog_item, text, voc_type_name, sentiment, when, platform, idx, tag):
    raw = text
    _, cleaned, turns = clean_transcript(raw)
    return {
        "渠道": platform,
        "原声情感": sentiment,
        "原声类型": voc_type_name,
        "原声日期": when.strftime("%Y-%m-%d %H:%M:%S"),
        "原声内容": raw,
        "店铺名称": catalog_item["shop_name"],
        "商品id": catalog_item["source_product_id"],
        "商品标题": catalog_item["item_title"],
        "商品链接": _url(catalog_item["source_product_id"]),
        "原声id": _voc_id(tag, idx),
        "_meta": {
            "brand": catalog_item["brand"],
            "category_l3": catalog_item["category_l3"],
            "cleaned": cleaned,
        },
    }


def generate(n: int = 600, seed: int = 42) -> tuple[list[dict], list[dict], dict]:
    rnd = random.Random(seed)
    catalog = build_catalog()
    rows: list[dict] = []
    idx = 0

    def add(item, text, type_name, sentiment, when, platform, tag):
        nonlocal idx
        idx += 1
        rows.append(_row(item, text, type_name, sentiment, when, platform, idx, tag))

    # Story 1: 暖熊厨电 电饭煲 涂层 7-10 月上升 8,15,24,32 (scaled) — use slightly smaller: 6,10,16,22
    coat_plan = {7: 6, 8: 10, 9: 16, 10: 22}
    for month, count in coat_plan.items():
        item = _pick_catalog(catalog, brand="暖熊厨电", category="电饭煲")
        for _ in range(count):
            add(item, rnd.choice(COATING), "投诉", "负向", _date_in(2026, month, rnd),
                rnd.choice(["天猫", "淘宝", "京东"]), "coat")

    # Story 2: 禾田 电热水壶 漏电/烫伤 共 9 条，散落 8-10 月
    kettle = _pick_catalog(catalog, brand="禾田电器", category="电热水壶")
    for i in range(9):
        month = [8, 8, 9, 9, 9, 10, 10, 10, 10][i]
        text = SAFETY[i % len(SAFETY)]
        typ = "投诉"
        add(kettle, text, typ, "负向", _date_in(2026, month, rnd),
            rnd.choice(["京东", "天猫"]), "safe")

    # Story 3: 空气炸锅咨询约占该品类 35%，跨品牌
    fryer_consult_n = 42
    for _ in range(fryer_consult_n):
        item = _pick_catalog(catalog, category="空气炸锅")
        add(item, rnd.choice(FRYER_CONSULT), "咨询", "中性",
            _date_in(2026, rnd.randint(5, 10), rnd), rnd.choice(PLATFORMS), "fryerq")

    # Story 4: 青禾 破壁机 京东 9 月破损 + 客服不回
    blender = _pick_catalog(catalog, brand="青禾生活", category="破壁机")
    for i in range(16):
        text = BREAKAGE[i % len(BREAKAGE)]
        add(blender, text, "投诉", "负向", _date_in(2026, 9, rnd), "京东", "break")

    # Fill the rest to reach n, with monthly coverage and type mix
    type_plan = [
        ("T1", "咨询", "中性", 0.38),
        ("T3", "投诉", "负向", 0.20),
        ("T4", "评价", "负向", 0.10),
        ("T2", "投诉", "负向", 0.07),
        ("T5", "投诉", "负向", 0.06),
        ("T7", "评价", "正向", 0.07),
        ("T3", "评价", "负向", 0.12),
    ]
    # already have some rows; compute remaining
    remaining = max(0, n - len(rows))
    # ensure every month has base volume
    months = [5, 6, 7, 8, 9, 10]
    # weight later months slightly higher so trends exist besides stories
    month_weights = {5: 0.12, 6: 0.14, 7: 0.16, 8: 0.18, 9: 0.20, 10: 0.20}
    for i in range(remaining):
        typ, type_name, sentiment, _ = rnd.choices(type_plan, weights=[t[3] for t in type_plan])[0]
        month = rnd.choices(months, weights=[month_weights[m] for m in months])[0]
        item = _pick_catalog(catalog)
        tmpl = rnd.choice(TEMPLATES[typ])
        text = tmpl.format(spec=item["spec"], brand=item["brand"])
        # 故意 5% 情感口径不一致
        if typ in {"T3", "T4", "T5"} and rnd.random() < 0.05:
            sentiment = "中性"
        platform = item["shop_name"] and ("京东" if "京东" in item["shop_name"] and rnd.random() < 0.5 else rnd.choice(PLATFORMS))
        add(item, text, type_name, sentiment, _date_in(2026, month, rnd), platform, "fill")

    # 2% 重复行（相同原声id）用于演示去重：复制最后 12 条
    dup_source = rows[:12]
    for i, src in enumerate(dup_source):
        clone = dict(src)
        rows.append(clone)

    # shuffle but keep dups
    body = rows[:-12]
    rnd.shuffle(body)
    rows = body + rows[-12:]

    analysis = {"by_source_voc_id": {}, "by_transcript": {}, "insights": {}}
    unique_for_analysis = []
    seen = set()
    for rec in rows:
        voc_id = rec["原声id"]
        if voc_id in seen:
            continue
        seen.add(voc_id)
        unique_for_analysis.append(rec)
        cleaned = rec["_meta"]["cleaned"]
        tagged = rule_tag(
            cleaned,
            category_l3=rec["_meta"]["category_l3"],
            source_voc_type=rec["原声类型"],
            source_sentiment=rec["原声情感"],
        )
        analysis["by_source_voc_id"][voc_id] = tagged
        analysis["by_transcript"][cleaned] = tagged

    for label in ("电饭煲", "电热水壶", "空气炸锅", "破壁机", "加湿器", "吸尘器"):
        samples = [
            {"content": r["_meta"]["cleaned"], "text": r["_meta"]["cleaned"]}
            for r in unique_for_analysis if r["_meta"]["category_l3"] == label
        ]
        if samples:
            analysis["insights"][label] = rule_insight(label, samples)

    # strip meta for csv
    csv_rows = [{k: v for k, v in rec.items() if not k.startswith("_")} for rec in rows]
    return catalog, csv_rows, analysis, unique_for_analysis


def write_files(n: int = 600) -> tuple[Path, Path, Path]:
    catalog, csv_rows, analysis, _ = generate(n=n)
    catalog_path = SEED_DIR / "catalog_demo.csv"
    voc_path = SEED_DIR / "voc_demo.csv"
    analysis_path = SEED_DIR / "voc_demo_analysis.json"
    with catalog_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(catalog[0].keys()))
        writer.writeheader()
        writer.writerows(catalog)
    fields = ["渠道", "原声情感", "原声类型", "原声日期", "原声内容", "店铺名称", "商品id", "商品标题", "商品链接", "原声id"]
    with voc_path.open("w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields)
        writer.writeheader()
        writer.writerows(csv_rows)
    analysis_path.write_text(json.dumps(analysis, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"catalog={len(catalog)} voc={len(csv_rows)} unique={len(analysis['by_source_voc_id'])}")
    return catalog_path, voc_path, analysis_path


if __name__ == "__main__":
    write_files()
