"""数据导入蓝图：POST /api/dataset/import、POST /api/dataset/record

支持：
- 原有两行表头英文字段模板（.xlsx）
- 赛题「原声明细」A–J 列中文表头（.xlsx / .csv）
- 隐私脱敏（手机号 / 身份证 / 邮箱 / 订单号），默认按 PII_MASKING_ENABLED 开启
- 可选参数 auto_analyze=true：导入后自动触发后台异步打标任务
不认识的列会被忽略，不再因未知列名 500。
"""
from __future__ import annotations

import csv
import io
from datetime import datetime

import openpyxl
from flask import Blueprint, current_app, jsonify, request
from sqlalchemy.exc import SQLAlchemyError

from ..db import db
from ..models import DatasetInfo
from ..services.pii import mask_pii_text
from ..services.product_catalog import resolve_product
from ..services.taxonomy import brand_from_shop, clean_transcript, infer_touchpoint
from .analysis import start_analysis_job


def _invalidate_board_cache():
    # 导入或新增原声后，让页面聚合接口的进程内缓存立即失效（其余 worker 通过数据指纹自动感知）
    try:
        from .board_pages import invalidate
        invalidate()
    except Exception:  # noqa: BLE001
        pass

bp = Blueprint("dataset", __name__, url_prefix="/api/dataset")

REQUIRED_FIELDS = [
    "customer_transcript",
    "touchpoint",
    "category_l1",
    "category_l2",
    "category_l3",
    "sku",
    "platform",
]

FIELD_LABELS = {
    "customer_transcript": "客户原文",
    "touchpoint": "触点渠道",
    "category_l1": "一级分类",
    "category_l2": "二级分类",
    "category_l3": "三级分类",
    "sku": "SKU编码",
    "platform": "购买平台",
}

FIELD_ALIASES = {
    "customer_transcript": "customer_transcript",
    "customer_review": "customer_transcript",
    "客户评价": "customer_transcript",
    "客户原文": "customer_transcript",
    "原声内容": "customer_transcript",
    "touchpoint": "touchpoint",
    "触点渠道": "touchpoint",
    "source_form": "source_form",
    "原始形态": "source_form",
    "category_l1": "category_l1",
    "一级分类": "category_l1",
    "category_l2": "category_l2",
    "二级分类": "category_l2",
    "category_l3": "category_l3",
    "三级分类": "category_l3",
    "sku": "sku",
    "sku编码": "sku",
    "购买平台": "platform",
    "platform": "platform",
    "渠道": "platform",
    "商品id": "source_product_id",
    "商品 ID": "source_product_id",
    "商品ID": "source_product_id",
    "产品id": "source_product_id",
    "产品ID": "source_product_id",
    "product_id": "source_product_id",
    "source_product_id": "source_product_id",
    "原声情感": "source_sentiment",
    "source_sentiment": "source_sentiment",
    "原声类型": "source_voc_type",
    "source_voc_type": "source_voc_type",
    "原声日期": "complaint_time",
    "complaint_time": "complaint_time",
    "店铺名称": "shop_name",
    "shop_name": "shop_name",
    "商品标题": "item_title",
    "item_title": "item_title",
    "商品链接": "item_url",
    "item_url": "item_url",
    "原声id": "source_voc_id",
    "原声ID": "source_voc_id",
    "source_voc_id": "source_voc_id",
    "品牌": "brand",
    "brand": "brand",
}

ALLOWED_FIELDS = {column.name for column in DatasetInfo.__table__.columns} - {"id", "created_at"}


def _parse_bool(value, default: bool) -> bool:
    if value is None or value == "":
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in {"1", "true", "yes", "on"}


def _normalize_field(value):
    value = _clean_value(value)
    if value is None:
        return None
    compact = value.lower().replace(" ", "").replace("_", "")
    for alias, field in FIELD_ALIASES.items():
        if alias.lower().replace(" ", "").replace("_", "") == compact:
            return field
    return None


def _clean_value(value):
    if value is None:
        return None
    s = str(value).strip()
    return s if s else None


def _parse_datetime(value):
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value
    text = str(value).strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%Y/%m/%d %H:%M:%S", "%Y/%m/%d", "%Y.%m.%d"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00").replace(" ", "T"))
    except ValueError:
        return None


def _convert(value, field):
    if value is None:
        return None
    if field == "is_gift":
        if value in ("是", "true", "True", "TRUE", "1"):
            return True
        if value in ("否", "false", "False", "FALSE", "0"):
            return False
        return value
    if field in ("paid_amount", "original_amount"):
        try:
            return float(value)
        except ValueError:
            return None
    if field == "complaint_time":
        return _parse_datetime(value)
    if field in ("source_product_id", "source_voc_id", "sku"):
        return str(value).strip()
    return value


