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
            .all()
        )
        if safety_rows:
            ev = [r.id for r in safety_rows]
            brands = sorted({r.brand for r in safety_rows if r.brand})
            cats = sorted({r.category_l3 for r in safety_rows if r.category_l3})
            db.session.add(ActionCard(
                title=f"{'、'.join(cats) or '电热水壶'} · 底座漏电/烫伤风险",
                issue_key="|".join(["电热水壶", "底座", "漏电"]),
                brand="、".join(brands) or "禾田电器",
                category_l3=cats[0] if cats else "电热水壶",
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
            .filter(DatasetInfo.brand == "暖熊厨电", DatasetInfo.category_l3 == "电饭煲")
            .filter(DatasetInfo.customer_transcript.ilike("%涂层%"))
            .all()
        )
        if coat_rows:
            ev = [r.id for r in coat_rows]
            db.session.add(ActionCard(
                title="暖熊厨电 · 电饭煲内胆涂层脱落",
                issue_key="电饭煲|涂层",
                brand="暖熊厨电",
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
            .filter(DatasetInfo.brand == "青禾生活", DatasetInfo.category_l3 == "破壁机")
            .filter(DatasetInfo.customer_transcript.ilike("%破损%") | DatasetInfo.customer_transcript.ilike("%碎了%") | DatasetInfo.customer_transcript.ilike("%裂了%"))
            .all()
        )
        if break_rows:
            ev = [r.id for r in break_rows]
            db.session.add(ActionCard(
                title="青禾生活 · 破壁机到货破损与客服不回",
                issue_key="破壁机|破损|客服",
                brand="青禾生活",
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
