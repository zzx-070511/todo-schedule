"""todo日程表 统一版本号与 GitHub 仓库元数据定义。"""

from __future__ import annotations

APP_NAME = "todo日程表"
APP_VERSION = "0.5.0"

GITHUB_REPO = "zzx-seabao/todo-schedule"
GITHUB_REPO_URL = f"https://github.com/{GITHUB_REPO}"
GITHUB_RELEASES_URL = f"{GITHUB_REPO_URL}/releases"
GITHUB_LATEST_RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest"
GITHUB_ALL_RELEASES_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases?per_page=5"
