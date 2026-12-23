"""行动卡：问题 → 证据 → 责任部门 → 状态闭环。"""
from __future__ import annotations

from datetime import date

from sqlalchemy import BigInteger, Date, DateTime, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from ..db import db


class ActionCard(db.Model):
    __tablename__ = "action_card"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    issue_key: Mapped[str | None] = mapped_column(Text)
    brand: Mapped[str | None] = mapped_column(String(50))
    category_l3: Mapped[str | None] = mapped_column(String(50))
    owner_dept: Mapped[str | None] = mapped_column(String(50))
    priority: Mapped[str | None] = mapped_column(String(10))
    risk_score: Mapped[object | None] = mapped_column(Numeric(10, 2))
    evidence_ids: Mapped[list | None] = mapped_column(ARRAY(BigInteger))
    root_cause_hypothesis: Mapped[str | None] = mapped_column(Text)
    suggestions: Mapped[object | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="待确认")
    due_date: Mapped[object | None] = mapped_column(Date)
    baseline_count: Mapped[int | None] = mapped_column(BigInteger)
    created_at: Mapped[object] = mapped_column(DateTime, nullable=False, server_default=func.now())
    updated_at: Mapped[object] = mapped_column(DateTime, nullable=False, server_default=func.now(), onupdate=func.now())

    def _reminder_fields(self) -> dict:
        if self.status == "已关闭":
            return {"days_remaining": None, "is_overdue": False, "reminder_status": "已关闭"}
        if not self.due_date:
            return {"days_remaining": None, "is_overdue": False, "reminder_status": "未设截止日"}
        due = self.due_date.date() if hasattr(self.due_date, "date") else self.due_date
        delta = (due - date.today()).days
        if delta < 0:
            return {"days_remaining": delta, "is_overdue": True, "reminder_status": "已逾期"}
        if delta <= 3:
            return {"days_remaining": delta, "is_overdue": False, "reminder_status": "即将到期"}
        return {"days_remaining": delta, "is_overdue": False, "reminder_status": "正常"}

    def to_dict(self) -> dict:
        reminder = self._reminder_fields()
        return {
            "id": self.id,
            "title": self.title,
            "issue_key": self.issue_key,
            "brand": self.brand,
            "category_l3": self.category_l3,
            "owner_dept": self.owner_dept,
            "priority": self.priority,
            "risk_score": float(self.risk_score) if self.risk_score is not None else None,
            "evidence_ids": self.evidence_ids or [],
            "root_cause_hypothesis": self.root_cause_hypothesis,
            "suggestions": self.suggestions or [],
            "status": self.status,
            "due_date": self.due_date.isoformat() if self.due_date else None,
            "baseline_count": self.baseline_count,
            "created_at": self.created_at.isoformat(sep=" ", timespec="seconds") if self.created_at else None,
            "updated_at": self.updated_at.isoformat(sep=" ", timespec="seconds") if self.updated_at else None,
            **reminder,
        }
