"""中国法定节假日与调休离线数据读取模块（来源：NateScarlet/holiday-cn）。"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Dict, Optional

from backend.config import RESOURCE_DIR

HOLIDAYS_FILE = RESOURCE_DIR / "backend" / "data" / "holidays_cn.json"


@lru_cache(maxsize=1)
def _load_holidays_map() -> Dict[str, Dict[str, object]]:
    if not HOLIDAYS_FILE.exists():
        return {}
    try:
        raw = json.loads(HOLIDAYS_FILE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    days = raw.get("days", {})
    return days if isinstance(days, dict) else {}


def get_holiday_info(date_str: str) -> Optional[Dict[str, object]]:
    """获取单日的节假日/调休信息；非节假日返回 None。"""
    return _load_holidays_map().get(date_str)


def get_holidays_for_month(year: int, month: int) -> Dict[str, Dict[str, object]]:
    """返回指定年月内所有的法定节假日与调休安排。"""
    prefix = f"{year:04d}-{month:02d}-"
    days = _load_holidays_map()
    return {k: v for k, v in days.items() if k.startswith(prefix)}
