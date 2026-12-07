"""Draw the Map Coverage icon: a folded map with covered (green) patches and a location pin, on the app blue.

Run: python tools/make_icon.py app/static   (writes icon.png and icon.ico; other files are previews)
"""

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

S = 1024  # draw large, scale down for crisp edges
out = Path(sys.argv[1])
img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)

# background: rounded square, app accent blue with a subtle lighter top
d.rounded_rectangle([24, 24, S - 24, S - 24], radius=210, fill=(45, 95, 139))
top = Image.new("RGBA", (S, S), (0, 0, 0, 0))
ImageDraw.Draw(top).rounded_rectangle([24, 24, S - 24, S // 2], radius=210, fill=(255, 255, 255, 22))
img.alpha_composite(top.filter(ImageFilter.GaussianBlur(40)))

# folded map: three panels in a zigzag
x0, x3, yt, yb, f = 190, 834, 300, 800, 44
xs = [x0, x0 + (x3 - x0) / 3, x0 + 2 * (x3 - x0) / 3, x3]
panels = [
    [(xs[0], yt + f), (xs[1], yt), (xs[1], yb - f), (xs[0], yb)],
    [(xs[1], yt), (xs[2], yt + f), (xs[2], yb), (xs[1], yb - f)],
    [(xs[2], yt + f), (xs[3], yt), (xs[3], yb - f), (xs[2], yb)],
]
shadow = Image.new("RGBA", (S, S), (0, 0, 0, 0))
sd = ImageDraw.Draw(shadow)
for p in panels:
    sd.polygon([(x + 10, y + 22) for x, y in p], fill=(0, 0, 0, 90))
img.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(14)))
d = ImageDraw.Draw(img)
for p, colour in zip(panels, [(236, 242, 247), (214, 225, 235), (236, 242, 247)], strict=True):
    d.polygon(p, fill=colour)


# covered patches (green) on the panels, following each panel's slant
def patch(panel, u0, u1, v0, v1, colour):
    (ax, ay), (bx, by), (cx, cy), (dx, dy) = panel  # top-left, top-right, bottom-right, bottom-left

    def at(u, v):
        tx, ty = ax + (bx - ax) * u, ay + (by - ay) * u
        bx_, by_ = dx + (cx - dx) * u, dy + (cy - dy) * u
        return (tx + (bx_ - tx) * v, ty + (by_ - ty) * v)

    d.polygon([at(u0, v0), at(u1, v0), at(u1, v1), at(u0, v1)], fill=colour)


green, green2 = (76, 175, 118), (120, 200, 150)
patch(panels[0], 0.12, 0.88, 0.55, 0.88, green)
patch(panels[1], 0.12, 0.88, 0.62, 0.88, green2)
patch(panels[2], 0.12, 0.88, 0.70, 0.88, green)
patch(panels[0], 0.12, 0.88, 0.14, 0.44, green2)

# a dashed route across the map
for i in range(0):
    x = xs[0] + 40 + i * 85
    y = 560 - 60 * (i % 2)
    d.ellipse([x - 9, y - 9, x + 9, y + 9], fill=(45, 95, 139, 200))

# location pin (orange), top right, overlapping the map
px, py, r = 690, 330, 120
pin = Image.new("RGBA", (S, S), (0, 0, 0, 0))
pd = ImageDraw.Draw(pin)
pd.ellipse([px - r + 12, py - r + 26, px + r + 12, py + r + 26], fill=(0, 0, 0, 80))
pd.polygon(
    [(px - r * 0.78 + 12, py + r * 0.6 + 26), (px + r * 0.78 + 12, py + r * 0.6 + 26), (px + 12, py + r * 2.05 + 26)],
    fill=(0, 0, 0, 80),
)
img.alpha_composite(pin.filter(ImageFilter.GaussianBlur(12)))
d = ImageDraw.Draw(img)
orange = (242, 140, 40)
d.ellipse([px - r, py - r, px + r, py + r], fill=orange)
d.polygon([(px - r * 0.78, py + r * 0.6), (px + r * 0.78, py + r * 0.6), (px, py + r * 2.05)], fill=orange)
d.ellipse([px - r * 0.42, py - r * 0.42, px + r * 0.42, py + r * 0.42], fill=(255, 255, 255))

out.mkdir(parents=True, exist_ok=True)
big = img.resize((256, 256), Image.LANCZOS)
big.save(out / "icon.png")
img.resize((512, 512), Image.LANCZOS).save(out / "preview-512.png")
big.save(out / "icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
# small-size check sheet
sheet = Image.new("RGBA", (16 + 32 + 48 + 64 + 50, 70), (255, 255, 255, 255))
x = 5
for size in (16, 32, 48, 64):
    sheet.alpha_composite(img.resize((size, size), Image.LANCZOS), (x, 3))
    x += size + 10
sheet.resize((sheet.width * 3, sheet.height * 3), Image.NEAREST).save(out / "small-sizes.png")
print("ok")
