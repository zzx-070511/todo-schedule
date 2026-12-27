"""到期提醒规则判定、QQ/163 邮箱 SMTP 发信与后台定时调度模块。"""

from __future__ import annotations

import logging
import smtplib
import threading
from datetime import datetime, timedelta
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from backend.db import get_connection
from backend.repositories import NotificationRepository, SettingRepository, now_iso

logger = logging.getLogger(__name__)

QUADRANT_LABELS = {
    "urgent_important": "重要且紧急",
    "not_urgent_important": "重要但不紧急",
    "urgent_not_important": "紧急但不重要",
    "not_urgent_not_important": "不重要不紧急",
}

EmailSenderFn = Callable[[Dict[str, Any], str, str, str], Tuple[bool, str]]


def _parse_hhmm(value: str, fallback: Tuple[int, int] = (9, 0)) -> Tuple[int, int]:
    try:
        h_str, m_str = value.strip().split(":")
        h, m = int(h_str), int(m_str)
        if 0 <= h <= 23 and 0 <= m <= 59:
            return h, m
    except (ValueError, AttributeError):
        pass
    return fallback


def evaluate_task_reminder(
    task: Dict[str, Any],
    now: datetime,
    date_only_hour: str = "09:00",
) -> Optional[Dict[str, Any]]:
    """
    判定单条任务当前是否应当触发提醒。

    规则：
    - 仅检查 status == 'todo'、reminder_enabled 为真、且有 due_date 的事项。
    - 无具体时间点（due_time 为空）：仅在截止前一天 date_only_hour（默认 09:00）触发一次 reminder_1d。
    - 有具体时间点（due_time 非空）：在截止前 24 小时触发 reminder_1d，在截止前 1 小时触发 reminder_1h。
      若创建/扫描时已进入 1 小时窗口，只触发 reminder_1h 并补记 reminded_1d_at，避免连发两封邮件。
    """
    if task.get("status") != "todo" or not task.get("reminder_enabled") or not task.get("due_date"):
        return None

    due_date_str = str(task["due_date"])
    due_time_str = task.get("due_time")

    if not due_time_str:
        # 纯日期任务：只触发截止前一天提醒
        if task.get("reminded_1d_at"):
            return None
        hour, minute = _parse_hhmm(date_only_hour, (9, 0))
        due_date_obj = datetime.strptime(due_date_str, "%Y-%m-%d")
        trigger_1d = (due_date_obj - timedelta(days=1)).replace(hour=hour, minute=minute, second=0, microsecond=0)
        if now >= trigger_1d:
            return {
                "kind": "reminder_1d",
                "title": f"明日截止：{task['title']}",
                "message": f"你的{QUADRANT_LABELS.get(task['quadrant'], '')}事项「{task['title']}」将于 {due_date_str} 截止，目前尚未完成。",
                "mark_1d": True,
                "mark_1h": False,
            }
        return None

    # 含具体时间点任务：提前一天 + 提前一小时
    due_dt = datetime.strptime(f"{due_date_str} {due_time_str}", "%Y-%m-%d %H:%M")
    trigger_1d = due_dt - timedelta(days=1)
    trigger_1h = due_dt - timedelta(hours=1)

    if now >= trigger_1h and not task.get("reminded_1h_at"):
        is_overdue = now > due_dt
        prefix = "已逾期提醒" if is_overdue else "1小时内截止"
        suffix = "已超过截止时间" if is_overdue else "将在 1 小时内截止"
        return {
            "kind": "reminder_1h",
            "title": f"{prefix}：{task['title']}",
            "message": f"你的{QUADRANT_LABELS.get(task['quadrant'], '')}事项「{task['title']}」截止时间为 {due_date_str} {due_time_str}，{suffix}，目前尚未完成。",
            "mark_1d": not bool(task.get("reminded_1d_at")),
            "mark_1h": True,
        }

    if now >= trigger_1d and not task.get("reminded_1d_at"):
        return {
            "kind": "reminder_1d",
            "title": f"明日截止：{task['title']}",
            "message": f"你的{QUADRANT_LABELS.get(task['quadrant'], '')}事项「{task['title']}」将于 {due_date_str} {due_time_str} 截止，目前尚未完成。",
            "mark_1d": True,
            "mark_1h": False,
        }

    return None


