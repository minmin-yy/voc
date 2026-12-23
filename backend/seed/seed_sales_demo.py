"""生成「销售与活动复盘」演示数据（销售额 / 订单量 / 双11 活动）。

全部为演示数据，不是小熊电器的真实店铺销售：
- 总量锚点：小熊电器官网 2020-11-11 战报「截至2020年11月11日24点，全网销售额突破3.18亿元」
  https://www.bears.com.cn/news/newsinfo/25/79.html
- 2025、2026 年双11 未检索到小熊电器公开的销售额数值，因此用 2020 年公开量级做示意。
- 品类 × 平台拆分：按演示数据集（排除 DEMO-IMPORT- 演示导入样例）中各品类、平台的原声条数占比。
- 分天节奏：按公开的 2026 双11 节点设定的示意权重（10-07 星图监测起点、10-20 天猫正式开售、
  11-09 天猫「巅峰价」、11-11 收官），不是真实分天销售。
- 客单价：取演示数据集中该品类实付金额（paid_amount）的平均值，订单量 = 销售额 / 客单价。

存储：
- sales_metric：month 列为 varchar(7)，只能存 YYYY-MM，因此按 月 × 品类 × 平台 汇总写入，sku='DEMO-SALES'
- marketing_campaign.notes：JSON，内含 daily 分天明细（一天 × 品类 × 平台 的销售额与订单量）
- marketing_campaign：name 以「【演示数据】」开头，notes 存 JSON（公开数据、生成逻辑、节奏假设）

用法：cd /opt/lingji-voc/backend && .venv/bin/python -m seed.seed_sales_demo
可重复执行：每次先删除 sku='DEMO-SALES' 的行和「【演示数据】」活动，再重新写入。
"""
from __future__ import annotations

import json
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

SKU_TAG = "DEMO-SALES"
CAMPAIGN_PREFIX = "【演示数据】"
ANCHOR_GMV = 318_000_000.0  # 2020 官方战报：全网销售额突破 3.18 亿元
START = date(2026, 10, 7)
END = date(2026, 11, 11)
SALE_START = date(2026, 10, 20)  # 天猫 2026 双11 正式开售
SALES_PLATFORMS = ["天猫", "淘宝", "京东", "抖音", "拼多多"]

PUBLIC_SOURCES = [
    {
        "year": "2026",
        "text": "天猫双11竞速榜：石头、科沃斯、小熊、苏泊尔、九阳稳居小家电成交额前十",
        "metric": "排名（前十，未公布具体名次与金额）",
        "date": "2026-11-16",
        "source": "央广网（来源：东方网）",
        "url": "http://www.cnr.cn/shanghai/shzx/zq/20261116/t20261116_527874968.shtml",
    },
    {
        "year": "2025",
        "text": "截至11月6日14:30，京东竞速榜双11家电品牌销售榜养生壶品类第一；天猫双11茶壶热卖榜前二均为小熊电器",
        "metric": "品类榜单排名",
        "date": "2025-11-07",
        "source": "投资界 / 新浪科技转载稿",
        "url": "https://news.pedaily.cn/20251107/117615.shtml",
    },
    {
        "year": "2025",
        "text": "2025 年第四季度营业收入 15.39 亿元（公司整体，含线上线下与海外，非双11口径）",
        "metric": "季度营业收入",
        "date": "2026-04-09",
        "source": "小熊电器 2025 年年度报告（巨潮资讯）",
        "url": "https://disc.static.szse.cn/disc/disk03/finalpage/2026-04-09/42636117-04dd-43fc-bd5b-89ef334500a5.PDF",
    },
    {
        "year": "2023",
        "text": "截至11月3日23:59，养生壶、电煮锅、电热饭盒、电动打蛋器等品类销售额在天猫、京东均排名第一；破壁机天猫渠道同比增长76.4%",
        "metric": "品类排名 / 同比",
        "date": "2023-11-08",
        "source": "太平洋科技（出处：快科技）",
        "url": "https://news.pconline.com.cn/1680/16803696.html",
    },
    {
        "year": "2022",
        "text": "截至2022年11月11日24点，全渠道销售额同比增长40%；电热水壶、电蒸锅、足浴器等9大品类同比增长超100%",
        "metric": "销售额同比（未披露金额）",
        "date": "2022-11-15",
        "source": "小熊电器官网",
        "url": "https://www.bears.com.cn/news/newsinfo/25/276.html",
    },
    {
        "year": "2020",
        "text": "截至2020年11月11日24点，全网销售额突破3.18亿元",
        "metric": "全网销售额（本页演示总量的量级锚点）",
        "date": "2020-11-11",
        "source": "小熊电器官网",
        "url": "https://www.bears.com.cn/news/newsinfo/25/79.html",
    },
]


def day_weight(d: date) -> tuple[float, str]:
    """示意节奏权重与阶段名。"""
    if d < SALE_START:
        return 0.6, "预售/预热期"
    if d <= date(2026, 10, 21):
        return 1.8, "开售高峰"
    if d <= date(2026, 10, 31):
        return 1.0, "平销期"
    if d <= date(2026, 11, 8):
        return 0.9, "返场期"
    if d <= date(2026, 11, 10):
        return 1.5, "巅峰价"
    return 2.2, "双11当天"


