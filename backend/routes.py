"""REST API 路由蓝图（阶段 1：任务、日历聚合、重要日）。"""

from __future__ import annotations

from datetime import date
from typing import Dict, List

from flask import Blueprint, current_app, jsonify, request

from backend.repositories import (
    ImportantDayRepository,
    TaskRepository,
    ValidationError,
)

api_bp = Blueprint("api", __name__, url_prefix="/api")


def _task_repo() -> TaskRepository:
    return TaskRepository(current_app.config["DB_PATH"])


def _important_day_repo() -> ImportantDayRepository:
    return ImportantDayRepository(current_app.config["DB_PATH"])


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