def send_smtp_email(
    smtp_config: Dict[str, Any],
    subject: str,
    body: str,
    to_email: str,
) -> Tuple[bool, str]:
    """通过 SMTP（兼容 QQ 邮箱 / 163 邮箱 SSL 465 与 STARTTLS 587）发送纯文本提醒邮件。"""
    host = str(smtp_config.get("smtp_host", "")).strip()
    port = int(smtp_config.get("smtp_port", 465) or 465)
    use_ssl = bool(smtp_config.get("smtp_use_ssl", True))
    user = str(smtp_config.get("smtp_user", "")).strip()
    password = str(smtp_config.get("smtp_password", "")).strip()
    recipient = str(to_email or "").strip()

    if not host or not user or not password or not recipient:
        return False, "邮件配置不完整，请先填写 SMTP 服务器、发件邮箱、授权码与收件邮箱。"

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = user
    msg["To"] = recipient
    msg.set_content(body, charset="utf-8")

    try:
        if use_ssl:
            with smtplib.SMTP_SSL(host, port, timeout=15) as server:
                server.login(user, password)
                server.send_message(msg)
        else:
            with smtplib.SMTP(host, port, timeout=15) as server:
                server.ehlo()
                server.starttls()
                server.ehlo()
                server.login(user, password)
                server.send_message(msg)
        return True, ""
    except smtplib.SMTPAuthenticationError:
        return False, "邮箱认证失败：QQ 邮箱和 163 邮箱请确认开启了 SMTP 服务，并使用「授权码」而非登录密码。"
    except (smtplib.SMTPException, OSError) as exc:
        return False, f"邮件发送失败：{exc}"


def build_email_body(task: Dict[str, Any], decision: Dict[str, Any]) -> str:
    due_text = f"{task['due_date']} {task['due_time']}" if task.get("due_time") else str(task["due_date"])
    lines = [
        decision["message"],
        "",
        f"事项：{task['title']}",
        f"象限：{QUADRANT_LABELS.get(task['quadrant'], task['quadrant'])}",
        f"截止：{due_text}",
    ]
    if task.get("notes"):
        lines.extend(["", "备忘内容：", task["notes"]])
    lines.extend(["", "—— 来自 todo日程表 本地提醒"])
    return "\n".join(lines)


def run_reminder_check(
    db_path: str | Path,
    default_settings: Optional[Dict[str, Any]] = None,
    now: Optional[datetime] = None,
    email_sender: Optional[EmailSenderFn] = None,
) -> List[Dict[str, Any]]:
    """扫描所有未完成且开启提醒的任务，写入通知并按需发送邮件。"""
    current_time = now or datetime.now()
    current_iso = current_time.replace(microsecond=0).isoformat(sep=" ")
    sender = email_sender or send_smtp_email

    settings = SettingRepository(db_path, defaults=default_settings).get_settings()
    notif_repo = NotificationRepository(db_path)

    conn = get_connection(db_path)
    try:
        rows = conn.execute(
            """
            SELECT * FROM tasks
            WHERE status = 'todo' AND reminder_enabled = 1 AND due_date IS NOT NULL
            """
        ).fetchall()
        tasks = [dict(row) for row in rows]
    finally:
        conn.close()

    triggered_notifications: List[Dict[str, Any]] = []

    for task in tasks:
        decision = evaluate_task_reminder(
            task,
            now=current_time,
            date_only_hour=str(settings.get("date_only_reminder_hour", "09:00")),
        )
        if not decision:
            continue

        email_status = "skipped"
        email_error = ""
        if settings.get("email_enabled"):
            subject = f"[todo日程表] {decision['title']}"
            body = build_email_body(task, decision)
            ok, err_msg = sender(settings, subject, body, str(settings.get("recipient_email", "")))
            if ok:
                email_status = "sent"
            else:
                email_status = "failed"
                email_error = err_msg
                logger.warning("提醒邮件发送失败（任务 #%s）：%s", task["id"], err_msg)

        notif = notif_repo.create_notification(
            task_id=task["id"],
            kind=decision["kind"],
            title=decision["title"],
            message=decision["message"],
            email_status=email_status,
            email_error=email_error,
        )
        triggered_notifications.append(notif)

        # 标记已提醒（防止重复发邮件和弹窗轰炸）
        updates: List[str] = []
        params: List[Any] = []
        if decision["mark_1d"]:
            updates.append("reminded_1d_at = ?")
            params.append(current_iso)
        if decision["mark_1h"]:
            updates.append("reminded_1h_at = ?")
            params.append(current_iso)
        if updates:
            updates.append("updated_at = ?")
            params.append(now_iso())
            params.append(task["id"])
            conn = get_connection(db_path)
            try:
                with conn:
                    conn.execute(f"UPDATE tasks SET {', '.join(updates)} WHERE id = ?", params)
            finally:
                conn.close()

    return triggered_notifications


class ReminderScheduler:
    """后台守护线程，定期扫描到期任务。"""

    def __init__(
        self,
        db_path: str | Path,
        default_settings: Optional[Dict[str, Any]] = None,
        interval_seconds: int = 30,
    ) -> None:
        self.db_path = Path(db_path)
        self.default_settings = default_settings or {}
        self.interval_seconds = interval_seconds
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._loop, name="todo-reminder-scheduler", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2)

    def _loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                run_reminder_check(self.db_path, default_settings=self.default_settings)
            except Exception as exc:  # pragma: no cover - 避免后台线程意外退出
                logger.exception("后台提醒扫描出错: %s", exc)
            self._stop_event.wait(self.interval_seconds)
