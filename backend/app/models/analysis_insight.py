"""观点级独立表：将一条原声拆解出的多个观点独立入库，支持按观点维度精确统计。"""
from __future__ import annotations

from sqlalchemy import BigInteger, Boolean, DateTime, ForeignKey, String, Text, func
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column

from ..db import db


class AnalysisInsight(db.Model):
    __tablename__ = "analysis_insight"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    analysis_result_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("analysis_result.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    dataset_info_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("dataset_info.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    phrase: Mapped[str | None] = mapped_column(Text)
    voc_type: Mapped[str | None] = mapped_column(String(16), index=True)
    function_tag_l1: Mapped[str | None] = mapped_column(String(30), index=True)
    function_tag_l2: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    part_name: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    owner_dept: Mapped[str | None] = mapped_column(String(50), index=True)
    rule_hit: Mapped[bool] = mapped_column(Boolean, default=False, server_default="false")
    safety_rule_terms: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    created_at: Mapped[object] = mapped_column(DateTime, nullable=False, server_default=func.now())

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "analysis_result_id": self.analysis_result_id,
            "dataset_info_id": self.dataset_info_id,
            "phrase": self.phrase,
            "voc_type": self.voc_type,
            "function_tag_l1": self.function_tag_l1,
            "function_tag_l2": self.function_tag_l2 or [],
            "part_name": self.part_name or [],
            "owner_dept": self.owner_dept,
            "rule_hit": bool(self.rule_hit),
            "safety_rule_terms": self.safety_rule_terms or [],
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


def sync_analysis_insights(analysis_result) -> int:
    """将 analysis_result.insights JSONB 同步写入 analysis_insight 独立表。"""
    if analysis_result is None or not analysis_result.id:
        return 0
    AnalysisInsight.query.filter_by(analysis_result_id=analysis_result.id).delete(synchronize_session=False)
    items = analysis_result.insights if isinstance(analysis_result.insights, list) else []
    created = 0
    for item in items:
        if not isinstance(item, dict):
            continue
        tags_l2 = item.get("function_tag_l2")
        if isinstance(tags_l2, str):
            tags_l2 = [tags_l2]
        parts = item.get("part_name")
        if isinstance(parts, str):
            parts = [parts]
        terms = item.get("safety_rule_terms")
        if isinstance(terms, str):
            terms = [terms]
        row = AnalysisInsight(
            analysis_result_id=analysis_result.id,
            dataset_info_id=analysis_result.dataset_info_id,
            phrase=str(item.get("phrase") or item.get("summary") or "")[:500] or None,
            voc_type=item.get("voc_type") or analysis_result.voc_type,
            function_tag_l1=item.get("function_tag_l1") or analysis_result.function_tag_l1,
            function_tag_l2=list(tags_l2) if tags_l2 else [],
            part_name=list(parts) if parts else [],
            owner_dept=item.get("owner_dept") or analysis_result.owner_dept,
            rule_hit=bool(item.get("rule_hit")),
            safety_rule_terms=list(terms) if terms else [],
        )
        db.session.add(row)
        created += 1
    return created
