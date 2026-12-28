"""数据访问层（Repository）：集中封装任务与重要日的校验与读写逻辑。"""

from __future__ import annotations

import calendar
import re
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.db import get_connection

VALID_QUADRANTS = (
    "urgent_important",
    "not_urgent_important",
    "urgent_not_important",
    "not_urgent_not_important",
)
IMPORTANT_QUADRANTS = ("urgent_important", "not_urgent_important")
VALID_STATUSES = ("todo", "done")
VALID_REPEAT_RULES = ("none", "daily", "weekly", "monthly")
VALID_IMPORTANT_DAY_MODES = ("auto", "countdown", "countup")
VALID_THEMES = ("minimal", "puppy", "ink_cat", "seal", "capybara", "starry")

IMPORTANT_DAY_ICONS: List[Dict[str, Any]] = [
    {"key": "heart", "label": "爱心纪念", "keywords": ("恋爱", "纪念", "结婚", "表白", "领证", "七夕", "情人", "周年")},
    {"key": "cake", "label": "生日蛋糕", "keywords": ("生日", "寿辰", "生辰", "周岁")},
    {"key": "plane", "label": "旅行出发", "keywords": ("旅行", "旅游", "出游", "度假", "机票", "飞机", "秋游", "春游", "露营")},
    {"key": "exam", "label": "考试学业", "keywords": ("考试", "考研", "答辩", "面试", "毕业", "高考", "四六级", "论文", "开学")},
    {"key": "star", "label": "目标里程碑", "keywords": ("目标", "打卡", "发薪", "工资", "上线", "发版", "里程碑", "比赛")},
    {"key": "gift", "label": "节日礼物", "keywords": ("节日", "礼物", "惊喜", "圣诞", "新年", "元旦", "春节", "聚会", "派对")},
    {"key": "paw", "label": "萌宠日常", "keywords": ("猫", "狗", "宠物", "喵", "汪", "小黑", "毛孩子")},
    {"key": "home", "label": "暖心居家", "keywords": ("搬家", "回家", "乔迁", "房子", "房租", "家人", "爸妈", "妈妈", "爸爸")},
]
VALID_ICON_KEYS = tuple(item["key"] for item in IMPORTANT_DAY_ICONS)


def resolve_important_day_icon(title: str, icon: str = "auto") -> str:
    """根据显式图标或标题关键词解析出最终使用的贴纸图标 key。"""
    if icon and icon != "auto" and icon in VALID_ICON_KEYS:
        return icon
    text = (title or "").strip().lower()
    for item in IMPORTANT_DAY_ICONS:
        for kw in item["keywords"]:
            if kw in text:
                return item["key"]
    return "star"


def _compute_next_due_date(base_date_str: Optional[str], repeat_rule: str) -> Optional[str]:
    base = date.fromisoformat(base_date_str) if base_date_str else date.today()
    if repeat_rule == "daily":
        return (base + timedelta(days=1)).isoformat()
    if repeat_rule == "weekly":
        return (base + timedelta(days=7)).isoformat()
    if repeat_rule == "monthly":
        next_year = base.year + (1 if base.month == 12 else 0)
        next_month = 1 if base.month == 12 else base.month + 1
        return _safe_date_for_year(next_year, next_month, base.day).isoformat()
    return None

DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
TIME_RE = re.compile(r"^\d{2}:\d{2}$")


class ValidationError(ValueError):
    """请求参数校验失败时抛出的业务异常。"""


def now_iso() -> str:
    return datetime.now().replace(microsecond=0).isoformat(sep=" ")


def validate_date_str(value: Any, field_name: str = "日期") -> Optional[str]:
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip()
    if not DATE_RE.match(text):
        raise ValidationError(f"{field_name}格式必须为 YYYY-MM-DD")
    try:
        date.fromisoformat(text)
    except ValueError as exc:
        raise ValidationError(f"{field_name}不是有效的日期：{text}") from exc
    return text


def validate_time_str(value: Any, field_name: str = "时间") -> Optional[str]:
    if value is None or str(value).strip() == "":
        return None
    text = str(value).strip()
    if not TIME_RE.match(text):
        raise ValidationError(f"{field_name}格式必须为 HH:MM")
    hour_str, minute_str = text.split(":")
    hour, minute = int(hour_str), int(minute_str)
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValidationError(f"{field_name}超出有效范围：{text}")
    return f"{hour:02d}:{minute:02d}"


