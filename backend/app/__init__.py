"""应用工厂。"""
from flask import Flask
from flask_cors import CORS
from sqlalchemy import text

from .config import Config
from .db import db


def create_app(config_class=Config) -> Flask:
    app = Flask(__name__)
    app.config.from_object(config_class)

    from .routes.agent import bp as agent_bp
    app.register_blueprint(agent_bp)
    # 演示模式显式隔离，不连接或修改业务数据库。
    if app.config.get("AGENT_DEMO_MODE"):
        CORS(app)
        return app

    CORS(app)  # 开发期放开跨域；生产可收紧为具体前端域名
    db.init_app(app)

    # 注册蓝图
    from .routes.health import bp as health_bp
    from .routes.dataset import bp as dataset_bp
    from .routes.analysis import bp as analysis_bp
    from .routes.reviews import bp as reviews_bp
    from .routes.analytics import bp as analytics_bp
    from .routes.actions import bp as actions_bp

    app.register_blueprint(health_bp, url_prefix="/api")
    app.register_blueprint(dataset_bp)
    app.register_blueprint(analysis_bp)
    app.register_blueprint(reviews_bp)
    app.register_blueprint(analytics_bp)
    app.register_blueprint(actions_bp)

    # 确保业务表存在（已存在的表不受影响）
    with app.app_context():
        from . import models  # noqa: F401  导入模型以便 create_all 识别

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
                "purchase_barrier TEXT[]",
                "selling_point TEXT[]",
                "insights JSONB",
                "model_name TEXT",
            ],
        }
        for table, cols in extra_columns.items():
            for col in cols:
                name = col.split()[0]
                db.session.execute(text(f"ALTER TABLE {table} ADD COLUMN IF NOT EXISTS {col}"))
        db.session.execute(text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_dataset_info_source_voc_id "
            "ON dataset_info (source_voc_id) WHERE source_voc_id IS NOT NULL"
        ))
        db.session.commit()

    return app
