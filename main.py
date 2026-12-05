#!/usr/bin/env python3
"""Cutest Cat Photo Contest — a programmatic portrait of a kitten.

Renders one 1024x1024 PNG to $MAKEFUN_OUTPUT_DIR/entry.png (default
/output/entry.png). Python 3.13 standard library only; the PNG encoder is
written by hand because the sandbox has no PIL.

The picture: a ginger kitten in warm window light, head tilted, huge amber
eyes, sitting beside a ball of yarn — cute first, charming moment second.
"""
import math
import os
import random
import struct
import zlib

W = H = 1024
OUT = os.environ.get("MAKEFUN_OUTPUT_DIR", "/output")
os.umask(0o022)

buf = bytearray(W * H * 3)
rng = random.Random(20261206)


def set_px(x, y, r, g, b):
    if 0 <= x < W and 0 <= y < H:
        i = (y * W + x) * 3
        buf[i] = r
        buf[i + 1] = g
        buf[i + 2] = b


def blend(x, y, r, g, b, a):
    """Alpha-blend colour (r,g,b) with alpha a (0-255) over pixel (x,y)."""
    if 0 <= x < W and 0 <= y < H and a > 0:
        i = (y * W + x) * 3
        na = 255 - a
        buf[i] = (r * a + buf[i] * na) // 255
        buf[i + 1] = (g * a + buf[i + 1] * na) // 255
        buf[i + 2] = (b * a + buf[i + 2] * na) // 255


def fill_ellipse(cx, cy, rx, ry, color, alpha=255):
    """Filled ellipse, optionally translucent."""
    r, g, b = color
    x0 = max(0, int(cx - rx))
    x1 = min(W - 1, int(cx + rx))
    y0 = max(0, int(cy - ry))
    y1 = min(H - 1, int(cy + ry))
    for y in range(y0, y1 + 1):
        dy = (y - cy) / ry
        rem = 1.0 - dy * dy
        if rem < 0:
            continue
        dx = rx * math.sqrt(rem)
        xa = max(x0, int(cx - dx))
        xb = min(x1, int(cx + dx))
        for x in range(xa, xb + 1):
            if alpha == 255:
                i = (y * W + x) * 3
                buf[i] = r
                buf[i + 1] = g
                buf[i + 2] = b
            else:
                blend(x, y, r, g, b, alpha)


def radial_ellipse(cx, cy, rx, ry, inner, outer):
    """Ellipse shaded from `inner` colour at centre to `outer` at the rim."""
    x0 = max(0, int(cx - rx))
    x1 = min(W - 1, int(cx + rx))
    y0 = max(0, int(cy - ry))
    y1 = min(H - 1, int(cy + ry))
    for y in range(y0, y1 + 1):
        dy = (y - cy) / ry
        for x in range(x0, x1 + 1):
            dx = (x - cx) / rx
            d = dx * dx + dy * dy
            if d > 1.0:
                continue
            t = math.sqrt(d)
            r = int(inner[0] + (outer[0] - inner[0]) * t)
            g = int(inner[1] + (outer[1] - inner[1]) * t)
            b = int(inner[2] + (outer[2] - inner[2]) * t)
            set_px(x, y, r, g, b)


def thick_line(x0, y0, x1, y1, color, width, alpha=255):
    """Line with a round brush of `width` pixels."""
    dx = x1 - x0
    dy = y1 - y0
    steps = int(max(abs(dx), abs(dy))) + 1
    rad = width / 2.0
    for s in range(steps + 1):
        t = s / steps
        cx = x0 + dx * t
        cy = y0 + dy * t
        fill_ellipse(cx, cy, rad, rad, color, alpha)


def arc(cx, cy, rx, ry, a0, a1, color, width, alpha=255):
    """Elliptical arc from angle a0 to a1 (radians)."""
    n = int(abs(a1 - a0) * max(rx, ry) / 3) + 4
    px = py = None
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        x = cx + rx * math.cos(a)
        y = cy + ry * math.sin(a)
        if px is not None:
            thick_line(px, py, x, y, color, width, alpha)
        px, py = x, y


def speckle(cx, cy, rx, ry, amount, n):
    """Deterministic fur speckle inside an ellipse: tiny darker/lighter dots."""
    for _ in range(n):
        a = rng.random() * 2 * math.pi
        rr = math.sqrt(rng.random())
        x = int(cx + rx * rr * math.cos(a))
        y = int(cy + ry * rr * math.sin(a))
        d = rng.choice((-1, 1)) * amount
        if 0 <= x < W and 0 <= y < H:
            i = (y * W + x) * 3
            for c in range(3):
                v = buf[i + c] + d
                buf[i + c] = 0 if v < 0 else (255 if v > 255 else v)


