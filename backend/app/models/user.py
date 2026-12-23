"""系统账号与部门权限模型。"""
from __future__ import annotations

import os
from datetime import datetime

from werkzeug.security import check_password_hash, generate_password_hash

from ..db import db

USER_ROLES = ("admin", "manager", "dept")
# 部门命名与行动中心（actions_center）的 owner_dept 保持一致：研发（非「研发部」）、仓储物流（非「供应链」「物流部」）
DEPARTMENTS = ("全部", "品质部", "研发", "仓储物流", "电商运营", "客服中心", "品牌营销")


class User(db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    username = db.Column(db.String(64), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    display_name = db.Column(db.String(100), nullable=False)
    role = db.Column(db.String(20), nullable=False, default="dept")  # admin / manager / dept
    department = db.Column(db.String(50), nullable=False, default="全部")
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow)

    def set_password(self, raw_password: str) -> None:
        self.password_hash = generate_password_hash(raw_password)

    def check_password(self, raw_password: str) -> bool:
        return check_password_hash(self.password_hash, raw_password)

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "username": self.username,
            "display_name": self.display_name,
            "role": self.role,
            "department": self.department,
            "is_active": bool(self.is_active),
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


def seed_default_users() -> None:
    """首次启动时初始化默认管理员与部门演示账号（密码可通过环境变量覆盖）。"""
    if User.query.first() is not None:
        return
    admin_pwd = os.getenv("DEFAULT_ADMIN_PASSWORD", "Lingji@2026")
    dept_pwd = os.getenv("DEFAULT_DEPT_PASSWORD", "Demo@2026")
    seeds = [
        ("admin", "系统管理员", "admin", "全部", admin_pwd),
        ("quality", "品质部负责人", "dept", "品质部", dept_pwd),
        ("rd", "研发负责人", "dept", "研发", dept_pwd),
        ("ecom", "电商运营负责人", "dept", "电商运营", dept_pwd),
        ("service", "客服中心负责人", "dept", "客服中心", dept_pwd),
        ("logistics", "仓储物流负责人", "dept", "仓储物流", dept_pwd),
        ("manager", "管理层", "manager", "全部", dept_pwd),
    ]
    for username, display_name, role, department, pwd in seeds:
        user = User(
            username=username,
            display_name=display_name,
            role=role,
            department=department,
            is_active=True,
        )
        user.set_password(pwd)
        db.session.add(user)
    db.session.commit()
