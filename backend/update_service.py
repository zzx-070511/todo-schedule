"""基于 GitHub Releases 的免费客户端更新检测与更新日志读取模块。"""

from __future__ import annotations

import json
import re
import time
import urllib.error
import urllib.request
from typing import Any, Callable, Dict, Optional, Tuple

from backend.config import RESOURCE_DIR
from backend.version import (
    APP_VERSION,
    GITHUB_ALL_RELEASES_API,
    GITHUB_LATEST_RELEASE_API,
    GITHUB_RELEASES_URL,
)

VERSION_RE = re.compile(r"^\s*[vV]?(\d+)(?:\.(\d+))?(?:\.(\d+))?(?:-([0-9A-Za-z.\-]+))?\s*$")

CACHE_TTL_SECONDS = 600
_cache_lock_time: float = 0.0
_cached_result: Optional[Dict[str, Any]] = None

JsonFetcherFn = Callable[[str], Tuple[int, Any]]


def parse_version(version_str: str) -> Tuple[int, int, int, int, str]:
    """解析语义化版本号为可比较元组：(major, minor, patch, is_stable, pre_tag)。"""
    match = VERSION_RE.match(str(version_str or ""))
    if not match:
        return (0, 0, 0, 0, str(version_str or ""))
    major = int(match.group(1) or 0)
    minor = int(match.group(2) or 0)
    patch = int(match.group(3) or 0)
    pre_tag = match.group(4) or ""
    # 正式版（is_stable=1）大于同号的预发布版（如 0.5.0 > 0.5.0-beta）
    is_stable = 0 if pre_tag else 1
    return (major, minor, patch, is_stable, pre_tag)


def compare_versions(version_a: str, version_b: str) -> int:
    """比较两个版本号：a > b 返回 1，a < b 返回 -1，相等返回 0。"""
    pa = parse_version(version_a)
    pb = parse_version(version_b)
    if pa > pb:
        return 1
    if pa < pb:
        return -1
    return 0


def _default_json_fetcher(url: str) -> Tuple[int, Any]:
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"todo-schedule/{APP_VERSION}",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=6) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw)
    except urllib.error.HTTPError as exc:
        return exc.code, None


def _pick_download_asset(assets: Any) -> Tuple[str, str]:
    """优先挑选 .exe 或 .zip 下载附件直链。"""
    if not isinstance(assets, list):
        return "", ""
    exe_hit = ("", "")
    zip_hit = ("", "")
    for item in assets:
        if not isinstance(item, dict):
            continue
        name = str(item.get("name", ""))
        url = str(item.get("browser_download_url", ""))
        lower = name.lower()
        if not url:
            continue
        if lower.endswith(".exe") and not exe_hit[1]:
            exe_hit = (name, url)
        elif lower.endswith(".zip") and not zip_hit[1]:
            zip_hit = (name, url)
    if exe_hit[1]:
        return exe_hit
    if zip_hit[1]:
        return zip_hit
    return "", ""


def check_for_updates(
    current_version: str = APP_VERSION,
    force: bool = False,
    fetcher: Optional[JsonFetcherFn] = None,
) -> Dict[str, Any]:
    """检查 GitHub Releases 上是否有比当前版本更新的发布版本。"""
    global _cache_lock_time, _cached_result

    use_cache = fetcher is None and not force
    now_ts = time.time()
    if use_cache and _cached_result is not None and (now_ts - _cache_lock_time) < CACHE_TTL_SECONDS:
        return dict(_cached_result)

    do_fetch = fetcher or _default_json_fetcher
    base_result: Dict[str, Any] = {
        "current_version": current_version,
        "latest_version": current_version,
        "has_update": False,
        "status": "up_to_date",
        "release_name": "",
        "release_notes": "",
        "published_at": "",
        "release_url": GITHUB_RELEASES_URL,
        "asset_name": "",
        "asset_download_url": "",
        "message": "",
    }

    try:
        status_code, data = do_fetch(GITHUB_LATEST_RELEASE_API)
        release: Optional[Dict[str, Any]] = None

        if status_code == 200 and isinstance(data, dict):
            release = data
        elif status_code == 404:
            # 尚无正式版或只有预发布版本（prerelease），回退查询列表
            list_status, list_data = do_fetch(GITHUB_ALL_RELEASES_API)
            if list_status == 200 and isinstance(list_data, list):
                for item in list_data:
                    if isinstance(item, dict) and not item.get("draft"):
                        release = item
                        break
                if release is None:
                    result = {
                        **base_result,
                        "status": "no_release",
                        "message": "当前已是最新版本（仓库暂未发布新版本）",
                    }
                    if fetcher is None:
                        _cached_result = result
                        _cache_lock_time = now_ts
                    return dict(result)
            else:
                raise RuntimeError(f"GitHub 返回状态码 {list_status}")
        else:
            raise RuntimeError(f"GitHub 返回状态码 {status_code}")

        tag = str(release.get("tag_name") or "").strip()
        latest_ver = tag.lstrip("vV") or current_version
        asset_name, asset_url = _pick_download_asset(release.get("assets"))
        has_update = compare_versions(latest_ver, current_version) > 0

        result = {
            **base_result,
            "latest_version": latest_ver,
            "has_update": has_update,
            "status": "update_available" if has_update else "up_to_date",
            "release_name": str(release.get("name") or tag or latest_ver),
            "release_notes": str(release.get("body") or "").strip(),
            "published_at": str(release.get("published_at") or "")[:10],
            "release_url": str(release.get("html_url") or GITHUB_RELEASES_URL),
            "asset_name": asset_name,
            "asset_download_url": asset_url,
            "message": f"发现新版本 v{latest_ver}" if has_update else f"当前已是最新版本（v{current_version}）",
        }
        if fetcher is None:
            _cached_result = result
            _cache_lock_time = now_ts
        return dict(result)
    except Exception:
        return {
            **base_result,
            "status": "error",
            "message": "暂时无法连接 GitHub（离线使用不受影响）",
        }


def clear_update_cache() -> None:
    """清空更新检测内存缓存（主要用于测试）。"""
    global _cache_lock_time, _cached_result
    _cache_lock_time = 0.0
    _cached_result = None


def read_changelog_text() -> str:
    """读取随程序内置的 CHANGELOG.md 升级维护记录。"""
    changelog_path = RESOURCE_DIR / "CHANGELOG.md"
    if not changelog_path.exists():
        return ""
    try:
        return changelog_path.read_text(encoding="utf-8")
    except OSError:
        return ""
