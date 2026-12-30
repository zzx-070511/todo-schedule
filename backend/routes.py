"""REST API 路由蓝图（阶段 1：任务、日历聚合、重要日）。"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Dict, List, Optional

from flask import Blueprint, current_app, jsonify, request, send_from_directory

from backend.config import BASE_DIR, SMTP_PRESETS
from backend.holidays import get_holidays_for_month
from backend.reminder_service import run_reminder_check, send_smtp_email
from backend.update_service import check_for_updates, read_changelog_text
from backend.version import APP_NAME, APP_VERSION, GITHUB_RELEASES_URL, GITHUB_REPO_URL
from backend.repositories import (
    IMPORTANT_DAY_ICONS,
    VALID_QUADRANTS,
    ImportantDayRepository,
    NotificationRepository,
    SettingRepository,
    TaskRepository,
    ValidationError,
    export_backup_data,
    import_backup_data,
)

api_bp = Blueprint("api", __name__, url_prefix="/api")

QUADRANT_ART_SLOT = {
    "urgent_important": "q1",
    "not_urgent_important": "q2",
    "urgent_not_important": "q3",
    "not_urgent_not_important": "q4",
}

THEME_CATALOG: List[dict] = [
    {
        "id": "minimal",
        "name": "极简白纸",
        "tagline": "零插画干扰 · 专注纯粹",
        "is_dark": False,
        "has_art": False,
        "has_seal_stamp": False,
        "swatches": ["#ffffff", "#e5534b", "#2f8f73", "#d4a024"],
    },
    {
        "id": "puppy",
        "name": "奶油绘本小狗",
        "tagline": "暖奶油手账 · 治愈绘本水彩",
        "is_dark": False,
        "has_art": True,
        "has_seal_stamp": False,
        "swatches": ["#faf6ee", "#f3a799", "#8ecdb2", "#b8a8e3"],
    },
    {
        "id": "ink_cat",
        "name": "国风水墨小猫",
        "tagline": "宣纸墨韵 · 完成盖朱砂印",
        "is_dark": False,
        "has_art": True,
        "has_seal_stamp": True,
        "swatches": ["#f7f3ea", "#c9382b", "#467d6a", "#26282c"],
    },
    {
        "id": "seal",
        "name": "糯米团海豹",
        "tagline": "海盐冰蓝 · 清爽软糯治愈",
        "is_dark": False,
        "has_art": True,
        "has_seal_stamp": False,
        "swatches": ["#f3fafd", "#ef7264", "#6bbcd4", "#9caee6"],
    },
    {
        "id": "capybara",
        "name": "卡皮时间官",
        "tagline": "暖柚橘茶 · 佛系反差破防",
        "is_dark": False,
        "has_art": True,
        "has_seal_stamp": False,
        "swatches": ["#fbf6ee", "#eb7e3d", "#74a875", "#b4845a"],
    },
    {
        "id": "starry",
        "name": "星夜疗愈",
        "tagline": "护眼暗色 · 温柔暮蓝星光",
        "is_dark": True,
        "has_art": True,
        "has_seal_stamp": False,
        "swatches": ["#15192b", "#f08c7d", "#6ed4bf", "#a799f2"],
    },
]

ALLOWED_IMAGE_EXTS = (".jpg", ".jpeg", ".png", ".webp")
MAX_UPLOAD_BYTES = 5 * 1024 * 1024


def _custom_themes_dir() -> Path:
    db_path = Path(current_app.config["DB_PATH"])
    return db_path.parent / "custom_themes"


def _find_theme_art_url(theme_id: str, slot: str) -> Optional[str]:
    theme_dir = BASE_DIR / "frontend" / "static" / "assets" / "themes" / theme_id
    for ext in (".jpg", ".jpeg", ".png", ".webp", ".svg"):
        candidate = theme_dir / f"{slot}{ext}"
        if candidate.exists():
            version = int(candidate.stat().st_mtime)
            return f"/static/assets/themes/{theme_id}/{slot}{ext}?v={version}"
    return None


def _find_custom_bg_file(quadrant: str) -> Optional[Path]:
    custom_dir = _custom_themes_dir()
    if not custom_dir.exists():
        return None
    slot = QUADRANT_ART_SLOT[quadrant]
    for ext in ALLOWED_IMAGE_EXTS:
        candidate = custom_dir / f"{slot}{ext}"
        if candidate.exists():
            return candidate
    return None


def _task_repo() -> TaskRepository:
    return TaskRepository(current_app.config["DB_PATH"])


def _important_day_repo() -> ImportantDayRepository:
    return ImportantDayRepository(current_app.config["DB_PATH"])


def _setting_repo() -> SettingRepository:
    defaults = current_app.config["APP_CONFIG"]["default_settings"]
    return SettingRepository(current_app.config["DB_PATH"], defaults=defaults)


def _notification_repo() -> NotificationRepository:
    return NotificationRepository(current_app.config["DB_PATH"])


def _json_body() -> dict:
    payload = request.get_json(silent=True)
    if payload is None:
        return {}
    if not isinstance(payload, dict):
        raise ValidationError("请求体必须是合法的 JSON 对象")
    return payload


@api_bp.errorhandler(ValidationError)
def handle_validation_error(err: ValidationError):
    return jsonify({"error": str(err)}), 400


@api_bp.get("/health")
def health_check():
    return jsonify({"status": "ok", "app": APP_NAME, "version": APP_VERSION})


@api_bp.get("/version")
def get_version_info():
    return jsonify(
        {
            "app_name": APP_NAME,
            "version": APP_VERSION,
            "repo_url": GITHUB_REPO_URL,
            "releases_url": GITHUB_RELEASES_URL,
            "changelog": read_changelog_text(),
        }
    )


@api_bp.get("/updates/check")
def check_updates():
    force = request.args.get("force", "").strip().lower() in {"1", "true", "yes"}
    return jsonify(check_for_updates(current_version=APP_VERSION, force=force))


@api_bp.get("/tasks")
def list_tasks():
    tasks = _task_repo().list_tasks(
        quadrant=request.args.get("quadrant"),
        status=request.args.get("status"),
        due_date=request.args.get("date"),
        month=request.args.get("month"),
        q=request.args.get("q"),
    )
    return jsonify({"tasks": tasks})


@api_bp.post("/tasks")
def create_task():
    task = _task_repo().create_task(_json_body())
    return jsonify({"task": task}), 201


@api_bp.get("/tasks/<int:task_id>")
def get_task(task_id: int):
    task = _task_repo().get_task(task_id)
    if not task:
        return jsonify({"error": "未找到该待办事项"}), 404
    return jsonify({"task": task})


@api_bp.patch("/tasks/<int:task_id>")
def update_task(task_id: int):
    task, next_task = _task_repo().update_task_with_repeat(task_id, _json_body())
    if not task:
        return jsonify({"error": "未找到该待办事项"}), 404
    return jsonify({"task": task, "next_task": next_task})


@api_bp.delete("/tasks/<int:task_id>")
def delete_task(task_id: int):
    deleted = _task_repo().delete_task(task_id)
    if not deleted:
        return jsonify({"error": "未找到该待办事项"}), 404
    return jsonify({"deleted": True})


@api_bp.get("/calendar")
def get_calendar():
    today = date.today()
    try:
        year = int(request.args.get("year", str(today.year)))
        month = int(request.args.get("month", str(today.month)))
    except ValueError as exc:
        raise ValidationError("年份和月份必须是整数") from exc

    if not (1900 <= year <= 2100 and 1 <= month <= 12):
        raise ValidationError("年份需在 1900-2100 之间，月份需在 1-12 之间")

    tasks = _task_repo().list_tasks_for_month(year, month)
    important_days = _important_day_repo().list_important_days_for_month(year, month, today=today)

    days_map: Dict[str, Dict[str, List[dict]]] = {}
    for task in tasks:
        day_key = task["due_date"]
        if day_key:
            days_map.setdefault(day_key, {"tasks": [], "important_days": []})["tasks"].append(task)

    for imp in important_days:
        day_key = imp["calendar_date"]
        days_map.setdefault(day_key, {"tasks": [], "important_days": []})["important_days"].append(imp)

    return jsonify(
        {
            "year": year,
            "month": month,
            "days": days_map,
            "holidays": get_holidays_for_month(year, month),
        }
    )


@api_bp.get("/important-days/icons")
def list_important_day_icons():
    return jsonify(
        {
            "icons": [
                {
                    "key": item["key"],
                    "label": item["label"],
                    "keywords": list(item["keywords"]),
                    "url": f"/static/assets/stickers/{item['key']}.png",
                }
                for item in IMPORTANT_DAY_ICONS
            ]
        }
    )


@api_bp.get("/important-days")
def list_important_days():
    items = _important_day_repo().list_important_days()
    return jsonify({"important_days": items})


@api_bp.post("/important-days")
def create_important_day():
    item = _important_day_repo().create_important_day(_json_body())
    return jsonify({"important_day": item}), 201


@api_bp.patch("/important-days/<int:day_id>")
def update_important_day(day_id: int):
    item = _important_day_repo().update_important_day(day_id, _json_body())
    if not item:
        return jsonify({"error": "未找到该重要日"}), 404
    return jsonify({"important_day": item})


@api_bp.delete("/important-days/<int:day_id>")
def delete_important_day(day_id: int):
    deleted = _important_day_repo().delete_important_day(day_id)
    if not deleted:
        return jsonify({"error": "未找到该重要日"}), 404
    return jsonify({"deleted": True})


@api_bp.get("/settings")
def get_settings():
    return jsonify(
        {
            "settings": _setting_repo().get_public_settings(),
            "presets": SMTP_PRESETS,
        }
    )


@api_bp.put("/settings")
def update_settings():
    updated = _setting_repo().update_settings(_json_body())
    return jsonify({"settings": updated})


@api_bp.post("/settings/test-email")
def send_test_email():
    payload = _json_body()
    # 允许用户先点测试再保存，也支持直接使用已保存配置
    saved = _setting_repo().get_settings()
    config = dict(saved)
    for key in ("smtp_host", "smtp_port", "smtp_use_ssl", "smtp_user", "recipient_email"):
        if key in payload and payload.get(key) not in (None, ""):
            config[key] = payload.get(key)
    if payload.get("smtp_password"):
        config["smtp_password"] = str(payload["smtp_password"]).strip()

    to_email = str(config.get("recipient_email") or config.get("smtp_user") or "").strip()
    ok, err_msg = send_smtp_email(
        config,
        subject="[todo日程表] 测试邮件：提醒功能配置成功",
        body="如果你收到了这封邮件，说明 todo日程表 的 SMTP 邮箱提醒已经配置成功！\n\n—— 来自 todo日程表 本地提醒",
        to_email=to_email,
    )
    if not ok:
        return jsonify({"ok": False, "error": err_msg}), 400
    return jsonify({"ok": True, "message": f"测试邮件已发送至 {to_email}"})


@api_bp.get("/notifications")
def list_notifications():
    unread_only = request.args.get("unread", "").lower() in {"1", "true", "yes"}
    repo = _notification_repo()
    return jsonify(
        {
            "notifications": repo.list_notifications(unread_only=unread_only),
            "unread_count": repo.count_unread(),
        }
    )


@api_bp.post("/notifications/<int:notif_id>/read")
def mark_notification_read(notif_id: int):
    updated = _notification_repo().mark_read(notif_id)
    if not updated:
        return jsonify({"error": "未找到该通知"}), 404
    return jsonify({"ok": True, "unread_count": _notification_repo().count_unread()})


@api_bp.post("/notifications/read-all")
def mark_all_notifications_read():
    count = _notification_repo().mark_all_read()
    return jsonify({"ok": True, "marked_count": count, "unread_count": 0})


@api_bp.post("/reminders/check-now")
def check_reminders_now():
    defaults = current_app.config["APP_CONFIG"]["default_settings"]
    triggered = run_reminder_check(current_app.config["DB_PATH"], default_settings=defaults)
    return jsonify(
        {
            "ok": True,
            "triggered_count": len(triggered),
            "triggered": triggered,
        }
    )


@api_bp.get("/themes")
def list_themes():
    themes_out = []
    for item in THEME_CATALOG:
        art_urls = {}
        is_placeholder = False
        if item["has_art"]:
            for quadrant, slot in QUADRANT_ART_SLOT.items():
                url = _find_theme_art_url(item["id"], slot)
                if url:
                    art_urls[quadrant] = url
                    if ".svg" in url:
                        is_placeholder = True
        themes_out.append({**item, "art_urls": art_urls, "is_placeholder": is_placeholder})

    custom_urls = {}
    for quadrant in VALID_QUADRANTS:
        bg_file = _find_custom_bg_file(quadrant)
        if bg_file is not None:
            version = int(bg_file.stat().st_mtime)
            custom_urls[quadrant] = f"/api/themes/custom-bg/{quadrant}?v={version}"

    return jsonify({"themes": themes_out, "custom_urls": custom_urls})


@api_bp.get("/themes/custom-bg/<quadrant>")
def get_custom_bg(quadrant: str):
    if quadrant not in VALID_QUADRANTS:
        return jsonify({"error": "无效的象限名称"}), 400
    bg_file = _find_custom_bg_file(quadrant)
    if bg_file is None:
        return jsonify({"error": "未设置自定义背景"}), 404
    return send_from_directory(str(bg_file.parent), bg_file.name)


@api_bp.post("/themes/custom-bg/<quadrant>")
def upload_custom_bg(quadrant: str):
    if quadrant not in VALID_QUADRANTS:
        raise ValidationError("无效的象限名称")
    file = request.files.get("file")
    if file is None or not file.filename:
        raise ValidationError("请选择要上传的图片文件")

    ext = Path(file.filename).suffix.lower()
    if ext not in ALLOWED_IMAGE_EXTS:
        raise ValidationError("仅支持上传 jpg / jpeg / png / webp 图片")

    content = file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise ValidationError("图片大小不能超过 5MB")

    custom_dir = _custom_themes_dir()
    custom_dir.mkdir(parents=True, exist_ok=True)
    slot = QUADRANT_ART_SLOT[quadrant]
    for old_ext in ALLOWED_IMAGE_EXTS:
        old_path = custom_dir / f"{slot}{old_ext}"
        if old_path.exists():
            old_path.unlink()

    target = custom_dir / f"{slot}{ext}"
    target.write_bytes(content)
    version = int(target.stat().st_mtime)
    return jsonify(
        {
            "ok": True,
            "quadrant": quadrant,
            "url": f"/api/themes/custom-bg/{quadrant}?v={version}",
        }
    )


@api_bp.delete("/themes/custom-bg/<quadrant>")
def delete_custom_bg(quadrant: str):
    if quadrant not in VALID_QUADRANTS:
        raise ValidationError("无效的象限名称")
    custom_dir = _custom_themes_dir()
    slot = QUADRANT_ART_SLOT[quadrant]
    removed = False
    for ext in ALLOWED_IMAGE_EXTS:
        candidate = custom_dir / f"{slot}{ext}"
        if candidate.exists():
            candidate.unlink()
            removed = True
    return jsonify({"ok": True, "removed": removed})


@api_bp.get("/backup/export")
def export_backup():
    defaults = current_app.config["APP_CONFIG"]["default_settings"]
    data = export_backup_data(current_app.config["DB_PATH"], defaults=defaults)
    return jsonify(data)


@api_bp.post("/backup/import")
def import_backup():
    body = _json_body()
    mode = str(body.get("mode", "merge")).strip().lower()
    payload = body.get("data") if "data" in body else body
    defaults = current_app.config["APP_CONFIG"]["default_settings"]
    result = import_backup_data(current_app.config["DB_PATH"], payload, mode=mode, defaults=defaults)
    return jsonify({"ok": True, **result})
