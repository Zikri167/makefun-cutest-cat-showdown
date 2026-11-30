#!/usr/bin/env python3
"""Cutest Cat Picture Showdown — pure stdlib PNG painter.

Draws a ginger-cream kitten curled in a too-small cardboard box, one paw
on the rim, pink yarn ball beside the box. 1024x1024 RGB PNG, deterministic.
Stdlib only: math, struct, zlib.
"""
import math
import struct
import zlib
import os

W = H = 1024
OUT = "/output/entry.png"

# ---------------------------------------------------------------- palette
def hx(s):
    return (int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16))

BG_TOP = hx("#FFDDBE")
BG_BOT = hx("#FFF4DE")
FUR = hx("#F8CF96")        # ginger-cream base
FUR_LIGHT = hx("#FBE7BE")  # light fur (face centre, chest)
FUR_DARK = hx("#E8A85C")   # fur shading at edges
STRIPE = hx("#DD8F3E")     # tabby stripes
EAR_OUT = hx("#F0B26A")
EAR_IN = hx("#FFB3C1")
NOSE = hx("#F27D96")
BLUSH = hx("#F6A8B8")
BOX = hx("#D8B98F")
BOX_RIM = hx("#E6CDA6")
BOX_SIDE = hx("#C0A074")
BOX_IN = hx("#9C7B52")
BOX_LINE = hx("#A9885E")
YARN = hx("#FF8FAE")
YARN_DARK = hx("#E56A92")
YARN_LIGHT = hx("#FFB7CC")
EYE_DARK = hx("#33231A")
IRIS_A = hx("#E8A83E")
IRIS_B = hx("#B96F1F")
PUPIL = hx("#1A0F0A")
OUTLINE = hx("#8A5A33")
SHADOW = hx("#7A4A28")
WHISKER = hx("#A0714B")

# ---------------------------------------------------------------- canvas
buf = bytearray(W * H * 3)  # RGB, opaque


def clamp(v, a, b):
    return a if v < a else (b if v > b else v)


