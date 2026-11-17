"""一键重置并灌入演示原声与预分析缓存。

用法（在 backend 目录下，按实际数据库端口设置 DB_PORT）：

    DB_PORT=55433 .venv/bin/python -m seed.load_demo
"""
from __future__ import annotations

import csv
import json
import sys
from pathlib import Path

SEED_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SEED_DIR.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from seed.gen_voc_demo import write_files  # noqa: E402


def _ensure_files():
    voc = SEED_DIR / "voc_demo.csv"
    catalog = SEED_DIR / "catalog_demo.csv"
    analysis = SEED_DIR / "voc_demo_analysis.json"
    if not (voc.exists() and catalog.exists() and analysis.exists()):
        write_files()
    return catalog, voc, analysis


REGIONS = [("华东", ["上海", "江苏", "浙江", "山东", "安徽"]), ("华南", ["广东", "福建", "广西"]), ("华北", ["北京", "河北", "天津", "山西"]),
           ("华中", ["湖北", "湖南", "河南"]), ("西南", ["四川", "重庆", "云南"]), ("西北", ["陕西", "甘肃"]), ("东北", ["辽宁", "黑龙江"])]
REGION_W = [30, 22, 14, 13, 11, 5, 5]


def _mock_crm(rec: dict) -> dict:
    """演示用：按原声 id 确定性模拟“订单/会员系统关联”字段，用于客户画像、生命周期、订单交易看板。"""
    import hashlib
    import random
    rnd = random.Random(int(hashlib.md5(str(rec.get("source_voc_id") or rec.get("customer_transcript")).encode()).hexdigest()[:8], 16))
    text = rec.get("customer_transcript") or ""
    vtype = rec.get("source_voc_type") or ""
    region, provinces = rnd.choices(REGIONS, weights=REGION_W)[0]
    price = rnd.choice([129, 169, 199, 259, 329, 399])
    promo = rnd.choices(["日常价", "满减", "直播间专享", "百亿补贴", "大促（618/双11）", "会员价"], weights=[30, 20, 18, 12, 14, 6])[0]
    discount = {"日常价": 1.0, "满减": 0.88, "直播间专享": 0.8, "百亿补贴": 0.75, "大促（618/双11）": 0.82, "会员价": 0.9}[promo]
    if "咨询" in vtype or vtype == "问大家":
        life = "售前咨询"
    elif any(w in text for w in ("破损", "碎了", "少发", "赠品", "还没到", "发货", "物流", "快递", "缺配件")):
        life = "签收 7 天内"
    elif any(w in text for w in ("涂层", "掉皮", "一个月", "两周", "40天")):
        life = rnd.choice(["使用 1–3 个月", "使用 1–3 个月", "使用 7–30 天"])
    else:
        life = rnd.choices(["使用 7–30 天", "使用 1–3 个月", "使用 3–12 个月", "使用 1 年以上"], weights=[30, 35, 25, 10])[0]
    month = int(str(rec.get("complaint_time") or "2026-08")[5:7] or 8)
    return {
        "region": region, "province": rnd.choice(provinces),
        "city_tier": rnd.choices(["一线", "新一线", "二线", "三线", "四线及以下"], weights=[18, 24, 22, 20, 16])[0],
        "gender": rnd.choices(["女", "男"], weights=[63, 37])[0],
        "age": rnd.choices(["18-24", "25-30", "31-40", "41-50", "50+"], weights=[14, 30, 32, 16, 8])[0],
        "use_scene": rnd.choice(["一人食", "三口之家", "有娃家庭", "租房党", "送父母", "办公室"]),
        "user_type": rnd.choices(["新客", "复购老客", "礼品购买"], weights=[55, 33, 12])[0],
        "member_level": rnd.choices(["普通会员", "银卡", "金卡", "非会员"], weights=[40, 22, 10, 28])[0],
        "price_band": "99-199" if price < 200 else "199-299" if price < 300 else "299-499",
        "paid_amount": round(price * discount, 2), "original_amount": price, "promo_type": promo,
        "warranty_status": "售前" if life == "售前咨询" else ("在保" if life != "使用 1 年以上" else rnd.choice(["在保", "过保"])),
        "is_gift": rnd.random() < 0.08,
        "duration_to_complaint": {"售前咨询": "未购买", "签收 7 天内": "0-7天"}.get(life, life.replace("使用 ", "")),
        "lifecycle_stage": life,
        "product_season": rnd.choice(["四季款", "秋冬款", "春夏款"]),
        "complaint_season": {3: "春", 4: "春", 5: "春", 6: "夏", 7: "夏", 8: "夏", 9: "秋", 10: "秋", 11: "秋"}.get(month, "冬"),
    }


