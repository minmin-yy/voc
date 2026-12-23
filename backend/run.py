"""后端开发启动入口：python run.py（生产环境请使用 gunicorn -w 2 -b 0.0.0.0:5000 wsgi:app）"""
from __future__ import annotations

import os

from app import create_app

app = create_app()

if __name__ == "__main__":
    host = os.getenv("HOST", "0.0.0.0")
    port = int(os.getenv("PORT", "5000") or 5000)
    debug = bool(app.config.get("FLASK_DEBUG", False))
    app.run(host=host, port=port, debug=debug)