def ss(a, b, x):
    """smoothstep 0..1 between a and b."""
    t = clamp((x - a) / (b - a), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def mix(c1, c2, t):
    return (round(c1[0] + (c2[0] - c1[0]) * t),
            round(c1[1] + (c2[1] - c1[1]) * t),
            round(c1[2] + (c2[2] - c1[2]) * t))


def put(x, y, col, a):
    """Blend one pixel; a in 0..1."""
    if a <= 0.0 or x < 0 or x >= W or y < 0 or y >= H:
        return
    i = (y * W + x) * 3
    if a >= 1.0:
        buf[i], buf[i + 1], buf[i + 2] = col[0], col[1], col[2]
    else:
        buf[i] = round(buf[i] * (1 - a) + col[0] * a)
        buf[i + 1] = round(buf[i + 1] * (1 - a) + col[1] * a)
        buf[i + 2] = round(buf[i + 2] * (1 - a) + col[2] * a)


def ellipse(cx, cy, rx, ry, col, feather=2.0, alpha=1.0,
            inner=None, outer=None):
    """Filled ellipse with soft edge and optional radial shade
    (inner colour at centre -> outer colour at rim)."""
    x0 = max(0, int(cx - rx) - 3)
    x1 = min(W - 1, int(cx + rx) + 3)
    y0 = max(0, int(cy - ry) - 3)
    y1 = min(H - 1, int(cy + ry) + 3)
    for y in range(y0, y1 + 1):
        ny = (y + 0.5 - cy) / ry
        ny2 = ny * ny
        if ny2 > 1.3:
            continue
        for x in range(x0, x1 + 1):
            nx = (x + 0.5 - cx) / rx
            d2 = nx * nx + ny2
            if d2 > 1.3:
                continue
            d = math.sqrt(d2)
            a = alpha * clamp(0.5 + (1.0 - d) * min(rx, ry) / max(feather, 0.5), 0.0, 1.0)
            if a <= 0.0:
                continue
            c = col
            if inner is not None and outer is not None:
                t = clamp(d * 1.25, 0.0, 1.0)
                c = mix(inner, outer, t)
            put(x, y, c, a)


def ellipse_ring(cx, cy, rx, ry, col, width=2.5, alpha=1.0):
    """Soft outline ring of an ellipse."""
    x0 = max(0, int(cx - rx) - 4)
    x1 = min(W - 1, int(cx + rx) + 4)
    y0 = max(0, int(cy - ry) - 4)
    y1 = min(H - 1, int(cy + ry) + 4)
    for y in range(y0, y1 + 1):
        ny = (y + 0.5 - cy) / ry
        for x in range(x0, x1 + 1):
            nx = (x + 0.5 - cx) / rx
            d = math.sqrt(nx * nx + ny * ny)
            dist = abs(d - 1.0) * min(rx, ry)
            a = alpha * clamp(0.5 + (width / 2.0 - dist) / 1.5, 0.0, 1.0)
            if a > 0.0:
                put(x, y, col, a)


def _seg_dist(px, py, ax, ay, bx, by):
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 == 0:
        return math.hypot(px - ax, py - ay)
    t = clamp(((px - ax) * dx + (py - ay) * dy) / L2, 0.0, 1.0)
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _point_in_poly(px, py, pts):
    inside = False
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        if (y1 > py) != (y2 > py):
            xin = (x2 - x1) * (py - y1) / (y2 - y1) + x1
            if px < xin:
                inside = not inside
    return inside


def poly(pts, col, feather=2.0, alpha=1.0):
    """Filled polygon with soft anti-aliased edge."""
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0 = max(0, int(min(xs)) - 4)
    x1 = min(W - 1, int(max(xs)) + 4)
    y0 = max(0, int(min(ys)) - 4)
    y1 = min(H - 1, int(max(ys)) + 4)
    n = len(pts)
    for y in range(y0, y1 + 1):
        for x in range(x0, x1 + 1):
            px, py = x + 0.5, y + 0.5
            inside = _point_in_poly(px, py, pts)
            d = min(_seg_dist(px, py, pts[i][0], pts[i][1],
                              pts[(i + 1) % n][0], pts[(i + 1) % n][1])
                    for i in range(n))
            if inside:
                a = alpha * clamp(0.5 + d / feather, 0.0, 1.0)
            else:
                a = alpha * clamp(0.5 - d / feather, 0.0, 1.0)
            if a > 0.0:
                put(x, y, col, a)


def stamp(cx, cy, r, col, alpha=1.0):
    ellipse(cx, cy, r, r, col, feather=1.5, alpha=alpha)


def arc(cx, cy, rx, ry, a0, a1, col, r, alpha=1.0):
    """Thick arc (angles in radians) drawn as stamps."""
    steps = max(8, int(abs(a1 - a0) * max(rx, ry) / 3.0))
    for i in range(steps + 1):
        a = a0 + (a1 - a0) * i / steps
        stamp(cx + rx * math.cos(a), cy + ry * math.sin(a), r, col, alpha)


def bezier(p0, p1, p2, col, r, alpha=1.0):
    """Quadratic bezier as a stamped thick curve."""
    steps = 90
    for i in range(steps + 1):
        t = i / steps
        u = 1 - t
        x = u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0]
        y = u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]
        stamp(x, y, r, col, alpha)


def line(x0, y0, x1, y1, col, r, a0=1.0, a1=0.0):
    """Thick line with fading alpha (for whiskers)."""
    dist = math.hypot(x1 - x0, y1 - y0)
    steps = max(4, int(dist * 1.5))
    for i in range(steps + 1):
        t = i / steps
        a = a0 + (a1 - a0) * t
        stamp(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, col, a)


def rect(x0, y0, x1, y1, col, alpha=1.0):
    for y in range(max(0, y0), min(H, y1)):
        for x in range(max(0, x0), min(W, x1)):
            put(x, y, col, alpha)


# ---------------------------------------------------------------- background
def draw_background():
    # vertical warm gradient + soft vignette, one pass
    for y in range(H):
        t = y / (H - 1)
        r = round(BG_TOP[0] + (BG_BOT[0] - BG_TOP[0]) * t)
        g = round(BG_TOP[1] + (BG_BOT[1] - BG_TOP[1]) * t)
        b = round(BG_TOP[2] + (BG_BOT[2] - BG_TOP[2]) * t)
        base = (r, g, b)
        for x in range(W):
            dx = (x - 512) / 512.0
            dy = (y - 480) / 512.0
            d = math.sqrt(dx * dx + dy * dy)
            if d > 0.62:
                a = min(0.13, (d - 0.62) * 0.30)
                col = mix(base, hx("#E8A06A"), a)
            else:
                col = base
            i = (y * W + x) * 3
            buf[i], buf[i + 1], buf[i + 2] = col


