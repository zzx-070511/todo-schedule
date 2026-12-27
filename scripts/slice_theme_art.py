"""todo日程表 图片素材裁切工具（使用 Pillow，零额外依赖）。

用法：
1. 裁切 2x2 四象限主题背景图（顺序：左上q1 / 右上q2 / 左下q3 / 右下q4）：
   python scripts/slice_theme_art.py theme <2x2原图路径> <theme_id>

2. 裁切 4x2 重要日贴纸图并自动做边缘纯白透明化：
   python scripts/slice_theme_art.py stickers <4x2原图路径>
"""

from __future__ import annotations

import sys
from collections import deque
from pathlib import Path

from PIL import Image

BASE_DIR = Path(__file__).resolve().parent.parent
THEMES_DIR = BASE_DIR / "frontend" / "static" / "assets" / "themes"
STICKERS_DIR = BASE_DIR / "frontend" / "static" / "assets" / "stickers"

QUADRANT_NAMES = ["q1", "q2", "q3", "q4"]
STICKER_NAMES = ["heart", "cake", "plane", "exam", "star", "gift", "paw", "home"]


def slice_theme_2x2(image_path: Path, theme_id: str, inset_px: int = 4) -> None:
    """将 2x2 无字四联背景图等分裁切保存到 themes/<theme_id>/q1..q4.jpg。"""
    if not image_path.exists():
        raise FileNotFoundError(f"找不到原图文件：{image_path}")

    out_dir = THEMES_DIR / theme_id
    out_dir.mkdir(parents=True, exist_ok=True)

    with Image.open(image_path) as img:
        img = img.convert("RGB")
        w, h = img.size
        hw, hh = w // 2, h // 2
        boxes = [
            (inset_px, inset_px, hw - inset_px, hh - inset_px),          # q1 左上：重要且紧急
            (hw + inset_px, inset_px, w - inset_px, hh - inset_px),      # q2 右上：重要但不紧急
            (inset_px, hh + inset_px, hw - inset_px, h - inset_px),      # q3 左下：紧急但不重要
            (hw + inset_px, hh + inset_px, w - inset_px, h - inset_px),  # q4 右下：不重要不紧急
        ]
        for name, box in zip(QUADRANT_NAMES, boxes):
            crop = img.crop(box)
            out_path = out_dir / f"{name}.jpg"
            crop.save(out_path, format="JPEG", quality=92, optimize=True)
            print(f"Saved theme art: {out_path} ({crop.size[0]}x{crop.size[1]})")


def _remove_outer_white_background(cell: Image.Image, threshold: int = 238, soft_band: int = 18) -> Image.Image:
    """从四条边缘做泛洪去白底，保留贴纸内部高光与白色描边细节。"""
    rgba = cell.convert("RGBA")
    w, h = rgba.size
    px = rgba.load()

    def is_bg_candidate(r: int, g: int, b: int) -> bool:
        return r >= threshold and g >= threshold and b >= threshold

    visited = [[False] * w for _ in range(h)]
    queue: deque[tuple[int, int]] = deque()

    for x in range(w):
        for y in (0, h - 1):
            r, g, b, _ = px[x, y]
            if is_bg_candidate(r, g, b):
                visited[y][x] = True
                queue.append((x, y))
    for y in range(1, h - 1):
        for x in (0, w - 1):
            r, g, b, _ = px[x, y]
            if is_bg_candidate(r, g, b):
                visited[y][x] = True
                queue.append((x, y))

    while queue:
        cx, cy = queue.popleft()
        px[cx, cy] = (255, 255, 255, 0)
        for nx, ny in ((cx - 1, cy), (cx + 1, cy), (cx, cy - 1), (cx, cy + 1)):
            if 0 <= nx < w and 0 <= ny < h and not visited[ny][nx]:
                r, g, b, _ = px[nx, ny]
                if is_bg_candidate(r, g, b):
                    visited[ny][nx] = True
                    queue.append((nx, ny))

    # 对与透明区域相邻的极浅灰白过渡像素做轻微柔化
    soft_updates: list[tuple[int, int, tuple[int, int, int, int]]] = []
    for y in range(1, h - 1):
        for x in range(1, w - 1):
            if visited[y][x]:
                continue
            if visited[y - 1][x] or visited[y + 1][x] or visited[y][x - 1] or visited[y][x + 1]:
                r, g, b, a = px[x, y]
                lo = threshold - soft_band
                if r >= lo and g >= lo and b >= lo:
                    lum = (r + g + b) / 3.0
                    alpha = int(max(0, min(255, (threshold - lum) / soft_band * 255)))
                    soft_updates.append((x, y, (r, g, b, alpha)))
    for x, y, val in soft_updates:
        px[x, y] = val

    return rgba


def slice_stickers_4x2(image_path: Path, output_size: int = 256) -> None:
    """将 4x2 贴纸原图等分为 8 张 256x256 透明 PNG。"""
    if not image_path.exists():
        raise FileNotFoundError(f"找不到贴纸原图：{image_path}")

    STICKERS_DIR.mkdir(parents=True, exist_ok=True)
    with Image.open(image_path) as img:
        img = img.convert("RGBA")
        w, h = img.size
        cw, ch = w / 4.0, h / 2.0

        for idx, name in enumerate(STICKER_NAMES):
            row = idx // 4
            col = idx % 4
            box = (
                int(round(col * cw)) + 2,
                int(round(row * ch)) + 2,
                int(round((col + 1) * cw)) - 2,
                int(round((row + 1) * ch)) - 2,
            )
            cell = img.crop(box)
            cleaned = _remove_outer_white_background(cell)
            bbox = cleaned.getbbox()
            if bbox:
                cleaned = cleaned.crop(bbox)

            # 保持比例居中放入 256x256 透明画布并留 8% 呼吸边距
            canvas = Image.new("RGBA", (output_size, output_size), (0, 0, 0, 0))
            max_inner = int(output_size * 0.86)
            cleaned.thumbnail((max_inner, max_inner), Image.Resampling.LANCZOS)
            ox = (output_size - cleaned.size[0]) // 2
            oy = (output_size - cleaned.size[1]) // 2
            canvas.paste(cleaned, (ox, oy), cleaned)

            out_path = STICKERS_DIR / f"{name}.png"
            canvas.save(out_path, format="PNG", optimize=True)
            print(f"Saved sticker: {out_path} ({output_size}x{output_size})")


def main(argv: list[str]) -> int:
    if len(argv) < 3:
        print(__doc__)
        return 1
    cmd = argv[1].lower()
    src = Path(argv[2])
    if cmd == "theme":
        if len(argv) < 4:
            print("用法: python scripts/slice_theme_art.py theme <2x2原图路径> <theme_id>")
            return 1
        slice_theme_2x2(src, argv[3].strip())
        return 0
    if cmd == "stickers":
        slice_stickers_4x2(src)
        return 0
    print(f"未知命令：{cmd}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
