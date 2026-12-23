"""销量分母与营销活动复盘模型：支持每千单客诉率与活动前后对比分析。"""
from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..db import db


class SalesMetric(db.Model):
    __tablename__ = "sales_metric"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    month: Mapped[str] = mapped_column(String(7), nullable=False, index=True)  # YYYY-MM
    category_l3: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    sku: Mapped[str | None] = mapped_column(String(80), index=True)
    platform: Mapped[str] = mapped_column(String(50), nullable=False, default="全部")
    order_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    gmv: Mapped[float | None] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "month": self.month,
            "category_l3": self.category_l3,
            "sku": self.sku,
            "platform": self.platform,
            "order_count": self.order_count,
            "gmv": self.gmv,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class MarketingCampaign(db.Model):
    __tablename__ = "marketing_campaign"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    platform: Mapped[str | None] = mapped_column(String(50))
    category_l3: Mapped[str | None] = mapped_column(String(80))
    promo_type: Mapped[str | None] = mapped_column(String(50))
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    exposure_count: Mapped[int | None] = mapped_column(Integer)
    order_count: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, default=datetime.utcnow)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "name": self.name,
            "platform": self.platform,
            "category_l3": self.category_l3,
            "promo_type": self.promo_type,
            "start_date": self.start_date.isoformat() if self.start_date else None,
            "end_date": self.end_date.isoformat() if self.end_date else None,
            "exposure_count": self.exposure_count,
            "order_count": self.order_count,
            "notes": self.notes,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