def allocate(total: int, weights: dict) -> dict:
    """按权重把整数 total 分配到各键，最大余数法保证合计不变。"""
    s = sum(weights.values()) or 1
    raw = {k: total * v / s for k, v in weights.items()}
    base = {k: int(v) for k, v in raw.items()}
    rest = total - sum(base.values())
    for k in sorted(raw, key=lambda k: raw[k] - base[k], reverse=True)[:rest]:
        base[k] += 1
    return base


def build():
    from app.models import DatasetInfo

    rows = DatasetInfo.query.all()
    rows = [r for r in rows if not (r.source_voc_id or "").startswith("DEMO-IMPORT-")]
    cat_counts: dict[str, int] = defaultdict(int)
    plat_counts: dict[str, int] = defaultdict(int)
    paid: dict[str, list[float]] = defaultdict(list)
    for r in rows:
        cat_counts[r.category_l3 or "未分类"] += 1
        if r.platform in SALES_PLATFORMS:
            plat_counts[r.platform] += 1
        if r.paid_amount is not None:
            paid[r.category_l3 or "未分类"].append(float(r.paid_amount))
    avg_paid = {c: (sum(v) / len(v) if v else 200.0) for c, v in paid.items()}

    days = [START + timedelta(days=i) for i in range((END - START).days + 1)]
    total_gmv = int(round(ANCHOR_GMV))
    day_gmv = allocate(total_gmv, {d: day_weight(d)[0] for d in days})

    daily_rows = []
    for d in days:
        cat_gmv = allocate(day_gmv[d], dict(cat_counts))
        for c, g in cat_gmv.items():
            plat_gmv = allocate(g, {p: plat_counts.get(p, 0) for p in SALES_PLATFORMS})
            for p, gp in plat_gmv.items():
                daily_rows.append([d.isoformat(), c, p, gp, int(round(gp / avg_paid.get(c, 200.0)))])

    monthly: dict[tuple, list] = defaultdict(lambda: [0.0, 0])
    for d, c, p, g, o in daily_rows:
        k = (d[:7], c, p)
        monthly[k][0] += g
        monthly[k][1] += o
    records = [
        {"month": m, "category_l3": c, "platform": p, "sku": SKU_TAG, "gmv": float(g), "order_count": o}
        for (m, c, p), (g, o) in sorted(monthly.items())
    ]
    meta = {
        "demo": True,
        "label": "演示数据",
        "anchor": {
            "value_yuan": ANCHOR_GMV,
            "text": "截至2020年11月11日24点，全网销售额突破3.18亿元",
            "source": "小熊电器官网 2020-11-11 战报",
            "url": "https://www.bears.com.cn/news/newsinfo/25/79.html",
        },
        "period": {"start": START.isoformat(), "end": END.isoformat(), "sale_start": SALE_START.isoformat()},
        "voc_rows_used": len(rows),
        "category_share": dict(cat_counts),
        "platform_share": dict(plat_counts),
        "avg_paid": {c: round(v, 2) for c, v in avg_paid.items()},
        "phases": [{"date": d.isoformat(), "phase": day_weight(d)[1], "weight": day_weight(d)[0]} for d in days],
        "method": [
            "总量：取小熊电器 2020 年官方双11战报「全网销售额突破3.18亿元」作为量级锚点；2025、2026 年双11 未检索到公开销售额。",
            "品类拆分：按演示数据集 1000 条原声中各品类的条数占比分配。",
            "平台拆分：按原声中天猫、淘宝、京东、抖音、拼多多五个销售平台的条数占比分配（小红书、企业客服电话不计入销售平台）。",
            "分天节奏：按公开的 2026 双11 节点设定示意权重（10-07 至 10-19 预热 0.6，10-20 至 10-21 开售 1.8，10-22 至 10-31 平销 1.0，11-01 至 11-08 返场 0.9，11-09 至 11-10 巅峰价 1.5，11-11 当天 2.2）。",
            "订单量：销售额 ÷ 该品类在演示数据集中的平均实付金额。",
        ],
        "public_sources": PUBLIC_SOURCES,
        "daily_columns": ["date", "category_l3", "platform", "gmv", "order_count"],
        "daily": daily_rows,
    }
    return records, meta


def seed():
    from app import create_app
    from app.db import db
    from app.models import MarketingCampaign, SalesMetric

    app = create_app()
    with app.app_context():
        records, meta = build()
        db.session.query(SalesMetric).filter(SalesMetric.sku == SKU_TAG).delete()
        db.session.query(MarketingCampaign).filter(MarketingCampaign.name.like(CAMPAIGN_PREFIX + "%")).delete(synchronize_session=False)
        for rec in records:
            db.session.add(SalesMetric(**rec))
        db.session.add(MarketingCampaign(
            name=CAMPAIGN_PREFIX + "2026 双11 大促（10-07 至 11-11）",
            platform=None,
            category_l3=None,
            promo_type="大促（618/双11）",
            start_date=START,
            end_date=END,
            exposure_count=None,
            order_count=sum(r["order_count"] for r in records),
            notes=json.dumps(meta, ensure_ascii=False),
        ))
        db.session.commit()
        print(f"seeded sales_metric rows={len(records)} gmv={sum(r['gmv'] for r in records):.0f} orders={sum(r['order_count'] for r in records)}")


if __name__ == "__main__":
    seed()