def fill_poly(points, color, alpha=255):
    """Scanline fill of a polygon given as [(x, y), ...]."""
    r, g, b = color
    ys = [p[1] for p in points]
    y0 = max(0, int(min(ys)))
    y1 = min(H - 1, int(max(ys)))
    n = len(points)
    for y in range(y0, y1 + 1):
        xs = []
        for i in range(n):
            x0, y0p = points[i]
            x1, y1p = points[(i + 1) % n]
            if (y0p <= y < y1p) or (y1p <= y < y0p):
                xs.append(x0 + (y - y0p) * (x1 - x0) / (y1p - y0p))
        if len(xs) < 2:
            continue
        xs.sort()
        for x in range(max(0, int(xs[0])), min(W - 1, int(xs[-1])) + 1):
            if alpha == 255:
                i = (y * W + x) * 3
                buf[i] = r
                buf[i + 1] = g
                buf[i + 2] = b
            else:
                blend(x, y, r, g, b, alpha)


def write_png(path):
    """Write buf as a 1024x1024 RGB PNG (filter 0 per scanline)."""
    raw = bytearray()
    stride = W * 3
    for y in range(H):
        raw.append(0)
        raw += buf[y * stride:(y + 1) * stride]
    comp = zlib.compress(bytes(raw), 6)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", comp)
    png += chunk(b"IEND", b"")
    with open(path, "wb") as f:
        f.write(png)
    os.chmod(path, 0o644)
    return len(png)


# ---------------------------------------------------------------- scene
# Palette: warm ginger kitten in golden window light.
FUR = (232, 164, 96)        # ginger
FUR_DARK = (203, 128, 66)
FUR_LIGHT = (247, 208, 158)  # cream chest / muzzle
CREAM = (252, 236, 205)
PINK = (244, 164, 158)
PINK_DARK = (226, 128, 122)
AMBER = (214, 138, 32)
AMBER_DEEP = (146, 84, 16)
BROWN = (88, 52, 28)
GREEN = (96, 128, 74)


def background():
    """Warm cream wall, golden sun glow top-left, soft plant right, sill."""
    for y in range(H):
        t = y / H
        r = int(255 - 14 * t)
        g = int(246 - 34 * t)
        b = int(224 - 42 * t)
        for x in range(W):
            set_px(x, y, r, g, b)
    # sun glow, top-left
    radial_ellipse(180, 120, 560, 420, (255, 250, 225), (252, 238, 210))
    # soft blurred plant leaves, right edge (kept faint: cat is the subject)
    for (lx, ly, lr) in ((960, 260, 150), (1000, 480, 170), (930, 700, 140),
                         (1010, 120, 110)):
        fill_ellipse(lx, ly, lr, lr * 1.5, (150, 172, 116), alpha=38)
        fill_ellipse(lx - 30, ly + 20, lr * 0.6, lr * 0.9, (120, 148, 92),
                     alpha=32)
    # wooden windowsill along the bottom
    for y in range(930, H):
        t = (y - 930) / 94
        r = int(176 - 30 * t)
        g = int(128 - 24 * t)
        b = int(84 - 16 * t)
        for x in range(W):
            set_px(x, y, r, g, b)
    thick_line(0, 930, W, 930, (120, 84, 52), 5)
    thick_line(0, 968, W, 968, (140, 100, 62), 3, alpha=120)


def tail():
    arc(760, 830, 150, 130, -0.4, 2.2, FUR, 46)
    arc(760, 830, 150, 130, 0.6, 1.4, FUR_DARK, 40, alpha=90)
    fill_ellipse(700, 700, 34, 30, FUR)


def body():
    fill_ellipse(512, 720, 265, 235, FUR)
    fill_ellipse(512, 760, 190, 175, FUR_LIGHT)   # cream chest
    # tabby stripes on the back
    for (sx, sy, ex, ey) in ((330, 560, 420, 600), (340, 640, 430, 670),
                             (700, 570, 610, 610), (690, 650, 600, 680)):
        thick_line(sx, sy, ex, ey, FUR_DARK, 16, alpha=110)
    speckle(512, 720, 250, 220, 10, 2600)


def ear(cx, cy, tilt):
    """One pointed cat ear: ginger triangle, pink inner triangle."""
    apex = (cx + tilt * 34, cy - 96)
    fill_poly([apex, (cx - 72, cy + 74), (cx + 72, cy + 74)], FUR)
    apex2 = (cx + tilt * 24, cy - 52)
    fill_poly([apex2, (cx - 40, cy + 52), (cx + 40, cy + 52)], PINK)
    fill_poly([(cx + tilt * 16, cy - 26), (cx - 22, cy + 34),
               (cx + 22, cy + 34)], PINK_DARK, alpha=140)


