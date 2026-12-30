"""将 todo日程表 打包为独立无黑框 Windows .exe 可执行文件。"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ICON_PATH = BASE_DIR / "frontend" / "static" / "assets" / "app_icon.ico"

EXCLUDED_MODULES = [
    "numpy",
    "pandas",
    "matplotlib",
    "scipy",
    "torch",
    "onnxruntime",
    "fitz",
    "pymupdf",
    "pymupdf4llm",
    "pymupdf_layout",
    "lxml",
    "openpyxl",
    "xlrd",
    "xlsxwriter",
    "jupyter",
    "jupyter_client",
    "jupyter_core",
    "notebook",
    "IPython",
    "google",
    "cv2",
    "tkinter",
    "pytest",
    "playwright",
    "tornado",
    "pyarrow",
    "zmq",
    "nbconvert",
    "nbformat",
    "pdfplumber",
    "pdfminer",
    "pypdfium2",
    "pptx",
    "docx",
    "bs4",
    "markitdown",
    "magika",
    "networkx",
    "pydantic",
    "requests",
    "aiohttp",
    "cryptography",
]


def main() -> int:
    if not ICON_PATH.exists():
        print("未找到 app_icon.ico，先生成软件图标...")
        subprocess.check_call([sys.executable, str(BASE_DIR / "scripts" / "make_icon.py")])

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--noconsole",
        "--name",
        "todo日程表",
        "--icon",
        str(ICON_PATH),
        "--add-data",
        f"{BASE_DIR / 'frontend'};frontend",
        "--add-data",
        f"{BASE_DIR / 'backend' / 'data' / 'holidays_cn.json'};backend/data",
        "--add-data",
        f"{BASE_DIR / 'CHANGELOG.md'};.",
        "--hidden-import",
        "pystray._win32",
    ]
    for mod in EXCLUDED_MODULES:
        cmd.extend(["--exclude-module", mod])
    cmd.append(str(BASE_DIR / "desktop_app.py"))

    print("开始打包独立 exe...")
    result = subprocess.run(cmd, cwd=str(BASE_DIR))
    if result.returncode == 0:
        out_exe = BASE_DIR / "dist" / "todo日程表.exe"
        size_mb = out_exe.stat().st_size / (1024 * 1024) if out_exe.exists() else 0
        print(f"打包成功: {out_exe} ({size_mb:.1f} MB)")
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
