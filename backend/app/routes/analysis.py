"""客诉智能分析接口：
- POST /api/analysis/run（支持同步或 async=true 异步后台队列）
- GET  /api/analysis/jobs
- GET  /api/analysis/jobs/<job_id>
- POST /api/analysis/insights
"""
from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime
from pathlib import Path

from flask import Blueprint, current_app, jsonify, request
from sqlalchemy import exists

from ..db import db
from ..models import AnalysisJob, AnalysisResult, DatasetInfo
from ..models.analysis_insight import sync_analysis_insights
from ..services.complaint_analyzer import analyze_dataset_info, generate_complaint_insight, llm_settings
from ..services.taxonomy import enrich_analysis, rule_insight, rule_tag, safety_hit_terms

bp = Blueprint("analysis", __name__, url_prefix="/api/analysis")

CACHE_CANDIDATES = [
    Path(__file__).resolve().parents[3] / "seed" / "voc_demo_analysis.json",
    Path(__file__).resolve().parents[2] / "seed" / "voc_demo_analysis.json",
]


def _safety_rule(records: list[dict]) -> dict:
    """规则词典命中，独立于模型：漏电/起火/烫伤/爆炸等一律 P0。"""
    terms: list[str] = []
    count = 0
    for rec in records:
        hits = safety_hit_terms(rec.get("content") or rec.get("text") or "")
        if hits:
            count += 1
            for word in hits:
                if word not in terms:
                    terms.append(word)
    return {"hit": bool(count), "count": count, "terms": terms, "independent_of_model": True}


def _cache():
    for path in CACHE_CANDIDATES:
        if path.exists():
            try:
                return json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                return {}
    return {}


def _analysis_columns():
    return {column.name for column in AnalysisResult.__table__.columns} - {"id", "created_at"}


def _cached_tag(item: DatasetInfo) -> dict | None:
    cache = _cache()
    by_id = cache.get("by_source_voc_id") or {}
    by_text = cache.get("by_transcript") or {}
    if item.source_voc_id and item.source_voc_id in by_id:
        return by_id[item.source_voc_id]
    text = (item.customer_transcript or "").strip()
    if text and text in by_text:
        return by_text[text]
    return None


def _build_result_payload(item: DatasetInfo, structured=None, source="live") -> dict:
    if structured is not None:
        payload = structured.model_dump() if hasattr(structured, "model_dump") else dict(structured)
    else:
        payload = _cached_tag(item) or rule_tag(
            item.customer_transcript or "",
            category_l3=item.category_l3,
            source_voc_type=getattr(item, "source_voc_type", None),
            source_sentiment=getattr(item, "source_sentiment", None),
        )
        source = payload.get("model_name") or "rule/cache"
    payload = enrich_analysis(
        item.customer_transcript or "",
        payload,
        category_l3=item.category_l3,
        source_voc_type=getattr(item, "source_voc_type", None),
        source_sentiment=getattr(item, "source_sentiment", None),
    )
    payload["model_name"] = payload.get("model_name") or source
    allowed = _analysis_columns()
    return {k: v for k, v in payload.items() if k in allowed}


def _analyze_one(item: DatasetInfo, prefer_cache: bool = True) -> AnalysisResult:
    structured = None
    source = "live"
    cached = _cached_tag(item) if prefer_cache else None
    if cached:
        structured = cached
        source = "cache"
    else:
        try:
            structured = analyze_dataset_info(item)
        except Exception as exc:
            current_app.logger.warning("模型打标失败，使用规则兜底 dataset_info_id=%s: %s", item.id, exc)
            structured = None
            source = "rule"
    payload = _build_result_payload(item, structured, source=source)
    ar = AnalysisResult(dataset_info_id=item.id, **payload)
    db.session.add(ar)
    db.session.flush()
    sync_analysis_insights(ar)
    return ar


def _run_job_worker(app, job_id: str, limit: int, prefer_cache: bool) -> None:
    with app.app_context():
        job = db.session.get(AnalysisJob, job_id)
        if job is None:
            return
        job.status = "running"
        job.started_at = datetime.utcnow()
        db.session.commit()

        try:
            pending = (
                DatasetInfo.query
                .filter(~exists().where(AnalysisResult.dataset_info_id == DatasetInfo.id))
                .order_by(DatasetInfo.id)
                .limit(limit)
                .all()
            )
            job.total = len(pending)
            db.session.commit()

            errors: list[dict] = []
            for item in pending:
                try:
                    _analyze_one(item, prefer_cache=prefer_cache)
                    job.analyzed += 1
                    job.processed += 1
                    db.session.commit()
                except Exception as exc:  # noqa: BLE001
                    db.session.rollback()
                    job = db.session.get(AnalysisJob, job_id)
                    if job is None:
                        return
                    current = str(exc).strip() or exc.__class__.__name__
                    errors.append({"dataset_info_id": item.id, "error": current[:300]})
                    job.failed += 1
                    job.processed += 1
                    job.errors = errors[-50:]
                    db.session.commit()

            job.status = "completed" if (job.analyzed > 0 or job.failed == 0) else "failed"
            job.finished_at = datetime.utcnow()
            db.session.commit()
        except Exception as exc:  # noqa: BLE001
            db.session.rollback()
            job = db.session.get(AnalysisJob, job_id)
            if job is not None:
                job.status = "failed"
                job.error_message = str(exc)[:500]
                job.finished_at = datetime.utcnow()
                db.session.commit()


