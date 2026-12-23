"""应用工厂。"""
from __future__ import annotations

from flask import Flask
from flask_cors import CORS
from sqlalchemy import text

from .config import Config
from .db import db


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    cors_origins = app.config.get("CORS_ORIGINS", ["*"])
    CORS(app, resources={r"/api/*": {"origins": cors_origins}})

    from .routes.agent import bp as agent_bp
    app.register_blueprint(agent_bp)
    # 演示模式显式隔离，不连接或修改业务数据库。
    if app.config.get("AGENT_DEMO_MODE"):
        return app

    db.init_app(app)

    # 注册蓝图
    from .routes.actions import bp as actions_bp
    from .routes.analysis import bp as analysis_bp
    from .routes.analytics import bp as analytics_bp
    from .routes.auth import bp as auth_bp, register_auth_middleware
    from .routes.dataset import bp as dataset_bp
    from .routes.health import bp as health_bp
    from .routes.metrics import bp as metrics_bp
    from .routes.reviews import bp as reviews_bp
    from .routes.rules import bp as rules_bp

    app.register_blueprint(health_bp, url_prefix="/api")
    app.register_blueprint(auth_bp)
    app.register_blueprint(dataset_bp)
    app.register_blueprint(analysis_bp)
    app.register_blueprint(reviews_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(actions_bp)
    app.register_blueprint(rules_bp)
    app.register_blueprint(metrics_bp)
    from .routes.actions_center import bp as actions_center_bp
    app.register_blueprint(actions_center_bp)
    from .routes.board_pages import bp as board_pages_bp
    app.register_blueprint(board_pages_bp)
    from .routes.board_pages import warm_up as _board_warm_up
    from .routes.roles_demo import bp as roles_demo_bp
    app.register_blueprint(roles_demo_bp)
    _board_warm_up(app)

    # 注册鉴权中间件（受 AUTH_ENABLED 开关控制，默认 false 不影响本地/演示免登体验）
    register_auth_middleware(app)

    # 确保业务表存在（已存在的表不受影响）
    with app.app_context():
        from . import models  # noqa: F401  导入模型以便 create_all 识别
        from .models.analysis_insight import AnalysisInsight, sync_analysis_insights
        from .models.analysis_result import AnalysisResult
        from .models.user import seed_default_users

        db.create_all()
        # create_all 不会给已有表补列；这里做幂等的小型迁移。
        db.session.execute(
            text("ALTER TABLE dataset_info ADD COLUMN IF NOT EXISTS source_product_id VARCHAR(50)")
        )
        db.session.execute(
            text("ALTER TABLE dataset_info ADD COLUMN IF NOT EXISTS qa_answers JSONB")
        )
        db.session.execute(text("""
            DO $$
            BEGIN
                IF EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_name = 'analysis_result' AND column_name = 'sentiment_polarity'
                ) AND NOT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_name = 'analysis_result' AND column_name = 'evaluation_level'
                ) THEN
                    ALTER TABLE analysis_result RENAME COLUMN sentiment_polarity TO evaluation_level;
                END IF;
                IF NOT EXISTS (
                    SELECT 1 FROM information_schema.columns
                    WHERE table_name = 'analysis_result' AND column_name = 'emotion_dimension'
                ) THEN
                    ALTER TABLE analysis_result ADD COLUMN emotion_dimension VARCHAR(30);
                END IF;
            END $$;
        """))
        extra_columns = {
            "dataset_info": [
                "source_voc_id TEXT",
                "brand TEXT",
                "shop_name TEXT",
                "item_title TEXT",
                "item_url TEXT",
                "source_sentiment TEXT",
                "source_voc_type TEXT",
                "customer_transcript_raw TEXT",
                "turns SMALLINT",
                "import_batch_id BIGINT",
            ],
            "analysis_result": [
                "voc_type TEXT",
                "sentiment TEXT",
                "severity SMALLINT",
                "is_safety BOOLEAN DEFAULT false",
                "owner_dept TEXT",
                "owner_depts TEXT[]",
                "safety_rule_hit BOOLEAN DEFAULT false",
                "safety_rule_terms TEXT[]",
                "attribution_confidence TEXT",
                "attribution_basis TEXT",
                "purchase_barrier TEXT[]",
                "selling_point TEXT[]",
                "insights JSONB",
                "model_name TEXT",
            ],
        }
        for table, cols in extra_columns.items():
            for col in cols:
                db.session.execute(text(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col}"))
        db.session.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_dataset_info_source_voc_id "
            "ON dataset_info (source_voc_id) WHERE source_voc_id IS NOT NULL"
        ))
        db.session.commit()

        # 初始化默认演示账号（仅在 users 表为空时幂等写入）
        seed_default_users()

        # 若 analysis_insight 独立观点表为空但已有分析结果，自动回填一次
        if AnalysisInsight.query.count() == 0:
            existing_results = AnalysisResult.query.all()
            if existing_results:
                for ar in existing_results:
                    sync_analysis_insights(ar)
                db.session.commit()

    return app