def draw_bokeh():
    for (x, y, r, a) in [
            (140, 180, 26, 0.10), (880, 150, 34, 0.10), (920, 420, 20, 0.08),
            (90, 480, 22, 0.08), (830, 120, 14, 0.12), (180, 700, 16, 0.06),
            (860, 700, 18, 0.06), (700, 90, 18, 0.09), (300, 110, 12, 0.09)]:
        ellipse(x, y, r, r, hx("#FFFFFF"), feather=r * 0.9, alpha=a)


# ---------------------------------------------------------------- scene
def draw_box_and_body():
    # soft ground shadow
    ellipse(512, 902, 300, 34, SHADOW, feather=22, alpha=0.20)
    # box interior (dark opening behind the cat)
    rect(296, 556, 728, 664, BOX_IN)
    # curled body mound peeking above the rim (kept inside the box walls)
    ellipse(512, 668, 204, 108, FUR, feather=3,
            inner=FUR_LIGHT, outer=FUR_DARK)
    # faint stripes on the visible body mound
    arc(430, 640, 60, 46, math.radians(200), math.radians(340),
        STRIPE, 7, alpha=0.55)
    arc(590, 640, 60, 46, math.radians(200), math.radians(340),
        STRIPE, 7, alpha=0.55)
    # (tail stays hidden inside the box — a visible tip read as a stray blob)
    # box right side face (depth)
    poly([(736, 606), (778, 582), (778, 860), (736, 884)], BOX_SIDE)
    # box front panel
    rect(288, 606, 736, 884, BOX)
    # front panel subtle vertical shade on the right
    rect(700, 606, 736, 884, BOX_SIDE, alpha=0.18)
    # rim lip: lighter band + shadow line under it
    rect(288, 606, 736, 624, BOX_RIM)
    rect(288, 624, 736, 632, BOX_LINE, alpha=0.30)
    # panel edges
    rect(288, 606, 292, 884, BOX_LINE, alpha=0.55)
    rect(732, 606, 736, 884, BOX_LINE, alpha=0.55)
    rect(288, 878, 736, 884, BOX_LINE, alpha=0.55)
    # tape strip down the centre of the front panel (below the rim)
    rect(500, 632, 524, 884, hx("#E8CFA3"), alpha=0.65)
    rect(500, 632, 503, 884, BOX_LINE, alpha=0.25)
    rect(521, 632, 524, 884, BOX_LINE, alpha=0.25)


def draw_yarn():
    # loose strand on the floor first (behind the ball)
    bezier((282, 852), (360, 886), (438, 852), YARN_DARK, 4.5, alpha=0.9)
    # strand draping with a relaxed sag from the paw down to the ball
    bezier((628, 598), (430, 800), (268, 782), YARN_DARK, 4.5, alpha=0.95)
    # ball
    ellipse(212, 828, 78, 78, YARN, feather=3, inner=YARN_LIGHT, outer=YARN_DARK)
    # wrap curves across the ball
    arc(212, 828, 62, 62, math.radians(20), math.radians(160),
        YARN_DARK, 5, alpha=0.75)
    arc(212, 828, 44, 44, math.radians(200), math.radians(340),
        YARN_DARK, 5, alpha=0.75)
    arc(212, 828, 70, 70, math.radians(250), math.radians(330),
        YARN_LIGHT, 4, alpha=0.8)
    # glossy highlight
    ellipse(186, 800, 18, 12, hx("#FFFFFF"), feather=6, alpha=0.55)