def start_analysis_job(app, limit: int = 100, prefer_cache: bool = True, created_by: str | None = None) -> dict:
    """创建异步分析任务并启动后台线程执行，返回任务字典。"""
    pending_count = (
        DatasetInfo.query
        .filter(~exists().where(AnalysisResult.dataset_info_id == DatasetInfo.id))
        .count()
    )
    job = AnalysisJob(
        id=uuid.uuid4().hex[:16],
        status="queued",
        total=min(pending_count, limit),
        processed=0,
        analyzed=0,
        failed=0,
        errors=[],
    )
    db.session.add(job)
    db.session.commit()
    payload = job.to_dict()

    worker = threading.Thread(
        target=_run_job_worker,
        args=(app, job.id, limit, prefer_cache),
        daemon=True,
        name=f"voc-analysis-{job.id}",
    )
    worker.start()
    return payload


@bp.get("/jobs")
def list_analysis_jobs():
    limit = min(max(request.args.get("limit", type=int) or 20, 1), 100)
    rows = AnalysisJob.query.order_by(AnalysisJob.created_at.desc()).limit(limit).all()
    remaining = (
        DatasetInfo.query
        .filter(~exists().where(AnalysisResult.dataset_info_id == DatasetInfo.id))
        .count()
    )
    return jsonify({"items": [row.to_dict() for row in rows], "remaining": remaining})


@bp.get("/jobs/<job_id>")
def get_analysis_job(job_id: str):
    job = db.session.get(AnalysisJob, job_id)
    if job is None:
        return jsonify({"error": "分析任务不存在"}), 404
    remaining = (
        DatasetInfo.query
        .filter(~exists().where(AnalysisResult.dataset_info_id == DatasetInfo.id))
        .count()
    )
    data = job.to_dict()
    data["remaining"] = remaining
    return jsonify(data)


@bp.post("/insights")
def complaint_insights():
    body = request.get_json(silent=True) or {}
    label = str(body.get("label") or "当前客诉集合").strip()[:200]
    raw_ids = body.get("dataset_info_ids")
    prefer_cache = bool(body.get("use_cache", True))
    if not isinstance(raw_ids, list):
        return jsonify({"error": "dataset_info_ids 必须是数组"}), 400
    try:
        ids = list(dict.fromkeys(int(value) for value in raw_ids))
    except (TypeError, ValueError):
        return jsonify({"error": "dataset_info_ids 只能包含整数"}), 400
    if not 1 <= len(ids) <= 200:
        return jsonify({"error": "每次请选择 1 到 200 条客诉"}), 400

    rows = DatasetInfo.query.filter(DatasetInfo.id.in_(ids)).all()
    by_id = {row.id: row for row in rows}
    records = []
    for item_id in ids:
        row = by_id.get(item_id)
        if row is None:
            continue
        records.append({
            "id": row.id,
            "content": row.customer_transcript,
            "category": "/".join(filter(None, [row.category_l1, row.category_l2, row.category_l3])),
            "sku": row.sku,
            "platform": row.platform,
            "touchpoint": row.touchpoint,
            "complaint_time": str(row.complaint_time or row.created_at),
        })
    if not records:
        return jsonify({"error": "没有找到可分析的客诉记录"}), 404

    settings = llm_settings()
    cached = (_cache().get("insights") or {}).get(label)
    insight = None
    source = "cache"
    if prefer_cache and cached:
        insight = cached
        source = "cache"
    else:
        try:
            generated = generate_complaint_insight(label, records)
            insight = generated.model_dump()
            source = "live"
        except Exception:
            current_app.logger.exception("聚合洞察失败，回退缓存/规则")
            insight = cached or rule_insight(label, records)
            source = "cache" if cached else "rule"

    return jsonify({
        **insight,
        "safety_rule": _safety_rule(records),
        "sample_count": len(records),
        "provider": settings["provider"] if source == "live" else ("缓存" if source == "cache" else "规则"),
        "model": settings["model"] if source == "live" else source,
        "cached": source != "live",
    })


@bp.post("/run")
def run_analysis():
    body = request.get_json(silent=True) or {}
    try:
        limit = int(body.get("limit", 100))
    except (TypeError, ValueError):
        return jsonify({"error": "limit 必须是整数"}), 400
    if not 1 <= limit <= 1000:
        return jsonify({"error": "limit 必须在 1 到 1000 之间"}), 400
    prefer_cache = bool(body.get("use_cache", True))
    async_mode = bool(body.get("async", False))

    if async_mode:
        job = start_analysis_job(
            current_app._get_current_object(),
            limit=limit,
            prefer_cache=prefer_cache,
        )
        return jsonify({"async": True, "job_id": job["id"], "job": job}), 202

    pending = (
        DatasetInfo.query
        .filter(~exists().where(AnalysisResult.dataset_info_id == DatasetInfo.id))
        .order_by(DatasetInfo.id)
        .limit(limit)
        .all()
    )
    analyzed = 0
    errors = []
    for item in pending:
        current_app.logger.info("开始分析 dataset_info_id=%s", item.id)
        try:
            _analyze_one(item, prefer_cache=prefer_cache)
            db.session.commit()
            analyzed += 1
        except Exception as exc:  # noqa: BLE001
            db.session.rollback()
            current = str(exc).strip() or exc.__class__.__name__
            current_app.logger.error("分析失败 dataset_info_id=%s: %s", item.id, current.splitlines()[0])
            errors.append({"dataset_info_id": item.id, "error": current[:500]})

    remaining = (
        DatasetInfo.query
        .filter(~exists().where(AnalysisResult.dataset_info_id == DatasetInfo.id))
        .count()
    )
    status = 200 if analyzed or not errors else 502
    return jsonify(
        {
            "requested": len(pending),
            "analyzed": analyzed,
            "failed": len(errors),
            "remaining": remaining,
            "errors": errors,
        }
    ), status
