"""生成赛题 A–J 列格式的小熊电器（单品牌、多渠道多店铺）演示原声，以及规则预打标缓存。"""
from __future__ import annotations

import csv
import hashlib
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

from app.services.taxonomy import clean_transcript, rule_insight, rule_tag

SEED_DIR = Path(__file__).resolve().parent

BRAND = "小熊电器"
# 单品牌多店铺：渠道 → 店铺
SHOPS = {
    "天猫": "小熊电器官方旗舰店",
    "淘宝": "小熊电器淘宝企业店",
    "京东": "小熊电器京东自营旗舰店",
    "拼多多": "小熊电器拼多多官方旗舰店",
    "抖音": "小熊电器抖音官方旗舰店",
    "小红书": "小熊电器小红书官方店",
    "企业客服电话": "小熊电器官方客服热线",
}

CATEGORIES = [
    ("厨电", "锅煲类", "电饭煲", "3L 智能电饭煲 家用多功能", "DFB"),
    ("厨电", "西式类", "空气炸锅", "4.5L 空气炸锅 可视化", "KQZ"),
    ("厨电", "壶类", "电热水壶", "1.7L 电热水壶 304不锈钢", "SHM"),
    ("厨电", "电动类", "破壁机", "1.2L 破壁机 低音罩", "PBJ"),
    ("厨电", "锅煲类", "电炖锅", "2L 电炖锅 陶瓷内胆", "DDG"),
    ("厨电", "西式类", "电饼铛", "双面加热 电饼铛 加深烤盘", "DBC"),
    ("生活小家电", "环境电器", "加湿器", "4L 加湿器 上加水", "JSQ"),
    ("生活小家电", "清洁电器", "吸尘器", "无线吸尘器 家用", "XCQ"),
    ("生活小家电", "衣物护理", "挂烫机", "手持挂烫机 大蒸汽", "GTJ"),
]

PLATFORMS = ["天猫", "淘宝", "京东", "拼多多", "抖音", "小红书", "企业客服电话"]
PLATFORM_WEIGHTS = [0.22, 0.14, 0.24, 0.12, 0.12, 0.08, 0.08]
ALL_CATS = [c[2] for c in CATEGORIES]
KITCHEN = ["电饭煲", "空气炸锅", "电热水壶", "破壁机", "电炖锅", "电饼铛"]

