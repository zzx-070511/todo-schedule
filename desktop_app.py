"""todo日程表 Windows 桌面版入口（支持打包为独立无黑框 .exe + 右下角系统托盘常驻）。"""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

from backend import create_app
from backend.config import DEFAULT_DATA_DIR, RESOURCE_DIR, get_app_config
from backend.reminder_service import run_reminder_check
from backend.version import APP_VERSION

RUN_REG_PATH = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_REG_NAME = "TodoScheduleApp"
ICON_FILE = RESOURCE_DIR / "frontend" / "static" / "assets" / "app_icon.ico"


def _setup_logging() -> None:
    DEFAULT_DATA_DIR.mkdir(parents=True, exist_ok=True)
    log_file = DEFAULT_DATA_DIR / "app.log"
    if sys.stdout is None or sys.stderr is None:
        stream = open(log_file, "a", encoding="utf-8", buffering=1)
        if sys.stdout is None:
            sys.stdout = stream
        if sys.stderr is None:
            sys.stderr = stream
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[logging.FileHandler(log_file, encoding="utf-8")],
    )


def _probe_health(base_url: str, timeout: float = 0.8) -> bool:
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        with opener.open(f"{base_url}/api/health", timeout=timeout) as resp:
            return resp.status == 200
    except Exception:
        return False


def _wait_until_ready(base_url: str, timeout_sec: float = 10.0) -> bool:
    deadline = time.time() + timeout_sec
    while time.time() < deadline:
        if _probe_health(base_url, timeout=0.6):
            return True
        time.sleep(0.12)
    return False


def _find_chromium_app_browser() -> str | None:
    candidates = [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for path in candidates:
        if Path(path).exists():
            return path
    for cmd in ("msedge", "chrome"):
        found = shutil.which(cmd)
        if found:
            return found
    return None


def open_app_window(url: str) -> None:
    """优先使用 Edge / Chrome 应用模式打开无地址栏的独立软件窗口。"""
    if os.environ.get("TODO_NO_BROWSER") == "1":
        return
    browser = _find_chromium_app_browser()
    if browser:
        try:
            subprocess.Popen(
                [browser, f"--app={url}", "--window-size=1280,840"],
                close_fds=True,
            )
            return
        except Exception as exc:
            logging.warning("启动独立应用窗口失败，回退默认浏览器: %s", exc)
    webbrowser.open(url)


def _startup_command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).resolve()}"'
    return f'"{Path(sys.executable).resolve()}" "{Path(__file__).resolve()}"'


def _is_autostart_enabled() -> bool:
    if os.name != "nt":
        return False
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_READ) as key:
            winreg.QueryValueEx(key, RUN_REG_NAME)
            return True
    except OSError:
        return False


def _set_autostart(enabled: bool) -> None:
    if os.name != "nt":
        return
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_REG_PATH, 0, winreg.KEY_SET_VALUE) as key:
        if enabled:
            winreg.SetValueEx(key, RUN_REG_NAME, 0, winreg.REG_SZ, _startup_command())
        else:
            try:
                winreg.DeleteValue(key, RUN_REG_NAME)
            except FileNotFoundError:
                pass


def _load_tray_icon_image():
    from PIL import Image, ImageDraw

    if ICON_FILE.exists():
        try:
            return Image.open(ICON_FILE).convert("RGBA")
        except Exception:
            pass
    img = Image.new("RGBA", (64, 64), (217, 111, 91, 255))
    draw = ImageDraw.Draw(img)
    draw.line([(16, 34), (28, 46), (48, 22)], fill=(255, 255, 255, 255), width=6)
    return img


def main() -> int:
    _setup_logging()
    cfg = get_app_config()
    host = str(cfg["app_host"])
    port = int(cfg["app_port"])
    base_url = f"http://{host}:{port}"

    # 单实例防重复启动：若已在后台运行，直接呼出窗口
    if _probe_health(base_url):
        logging.info("检测到 todo日程表 已在运行，直接打开窗口。")
        open_app_window(base_url)
        return 0

    from werkzeug.serving import make_server

    app = create_app(start_scheduler=True)
    server = make_server(host, port, app, threaded=True)
    server_thread = threading.Thread(target=server.serve_forever, name="todo-wsgi-server", daemon=True)
    server_thread.start()
    logging.info("todo日程表 桌面服务已启动: %s", base_url)

    _wait_until_ready(base_url, timeout_sec=10.0)
    open_app_window(base_url)

    def shutdown() -> None:
        logging.info("正在退出 todo日程表...")
        scheduler = app.extensions.get("reminder_scheduler")
        if scheduler is not None:
            scheduler.stop()
        try:
            server.shutdown()
        except Exception:
            pass

    if os.environ.get("TODO_NO_TRAY") == "1":
        try:
            while server_thread.is_alive():
                time.sleep(0.5)
        except KeyboardInterrupt:
            pass
        finally:
            shutdown()
        return 0

    import pystray

    def on_open(_icon, _item):
        open_app_window(base_url)

    def on_check_now(_icon, _item):
        def _job():
            try:
                triggered = run_reminder_check(app.config["DB_PATH"], default_settings=cfg["default_settings"])
                logging.info("手动托盘检查完成，新触发 %d 条提醒。", len(triggered))
            except Exception as exc:
                logging.exception("托盘手动检查提醒出错: %s", exc)

        threading.Thread(target=_job, daemon=True).start()

    def on_toggle_autostart(_icon, _item):
        try:
            _set_autostart(not _is_autostart_enabled())
        except Exception as exc:
            logging.exception("切换开机自启失败: %s", exc)

    def on_open_data(_icon, _item):
        DEFAULT_DATA_DIR.mkdir(parents=True, exist_ok=True)
        try:
            os.startfile(str(DEFAULT_DATA_DIR))
        except Exception as exc:
            logging.warning("打开数据目录失败: %s", exc)

    def on_quit(icon, _item):
        shutdown()
        icon.stop()

    menu = pystray.Menu(
        pystray.MenuItem("打开 todo日程表", on_open, default=True),
        pystray.MenuItem("立即检查到期提醒", on_check_now),
        pystray.MenuItem("开机自动启动", on_toggle_autostart, checked=lambda _item: _is_autostart_enabled()),
        pystray.MenuItem("打开数据目录", on_open_data),
        pystray.Menu.SEPARATOR,
        pystray.MenuItem("退出 todo日程表", on_quit),
    )

    tray_icon = pystray.Icon("todo-schedule", _load_tray_icon_image(), f"todo日程表 v{APP_VERSION}（后台运行中）", menu)
    tray_icon.run()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