def eye(cx, cy):
    """One huge amber eye: dark rim, radial iris, slit pupil, catchlights."""
    fill_ellipse(cx, cy, 66, 76, BROWN)
    radial_ellipse(cx, cy, 58, 68, (240, 176, 60), AMBER_DEEP)
    # iris striations
    for k in range(18):
        a = rng.random() * 2 * math.pi
        r0 = 14 + rng.random() * 36
        thick_line(cx + r0 * math.cos(a) * 0.8, cy + r0 * math.sin(a) * 0.9,
                   cx + (r0 + 14) * math.cos(a) * 0.8,
                   cy + (r0 + 14) * math.sin(a) * 0.9,
                   (120, 66, 10), 3, alpha=90)
    fill_ellipse(cx, cy, 15, 52, (30, 16, 8))     # vertical slit pupil
    fill_ellipse(cx - 20, cy - 26, 15, 15, (255, 255, 255))  # catchlight
    fill_ellipse(cx + 16, cy + 22, 6, 6, (255, 255, 255), alpha=200)
    arc(cx, cy - 8, 66, 76, math.pi * 1.08, math.pi * 1.92, BROWN, 7)


def head():
    # ears first, then head over their bases
    ear(352, 238, -1)
    ear(672, 238, 1)
    fill_ellipse(512, 430, 228, 222, FUR)
    # forehead tabby stripes
    for (sx, sy, ex, ey) in ((452, 268, 462, 310), (512, 256, 512, 300),
                             (572, 268, 562, 310)):
        thick_line(sx, sy, ex, ey, FUR_DARK, 13, alpha=120)
    speckle(512, 430, 220, 214, 9, 2200)
    # cream muzzle + cheeks
    fill_ellipse(512, 520, 128, 92, FUR_LIGHT)
    fill_ellipse(408, 508, 52, 36, (250, 190, 170), alpha=110)  # blush
    fill_ellipse(616, 508, 52, 36, (250, 190, 170), alpha=110)
    eye(420, 408)
    eye(604, 408)
    # tiny pink nose
    for y in range(486, 514):
        w = (y - 486) * 1.1
        for x in range(int(512 - w), int(512 + w) + 1):
            set_px(x, y, 232, 130, 122)
    # little "w" mouth
    arc(492, 516, 20, 14, 0.15, math.pi - 0.15, BROWN, 4)
    arc(532, 516, 20, 14, 0.15, math.pi - 0.15, BROWN, 4)
    # whiskers
    for (x0, y0, x1, y1) in ((400, 500, 250, 470), (400, 520, 252, 522),
                             (402, 540, 268, 566), (624, 500, 774, 470),
                             (624, 520, 772, 522), (622, 540, 756, 566)):
        thick_line(x0, y0, x1, y1, (255, 250, 238), 3, alpha=220)


def paws_and_yarn():
    fill_ellipse(428, 892, 74, 46, FUR_LIGHT)
    fill_ellipse(596, 892, 74, 46, FUR_LIGHT)
    for cx in (428, 596):
        thick_line(cx - 22, 872, cx - 22, 906, FUR_DARK, 4, alpha=110)
        thick_line(cx + 22, 872, cx + 22, 906, FUR_DARK, 4, alpha=110)
    # ball of yarn, loose thread to the paw
    fill_ellipse(836, 896, 56, 52, (196, 64, 64))
    arc(836, 896, 56, 52, 0.4, 2.4, (150, 40, 40), 5, alpha=160)
    arc(836, 896, 40, 38, 2.6, 4.6, (150, 40, 40), 5, alpha=160)
    arc(836, 896, 24, 22, 0.2, 2.8, (150, 40, 40), 5, alpha=160)
    thick_line(790, 920, 660, 900, (196, 64, 64), 5)


def vignette():
    for y in range(H):
        for x in range(W):
            dx = (x - 512) / 512.0
            dy = (y - 512) / 512.0
            d = dx * dx + dy * dy
            if d > 0.75:
                a = int(min(70, (d - 0.75) * 220))
                blend(x, y, 60, 30, 10, a)


def main():
    background()
    tail()
    body()
    head()
    paws_and_yarn()
    vignette()
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, "entry.png")
    size = write_png(path)
    assert size <= 1048576, f"entry.png too big: {size}"
    print(f"wrote {path} ({size} bytes, 1024x1024)")


if __name__ == "__main__":
    main()