def _to_bool_int(value: Any, default: int = 0) -> int:
    if value is None:
        return default
    if isinstance(value, bool):
        return 1 if value else 0
    if isinstance(value, int):
        return 1 if value != 0 else 0
    return 1 if str(value).strip().lower() in {"1", "true", "yes", "on"} else 0


def _safe_date_for_year(year: int, month: int, day: int) -> date:
    """构建指定年份的日期；若 2 月 29 日遇非闰年则回退到 2 月 28 日。"""
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(day, last_day))


class TaskRepository:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)

    @staticmethod
    def _serialize(row: Any) -> Dict[str, Any]:
        keys = row.keys()
        repeat_rule = row["repeat_rule"] if "repeat_rule" in keys else "none"
        return {
            "id": row["id"],
            "title": row["title"],
            "notes": row["notes"],
            "quadrant": row["quadrant"],
            "status": row["status"],
            "due_date": row["due_date"],
            "due_time": row["due_time"],
            "repeat_rule": repeat_rule or "none",
            "reminder_enabled": bool(row["reminder_enabled"]),
            "reminded_1d_at": row["reminded_1d_at"],
            "reminded_1h_at": row["reminded_1h_at"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "completed_at": row["completed_at"],
        }

    def list_tasks(
        self,
        quadrant: Optional[str] = None,
        status: Optional[str] = None,
        due_date: Optional[str] = None,
        month: Optional[str] = None,
        q: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        clauses: List[str] = []
        params: List[Any] = []

        if quadrant:
            if quadrant not in VALID_QUADRANTS:
                raise ValidationError("无效的象限参数")
            clauses.append("quadrant = ?")
            params.append(quadrant)

        if status:
            if status not in VALID_STATUSES:
                raise ValidationError("无效的任务状态参数")
            clauses.append("status = ?")
            params.append(status)

        if due_date:
            validated_date = validate_date_str(due_date, "筛选日期")
            clauses.append("due_date = ?")
            params.append(validated_date)

        if month:
            if not re.match(r"^\d{4}-\d{2}$", month.strip()):
                raise ValidationError("月份格式必须为 YYYY-MM")
            clauses.append("due_date LIKE ?")
            params.append(f"{month.strip()}-%")

        if q and q.strip():
            like_term = f"%{q.strip()}%"
            clauses.append("(title LIKE ? OR notes LIKE ?)")
            params.extend([like_term, like_term])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT * FROM tasks
            {where_sql}
            ORDER BY
                CASE WHEN status = 'todo' THEN 0 ELSE 1 END,
                CASE WHEN due_date IS NULL THEN 1 ELSE 0 END,
                due_date ASC,
                CASE WHEN due_time IS NULL THEN 1 ELSE 0 END,
                due_time ASC,
                id DESC
        """
        conn = get_connection(self.db_path)
        try:
            rows = conn.execute(sql, params).fetchall()
            return [self._serialize(row) for row in rows]
        finally:
            conn.close()

    def list_tasks_for_month(self, year: int, month: int) -> List[Dict[str, Any]]:
        return self.list_tasks(month=f"{year:04d}-{month:02d}")

    def get_task(self, task_id: int) -> Optional[Dict[str, Any]]:
        conn = get_connection(self.db_path)
        try:
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            return self._serialize(row) if row else None
        finally:
            conn.close()

    def create_task(self, data: Dict[str, Any]) -> Dict[str, Any]:
        title = str(data.get("title", "")).strip()
        if not title:
            raise ValidationError("事项标题不能为空")
        if len(title) > 200:
            raise ValidationError("事项标题不能超过 200 个字符")

        notes = str(data.get("notes", "") or "").strip()
        quadrant = str(data.get("quadrant", "urgent_important")).strip()
        if quadrant not in VALID_QUADRANTS:
            raise ValidationError("无效的象限类型")

        status = str(data.get("status", "todo")).strip()
        if status not in VALID_STATUSES:
            raise ValidationError("无效的任务状态")

        due_date = validate_date_str(data.get("due_date"), "截止日期")
        due_time = validate_time_str(data.get("due_time"), "截止时间")
        if due_time and not due_date:
            raise ValidationError("设置具体时间点前请先选择截止日期")

        repeat_rule = str(data.get("repeat_rule", "none") or "none").strip()
        if repeat_rule not in VALID_REPEAT_RULES:
            raise ValidationError("无效的重复周期，请选 none / daily / weekly / monthly")

        if "reminder_enabled" in data and data.get("reminder_enabled") is not None:
            reminder_enabled = _to_bool_int(data.get("reminder_enabled"))
        else:
            # 重要象限且设置了截止日期时，默认开启提醒
            reminder_enabled = 1 if (quadrant in IMPORTANT_QUADRANTS and due_date) else 0

        if not due_date:
            reminder_enabled = 0

        timestamp = now_iso()
        completed_at = timestamp if status == "done" else None

        conn = get_connection(self.db_path)
        try:
            with conn:
                cursor = conn.execute(
                    """
                    INSERT INTO tasks (
                        title, notes, quadrant, status, due_date, due_time,
                        repeat_rule, reminder_enabled, created_at, updated_at, completed_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        title,
                        notes,
                        quadrant,
                        status,
                        due_date,
                        due_time,
                        repeat_rule,
                        reminder_enabled,
                        timestamp,
                        timestamp,
                        completed_at,
                    ),
                )
                task_id = cursor.lastrowid
            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            return self._serialize(row)
        finally:
            conn.close()

    def update_task_with_repeat(
        self, task_id: int, data: Dict[str, Any]
    ) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]]]:
        """更新任务；若从未完成变为已完成且设置了循环规则，自动生成下一期任务。"""
        conn = get_connection(self.db_path)
        try:
            existing = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            if not existing:
                return None, None

            title = existing["title"]
            if "title" in data:
                title = str(data.get("title", "")).strip()
                if not title:
                    raise ValidationError("事项标题不能为空")
                if len(title) > 200:
                    raise ValidationError("事项标题不能超过 200 个字符")

            notes = existing["notes"]
            if "notes" in data:
                notes = str(data.get("notes", "") or "").strip()

            quadrant = existing["quadrant"]
            if "quadrant" in data:
                quadrant = str(data.get("quadrant", "")).strip()
                if quadrant not in VALID_QUADRANTS:
                    raise ValidationError("无效的象限类型")

            status = existing["status"]
            completed_at = existing["completed_at"]
            if "status" in data:
                status = str(data.get("status", "")).strip()
                if status not in VALID_STATUSES:
                    raise ValidationError("无效的任务状态")
                if status == "done" and existing["status"] != "done":
                    completed_at = now_iso()
                elif status == "todo":
                    completed_at = None

            due_date = existing["due_date"]
            if "due_date" in data:
                due_date = validate_date_str(data.get("due_date"), "截止日期")

            due_time = existing["due_time"]
            if "due_time" in data:
                due_time = validate_time_str(data.get("due_time"), "截止时间")

            if due_time and not due_date:
                raise ValidationError("设置具体时间点前请先选择截止日期")

            existing_repeat = existing["repeat_rule"] if "repeat_rule" in existing.keys() else "none"
            repeat_rule = existing_repeat or "none"
            if "repeat_rule" in data:
                repeat_rule = str(data.get("repeat_rule", "none") or "none").strip()
                if repeat_rule not in VALID_REPEAT_RULES:
                    raise ValidationError("无效的重复周期")

            reminder_enabled = existing["reminder_enabled"]
            if "reminder_enabled" in data:
                reminder_enabled = _to_bool_int(data.get("reminder_enabled"))
            if not due_date:
                reminder_enabled = 0

            due_changed = (due_date != existing["due_date"]) or (due_time != existing["due_time"])
            reminded_1d_at = None if due_changed else existing["reminded_1d_at"]
            reminded_1h_at = None if due_changed else existing["reminded_1h_at"]

            timestamp = now_iso()
            just_completed = existing["status"] != "done" and status == "done"
            next_task: Optional[Dict[str, Any]] = None

            with conn:
                conn.execute(
                    """
                    UPDATE tasks
                    SET title = ?, notes = ?, quadrant = ?, status = ?,
                        due_date = ?, due_time = ?, repeat_rule = ?, reminder_enabled = ?,
                        reminded_1d_at = ?, reminded_1h_at = ?,
                        updated_at = ?, completed_at = ?
                    WHERE id = ?
                    """,
                    (
                        title,
                        notes,
                        quadrant,
                        status,
                        due_date,
                        due_time,
                        repeat_rule,
                        reminder_enabled,
                        reminded_1d_at,
                        reminded_1h_at,
                        timestamp,
                        completed_at,
                        task_id,
                    ),
                )

                if just_completed and repeat_rule in ("daily", "weekly", "monthly"):
                    next_due_date = _compute_next_due_date(due_date, repeat_rule)
                    next_reminder = 1 if (reminder_enabled or quadrant in IMPORTANT_QUADRANTS) else 0
                    cursor = conn.execute(
                        """
                        INSERT INTO tasks (
                            title, notes, quadrant, status, due_date, due_time,
                            repeat_rule, reminder_enabled, created_at, updated_at, completed_at
                        ) VALUES (?, ?, ?, 'todo', ?, ?, ?, ?, ?, ?, NULL)
                        """,
                        (
                            title,
                            notes,
                            quadrant,
                            next_due_date,
                            due_time,
                            repeat_rule,
                            next_reminder,
                            timestamp,
                            timestamp,
                        ),
                    )
                    next_row = conn.execute("SELECT * FROM tasks WHERE id = ?", (cursor.lastrowid,)).fetchone()
                    next_task = self._serialize(next_row)

            row = conn.execute("SELECT * FROM tasks WHERE id = ?", (task_id,)).fetchone()
            return self._serialize(row), next_task
        finally:
            conn.close()

    def update_task(self, task_id: int, data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        updated, _ = self.update_task_with_repeat(task_id, data)
        return updated

    def delete_task(self, task_id: int) -> bool:
        conn = get_connection(self.db_path)
        try:
            with conn:
                cursor = conn.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
                return cursor.rowcount > 0
        finally:
            conn.close()


def compute_important_day_metrics(row: Any, today: Optional[date] = None) -> Dict[str, Any]:
    """计算重要日的倒计时 / 正计时指标与显示文案。"""
    current_date = today or date.today()
    original_target = date.fromisoformat(row["target_date"])
    mode = row["mode"]
    repeat_yearly = bool(row["repeat_yearly"])

    if repeat_yearly and mode in ("auto", "countdown"):
        candidate = _safe_date_for_year(current_date.year, original_target.month, original_target.day)
        if candidate < current_date:
            candidate = _safe_date_for_year(current_date.year + 1, original_target.month, original_target.day)
        effective_target = candidate
    else:
        effective_target = original_target

    days_diff = (effective_target - current_date).days
    abs_days = abs(days_diff)
    inclusive_days = abs_days + 1

    if mode == "auto":
        effective_mode = "countdown" if days_diff >= 0 else "countup"
    else:
        effective_mode = mode

    if days_diff == 0:
        display_text = "就是今天！"
        short_label = "今天"
    elif effective_mode == "countdown":
        if days_diff > 0:
            display_text = f"还有 {days_diff} 天"
            short_label = f"剩 {days_diff} 天"
        else:
            display_text = f"已过目标日 {abs_days} 天"
            short_label = f"已过 {abs_days} 天"
    else:
        # 正计时
        if days_diff < 0:
            display_text = f"已过去 {abs_days} 天（第 {inclusive_days} 天）"
            short_label = f"第 {inclusive_days} 天"
        else:
            display_text = f"距离开始还有 {days_diff} 天"
            short_label = f"还有 {days_diff} 天"

    raw_icon = row["icon"] if "icon" in row.keys() else "auto"
    raw_icon = raw_icon or "auto"
    resolved_icon = resolve_important_day_icon(row["title"], raw_icon)

    return {
        "id": row["id"],
        "title": row["title"],
        "target_date": row["target_date"],
        "effective_target_date": effective_target.isoformat(),
        "mode": mode,
        "effective_mode": effective_mode,
        "icon": raw_icon,
        "resolved_icon": resolved_icon,
        "icon_url": f"/static/assets/stickers/{resolved_icon}.png",
        "notes": row["notes"],
        "repeat_yearly": repeat_yearly,
        "days_diff": days_diff,
        "abs_days": abs_days,
        "inclusive_days": inclusive_days,
        "display_text": display_text,
        "short_label": short_label,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }


class ImportantDayRepository:
    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)

    def list_important_days(self, today: Optional[date] = None) -> List[Dict[str, Any]]:
        conn = get_connection(self.db_path)
        try:
            rows = conn.execute("SELECT * FROM important_days ORDER BY id DESC").fetchall()
            items = [compute_important_day_metrics(row, today=today) for row in rows]
            # 今天最优先，其次按倒计时剩余天数升序，再按正计时天数升序
            items.sort(
                key=lambda item: (
                    0 if item["days_diff"] == 0 else (1 if item["effective_mode"] == "countdown" and item["days_diff"] > 0 else 2),
                    item["abs_days"],
                    -item["id"],
                )
            )
            return items
        finally:
            conn.close()

    def list_important_days_for_month(self, year: int, month: int, today: Optional[date] = None) -> List[Dict[str, Any]]:
        """返回指定月份内应当显示的全部重要日（含每年重复的生日/纪念日）。"""
        conn = get_connection(self.db_path)
        try:
            rows = conn.execute("SELECT * FROM important_days ORDER BY target_date ASC, id DESC").fetchall()
            results: List[Dict[str, Any]] = []
            for row in rows:
                target = date.fromisoformat(row["target_date"])
                occurrence: Optional[date] = None
                if bool(row["repeat_yearly"]):
                    if target.month == month:
                        occurrence = _safe_date_for_year(year, target.month, target.day)
                else:
                    if target.year == year and target.month == month:
                        occurrence = target
                if occurrence is not None:
                    item = compute_important_day_metrics(row, today=today)
                    item["calendar_date"] = occurrence.isoformat()
                    results.append(item)
            return results
        finally:
            conn.close()

    def get_important_day(self, day_id: int, today: Optional[date] = None) -> Optional[Dict[str, Any]]:
        conn = get_connection(self.db_path)
        try:
            row = conn.execute("SELECT * FROM important_days WHERE id = ?", (day_id,)).fetchone()
            return compute_important_day_metrics(row, today=today) if row else None
        finally:
            conn.close()

    def create_important_day(self, data: Dict[str, Any], today: Optional[date] = None) -> Dict[str, Any]:
        title = str(data.get("title", "")).strip()
        if not title:
            raise ValidationError("重要日名称不能为空")
        if len(title) > 120:
            raise ValidationError("重要日名称不能超过 120 个字符")

        target_date = validate_date_str(data.get("target_date"), "目标日期")
        if not target_date:
            raise ValidationError("请选择目标日期")

        mode = str(data.get("mode", "auto")).strip()
        if mode not in VALID_IMPORTANT_DAY_MODES:
            raise ValidationError("无效的计时方式，请选 auto / countdown / countup")

        notes = str(data.get("notes", "") or "").strip()
        repeat_yearly = _to_bool_int(data.get("repeat_yearly"), 0)
        icon = str(data.get("icon", "auto") or "auto").strip()
        if icon != "auto" and icon not in VALID_ICON_KEYS:
            raise ValidationError("无效的贴纸图标类型")
        timestamp = now_iso()

        conn = get_connection(self.db_path)
        try:
            with conn:
                cursor = conn.execute(
                    """
                    INSERT INTO important_days (
                        title, target_date, mode, icon, notes, repeat_yearly, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (title, target_date, mode, icon, notes, repeat_yearly, timestamp, timestamp),
                )
                day_id = cursor.lastrowid
            row = conn.execute("SELECT * FROM important_days WHERE id = ?", (day_id,)).fetchone()
            return compute_important_day_metrics(row, today=today)
        finally:
            conn.close()

    def update_important_day(
        self,
        day_id: int,
        data: Dict[str, Any],
        today: Optional[date] = None,
    ) -> Optional[Dict[str, Any]]:
        conn = get_connection(self.db_path)
        try:
            existing = conn.execute("SELECT * FROM important_days WHERE id = ?", (day_id,)).fetchone()
            if not existing:
                return None

            title = existing["title"]
            if "title" in data:
                title = str(data.get("title", "")).strip()
                if not title:
                    raise ValidationError("重要日名称不能为空")
                if len(title) > 120:
                    raise ValidationError("重要日名称不能超过 120 个字符")

            target_date = existing["target_date"]
            if "target_date" in data:
                target_date = validate_date_str(data.get("target_date"), "目标日期")
                if not target_date:
                    raise ValidationError("请选择目标日期")

            mode = existing["mode"]
            if "mode" in data:
                mode = str(data.get("mode", "")).strip()
                if mode not in VALID_IMPORTANT_DAY_MODES:
                    raise ValidationError("无效的计时方式")

            notes = existing["notes"]
            if "notes" in data:
                notes = str(data.get("notes", "") or "").strip()

            repeat_yearly = existing["repeat_yearly"]
            if "repeat_yearly" in data:
                repeat_yearly = _to_bool_int(data.get("repeat_yearly"))

            existing_icon = existing["icon"] if "icon" in existing.keys() else "auto"
            icon = existing_icon or "auto"
            if "icon" in data:
                icon = str(data.get("icon", "auto") or "auto").strip()
                if icon != "auto" and icon not in VALID_ICON_KEYS:
                    raise ValidationError("无效的贴纸图标类型")

            timestamp = now_iso()
            with conn:
                conn.execute(
                    """
                    UPDATE important_days
                    SET title = ?, target_date = ?, mode = ?, icon = ?, notes = ?,
                        repeat_yearly = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (title, target_date, mode, icon, notes, repeat_yearly, timestamp, day_id),
                )
            row = conn.execute("SELECT * FROM important_days WHERE id = ?", (day_id,)).fetchone()
            return compute_important_day_metrics(row, today=today)
        finally:
            conn.close()

    def delete_important_day(self, day_id: int) -> bool:
        conn = get_connection(self.db_path)
        try:
            with conn:
                cursor = conn.execute("DELETE FROM important_days WHERE id = ?", (day_id,))
                return cursor.rowcount > 0
        finally:
            conn.close()