# 主题：(名称, 期望 voc 代码, 可选原声类型, 原声情感, 权重, 适用品类, 文本)
THEMES = [
    # —— 售前咨询（购买阻力）——
    ("容量咨询", "T1", ["咨询", "问大家"], "中性", 5, ALL_CATS, [
        "{spec}一家三口够用吗", "这个容量实际能装多少，按米量还是熟食算", "内径多大？我家的蒸架放得进去不",
        "单身狗一个人用会不会太大了", "最多能放几个人的量啊"]),
    ("材质咨询", "T1", ["咨询", "问大家"], "中性", 3, KITCHEN, [
        "内胆是什么材质的，304还是201", "接触食物的部分是食品级的吗", "新机会不会有味道，要怎么开锅",
        "陶瓷内胆会不会裂，可以直接放冰箱吗"]),
    ("价格咨询", "T1", ["咨询"], "中性", 3, ALL_CATS, [
        "现在下单有优惠券吗，直播间价格是不是更便宜", "跟官方旗舰店是同一款吗，价格差这么多",
        "双11还会降价吗，现在买亏不亏", "满减能叠加店铺券吗"]),
    ("功能咨询", "T1", ["咨询", "问大家"], "中性", 4, ALL_CATS, [
        "能预约定时吗，早上起来直接吃那种", "这个能做酸奶吗", "能不能烤红薯，要多久",
        "可以做蛋糕吗，有没有食谱", "能炖燕窝吗，火力会不会太猛"]),
    ("噪音咨询", "T1", ["咨询", "问大家"], "中性", 2, ["破壁机", "吸尘器", "加湿器", "空气炸锅"], [
        "晚上用会不会很吵，宝宝睡眠浅", "噪音大概多少分贝", "开放式厨房用吵不吵"]),
    ("清洁咨询", "T1", ["咨询", "问大家"], "中性", 2, ALL_CATS, [
        "好清洗吗，内胆能拆下来不", "能进洗碗机吗", "清洁起来麻不麻烦，有没有死角"]),
    ("耗电咨询", "T1", ["咨询"], "中性", 2, ALL_CATS, [
        "功率多大，一次大概几度电", "开一晚上耗电多少", "老小区电路能带得动吗，功率多少"]),
    ("联网咨询", "T1", ["咨询"], "中性", 2, ["电饭煲", "空气炸锅", "加湿器", "吸尘器"], [
        "能连手机App远程控制吗", "支持小爱同学吗，WiFi是2.4G还是5G", "App里有菜谱吗，联网要不要会员"]),
    ("保修咨询", "T1", ["咨询"], "中性", 2, ALL_CATS, [
        "保修多久，有问题是上门还是寄修", "电机质保几年", "七天无理由吗，拆封了还能退不"]),
    ("安装咨询", "T1", ["咨询", "问大家"], "中性", 1, ["加湿器", "吸尘器", "挂烫机"], [
        "需要自己组装吗，老人会不会弄", "上加水怎么加，好装吗", "挂烫机的杆子怎么装"]),
    # —— 产品故障 ——
    ("不加热", "T3", ["投诉", "评价", "售后工单"], "负向", 3, ["电饭煲", "电热水壶", "电炖锅", "电饼铛"], [
        "用了不到一个月就不加热了", "插上电指示灯亮但是不加热，煮了半小时米还是生的",
        "加热慢得离谱，烧一壶水要二十分钟"]),
    ("异响噪音", "T3", ["投诉", "评价", "追评"], "负向", 3, ["破壁机", "吸尘器", "空气炸锅", "加湿器"], [
        "机身有异响，咔咔咔的", "噪音大到邻居来敲门", "用了两周声音越来越大，像拖拉机"]),
    ("按键失灵", "T3", ["投诉", "售后工单"], "负向", 2, ALL_CATS, [
        "按键失灵，怎么按都没反应", "触摸屏不灵，按好几下才不启动", "开机没反应，换了插座也一样"]),
    ("漏水", "T3", ["投诉", "退货原因"], "负向", 2, ["加湿器", "挂烫机", "电热水壶", "破壁机"], [
        "水箱漏水，桌子上全是水", "底部一直漏水，地板都泡了", "密封圈不严，打豆浆漏汁"]),
    ("联网失败", "T3", ["投诉", "评价"], "负向", 2, ["电饭煲", "空气炸锅", "加湿器", "吸尘器"], [
        "App一直连不上，配网失败十几次", "联网失败，客服让重置也没用", "用两天就掉线，远程控制形同虚设"]),
    ("异味", "T3", ["评价", "退货原因", "追评"], "负向", 2, KITCHEN + ["加湿器"], [
        "一股塑料味，开了好几次锅还有", "新机异味很重，煮出来的东西都有味", "塑料味太大了，不敢给孩子用"]),
    ("耗电", "T3", ["评价", "追评"], "负向", 1, ["加湿器", "电饼铛", "挂烫机", "吸尘器"], [
        "太费电了，这个月电费多了五十", "耗电太快，充满电十分钟就没了", "续航太拉胯，一个房间都吸不完"]),
    ("外观色差", "T3", ["评价", "退货原因"], "负向", 2, ALL_CATS, [
        "实物有色差，跟图片完全两个颜色", "收到就有划痕，像是二手的", "颜色和详情页差太多，奶白变成米黄"]),
    ("挂烫机故障", "T3", ["投诉", "评价"], "负向", 1, ["挂烫机"], [
        "不出蒸汽，等了五分钟还是干的", "喷嘴堵了，蒸汽断断续续"]),
    ("吸尘器衰减", "T3", ["投诉", "评价"], "负向", 1, ["吸尘器"], [
        "吸力变小了，滤网洗了也没用", "电池充不进电了，才用两个月"]),
    ("加湿器故障", "T3", ["投诉", "评价"], "负向", 1, ["加湿器"], [
        "不出雾了，加了水也没效果", "雾量越来越小，最后直接不出雾"]),
    ("糊底", "T3", ["评价", "追评"], "负向", 1, ["电饭煲", "电炖锅", "电饼铛"], [
        "每次煮饭都糊底，刷都刷不掉", "炖汤糊底了，温控有问题吧"]),
    # —— 使用体验 ——
    ("清洁难", "T4", ["评价", "追评"], "负向", 3, ALL_CATS, [
        "死角太多，太难清洗了", "清洗麻烦，刀头那里根本刷不到", "不好清洗，每次洗比做饭还累"]),
    ("说明书", "T4", ["评价", "咨询转投诉"], "负向", 2, ALL_CATS, [
        "说明书看不懂，全是图标没有文字", "说明书写得太简单了，功能都不会用", "看不懂说明书，按了半天不知道哪个是预约"]),
    ("操作复杂", "T4", ["评价"], "负向", 1, ALL_CATS, [
        "操作太复杂了，老人根本不会用", "机身太重，单手拿不动", "电源线太短，必须插排"]),
    ("容量虚标", "T4", ["评价", "退货原因"], "负向", 1, ["电饭煲", "空气炸锅", "电炖锅", "加湿器"], [
        "容量虚标，说4.5L实际装不了多少", "容量感觉有点虚标，两个人都不够"]),
    # —— 物流与交付 ——
    ("物流破损", "T2", ["投诉", "退货原因"], "负向", 2, ALL_CATS, [
        "到货外箱就瘪了，机身磕坏一块，破损严重", "快递暴力，盖子碎了", "收到时包装破损，里面配件散了一箱子"]),
    ("送货慢", "T2", ["投诉", "评价"], "负向", 2, ALL_CATS, [
        "下单一周了还没到，物流信息不更新", "发货太慢了，说好48小时发货", "配送太慢了，等得花都谢了"]),
    ("配件缺失", "T2", ["投诉", "售后工单"], "负向", 2, ALL_CATS, [
        "少发了一个量杯", "缺配件，蒸架没有", "打开发现少了一个刷头，配件没给齐"]),
    ("赠品未发", "T2", ["投诉"], "负向", 2, ALL_CATS, [
        "说好的赠品没发，直播间说送硅胶垫", "赠品漏了，说要等活动结束统一补发", "下单页写送清洁剂，赠品一个都没有"]),
    # —— 售后服务 ——
    ("客服不回", "T5", ["投诉", "售后工单"], "负向", 2, ALL_CATS, [
        "客服一直不回，问题都没人管", "留言三天了不理人", "申请退货不理人，沟通成本太高"]),
    ("客服态度", "T5", ["投诉", "企业客服电话"], "负向", 2, ALL_CATS, [
        "客服态度很差，问两句就不耐烦", "售后敷衍，一直让我自己找原因", "态度极差，还说是我不会用"]),
    ("维修慢", "T5", ["售后工单", "投诉"], "负向", 1, ALL_CATS, [
        "寄修半个月了还没修好，维修要等两周", "售后推来推去，维修慢得要命"]),
    ("价保", "T5", ["投诉", "售后工单"], "负向", 2, ALL_CATS, [
        "刚买三天就降价50，申请价保被拒", "差价不给退，说活动不参与价保", "隔壁直播间便宜80，退差价推来推去"]),
    # —— 表扬与建议 ——
    ("表扬", "T7", ["评价", "追评"], "正向", 6, ALL_CATS, [
        "颜值很高，放厨房很好看，推荐", "用了一个月了很满意，煮饭香", "性价比高，比之前那个好用多了",
        "送给爸妈的，老人说操作简单很喜欢", "噪音比想象中小，回购第二台了", "出雾很均匀，宝宝房间用很满意",
        "吸力很足，猫毛一下就吸干净了，五星好评", "蒸汽很大，衬衫两下就平了，不错", "炖汤很香，陶瓷内胆好清洗，超爱"]),
    ("建议需求", "T7", ["建议", "评价", "追评"], "中性", 2, ALL_CATS, [
        "建议加个预约功能，早上起来就能喝", "希望出个大容量的，三口之家有点小", "要是能连App就更好了",
        "建议内胆加刻度线，加水不好把握", "期待出个白色款，现在颜色有点老气"]),
]

