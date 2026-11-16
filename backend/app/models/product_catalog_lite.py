"""行业商品主数据（不依赖外部 product_catalog 库）。"""
from sqlalchemy import Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from ..db import db


class ProductCatalogLite(db.Model):
    __tablename__ = "product_catalog_lite"

    source_product_id: Mapped[str] = mapped_column(String(50), primary_key=True)
    brand: Mapped[str | None] = mapped_column(String(50))
    shop_name: Mapped[str | None] = mapped_column(String(100))
    item_title: Mapped[str | None] = mapped_column(Text)
    category_l1: Mapped[str | None] = mapped_column(String(50))
    category_l2: Mapped[str | None] = mapped_column(String(50))
    category_l3: Mapped[str | None] = mapped_column(String(50))
    sku: Mapped[str | None] = mapped_column(String(50))
    spec: Mapped[str | None] = mapped_column(String(80))
    price: Mapped[object | None] = mapped_column(Numeric(10, 2))
    monthly_sales: Mapped[int | None] = mapped_column(Integer)

    def to_dict(self) -> dict:
        return {
            "source_product_id": self.source_product_id,
            "brand": self.brand,
            "shop_name": self.shop_name,
            "item_title": self.item_title,
            "category_l1": self.category_l1,
            "category_l2": self.category_l2,
            "category_l3": self.category_l3,
            "sku": self.sku,
            "spec": self.spec,
            "price": float(self.price) if self.price is not None else None,
            "monthly_sales": self.monthly_sales,
        }