SETTING_KEYS = (
    "email_enabled",
    "smtp_provider",
    "smtp_host",
    "smtp_port",
    "smtp_use_ssl",
    "smtp_user",
    "smtp_password",
    "recipient_email",
    "date_only_reminder_hour",
    "theme",
    "bg_opacity",
    "show_today_bar",
)


class SettingRepository:
    """应用设置仓储：从 SQLite 读写，缺失项回退到 .env 默认配置。"""

    def __init__(self, db_path: str | Path, defaults: Optional[Dict[str, Any]] = None) -> None:
        self.db_path = Path(db_path)
        self.defaults = defaults or {}

    def get_settings(self) -> Dict[str, Any]:
        conn = get_connection(self.db_path)
        try:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
            stored = {row["key"]: row["value"] for row in rows}
        finally:
            conn.close()

        def _get_raw(key: str, fallback: Any = "") -> Any:
            if key in stored:
                return stored[key]
            return self.defaults.get(key, fallback)

        try:
            smtp_port = int(_get_raw("smtp_port", 465))
        except (TypeError, ValueError):
            smtp_port = 465

        provider = str(_get_raw("smtp_provider", "qq")).strip().lower()
        if provider not in ("qq", "163", "custom"):
            provider = "custom"

        theme = str(_get_raw("theme", "puppy")).strip().lower()
        if theme not in VALID_THEMES:
            theme = "puppy"

        try:
            bg_opacity = max(0, min(85, int(_get_raw("bg_opacity", 45))))
        except (TypeError, ValueError):
            bg_opacity = 45

        return {
            "email_enabled": _to_bool_int(_get_raw("email_enabled", False)) == 1,
            "smtp_provider": provider,
            "smtp_host": str(_get_raw("smtp_host", "smtp.qq.com")).strip(),
            "smtp_port": smtp_port,
            "smtp_use_ssl": _to_bool_int(_get_raw("smtp_use_ssl", True), default=1) == 1,
            "smtp_user": str(_get_raw("smtp_user", "")).strip(),
            "smtp_password": str(_get_raw("smtp_password", "")).strip(),
            "recipient_email": str(_get_raw("recipient_email", "")).strip(),
            "date_only_reminder_hour": str(_get_raw("date_only_reminder_hour", "09:00")).strip() or "09:00",
            "theme": theme,
            "bg_opacity": bg_opacity,
            "show_today_bar": _to_bool_int(_get_raw("show_today_bar", True), default=1) == 1,
        }

    def get_public_settings(self) -> Dict[str, Any]:
        """返回给前端的安全配置视图（隐藏 SMTP 授权码明文）。"""
        settings = self.get_settings()
        password = settings.pop("smtp_password", "")
        settings["smtp_password_set"] = bool(password)
        return settings

    def update_settings(self, data: Dict[str, Any]) -> Dict[str, Any]:
        current = self.get_settings()

        if "email_enabled" in data:
            current["email_enabled"] = _to_bool_int(data.get("email_enabled")) == 1

        if "smtp_provider" in data:
            provider = str(data.get("smtp_provider", "")).strip().lower()
            if provider not in ("qq", "163", "custom"):
                raise ValidationError("不支持的邮箱类型，请选择 qq / 163 / custom")
            current["smtp_provider"] = provider

        if "smtp_host" in data:
            current["smtp_host"] = str(data.get("smtp_host", "") or "").strip()

        if "smtp_port" in data:
            try:
                port = int(data.get("smtp_port"))
            except (TypeError, ValueError) as exc:
                raise ValidationError("SMTP 端口必须是数字") from exc
            if not (1 <= port <= 65535):
                raise ValidationError("SMTP 端口必须在 1-65535 之间")
            current["smtp_port"] = port

        if "smtp_use_ssl" in data:
            current["smtp_use_ssl"] = _to_bool_int(data.get("smtp_use_ssl")) == 1

        if "smtp_user" in data:
            current["smtp_user"] = str(data.get("smtp_user", "") or "").strip()

        if "smtp_password" in data:
            new_pwd = str(data.get("smtp_password", "") or "").strip()
            # 前端留空时保留原有授权码，避免编辑其他项时意外清空
            if new_pwd:
                current["smtp_password"] = new_pwd

        if "clear_smtp_password" in data and _to_bool_int(data.get("clear_smtp_password")) == 1:
            current["smtp_password"] = ""

        if "recipient_email" in data:
            current["recipient_email"] = str(data.get("recipient_email", "") or "").strip()

        if "date_only_reminder_hour" in data:
            validated_hour = validate_time_str(data.get("date_only_reminder_hour"), "纯日期提醒时刻")
            current["date_only_reminder_hour"] = validated_hour or "09:00"

        if "theme" in data:
            theme = str(data.get("theme", "")).strip().lower()
            if theme not in VALID_THEMES:
                raise ValidationError("不支持的主题名称")
            current["theme"] = theme

        if "bg_opacity" in data:
            try:
                opacity = int(data.get("bg_opacity"))
            except (TypeError, ValueError) as exc:
                raise ValidationError("背景透明度必须是数字") from exc
            current["bg_opacity"] = max(0, min(85, opacity))

        if "show_today_bar" in data:
            current["show_today_bar"] = _to_bool_int(data.get("show_today_bar")) == 1

        conn = get_connection(self.db_path)
        try:
            with conn:
                for key in SETTING_KEYS:
                    val = current[key]
                    if isinstance(val, bool):
                        serialized = "true" if val else "false"
                    else:
                        serialized = str(val)
                    conn.execute(
                        """
                        INSERT INTO settings (key, value) VALUES (?, ?)
                        ON CONFLICT(key) DO UPDATE SET value = excluded.value
                        """,
                        (key, serialized),
                    )
        finally:
            conn.close()

        return self.get_public_settings()


