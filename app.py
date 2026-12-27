"""todo日程表 本地服务启动入口。"""

from __future__ import annotations

from backend import create_app
from backend.config import get_app_config

app = create_app(start_scheduler=True)

if __name__ == "__main__":
    cfg = get_app_config()
    host = str(cfg["app_host"])
    port = int(cfg["app_port"])
    print(f"todo日程表 已启动: http://{host}:{port}")
    # 关闭 reloader，避免开发模式下后台提醒调度线程重复启动
    app.run(host=host, port=port, debug=False, use_reloader=False)