def _locate_header_row(rows):
    """rows: list[list]; return (index, mapped_fields)."""
    candidates = []
    for i, raw in enumerate(rows[:6]):
        values = [_normalize_field(v) for v in raw]
        if "customer_transcript" in values or "platform" in values or "source_voc_type" in values:
            return i, values
        if "source_product_id" in values:
            candidates.append((i, values))
    if candidates:
        return candidates[0]
    return None, None


def _read_tabular(file_storage):
    filename = (file_storage.filename or "").lower()
    payload = file_storage.read()
    if filename.endswith(".csv"):
        for encoding in ("utf-8-sig", "utf-8", "gbk"):
            try:
                text = payload.decode(encoding)
                break
            except UnicodeDecodeError:
                text = None
        if text is None:
            raise ValueError("CSV 编码无法识别，请使用 UTF-8 或 GBK")
        reader = csv.reader(io.StringIO(text))
        return [list(row) for row in reader]
    if filename.endswith(".xlsx"):
        wb = openpyxl.load_workbook(io.BytesIO(payload), data_only=True)
        ws = wb.active
        rows = []
        for r in range(1, ws.max_row + 1):
            rows.append([ws.cell(row=r, column=c).value for c in range(1, ws.max_column + 1)])
        return rows
    raise ValueError("仅支持 .xlsx 或 .csv 文件")


def _enrich_record(rec, mask_pii: bool = True):
    catalog = resolve_product(
        rec.get("source_product_id"),
        item_title=rec.get("item_title"),
        shop_name=rec.get("shop_name"),
    ) or {}
    for field in ("sku", "category_l1", "category_l2", "category_l3", "brand", "item_title"):
        if not rec.get(field) and catalog.get(field):
            rec[field] = catalog[field]
    if catalog.get("source_product_id"):
        rec["source_product_id"] = catalog["source_product_id"]
    if not rec.get("brand"):
        rec["brand"] = brand_from_shop(rec.get("shop_name"), rec.get("item_title"))

    raw, cleaned, turns = clean_transcript(rec.get("customer_transcript"))
    masked_hits = 0
    if mask_pii:
        if raw:
            raw, _, _ = mask_pii_text(raw)
        if cleaned:
            cleaned, masked_hits, _ = mask_pii_text(cleaned)
    if raw:
        rec.setdefault("customer_transcript_raw", raw)
    if cleaned:
        rec["customer_transcript"] = cleaned
        rec["turns"] = turns
    if not rec.get("touchpoint"):
        rec["touchpoint"] = infer_touchpoint(rec.get("source_voc_type"), rec.get("platform"))
    if not rec.get("platform"):
        rec["platform"] = "未提供"
    if rec.get("source_product_id") and not rec.get("sku"):
        rec["sku"] = rec["source_product_id"]
    if not rec.get("category_l1"):
        rec["category_l1"] = "其他"
        rec.setdefault("category_l2", "未识别")
        rec.setdefault("category_l3", "待人工确认")
    rec.setdefault("customer_transcript", "未提供客户原文")
    rec.setdefault("touchpoint", "S1")
    matched = bool(catalog.get("category_l3") and catalog.get("category_l3") != "待人工确认") or (
        rec.get("category_l3") not in {None, "待人工确认", "未识别"}
    )
    return rec, matched, masked_hits


def _allowed_rec(rec):
    return {k: v for k, v in rec.items() if k in ALLOWED_FIELDS and v is not None}


@bp.post("/record")
def insert_dataset_record():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify({"error": "请求体必须是 JSON 对象"}), 400

    rec = {}
    for key, value in payload.items():
        field = _normalize_field(key)
        if field not in ALLOWED_FIELDS:
            continue
        rec[field] = _convert(_clean_value(value) if field != "complaint_time" else value, field)

    if not rec.get("source_product_id") or not rec.get("customer_transcript"):
        return jsonify({"error": "商品 ID 和客户评价具体内容不能为空"}), 400

    mask_pii = _parse_bool(payload.get("mask_pii"), bool(current_app.config.get("PII_MASKING_ENABLED", True)))
    rec, matched, masked_hits = _enrich_record(rec, mask_pii=mask_pii)
    rec = _allowed_rec(rec)
    try:
        row = DatasetInfo(**rec)
        db.session.add(row)
        db.session.commit()
        _invalidate_board_cache()
    except SQLAlchemyError as exc:
        db.session.rollback()
        return jsonify({"error": f"写入数据库失败：{exc}"}), 500

    return jsonify(
        {
            "id": row.id,
            "source_product_id": row.source_product_id,
            "sku": row.sku,
            "category_l1": row.category_l1,
            "category_l2": row.category_l2,
            "category_l3": row.category_l3,
            "catalog_matched": matched,
            "pii_masked": masked_hits,
        }
    ), 201


