"""Flask 应用工厂模块。"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from flask import Flask, send_from_directory

from backend.config import BASE_DIR, get_app_config
from backend.db import init_db
from backend.reminder_service import ReminderScheduler
from backend.routes import api_bp


def create_app(db_path: Optional[str | Path] = None, start_scheduler: bool = True) -> Flask:
    """创建并配置 todo日程表 Flask 应用实例。"""
    cfg = get_app_config()
    resolved_db_path = Path(db_path) if db_path is not None else Path(cfg["db_path"])
    frontend_dir = BASE_DIR / "frontend"

    app = Flask(
        __name__,
        static_folder=str(frontend_dir / "static"),
        static_url_path="/static",
    )
    app.json.ensure_ascii = False
    app.config["DB_PATH"] = resolved_db_path
    app.config["APP_CONFIG"] = cfg
    app.config["FRONTEND_DIR"] = frontend_dir

    init_db(resolved_db_path)
    app.register_blueprint(api_bp)

    if start_scheduler:
        scheduler = ReminderScheduler(
            db_path=resolved_db_path,
            default_settings=cfg["default_settings"],
            interval_seconds=30,
        )
        scheduler.start()
        app.extensions["reminder_scheduler"] = scheduler

    @app.get("/")
    def index():
        return send_from_directory(str(frontend_dir), "index.html")

    return app
