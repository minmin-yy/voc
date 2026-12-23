"""账号鉴权与角色/部门权限控制（Bearer Token + 可配置开关）。"""
from __future__ import annotations

from functools import wraps
from typing import Optional

from flask import Blueprint, current_app, g, jsonify, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer

from ..db import db
from ..models.user import DEPARTMENTS, USER_ROLES, User

bp = Blueprint("auth", __name__, url_prefix="/api/auth")

PUBLIC_PREFIXES = (
    "/api/health",
    "/api/auth/login",
    "/api/auth/me",
)


def _serializer() -> URLSafeTimedSerializer:
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="lingji-voc-auth-v1")


def create_access_token(user: User) -> str:
    return _serializer().dumps({"uid": user.id, "role": user.role, "dept": user.department})


def verify_access_token(token: str) -> Optional[User]:
    if not token:
        return None
    max_age = int(current_app.config.get("AUTH_TOKEN_MAX_AGE", 7 * 86400))
    try:
        payload = _serializer().loads(token, max_age=max_age)
    except (BadSignature, SignatureExpired):
        return None
    uid = payload.get("uid")
    if not uid:
        return None
    user = db.session.get(User, int(uid))
    if user is None or not user.is_active:
        return None
    return user


def _extract_bearer_token() -> str:
    header = (request.headers.get("Authorization") or "").strip()
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    return (request.args.get("token") or "").strip()


def require_roles(*roles: str):
    """路由级角色校验：AUTH_ENABLED=true 或已登录用户均受角色约束。"""
    def decorator(fn):
        @wraps(fn)
        def wrapper(*args, **kwargs):
            user = getattr(g, "current_user", None)
            auth_enabled = bool(current_app.config.get("AUTH_ENABLED", False))
            if user is None:
                if auth_enabled:
                    return jsonify({"error": "请先登录"}), 401
                return fn(*args, **kwargs)
            if roles and user.role not in roles:
                return jsonify({"error": f"权限不足，需要角色：{'/'.join(roles)}"}), 403
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def can_manage_department(department: Optional[str]) -> bool:
    """检查当前登录用户是否有权操作指定部门数据（未开启鉴权或未登录且非强制模式放行）。"""
    user = getattr(g, "current_user", None)
    if user is None:
        return not bool(current_app.config.get("AUTH_ENABLED", False))
    if user.role in ("admin", "manager") or user.department == "全部":
        return True
    if not department:
        return True
    return user.department == department


def register_auth_middleware(app) -> None:
    @app.before_request
    def _load_and_guard_user():
        g.current_user = None
        if request.method == "OPTIONS":
            return None
        token = _extract_bearer_token()
        if token:
            g.current_user = verify_access_token(token)

        if not app.config.get("AUTH_ENABLED", False):
            return None

        path = request.path or ""
        if not path.startswith("/api/"):
            return None
        if any(path == prefix or path.startswith(prefix + "/") for prefix in PUBLIC_PREFIXES):
            return None

        if g.current_user is None:
            return jsonify({"error": "未登录或登录已过期，请重新登录"}), 401
        return None


@bp.post("/login")
def login():
    body = request.get_json(silent=True) or {}
    username = (body.get("username") or "").strip()
    password = body.get("password") or ""
    if not username or not password:
        return jsonify({"error": "请输入用户名和密码"}), 400
    user = User.query.filter_by(username=username).first()
    if user is None or not user.check_password(password):
        return jsonify({"error": "用户名或密码错误"}), 401
    if not user.is_active:
        return jsonify({"error": "账号已停用，请联系管理员"}), 403
    token = create_access_token(user)
    return jsonify({
        "token": token,
        "user": user.to_dict(),
        "auth_enabled": bool(current_app.config.get("AUTH_ENABLED", False)),
    })


@bp.get("/me")
def me():
    user = getattr(g, "current_user", None)
    return jsonify({
        "authenticated": user is not None,
        "auth_enabled": bool(current_app.config.get("AUTH_ENABLED", False)),
        "user": user.to_dict() if user else None,
        "roles": list(USER_ROLES),
        "departments": list(DEPARTMENTS),
    })


@bp.get("/users")
@require_roles("admin", "manager")
def list_users():
    users = User.query.order_by(User.id.asc()).all()
    return jsonify({"items": [u.to_dict() for u in users], "total": len(users)})


@bp.post("/users")
@require_roles("admin")
def create_user():
    body = request.get_json(silent=True) or {}
    username = (body.get("username") or "").strip()
    password = body.get("password") or ""
    display_name = (body.get("display_name") or username).strip()
    role = (body.get("role") or "dept").strip()
    department = (body.get("department") or "品质部").strip()
    if not username or len(password) < 6:
        return jsonify({"error": "用户名不能为空，且密码长度至少 6 位"}), 400
    if role not in USER_ROLES:
        return jsonify({"error": f"role 只能是 {', '.join(USER_ROLES)}"}), 400
    if User.query.filter_by(username=username).first() is not None:
        return jsonify({"error": f"用户名 {username} 已存在"}), 409
    user = User(
        username=username,
        display_name=display_name,
        role=role,
        department=department,
        is_active=True,
    )
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    return jsonify(user.to_dict()), 201


@bp.patch("/users/<int:user_id>")
@require_roles("admin")
def update_user(user_id: int):
    user = db.session.get(User, user_id)
    if user is None:
        return jsonify({"error": "用户不存在"}), 404
    body = request.get_json(silent=True) or {}
    if "display_name" in body and body["display_name"]:
        user.display_name = str(body["display_name"]).strip()
    if "role" in body:
        if body["role"] not in USER_ROLES:
            return jsonify({"error": f"role 只能是 {', '.join(USER_ROLES)}"}), 400
        user.role = body["role"]
    if "department" in body and body["department"]:
        user.department = str(body["department"]).strip()
    if "is_active" in body:
        user.is_active = bool(body["is_active"])
    if body.get("password"):
        if len(str(body["password"])) < 6:
            return jsonify({"error": "密码长度至少 6 位"}), 400
        user.set_password(str(body["password"]))
    db.session.commit()
    return jsonify(user.to_dict())