COATING = [
    "用了没多久内胆涂层就开始掉，饭里都能看到皮",
    "锅底掉皮掉得好厉害，完全不敢给小孩用了",
    "3L电饭煲内胆不粘涂层脱落，越来越严重",
    "刚过一个月涂层就起泡掉了，质量不行",
    "内胆掉涂层，联系了也还没人给解决方案",
    "涂层一块一块地掉<br>这吃进肚子里怎么办<br>要求换内胆",
    "追评：用了40天内胆涂层全花了，之前给的好评收回",
    "米饭里有黑色碎片，仔细一看是涂层",
    "涂层掉了申请换内胆，说要自费😡",
    "内胆涂层鼓包，煮粥的时候一直往下掉",
]

SAFETY = [
    "电热水壶底座摸着麻手，是不是漏电啊，不敢用了",
    "插上电底座会麻手，感觉漏电，请尽快处理",
    "烧水时外壳带电，手一碰就麻，太危险了",
    "底座耦合器那里有火花，会不会漏电烫伤",
    "蒸汽口设计不合理，倒水时差点烫伤手",
    "家里老人说烧水的时候手麻了一下，疑似漏电<br>已经拔掉不敢用",
    "壶身底部漏电，测电笔一测就亮",
]

FRYER_SMOKE = [
    "空气炸锅第一次用就冒烟，一股焦糊味",
    "炸鸡翅的时候突然冒烟，焦糊味很重，吓得赶紧拔了",
]