@bp.post("/import")
def import_dataset():
    file = request.files.get("file")
    if file is None or file.filename == "":
        return jsonify({"error": "请上传 xlsx 或 csv 文件（字段名 file）"}), 400

    try:
        table = _read_tabular(file)
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:  # noqa: BLE001
        return jsonify({"error": f"文件解析失败：{exc}"}), 400

    header_idx, fields = _locate_header_row(table)
    if header_idx is None:
        return jsonify({"error": "未找到表头（应含 原声内容 / 渠道 / customer_transcript 等列）"}), 400

    mask_pii = _parse_bool(
        request.form.get("mask_pii") or request.args.get("mask_pii"),
        bool(current_app.config.get("PII_MASKING_ENABLED", True)),
    )
    auto_analyze = _parse_bool(
        request.form.get("auto_analyze") or request.args.get("auto_analyze"),
        False,
    )

    records = []
    for r, raw in enumerate(table[header_idx + 1 :], start=header_idx + 2):
        rec = {}
        for c, field in enumerate(fields):
            if not field or c >= len(raw):
                continue
            value = raw[c]
            clean = value if field == "complaint_time" else _clean_value(value)
            rec[field] = _convert(clean, field)
        if all(v is None or v == "" for v in rec.values()):
            continue
        records.append((r, rec))

    errors = []
    valid = []
    catalog_matched = 0
    catalog_unmatched = 0
    cleaned_br = 0
    pii_masked_rows = 0
    skipped_dup = 0
    seen_voc_ids = set()
    existing_ids = set()
    incoming_ids = [rec.get("source_voc_id") for _, rec in records if rec.get("source_voc_id")]
    if incoming_ids:
        existing_ids = {
            row[0]
            for row in db.session.query(DatasetInfo.source_voc_id)
            .filter(DatasetInfo.source_voc_id.in_(incoming_ids))
            .all()
        }

    for row_no, rec in records:
        voc_id = rec.get("source_voc_id")
        if voc_id and (voc_id in seen_voc_ids or voc_id in existing_ids):
            skipped_dup += 1
            continue
        if voc_id:
            seen_voc_ids.add(voc_id)
        original = rec.get("customer_transcript") or ""
        rec, matched, masked_hits = _enrich_record(rec, mask_pii=mask_pii)
        if original and ("<br" in str(original).lower() or "&lt;br" in str(original).lower()):
            cleaned_br += 1
        if masked_hits > 0:
            pii_masked_rows += 1
        catalog_matched += int(bool(matched))
        catalog_unmatched += int(not matched)
        missing = [f for f in REQUIRED_FIELDS if not rec.get(f)]
        if missing:
            labels = "、".join(FIELD_LABELS.get(f, f) for f in missing)
            errors.append({"row": row_no, "error": f"缺少必填字段：{labels}"})
            continue
        valid.append(_allowed_rec(rec))

    if not valid:
        return jsonify({
            "imported": 0, "errors": errors, "total": len(records),
            "skipped_dup": skipped_dup, "cleaned_br": cleaned_br,
            "pii_masked": pii_masked_rows,
        }), 400

    try:
        db.session.add_all(DatasetInfo(**rec) for rec in valid)
        db.session.commit()
        _invalidate_board_cache()
    except SQLAlchemyError as exc:
        db.session.rollback()
        return jsonify({"error": f"写入数据库失败：{exc}"}), 500

    analysis_job = None
    if auto_analyze:
        analysis_job = start_analysis_job(
            current_app._get_current_object(),
            limit=min(len(valid), 1000),
            prefer_cache=True,
        )

    unrecognized = [rec.get("item_title") or rec.get("source_product_id") for rec in valid if rec.get("category_l3") == "待人工确认"]
    return jsonify(
        {
            "imported": len(valid),
            "errors": errors,
            "total": len(records),
            "skipped_dup": skipped_dup,
            "cleaned_br": cleaned_br,
            "pii_masked": pii_masked_rows,
            "catalog_matched": catalog_matched,
            "catalog_unmatched": catalog_unmatched,
            "unrecognized": unrecognized[:20],
            "analysis_job": analysis_job,
            "analysis_job_id": analysis_job.get("job_id") if analysis_job else None,
            "quality": {
                "read": len(records),
                "imported": len(valid),
                "deduplicated": skipped_dup,
                "br_cleaned": cleaned_br,
                "pii_masked": pii_masked_rows,
                "category_recognized_rate": round(catalog_matched / max(len(records), 1), 3),
            },
        }
    )
