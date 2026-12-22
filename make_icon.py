"""App icon generate karta hai — colorful gradient + fingerprint glyph.
Output: assets/icon.ico (exe ke liye) + assets/icon.png (window ke liye)."""

import math
from pathlib import Path

from PIL import Image, ImageDraw

ASSETS = Path(__file__).resolve().parent / "assets"
ASSETS.mkdir(exist_ok=True)

SIZE = 256


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def make(size: int = SIZE) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    # ---- rounded square with diagonal purple->blue gradient ----
    top = (124, 58, 237)     # violet
    bot = (37, 99, 235)      # blue
    radius = int(size * 0.22)
    grad = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    for y in range(size):
        gd.line([(0, y), (size, y)], fill=lerp(top, bot, y / size) + (255,))
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, size - 1, size - 1], radius=radius, fill=255
    )
    img.paste(grad, (0, 0), mask)
    d = ImageDraw.Draw(img)

    # ---- fingerprint: concentric arcs (white) ----
    cx, cy = size // 2, int(size * 0.52)
    white = (255, 255, 255, 235)
    for i, r in enumerate(range(int(size * 0.10), int(size * 0.34), int(size * 0.055))):
        start = 200 + i * 8
        end = 520 - i * 6
        d.arc([cx - r, cy - r, cx + r, cy + r], start=start, end=end,
              fill=white, width=max(3, size // 40))
    # center dot
    rr = size // 26
    d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=white)

    return img


base = make(256)
base.save(ASSETS / "icon.png")
# multi-size ico
base.save(
    ASSETS / "icon.ico",
    sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
)
print("Wrote", ASSETS / "icon.ico", "and icon.png")