FRYER_CONSULT = [
    "这款空气炸锅内径多大，一次能放几个鸡翅？",
    "容量是4.5L，实际能放多少食物啊",
    "噪音大吗？开放式厨房会不会很吵",
    "能烤冻鸡翅吗，要不要提前解冻",
    "内壁尺寸能放进家用烤架吗",
    "锅体是什么材质，涂层是不是食品级的",
    "现在这款有优惠吗，满减能用吗",
    "能放下一只整鸡吗？大概几斤的",
    "可视化窗口好清洗吗，会不会起雾看不清",
    "炸薯条要不要放油，一次能炸多少",
    "两个人用4.5L够吗还是买6L的",
    "功率多大，跟烤箱比哪个省电",
]

BREAKAGE = [
    "京东发来的破壁机杯体都裂了，包装太简单",
    "收到玻璃/杯身破损，箱子里全是渣",
    "物流暴力，杯体碎了一块，客服还不回",
    "包装防护几乎没有，到货杯体破损",
    "杯体破损<br>申请补发三天没人理",
]

NEG_PREFIX = ["无语了，", "真的会谢，", "家人们谁懂啊，", "唉，", "第一次给差评，", "气死了！"]
NEG_EMOJI = ["😡", "😤", "🙄", "😭", "💔", "！！！"]
POS_PREFIX = ["家人们，", "真心话，", "第二次买了，", "买给我妈的，"]
POS_EMOJI = ["👍", "❤️", "😄", "✨", "💯"]
NEU_PREFIX = ["你好，", "请问一下，", "亲，", "想问下，"]
NEU_EMOJI = ["🤔", "🙏", "~"]
TYPOS = [("非常", "灰常"), ("怎么", "肿么"), ("这样", "酱紫"), ("什么", "神马"), ("东西", "东东")]


def _voc_id(tag: str, idx: int) -> str:
    return hashlib.md5(f"lingji-demo|{tag}|{idx}".encode()).hexdigest()