class NotificationRepository:
    """应用内通知记录仓储（供顶栏通知铃铛和浏览器弹窗轮询使用）。"""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)

    @staticmethod
    def _serialize(row: Any) -> Dict[str, Any]:
        return {
            "id": row["id"],
            "task_id": row["task_id"],
            "kind": row["kind"],
            "title": row["title"],
            "message": row["message"],
            "email_status": row["email_status"],
            "email_error": row["email_error"],
            "is_read": bool(row["is_read"]),
            "created_at": row["created_at"],
        }

    def create_notification(
        self,
        *,
        task_id: Optional[int],
        kind: str,
        title: str,
        message: str,
        email_status: str = "skipped",
        email_error: str = "",
    ) -> Dict[str, Any]:
        created_at = now_iso()
        conn = get_connection(self.db_path)
        try:
            with conn:
                cursor = conn.execute(
                    """
                    INSERT INTO notifications (
                        task_id, kind, title, message, email_status, email_error, is_read, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, 0, ?)
                    """,
                    (task_id, kind, title, message, email_status, email_error, created_at),
                )
                notif_id = cursor.lastrowid
            row = conn.execute("SELECT * FROM notifications WHERE id = ?", (notif_id,)).fetchone()
            return self._serialize(row)
        finally:
            conn.close()

    def list_notifications(self, unread_only: bool = False, limit: int = 50) -> List[Dict[str, Any]]:
        safe_limit = max(1, min(int(limit), 200))
        where_sql = "WHERE is_read = 0" if unread_only else ""
        conn = get_connection(self.db_path)
        try:
            rows = conn.execute(
                f"SELECT * FROM notifications {where_sql} ORDER BY id DESC LIMIT ?",
                (safe_limit,),
            ).fetchall()
            return [self._serialize(row) for row in rows]
        finally:
            conn.close()

    def count_unread(self) -> int:
        conn = get_connection(self.db_path)
        try:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM notifications WHERE is_read = 0").fetchone()
            return int(row["cnt"])
        finally:
            conn.close()

    def mark_read(self, notif_id: int) -> bool:
        conn = get_connection(self.db_path)
        try:
            with conn:
                cursor = conn.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (notif_id,))
                return cursor.rowcount > 0
        finally:
            conn.close()

    def mark_all_read(self) -> int:
        conn = get_connection(self.db_path)
        try:
            with conn:
                cursor = conn.execute("UPDATE notifications SET is_read = 1 WHERE is_read = 0")
                return cursor.rowcount
        finally:
            conn.close()


