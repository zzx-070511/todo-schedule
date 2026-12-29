"""生成 todo日程表 专属多尺寸 Windows .ico 软件图标。"""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw

BASE_DIR = Path(__file__).resolve().parent.parent
ICON_PATH = BASE_DIR / "frontend" / "static" / "assets" / "app_icon.ico"


def render_app_icon(size: int = 512) -> Image.Image:
    """绘制暖珊瑚奶油圆角日历 + 白色对勾图标。"""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # 柔和阴影底圆角矩形
    pad = int(size * 0.06)
    radius = int(size * 0.22)
    draw.rounded_rectangle(
        [pad, pad + int(size * 0.02), size - pad, size - pad + int(size * 0.02)],
        radius=radius,
        fill=(185, 88, 72, 70),
    )

    # 主体暖珊瑚奶油底色
    draw.rounded_rectangle(
        [pad, pad, size - pad, size - pad],
        radius=radius,
        fill=(252, 246, 238, 255),
        outline=(217, 111, 91, 255),
        width=max(2, int(size * 0.028)),
    )

    # 日历顶部珊瑚红横条
    top_h = int(size * 0.30)
    draw.rounded_rectangle(
        [pad, pad, size - pad, pad + top_h],
        radius=radius,
        fill=(217, 111, 91, 255),
    )
    draw.rectangle(
        [pad, pad + top_h - radius // 2, size - pad, pad + top_h],
        fill=(217, 111, 91, 255),
    )

    # 顶部两个小挂环
    ring_w = int(size * 0.075)
    ring_h = int(size * 0.12)
    ring_y = int(size * 0.01)
    for rx in (int(size * 0.29), int(size * 0.71) - ring_w):
        draw.rounded_rectangle(
            [rx, ring_y, rx + ring_w, ring_y + ring_h],
            radius=ring_w // 2,
            fill=(255, 252, 247, 255),
            outline=(181, 82, 64, 255),
            width=max(1, int(size * 0.016)),
        )

    # 顶部两个小圆点高光
    for dx in (0.327, 0.673):
        cx = int(size * dx)
        cy = int(size * 0.22)
        rr = int(size * 0.026)
        draw.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(255, 244, 238, 235))

    # 中部大号薄荷绿治愈对勾
    check_pts = [
        (int(size * 0.29), int(size * 0.62)),
        (int(size * 0.45), int(size * 0.76)),
        (int(size * 0.73), int(size * 0.49)),
    ]
    stroke_w = max(3, int(size * 0.085))
    draw.line(check_pts, fill=(61, 153, 121, 255), width=stroke_w, joint="curve")
    # 端点圆帽
    for px, py in (check_pts[0], check_pts[-1]):
        r = stroke_w // 2
        draw.ellipse([px - r, py - r, px + r, py + r], fill=(61, 153, 121, 255))

    return img


def main() -> None:
    ICON_PATH.parent.mkdir(parents=True, exist_ok=True)
    master = render_app_icon(512)
    sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
    master.save(ICON_PATH, format="ICO", sizes=sizes)
    print(f"Generated icon: {ICON_PATH}")


if __name__ == "__main__":
    main()
