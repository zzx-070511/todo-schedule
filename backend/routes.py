"""REST API 路由蓝图（阶段 1：任务、日历聚合、重要日）。"""

from __future__ import annotations

from datetime import date
from typing import Dict, List

from flask import Blueprint, current_app, jsonify, request

from backend.config import SMTP_PRESETS
from backend.reminder_service import run_reminder_check, send_smtp_email
from backend.repositories import (
    ImportantDayRepository,
    NotificationRepository,
    SettingRepository,
    TaskRepository,
    ValidationError,
)

api_bp = Blueprint("api", __name__, url_prefix="/api")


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
    return jsonify({"status": "ok", "app": "todo日程表"})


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
    task = _task_repo().update_task(task_id, _json_body())
    if not task:
        return jsonify({"error": "未找到该待办事项"}), 404
    return jsonify({"task": task})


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
