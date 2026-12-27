"""SQLite 数据库连接与建表初始化模块。"""

from __future__ import annotations

import sqlite3
from pathlib import Path


def get_connection(db_path: str | Path) -> sqlite3.Connection:
    """打开一个开启外键约束和 Row 工厂的 SQLite 连接。"""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: str | Path) -> None:
    """初始化 todo日程表 所需的全部数据表与索引。"""
    conn = get_connection(db_path)
    try:
        with conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS tasks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    quadrant TEXT NOT NULL CHECK (
                        quadrant IN (
                            'urgent_important',
                            'not_urgent_important',
                            'urgent_not_important',
                            'not_urgent_not_important'
                        )
                    ),
                    status TEXT NOT NULL DEFAULT 'todo' CHECK (status IN ('todo', 'done')),
                    due_date TEXT,
                    due_time TEXT,
                    repeat_rule TEXT NOT NULL DEFAULT 'none',
                    reminder_enabled INTEGER NOT NULL DEFAULT 0,
                    reminded_1d_at TEXT,
                    reminded_1h_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_tasks_due_date ON tasks(due_date);
                CREATE INDEX IF NOT EXISTS idx_tasks_quadrant ON tasks(quadrant);
                CREATE INDEX IF NOT EXISTS idx_tasks_status ON tasks(status);

                CREATE TABLE IF NOT EXISTS important_days (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    target_date TEXT NOT NULL,
                    mode TEXT NOT NULL DEFAULT 'auto' CHECK (mode IN ('auto', 'countdown', 'countup')),
                    icon TEXT NOT NULL DEFAULT 'auto',
                    notes TEXT NOT NULL DEFAULT '',
                    repeat_yearly INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_important_days_target_date ON important_days(target_date);

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS notifications (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_id INTEGER,
                    kind TEXT NOT NULL,
                    title TEXT NOT NULL,
                    message TEXT NOT NULL,
                    email_status TEXT NOT NULL DEFAULT 'skipped',
                    email_error TEXT NOT NULL DEFAULT '',
                    is_read INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (task_id) REFERENCES tasks(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_notifications_is_read ON notifications(is_read);
                """
            )
            # 无损增量迁移（兼容阶段 1/2 已有本地 SQLite 数据库）
            task_cols = {row["name"] for row in conn.execute("PRAGMA table_info(tasks)").fetchall()}
            if "repeat_rule" not in task_cols:
                conn.execute("ALTER TABLE tasks ADD COLUMN repeat_rule TEXT NOT NULL DEFAULT 'none'")

            imp_cols = {row["name"] for row in conn.execute("PRAGMA table_info(important_days)").fetchall()}
            if "icon" not in imp_cols:
                conn.execute("ALTER TABLE important_days ADD COLUMN icon TEXT NOT NULL DEFAULT 'auto'")
    finally:
        conn.close()
