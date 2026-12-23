"""应用配置：从 .env 或环境变量读取，默认连接本机无密码 PostgreSQL。"""
from __future__ import annotations

import os

from dotenv import load_dotenv

load_dotenv()


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "lingji-voc-dev-secret-change-in-prod")
    FLASK_DEBUG = os.getenv("FLASK_DEBUG", "false").lower() == "true"

    # --- 跨域配置：逗号分隔的允许来源，生产环境请配置具体域名 ---
    _raw_cors = os.getenv("CORS_ORIGINS", "*").strip()
    CORS_ORIGINS = [item.strip() for item in _raw_cors.split(",") if item.strip()] or ["*"]

    # --- 鉴权与权限控制（默认关闭以兼容本地/演示，生产请设 AUTH_ENABLED=true）---
    AUTH_ENABLED = os.getenv("AUTH_ENABLED", "false").lower() == "true"
    AUTH_TOKEN_MAX_AGE = int(os.getenv("AUTH_TOKEN_MAX_AGE", str(7 * 86400)) or (7 * 86400))

    # --- 数据安全与脱敏 ---
    PII_MASKING_ENABLED = os.getenv("PII_MASKING_ENABLED", "true").lower() == "true"

    # --- 行动卡 Webhook 推送（支持 feishu / dingtalk / generic）---
    WEBHOOK_URL = os.getenv("WEBHOOK_URL", "").strip()
    WEBHOOK_TYPE = os.getenv("WEBHOOK_TYPE", "feishu").strip().lower()

    AGENT_MAX_STEPS = int(os.getenv("AGENT_MAX_STEPS", "0") or 0)
    AGENT_DEMO_MODE = os.getenv("AGENT_DEMO_MODE", "false").lower() == "true"
    AGENT_API_KEY = os.getenv("AGENT_API_KEY", os.getenv("MIMO_API_KEY", ""))
    AGENT_BASE_URL = os.getenv("AGENT_BASE_URL", os.getenv("MIMO_BASE_URL", "https://api.xiaomimimo.com/v1"))
    AGENT_MODEL = os.getenv("AGENT_MODEL", os.getenv("MIMO_MODEL", "mimo-v2.5-pro"))

    # --- 数据库配置 ---
    DB_HOST = os.getenv("DB_HOST", "localhost")
    DB_PORT = os.getenv("DB_PORT", "5432")
    DB_USER = os.getenv("DB_USER", "postgres")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")
    DB_NAME = os.getenv("DB_NAME", "postgres")
    CATALOG_DB_NAME = os.getenv("CATALOG_DB_NAME", "product_catalog")

    # 无密码时不拼 :password@，避免空凭据
    if DB_PASSWORD:
        SQLALCHEMY_DATABASE_URI = (
            f"postgresql+psycopg2://{DB_USER}:{DB_PASSWORD}"
            f"@{DB_HOST}:{DB_PORT}/{DB_NAME}"
        )
    else:
        SQLALCHEMY_DATABASE_URI = (
            f"postgresql+psycopg2://{DB_USER}"
            f"@{DB_HOST}:{DB_PORT}/{DB_NAME}"
        )

    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True}

    # --- Xiaomi MiMo（密钥只从本地 .env / 系统环境读取；修改后由 Flask 热重载）---
    MIMO_API_KEY = os.getenv("MIMO_API_KEY", "")
    MIMO_BASE_URL = os.getenv("MIMO_BASE_URL", "https://api.xiaomimimo.com/v1")
    MIMO_MODEL = os.getenv("MIMO_MODEL", "mimo-v2.5-pro")

    @staticmethod
    def llm_credentials():
        """Prefer AGENT_* (DeepSeek / OpenAI-compatible), fall back to MIMO_*."""
        agent_key = os.getenv("AGENT_API_KEY", "").strip()
        mimo_key = os.getenv("MIMO_API_KEY", "").strip()
        if agent_key:
            key = agent_key
            base = os.getenv("AGENT_BASE_URL") or os.getenv("MIMO_BASE_URL") or "https://api.deepseek.com"
            model = os.getenv("AGENT_MODEL") or os.getenv("MIMO_MODEL") or "deepseek-chat"
        else:
            key = mimo_key
            base = os.getenv("MIMO_BASE_URL") or os.getenv("AGENT_BASE_URL") or "https://api.xiaomimimo.com/v1"
            model = os.getenv("MIMO_MODEL") or os.getenv("AGENT_MODEL") or "mimo-v2.5-pro"
        blob = f"{base} {model}".lower()
        if "deepseek" in blob:
            provider = "DeepSeek"
        elif "mimo" in blob or "xiaomi" in blob:
            provider = "Xiaomi MiMo"
        else:
            provider = "OpenAI-compatible"
        return {"api_key": key, "base_url": base, "model": model, "provider": provider}
