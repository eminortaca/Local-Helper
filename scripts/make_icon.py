"""Jarvis için çoklu çözünürlüklü .ico ve .png masaüstü logosu üretir."""

from __future__ import annotations

import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets"


def create_jarvis_icon() -> tuple[Path, Path]:
    """256x256 anti-aliased Jarvis logosu ve Windows .ico dosyası oluşturur."""
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)

    size = 1024
    cx, cy = size // 2, size // 2
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))

    glow = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glow)
    gdraw.ellipse((96, 96, size - 96, size - 96), fill=(14, 165, 233, 95))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=42))
    img = Image.alpha_composite(img, glow)

    draw = ImageDraw.Draw(img)
    draw.ellipse((116, 116, size - 116, size - 116), fill=(11, 18, 32, 255))
    draw.ellipse((128, 128, size - 128, size - 128), outline=(56, 189, 248, 220), width=18)

    ring_box = (212, 212, size - 212, size - 212)
    draw.arc(ring_box, start=20, end=155, fill=(34, 211, 238, 230), width=20)
    draw.arc(ring_box, start=195, end=340, fill=(14, 165, 233, 210), width=20)

    for angle_deg in (175, 358):
        rad = math.radians(angle_deg)
        r = (size // 2) - 212
        px = cx + int(r * math.cos(rad))
        py = cy + int(r * math.sin(rad))
        draw.ellipse((px - 16, py - 16, px + 16, py + 16), fill=(125, 211, 252, 255))

    draw.ellipse((306, 306, size - 306, size - 306), fill=(15, 28, 48, 255), outline=(56, 189, 248, 130), width=10)

    j_color = (224, 242, 254, 255)
    draw.rounded_rectangle((428, 358, 608, 410), radius=26, fill=j_color)
    draw.rounded_rectangle((512, 368, 564, 582), radius=26, fill=j_color)
    draw.arc((388, 468, 564, 644), start=0, end=180, fill=j_color, width=52)
    draw.ellipse((388, 530, 440, 582), fill=j_color)

    final_png = img.resize((256, 256), Image.Resampling.LANCZOS)
    png_path = ASSETS_DIR / "jarvis.png"
    final_png.save(png_path, format="PNG")

    ico_path = ASSETS_DIR / "jarvis.ico"
    final_png.save(
        ico_path,
        format="ICO",
        sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
    )
    return png_path, ico_path


if __name__ == "__main__":
    png, ico = create_jarvis_icon()
    print(f"LOGO_OK: {png} | {ico}")