def _url(pid: str) -> str:
    return f"https://detail.example.com/item.htm?id={pid}"


def build_catalog(rnd: random.Random | None = None) -> list[dict]:
    rnd = rnd or random.Random(7)
    catalog = []
    pid = 88001001
    for platform, shop in SHOPS.items():
        for l1, l2, l3, title, sku_pre in CATEGORIES:
            pid += 1
            catalog.append({
                "source_product_id": str(pid),
                "brand": BRAND,
                "shop_name": shop,
                "item_title": f"小熊{title}",
                "category_l1": l1,
                "category_l2": l2,
                "category_l3": l3,
                "sku": f"{sku_pre}-小熊-{l3}",
                "spec": title.split()[0],
                "price": rnd.choice([129, 169, 199, 259, 329, 399]),
                "monthly_sales": rnd.randint(800, 6000),
                "_platform": platform,
            })
    return catalog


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
            "tag": tag,
        },
    }


def _style(text: str, sentiment: str, platform: str, type_name: str, rnd: random.Random) -> str:
    """口语化：前缀、emoji、错别字、<br> 多行、追评、来电转写、小红书话题。"""
    if sentiment == "负向":
        prefix, emoji = NEG_PREFIX, NEG_EMOJI
    elif sentiment == "正向":
        prefix, emoji = POS_PREFIX, POS_EMOJI
    else:
        prefix, emoji = NEU_PREFIX, NEU_EMOJI
    if rnd.random() < 0.18:
        text = rnd.choice(prefix) + text
    if rnd.random() < 0.16:
        text = text + rnd.choice(emoji)
    if rnd.random() < 0.08:
        for a, b in TYPOS:
            if a in text:
                text = text.replace(a, b, 1)
                break
    if "<br>" not in text and "，" in text and rnd.random() < 0.15:
        text = text.replace("，", "<br>", 1)
    if type_name == "追评" and not text.startswith("追评"):
        text = f"追评：用了{rnd.choice([15, 20, 30, 45, 60])}天，" + text
    if platform == "企业客服电话":
        text = f"客户来电：{text}<br>坐席：已记录，48小时内回电"
    elif platform == "小红书" and rnd.random() < 0.6:
        text = rnd.choice(["#小家电测评# ", "#好物分享# ", "#避雷# " if sentiment == "负向" else "#厨房好物# "]) + text
    return text