def load():
    catalog_path, voc_path, analysis_path = _ensure_files()
    from app import create_app
    from app.db import db
    from app.models import ActionCard, AnalysisResult, DatasetInfo, ProductCatalogLite
    from app.routes.dataset import _allowed_rec, _enrich_record, _convert, _normalize_field, ALLOWED_FIELDS
    from app.services.taxonomy import enrich_analysis, rule_tag

    app = create_app()
    with app.app_context():
        # 演示环境允许整库重置原声/分析/行动卡/lite 目录
        db.session.query(AnalysisResult).delete()
        db.session.query(ActionCard).delete()
        db.session.query(DatasetInfo).delete()
        db.session.query(ProductCatalogLite).delete()
        db.session.commit()

        with catalog_path.open(encoding="utf-8-sig", newline="") as fh:
            for rec in csv.DictReader(fh):
                rec["price"] = float(rec["price"]) if rec.get("price") else None
                rec["monthly_sales"] = int(rec["monthly_sales"]) if rec.get("monthly_sales") else None
                db.session.add(ProductCatalogLite(**{k: v for k, v in rec.items() if v not in (None, "")}))
        db.session.commit()

        analysis = json.loads(analysis_path.read_text(encoding="utf-8"))
        by_id = analysis.get("by_source_voc_id") or {}
        imported = 0
        skipped = 0
        seen = set()
        with voc_path.open(encoding="utf-8-sig", newline="") as fh:
            for rec in csv.DictReader(fh):
                mapped = {}
                for key, value in rec.items():
                    field = _normalize_field(key)
                    if not field:
                        continue
                    mapped[field] = _convert(value, field)
                voc_id = mapped.get("source_voc_id")
                if voc_id and voc_id in seen:
                    skipped += 1
                    continue
                if voc_id:
                    seen.add(voc_id)
                mapped, _ = _enrich_record(mapped)
                for key, value in _mock_crm(mapped).items():
                    mapped.setdefault(key, value)
                mapped = _allowed_rec(mapped)
                row = DatasetInfo(**mapped)
                db.session.add(row)
                db.session.flush()
                tagged = by_id.get(voc_id) or rule_tag(
                    row.customer_transcript or "",
                    category_l3=row.category_l3,
                    source_voc_type=row.source_voc_type,
                    source_sentiment=row.source_sentiment,
                )
                tagged = enrich_analysis(
                    row.customer_transcript or "",
                    tagged,
                    category_l3=row.category_l3,
                    source_voc_type=row.source_voc_type,
                    source_sentiment=row.source_sentiment,
                )
                tagged["model_name"] = tagged.get("model_name") or "rule/cache"
                allowed = {c.name for c in AnalysisResult.__table__.columns} - {"id", "created_at", "dataset_info_id"}
                db.session.add(AnalysisResult(dataset_info_id=row.id, **{k: v for k, v in tagged.items() if k in allowed}))
                imported += 1
        db.session.commit()

        # 预置一张 P0 安全行动卡，方便首页和行动中心首屏可见
        safety_rows = (
            DatasetInfo.query
            .join(AnalysisResult, AnalysisResult.dataset_info_id == DatasetInfo.id)
            .filter(AnalysisResult.is_safety.is_(True))
            .filter(DatasetInfo.category_l3 == "电热水壶")
            .all()
        )
        if safety_rows:
            ev = [r.id for r in safety_rows]
            db.session.add(ActionCard(
                title="小熊电热水壶 · 底座漏电/烫伤风险",
                issue_key="|".join(["电热水壶", "底座", "漏电"]),
                brand="小熊电器",
                category_l3="电热水壶",
                owner_dept="品质部",
                priority="P0",
                risk_score=1000 + len(ev),
                evidence_ids=ev,
                root_cause_hypothesis="用户反馈底座麻手/漏电，数量虽少但触发安全一票否决，疑似绝缘或耦合器问题，待质检确认。",
                suggestions=["隔离相关批次并复核安规测试", "客服对来访统一升级并引导停用"],
                status="待确认",
                baseline_count=len(ev),
            ))
            db.session.commit()

        coat_rows = (
            DatasetInfo.query
            .filter(DatasetInfo.category_l3 == "电饭煲")
            .filter(DatasetInfo.customer_transcript.ilike("%涂层%"))
            .all()
        )
        if coat_rows:
            ev = [r.id for r in coat_rows]
            db.session.add(ActionCard(
                title="小熊电饭煲 · 内胆涂层脱落",
                issue_key="电饭煲|涂层",
                brand="小熊电器",
                category_l3="电饭煲",
                owner_dept="品质部",
                priority="P1",
                risk_score=200 + len(ev),
                evidence_ids=ev,
                root_cause_hypothesis="7–10 月涂层脱落原声持续上升，怀疑某批次不粘涂层工艺或来料变更，待改进措施落地后观察是否回落。",
                suggestions=["追溯 7 月后内胆供应商批次", "暂停问题批次出货", "详情页与客服同步涂层保修口径"],
                status="待验证",
                baseline_count=len(ev),
            ))

        break_rows = (
            DatasetInfo.query
            .filter(DatasetInfo.category_l3 == "破壁机", DatasetInfo.platform == "京东")
            .filter(DatasetInfo.customer_transcript.ilike("%破损%") | DatasetInfo.customer_transcript.ilike("%碎了%") | DatasetInfo.customer_transcript.ilike("%裂了%"))
            .all()
        )
        if break_rows:
            ev = [r.id for r in break_rows]
            db.session.add(ActionCard(
                title="小熊破壁机 · 京东到货破损与客服不回",
                issue_key="破壁机|破损|客服",
                brand="小熊电器",
                category_l3="破壁机",
                owner_dept="仓储物流",
                priority="P2",
                risk_score=80 + len(ev),
                evidence_ids=ev,
                root_cause_hypothesis="京东渠道 9 月集中出现杯体破损，同时客服响应缺失，物流包装与售后协同都需补位。",
                suggestions=["加厚杯体包装与防撞衬垫", "破损来访 2 小时内必回并先行补发"],
                status="已关闭",
                baseline_count=len(ev),
            ))
        db.session.commit()

        print(f"seeded voc={imported} skipped_dup={skipped} safety={len(safety_rows)} coat={len(coat_rows)} break={len(break_rows)}")


if __name__ == "__main__":
    load()
