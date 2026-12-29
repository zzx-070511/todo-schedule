"""应用配置与环境变量读取模块（无外部依赖）。"""

from __future__ import annotations

import os
import sys
from pathlib import Path
from typing import Dict

# 冻结为 .exe 后：
# - RESOURCE_DIR 指向 PyInstaller 解压的只读资源目录（frontend、holidays_cn.json）
# - APP_ROOT_DIR 指向 .exe 所在目录（用于持久化保存 data/、.env）
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
APP_ROOT_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent.parent
)

BASE_DIR = RESOURCE_DIR
DEFAULT_DATA_DIR = APP_ROOT_DIR / "data"
DEFAULT_DB_PATH = DEFAULT_DATA_DIR / "todo_schedule.db"
ENV_FILE_PATH = APP_ROOT_DIR / ".env"

SMTP_PRESETS: Dict[str, Dict[str, object]] = {
    "qq": {
        "label": "QQ 邮箱",
        "host": "smtp.qq.com",
        "port": 465,
        "use_ssl": True,
    },
    "163": {
        "label": "163 邮箱",
        "host": "smtp.163.com",
        "port": 465,
        "use_ssl": True,
    },
    "custom": {
        "label": "自定义 SMTP",
        "host": "",
        "port": 465,
        "use_ssl": True,
    },
}


def load_dotenv(env_path: Path = ENV_FILE_PATH) -> None:
    """简易 .env 解析器，仅在环境变量尚未设置时注入默认值。"""
    if not env_path.exists():
        return
    try:
        content = env_path.read_text(encoding="utf-8")
    except OSError:
        return
    for raw_line in content.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and (
            (value[0] == '"' and value[-1] == '"')
            or (value[0] == "'" and value[-1] == "'")
        ):
            value = value[1:-1]
        if key and key not in os.environ:
            os.environ[key] = value


def _str_to_bool(value: str | None, default: bool = False) -> bool:
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def get_app_config() -> Dict[str, object]:
    """读取运行配置与默认 SMTP 配置。"""
    load_dotenv()
    host = os.environ.get("APP_HOST", "127.0.0.1").strip() or "127.0.0.1"
    try:
        port = int(os.environ.get("APP_PORT", "5000"))
    except ValueError:
        port = 5000

    provider = os.environ.get("SMTP_PROVIDER", "qq").strip().lower()
    if provider not in SMTP_PRESETS:
        provider = "custom"
    preset = SMTP_PRESETS[provider]

    try:
        smtp_port = int(os.environ.get("SMTP_PORT", str(preset["port"])))
    except ValueError:
        smtp_port = int(preset["port"])

    return {
        "app_host": host,
        "app_port": port,
        "db_path": Path(os.environ.get("DB_PATH", str(DEFAULT_DB_PATH))),
        "default_settings": {
            "email_enabled": _str_to_bool(os.environ.get("EMAIL_ENABLED"), False),
            "smtp_provider": provider,
            "smtp_host": os.environ.get("SMTP_HOST", str(preset["host"])).strip(),
            "smtp_port": smtp_port,
            "smtp_use_ssl": _str_to_bool(os.environ.get("SMTP_USE_SSL"), bool(preset["use_ssl"])),
            "smtp_user": os.environ.get("SMTP_USER", "").strip(),
            "smtp_password": os.environ.get("SMTP_PASSWORD", "").strip(),
            "recipient_email": os.environ.get("RECIPIENT_EMAIL", "").strip(),
            "date_only_reminder_hour": os.environ.get("DATE_ONLY_REMINDER_HOUR", "09:00").strip() or "09:00",
            "theme": "puppy",
            "bg_opacity": 45,
            "show_today_bar": True,
        },
    }