def generate(n: int = 1000, seed: int = 42) -> tuple[list[dict], list[dict], dict]:
    rnd = random.Random(seed)
    catalog = build_catalog(rnd)
    rows: list[dict] = []
    idx = 0

    def pick(category, platform):
        return next(r for r in catalog if r["category_l3"] == category and r["_platform"] == platform)

    def chan(choices=None):
        return rnd.choice(choices) if choices else rnd.choices(PLATFORMS, weights=PLATFORM_WEIGHTS)[0]

    def add(item, text, type_name, sentiment, when, platform, tag, styled=True):
        nonlocal idx
        idx += 1
        if styled:
            text = _style(text, sentiment, platform, type_name, rnd)
        rows.append(_row(item, text, type_name, sentiment, when, platform, idx, tag))

    # Story 1：小熊 电饭煲 内胆涂层脱落，7–10 月持续上升
    for month, count in {7: 9, 8: 15, 9: 24, 10: 34}.items():
        for _ in range(count):
            p = chan(["天猫", "淘宝", "京东", "抖音", "拼多多"])
            add(pick("电饭煲", p), rnd.choice(COATING), rnd.choice(["投诉", "投诉", "评价", "追评", "退货原因"]), "负向",
                _date_in(2026, month, rnd), p, "coat")

    # Story 2：小熊 电热水壶 漏电/烫伤（P0，规则一票置顶），8–10 月逐月增加
    for i, month in enumerate([8, 8, 8, 9, 9, 9, 9, 10, 10, 10, 10, 10, 10, 10]):
        p = chan(["京东", "天猫", "企业客服电话"])
        add(pick("电热水壶", p), SAFETY[i % len(SAFETY)], rnd.choice(["投诉", "售后工单"]), "负向", _date_in(2026, month, rnd),
            p, "safe", styled=False)
    # 第二条安全线（小）：小熊 空气炸锅 冒烟/焦糊味，验证规则跨品类生效
    for i in range(2):
        add(pick("空气炸锅", "抖音"), FRYER_SMOKE[i], "投诉", "负向", _date_in(2026, 10, rnd), "抖音", "smoke", styled=False)

    # Story 3：小熊 空气炸锅售前咨询（购买阻力），多渠道
    for _ in range(70):
        p = chan()
        add(pick("空气炸锅", p), rnd.choice(FRYER_CONSULT), rnd.choice(["咨询", "咨询", "问大家"]), "中性",
            _date_in(2026, rnd.randint(5, 10), rnd), p, "fryerq")

    # Story 4：小熊 破壁机 京东 9 月到货破损 + 客服不回（行动卡已关闭，10 月无复发）
    for i in range(24):
        add(pick("破壁机", "京东"), BREAKAGE[i % len(BREAKAGE)], rnd.choice(["投诉", "退货原因"]), "负向", _date_in(2026, 9, rnd), "京东", "break")

    # 其余：按主题权重铺满 6 个月
    months = [5, 6, 7, 8, 9, 10]
    month_weights = [0.13, 0.15, 0.16, 0.18, 0.19, 0.19]
    weights = [t[4] for t in THEMES]
    remaining = max(0, n - len(rows))
    for _ in range(remaining):
        name, voc, types, sentiment, _w, cats, texts = rnd.choices(THEMES, weights=weights)[0]
        category = rnd.choice(cats)
        type_name = rnd.choice(types)
        platform = chan()
        if type_name == "企业客服电话":
            platform, type_name = "企业客服电话", "投诉"
        if type_name == "咨询转投诉":
            type_name = "投诉"
        if platform == "企业客服电话" and type_name in {"评价", "追评", "问大家"}:
            type_name = "咨询" if voc == "T1" else "投诉"
        item = pick(category, platform)
        text = rnd.choice(texts).format(spec=item["spec"], brand=item["brand"])
        s = sentiment
        if voc in {"T3", "T4", "T5", "T2"} and rnd.random() < 0.05:
            s = "中性"  # 故意 5% 情感口径不一致，演示模型复核
        add(item, text, type_name, s, _date_in(2026, rnd.choices(months, weights=month_weights)[0], rnd), platform, "fill:" + name)

    # 2% 重复行（相同原声id）用于演示去重
    dup_n = max(1, n // 50)
    dups = [dict(r) for r in rows[:dup_n]]
    rnd.shuffle(rows)
    rows = rows + dups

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

    for label in ALL_CATS:
        samples = [
            {"content": r["_meta"]["cleaned"], "text": r["_meta"]["cleaned"]}
            for r in unique_for_analysis if r["_meta"]["category_l3"] == label
        ]
        if samples:
            analysis["insights"][label] = rule_insight(label, samples)

    # strip meta for csv
    csv_rows = [{k: v for k, v in rec.items() if not k.startswith("_")} for rec in rows]
    return catalog, csv_rows, analysis, unique_for_analysis


def write_files(n: int = 1000) -> tuple[Path, Path, Path]:
    catalog, csv_rows, analysis, _ = generate(n=n)
    catalog_path = SEED_DIR / "catalog_demo.csv"
    voc_path = SEED_DIR / "voc_demo.csv"
    analysis_path = SEED_DIR / "voc_demo_analysis.json"
    with catalog_path.open("w", encoding="utf-8-sig", newline="") as fh:
        cat_rows = [{k: v for k, v in rec.items() if not k.startswith("_")} for rec in catalog]
        writer = csv.DictWriter(fh, fieldnames=list(cat_rows[0].keys()))
        writer.writeheader()
        writer.writerows(cat_rows)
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