def draw_head():
    # ---- ears (behind head) ----
    # left outer / inner — tall fluffy triangles, clearly visible above head
    poly([(336, 176), (388, 356), (486, 330)], EAR_OUT)
    poly([(362, 216), (404, 332), (466, 322)], EAR_IN)
    # right outer / inner (slightly tilted out for life)
    poly([(688, 186), (636, 356), (538, 330)], EAR_OUT)
    poly([(662, 224), (620, 332), (558, 322)], EAR_IN)
    # ear edge tufts
    stamp(336, 176, 10, FUR_LIGHT, 0.9)
    stamp(688, 186, 10, FUR_LIGHT, 0.9)

    # ---- head ----
    ellipse(512, 432, 208, 182, FUR, feather=3,
            inner=FUR_LIGHT, outer=FUR_DARK)
    # soft cheek puffs
    ellipse(398, 540, 62, 48, FUR_LIGHT, feather=8, alpha=0.85)
    ellipse(626, 540, 62, 48, FUR_LIGHT, feather=8, alpha=0.85)
    # muzzle patch
    ellipse(512, 566, 74, 46, hx("#FFF6E0"), feather=6, alpha=0.95)

    # ---- forehead tabby stripes: three short vertical dashes ----
    # centre dash (slightly curved), two side dashes leaning outward
    arc(502, 336, 10, 42, math.radians(-32), math.radians(32),
        STRIPE, 8, alpha=0.85)
    arc(462, 340, 10, 40, math.radians(148), math.radians(212),
        STRIPE, 7, alpha=0.8)
    arc(562, 340, 10, 40, math.radians(-32), math.radians(32),
        STRIPE, 7, alpha=0.8)

    # ---- blush ----
    ellipse(372, 556, 42, 26, BLUSH, feather=14, alpha=0.38)
    ellipse(652, 556, 42, 26, BLUSH, feather=14, alpha=0.38)

    # ---- eyes (bigger: the single cutest feature) ----
    for ex in (412, 612):
        ellipse(ex, 468, 59, 59, EYE_DARK, feather=2.5)
        ellipse(ex, 468, 48, 48, IRIS_A, feather=2,
                inner=IRIS_A, outer=IRIS_B)
        ellipse(ex, 470, 22, 31, PUPIL, feather=2)
        # glossy double highlight
        ellipse(ex - 19, 447, 16, 16, hx("#FFFFFF"), feather=3, alpha=0.97)
        ellipse(ex + 17, 487, 7, 7, hx("#FFFFFF"), feather=2, alpha=0.9)
        # thin warm rim light under the eye
        arc(ex, 470, 59, 59, math.radians(30), math.radians(150),
            FUR_LIGHT, 3, alpha=0.5)

    # ---- nose + mouth ----
    poly([(512, 532), (494, 552), (530, 552)], NOSE)
    stamp(494, 552, 5, NOSE, 0.95)
    stamp(530, 552, 5, NOSE, 0.95)
    stamp(512, 532, 5, NOSE, 0.95)
    ellipse(505, 538, 6, 4, hx("#FFFFFF"), feather=2, alpha=0.7)
    # philtrum + tiny "w" mouth
    line(512, 552, 512, 568, hx("#B06A4A"), 2.0, a0=0.8, a1=0.6)
    arc(499, 566, 13, 11, math.radians(10), math.radians(170),
        hx("#B06A4A"), 2.2, alpha=0.85)
    arc(525, 566, 13, 11, math.radians(10), math.radians(170),
        hx("#B06A4A"), 2.2, alpha=0.85)

    # ---- whiskers ----
    for (sx, sy, ex, ey) in [
            (392, 548, 300, 522), (392, 560, 302, 556), (394, 572, 312, 590),
            (632, 548, 724, 522), (632, 560, 722, 556), (630, 572, 712, 590)]:
        line(sx, sy, ex, ey, WHISKER, 1.6, a0=0.75, a1=0.05)


def draw_paw():
    # one small paw resting on the rim, right side
    ellipse(640, 590, 56, 32, FUR, feather=3, inner=FUR_LIGHT, outer=FUR_DARK)
    ellipse_ring(640, 590, 56, 32, OUTLINE, width=2.0, alpha=0.25)
    # toe beans: two tiny arcs on the paw front
    arc(622, 592, 12, 10, math.radians(200), math.radians(340),
        STRIPE, 2.5, alpha=0.6)
    arc(652, 592, 12, 10, math.radians(200), math.radians(340),
        STRIPE, 2.5, alpha=0.6)


# ---------------------------------------------------------------- PNG encode
def chunk(typ, data):
    c = struct.pack(">I", len(data)) + typ + data
    c += struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)
    return c


def write_png(path):
    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)  # 8-bit RGB
    raw = bytearray()
    for y in range(H):
        raw.append(0)  # filter None
        raw += buf[y * W * 3:(y + 1) * W * 3]
    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
           chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(png)
    return len(png)


def main():
    draw_background()
    draw_bokeh()
    draw_box_and_body()
    draw_yarn()
    draw_head()
    draw_paw()
    n = write_png(OUT)
    print(f"wrote {OUT} ({n} bytes, {W}x{H})")


if __name__ == "__main__":
    main()