def export_backup_data(db_path: str | Path, defaults: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """导出任务、重要日与外观偏好为安全 JSON（不包含邮箱授权码等隐私信息）。"""
    tasks = TaskRepository(db_path).list_tasks()
    important_days = ImportantDayRepository(db_path).list_important_days()
    settings = SettingRepository(db_path, defaults=defaults).get_public_settings()
    return {
        "app": "todo日程表",
        "version": 3,
        "exported_at": now_iso(),
        "tasks": [
            {
                "title": t["title"],
                "notes": t["notes"],
                "quadrant": t["quadrant"],
                "status": t["status"],
                "due_date": t["due_date"],
                "due_time": t["due_time"],
                "repeat_rule": t["repeat_rule"],
                "reminder_enabled": t["reminder_enabled"],
            }
            for t in tasks
        ],
        "important_days": [
            {
                "title": d["title"],
                "target_date": d["target_date"],
                "mode": d["mode"],
                "icon": d["icon"],
                "notes": d["notes"],
                "repeat_yearly": d["repeat_yearly"],
            }
            for d in important_days
        ],
        "appearance": {
            "theme": settings["theme"],
            "bg_opacity": settings["bg_opacity"],
            "show_today_bar": settings["show_today_bar"],
        },
    }


def import_backup_data(
    db_path: str | Path,
    payload: Dict[str, Any],
    mode: str = "merge",
    defaults: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """导入 JSON 备份（merge: 追加，replace: 清空旧任务/重要日后恢复）。"""
    if not isinstance(payload, dict):
        raise ValidationError("备份文件格式无效")
    if mode not in ("merge", "replace"):
        raise ValidationError("导入模式必须是 merge 或 replace")

    tasks_in = payload.get("tasks", [])
    days_in = payload.get("important_days", [])
    if not isinstance(tasks_in, list) or not isinstance(days_in, list):
        raise ValidationError("备份文件中的 tasks 和 important_days 必须是数组")

    if mode == "replace":
        conn = get_connection(db_path)
        try:
            with conn:
                conn.execute("DELETE FROM notifications")
                conn.execute("DELETE FROM tasks")
                conn.execute("DELETE FROM important_days")
        finally:
            conn.close()

    task_repo = TaskRepository(db_path)
    imp_repo = ImportantDayRepository(db_path)

    imported_tasks = 0
    for item in tasks_in:
        if isinstance(item, dict) and str(item.get("title", "")).strip():
            task_repo.create_task(item)
            imported_tasks += 1

    imported_days = 0
    for item in days_in:
        if isinstance(item, dict) and str(item.get("title", "")).strip() and item.get("target_date"):
            imp_repo.create_important_day(item)
            imported_days += 1

    appearance = payload.get("appearance")
    if isinstance(appearance, dict):
        SettingRepository(db_path, defaults=defaults).update_settings(
            {k: appearance[k] for k in ("theme", "bg_opacity", "show_today_bar") if k in appearance}
        )

    return {
        "mode": mode,
        "imported_tasks": imported_tasks,
        "imported_important_days": imported_days,
    }

