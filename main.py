#!/usr/bin/env python3
"""Loaf Achieved: a flour-dusted kitchen robot vs. a lopsided sourdough.

Stdlib-only supersampling rasterizer. Renders at 2048x2048 with scanline
span fills, box-downsamples 2x to 1024x1024, encodes PNG via zlib+struct.
Deterministic: fixed seed, byte-identical output every run.
"""
import math
import os
import random
import struct
import zlib

SS = 2                 # supersampling factor
OUT = 1024             # final size
W = OUT * SS           # render size (2048)
buf = bytearray(W * W * 3)
rng = random.Random(20261215)

# ---------------------------------------------------------------- palette
CREAM_TOP = (250, 231, 199)
APRICOT = (233, 168, 110)
FLOOR_HI = (196, 130, 78)
FLOOR_LO = (122, 72, 40)
ENAMEL_HI = (255, 248, 232)
ENAMEL_LO = (232, 205, 170)
ENAMEL_SH = (198, 164, 124)
TEAL = (64, 168, 158)
TEAL_DK = (38, 116, 112)
TEAL_HI = (128, 214, 200)
FACE_HI = (52, 72, 88)
FACE_LO = (22, 32, 44)
AMBER = (255, 176, 64)
AMBER_HI = (255, 214, 120)
APRON = (198, 219, 226)
APRON_SH = (124, 156, 170)
CORAL = (244, 120, 96)
CRUST_HI = (238, 166, 80)
CRUST_LO = (146, 78, 30)
CRUST_SH = (110, 54, 22)
SCORE = (246, 220, 170)
FLOUR = (255, 252, 244)
BROWN_DK = (84, 48, 28)
BLUSH = (248, 150, 140)


def lerp_c(a, b, t):
    return (int(a[0] + (b[0] - a[0]) * t),
            int(a[1] + (b[1] - a[1]) * t),
            int(a[2] + (b[2] - a[2]) * t))


_table_cache = {}


def _blend_table(color, alpha):
    key = (color, round(alpha, 3))
    tab = _table_cache.get(key)
    if tab is None:
        a = alpha
        tab = tuple(bytes(int(color[c] * a + i * (1.0 - a)) for i in range(256))
                    for c in range(3))
        _table_cache[key] = tab
    return tab


def fill_span(y, x0, x1, color, alpha=1.0):
    """Fill pixels [x0, x1) on render row y (render-pixel coordinates)."""
    if x1 <= x0 or y < 0 or y >= W:
        return
    x0 = max(0, x0)
    x1 = min(W, x1)
    if x1 <= x0:
        return
    base = y * W * 3
    start = base + x0 * 3
    end = base + x1 * 3
    if alpha >= 0.999:
        buf[start:end] = bytes(color) * (x1 - x0)
    elif alpha > 0.001:
        tabs = _blend_table(color, alpha)
        for c in range(3):
            buf[start + c:end:3] = buf[start + c:end:3].translate(tabs[c])


def poly(points, color, alpha=1.0, grad=None):
    """Scanline polygon fill. Points in 1024-space. grad=(top,bottom)."""
    ys = [p[1] for p in points]
    y_top, y_bot = min(ys), max(ys)
    y0 = max(0, int(math.floor(y_top * SS)))
    y1 = min(W - 1, int(math.ceil(y_bot * SS)))
    edges = [(points[i], points[(i + 1) % len(points)])
             for i in range(len(points))]
    span_y = max(1.0, y_bot - y_top)
    for py in range(y0, y1 + 1):
        y = (py + 0.5) / SS
        xs = []
        for (ax, ay), (bx, by) in edges:
            if (ay <= y < by) or (by <= y < ay):
                xs.append(ax + (y - ay) * (bx - ax) / (by - ay))
        if len(xs) < 2:
            continue
        xs.sort()
        c = lerp_c(grad[0], grad[1], (y - y_top) / span_y) if grad else color
        for i in range(0, len(xs) - 1, 2):
            fill_span(py, int(round(xs[i] * SS)), int(round(xs[i + 1] * SS)),
                      c, alpha)


def ellipse_pts(cx, cy, rx, ry, rot=0.0, n=72):
    cr, sr = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    pts = []
    for i in range(n):
        t = 2.0 * math.pi * i / n
        x, y = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + x * cr - y * sr, cy + x * sr + y * cr))
    return pts


def ellipse(cx, cy, rx, ry, color, alpha=1.0, rot=0.0, grad=None):
    poly(ellipse_pts(cx, cy, rx, ry, rot), color, alpha, grad)


def soft_ellipse(cx, cy, rx, ry, color, max_alpha, rot=0.0, layers=30):
    """Concentric alpha layers -> soft radial falloff.

    Many layers with small alpha steps so no banding/checker pattern
    shows in flat background areas."""
    if max_alpha <= 0:
        return
    a = 1.0 - (1.0 - max_alpha) ** (1.0 / layers)
    for i in range(layers):
        s = 1.0 - 0.90 * i / layers
        ellipse(cx, cy, rx * s, ry * s, color, a, rot)


def rounded_rect_pts(cx, cy, w, h, r, rot=0.0):
    pts = []
    for (ox, oy, a0) in ((w / 2 - r, -h / 2 + r, -90), (w / 2 - r, h / 2 - r, 0),
                         (-w / 2 + r, h / 2 - r, 90), (-w / 2 + r, -h / 2 + r, 180)):
        for i in range(9):
            t = math.radians(a0 + 90.0 * i / 8)
            pts.append((ox + r * math.cos(t), oy + r * math.sin(t)))
    cr, sr = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    return [(cx + x * cr - y * sr, cy + x * sr + y * cr) for x, y in pts]


def bez(p0, p1, p2, n=28):
    pts = []
    for i in range(n + 1):
        t = i / n
        u = 1.0 - t
        pts.append((u * u * p0[0] + 2 * u * t * p1[0] + t * t * p2[0],
                    u * u * p0[1] + 2 * u * t * p1[1] + t * t * p2[1]))
    return pts


def arc_pts(cx, cy, rx, ry, a0, a1, rot=0.0, n=36):
    cr, sr = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    pts = []
    for i in range(n + 1):
        t = math.radians(a0 + (a1 - a0) * i / n)
        x, y = rx * math.cos(t), ry * math.sin(t)
        pts.append((cx + x * cr - y * sr, cy + x * sr + y * cr))
    return pts


def thick_line(points, width, color, alpha=1.0):
    """Polyline with round caps/joints: quads between stamps."""
    r = width / 2.0
    for i in range(len(points) - 1):
        (ax, ay), (bx, by) = points[i], points[i + 1]
        dx, dy = bx - ax, by - ay
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = -dy / ln * r, dx / ln * r
        poly([(ax + nx, ay + ny), (bx + nx, by + ny),
              (bx - nx, by - ny), (ax - nx, ay - ny)], color, alpha)
    for (x, y) in points:
        ellipse(x, y, r, r, color, alpha)


def ribbon(points, w0, w1, color, alpha=1.0):
    """Tapering ribbon along a curve (apron strings, skid streaks)."""
    left, right = [], []
    n = len(points)
    for i, (x, y) in enumerate(points):
        j0, j1 = max(0, i - 1), min(n - 1, i + 1)
        dx = points[j1][0] - points[j0][0]
        dy = points[j1][1] - points[j0][1]
        ln = math.hypot(dx, dy) or 1.0
        r = (w0 + (w1 - w0) * i / max(1, n - 1)) / 2.0
        nx, ny = -dy / ln * r, dx / ln * r
        left.append((x + nx, y + ny))
        right.append((x - nx, y - ny))
    poly(left + right[::-1], color, alpha)
    ellipse(points[0][0], points[0][1], w0 / 2, w0 / 2, color, alpha)
    ellipse(points[-1][0], points[-1][1], w1 / 2, w1 / 2, color, alpha)


def speckles(cx, cy, rx, ry, count, color, alpha, rmin=2.0, rmax=6.0, rot=0.0):
    cr, sr = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    for _ in range(count):
        t = rng.uniform(0, 2 * math.pi)
        d = math.sqrt(rng.uniform(0, 1))
        x, y = rx * d * math.cos(t), ry * d * math.sin(t)
        r = rng.uniform(rmin, rmax)
        ellipse(cx + x * cr - y * sr, cy + x * sr + y * cr,
                r, r * rng.uniform(0.55, 0.9), color, alpha * rng.uniform(0.5, 1.0))


# ------------------------------------------------------------------- scene
def draw_background():
    # wall: warm cream -> apricot vertical gradient, with smooth radial
    # corner darkening baked in per segment (no layered-arc banding)
    for py in range(W):
        y = py / SS
        if y < 712:
            base = lerp_c(CREAM_TOP, APRICOT, y / 712.0)
        else:
            base = lerp_c(FLOOR_HI, FLOOR_LO, (y - 712) / 312.0)
        dy = (y - 500) / 640.0
        for seg in range(64):
            x = (seg + 0.5) * 16
            dx = (x - 512) / 660.0
            d = math.sqrt(dx * dx + dy * dy)
            dark = min(1.0, max(0.0, (d - 0.72) / 0.80)) * 0.30
            fill_span(py, seg * 32, seg * 32 + 32,
                      lerp_c(base, (96, 52, 28), dark))
    # window glow, upper left (kept compact + gentle so corners stay smooth)
    soft_ellipse(195, 205, 172, 172, (255, 240, 205), 0.62)
    ellipse(195, 205, 128, 142, (255, 246, 218), 0.75)
    thick_line(arc_pts(195, 205, 128, 142, 0, 360), 9, (176, 116, 72), 0.35)
    thick_line([(195, 66), (195, 344)], 8, (176, 116, 72), 0.28)
    thick_line([(70, 205), (320, 205)], 8, (176, 116, 72), 0.28)
    # faint backsplash tiles
    for ty in (560, 615, 670):
        thick_line([(0, ty), (1024, ty - 14)], 3, (255, 238, 210), 0.16)
    for tx in range(60, 1024, 128):
        thick_line([(tx, 545), (tx - 8, 712)], 3, (255, 238, 210), 0.12)
    # blurred shelf + jars, right (very low contrast)
    poly(rounded_rect_pts(845, 478, 300, 20, 9), (150, 94, 58), 0.16)
    for (jx, jw, jh) in ((745, 52, 78), (820, 64, 96), (900, 48, 70), (955, 40, 58)):
        poly(rounded_rect_pts(jx, 468 - jh / 2, jw, jh, 12), (166, 108, 66), 0.12)
        ellipse(jx, 468 - jh, jw / 2, 9, (140, 88, 52), 0.12)
    # hanging pans, left (soft silhouettes)
    for (px, py, pr) in ((108, 452, 44), (188, 486, 34)):
        thick_line([(px, py - pr - 46), (px, py - pr + 4)], 7, (120, 76, 48), 0.30)
        ellipse(px, py, pr, pr, (128, 84, 54), 0.30)
        ellipse(px, py, pr * 0.72, pr * 0.72, (104, 64, 40), 0.30)
        thick_line(arc_pts(px, py, pr * 0.86, pr * 0.86, 130, 250), 5,
                   (255, 230, 196), 0.25)
    # floor planks: perspective seams + soft sheen
    for i, fx in enumerate(range(-160, 1200, 170)):
        thick_line([(512 + (fx - 512) * 0.55, 712), (fx, 1024)], 4,
                   BROWN_DK, 0.18)
    for fy, fa in ((770, 0.14), (845, 0.16), (935, 0.18)):
        thick_line([(0, fy), (1024, fy - 10)], 4, BROWN_DK, fa)
    thick_line([(0, 712), (1024, 700)], 7, (255, 222, 178), 0.55)
    # big soft pool of light on the counter
    soft_ellipse(520, 862, 440, 118, (255, 214, 150), 0.42)
    soft_ellipse(520, 858, 280, 74, (255, 232, 188), 0.35)


def draw_shadow_and_skid():
    # contact shadow under robot
    soft_ellipse(478, 884, 300, 52, (70, 38, 20), 0.55)
    soft_ellipse(478, 880, 190, 34, (58, 30, 16), 0.45)
    # spilled flour patch the skid cuts through
    soft_ellipse(545, 862, 235, 46, FLOUR, 0.55)
    ellipse(545, 860, 180, 32, FLOUR, 0.45)
    speckles(545, 862, 240, 44, 90, FLOUR, 0.8, 2, 7)
    # curved skid trail arcing behind the skidding foot
    trail = bez((368, 892), (520, 898), (656, 838), 40)
    ribbon(trail, 7, 30, FLOUR, 0.92)
    ribbon(bez((392, 868), (530, 872), (648, 820), 40), 4, 13, FLOUR, 0.75)
    ribbon(bez((350, 906), (500, 916), (640, 862), 40), 3, 10, FLOUR, 0.55)
    # flour spray kicked up along the trail
    for i in range(46):
        t = rng.uniform(0.45, 1.0)
        p = bez((368, 892), (520, 898), (656, 838), 40)[int(t * 40)]
        ellipse(p[0] + rng.uniform(-26, 10), p[1] + rng.uniform(-34, 4),
                rng.uniform(2, 6), rng.uniform(2, 5), FLOUR, rng.uniform(0.5, 0.95))


def draw_apron_strings():
    # strings flying behind (left), motion ribbons with a bow at the waist
    ribbon(bez((372, 632), (262, 552), (168, 592), 36), 17, 7, TEAL, 0.95)
    ribbon(bez((372, 632), (262, 552), (168, 592), 36), 8, 3, TEAL_HI, 0.7)
    ribbon(bez((378, 662), (268, 724), (182, 692), 36), 16, 6, TEAL_DK, 0.95)
    ribbon(bez((378, 662), (268, 724), (182, 692), 36), 7, 3, TEAL, 0.8)
    ellipse(366, 640, 30, 16, TEAL, 1.0, rot=-32)
    ellipse(372, 668, 28, 15, TEAL_DK, 1.0, rot=28)
    ellipse(374, 652, 13, 13, TEAL_HI)


def draw_legs():
    # planted, braced leg (left)
    thick_line([(408, 716), (356, 786), (348, 838)], 46, ENAMEL_SH)
    thick_line([(408, 716), (356, 786), (348, 838)], 36, ENAMEL_LO)
    thick_line([(398, 728), (360, 788)], 14, ENAMEL_HI, 0.8)
    ellipse(356, 788, 27, 27, TEAL)                    # knee joint
    ellipse(349, 781, 11, 11, TEAL_HI)
    thick_line([(350, 824), (348, 842)], 40, CORAL)    # sock stripe
    ellipse(340, 858, 58, 27, TEAL_DK, rot=-6)         # planted shoe
    ellipse(334, 848, 52, 22, TEAL, rot=-6)
    thick_line(arc_pts(334, 848, 46, 18, 160, 300, rot=-6), 7, TEAL_HI, 0.85)
    ellipse(340, 876, 60, 10, BROWN_DK, 0.85)          # sole
    speckles(336, 850, 46, 18, 14, FLOUR, 0.85, 2, 5)
    # skidding leg (right), extended, heel dragging through flour
    thick_line([(498, 722), (582, 772), (648, 812)], 46, ENAMEL_SH)
    thick_line([(498, 722), (582, 772), (648, 812)], 36, ENAMEL_LO)
    thick_line([(506, 716), (584, 762)], 14, ENAMEL_HI, 0.8)
    ellipse(584, 774, 27, 27, TEAL)
    ellipse(577, 767, 11, 11, TEAL_HI)
    thick_line([(630, 800), (650, 814)], 40, CORAL)
    ellipse(668, 830, 60, 27, TEAL_DK, rot=-26)        # skidding shoe, toe up
    ellipse(662, 819, 54, 22, TEAL, rot=-26)
    thick_line(arc_pts(662, 819, 47, 18, 150, 300, rot=-26), 7, TEAL_HI, 0.85)
    speckles(660, 822, 48, 20, 22, FLOUR, 0.95, 2, 6)


def draw_arms():
    # back arm: shoulder left, elbow out, forearm up behind head to loaf
    thick_line([(368, 552), (296, 440)], 52, TEAL_DK)          # sleeve
    thick_line([(368, 552), (296, 440)], 42, TEAL)
    ellipse(296, 440, 28, 28, TEAL_DK)                          # elbow
    # forearm rises behind the head and emerges clear of its silhouette,
    # ending at the loaf's lower-left edge where the back hand grips
    thick_line([(296, 440), (492, 292)], 40, ENAMEL_SH)        # forearm
    thick_line([(296, 440), (492, 292)], 31, ENAMEL_LO)
    thick_line([(306, 426), (482, 288)], 11, ENAMEL_HI, 0.85)
    speckles(400, 362, 104, 26, 26, FLOUR, 0.9, 2, 6, rot=-37)
    # front arm: shoulder right, straining up to the loaf's drooping side
    thick_line([(512, 556), (592, 462)], 54, TEAL_DK)
    thick_line([(512, 556), (592, 462)], 44, TEAL)
    thick_line([(506, 542), (578, 456)], 13, TEAL_HI, 0.8)
    ellipse(592, 462, 29, 29, TEAL_DK)
    ellipse(585, 455, 12, 12, TEAL_HI)
    thick_line([(592, 462), (694, 378)], 42, ENAMEL_SH)
    thick_line([(592, 462), (694, 378)], 33, ENAMEL_LO)
    thick_line([(600, 448), (686, 370)], 12, ENAMEL_HI, 0.85)
    speckles(645, 418, 62, 24, 24, FLOUR, 0.9, 2, 6, rot=-40)


def draw_torso():
    # body leaning BACK (left), -14 degrees; shadow crescent first
    ellipse(464, 628, 128, 148, ENAMEL_SH, rot=-14)
    ellipse(445, 615, 128, 148, ENAMEL_LO, rot=-14, grad=(ENAMEL_HI, ENAMEL_LO))
    thick_line(arc_pts(445, 615, 122, 142, 120, 245, rot=-14), 10,
               (255, 255, 246), 0.75)                          # rim light
    ellipse(452, 700, 78, 52, TEAL, 0.9, rot=-14)             # belly panel
    ellipse(452, 700, 62, 39, TEAL_HI, 0.55, rot=-14)
    # neck
    poly(rounded_rect_pts(424, 492, 56, 44, 14, rot=-10), ENAMEL_SH)
    # apron: pale, flour-covered, following the lean
    apron = [(398, 512), (492, 528), (528, 640), (540, 726),
             (470, 748), (392, 740), (352, 716), (362, 612)]
    poly(apron, APRON_SH)
    poly([(x - 5, y - 6) for x, y in apron], APRON,
         grad=((224, 238, 242), APRON))
    poly([(492, 522), (528, 634), (540, 720), (496, 736), (488, 620)],
         APRON_SH, 0.55)                                       # apron shade side
    # visible edge shading so the panel reads against the cream body
    thick_line([(x - 5, y - 6) for x, y in apron] + [(apron[0][0] - 5,
                apron[0][1] - 6)], 6, (96, 128, 144), 0.85)
    thick_line([(398, 506), (414, 478)], 15, TEAL_DK)          # neck straps
    thick_line([(486, 522), (462, 486)], 15, TEAL_DK)
    thick_line([(398, 506), (414, 478)], 8, TEAL)
    thick_line([(486, 522), (462, 486)], 8, TEAL)
    # bib top edge + waistband with ties wrapping the sides
    thick_line([(393, 506), (487, 522)], 10, TEAL)
    thick_line(bez((362, 618), (445, 640), (532, 632), 24), 19, TEAL_DK)
    thick_line(bez((362, 614), (445, 636), (532, 628), 24), 11, TEAL)
    # pocket with stitching + a peeking spoon
    thick_line([(486, 640), (512, 596)], 10, (150, 100, 60))
    ellipse(516, 590, 13, 18, (190, 140, 92), rot=24)
    poly(rounded_rect_pts(448, 678, 104, 78, 16, rot=-6), (96, 128, 144))
    poly(rounded_rect_pts(446, 674, 104, 78, 16, rot=-6), (232, 243, 245))
    for i in range(7):                                         # stitches
        sx = 404 + i * 14
        thick_line([(sx, 648 - i), (sx + 7, 648 - i)], 3.5, CORAL, 0.85)
    # flour dusting on apron + shoulders
    soft_ellipse(440, 600, 92, 76, FLOUR, 0.28, rot=-10)
    speckles(445, 640, 96, 96, 70, FLOUR, 0.85, 2, 6)
    speckles(392, 522, 58, 30, 30, FLOUR, 0.9, 2, 6, rot=-14)
    speckles(520, 560, 40, 44, 22, FLOUR, 0.85, 2, 6)
    # shoulder joints over torso
    ellipse(368, 552, 34, 34, TEAL)
    ellipse(360, 544, 14, 14, TEAL_HI)
    ellipse(512, 556, 35, 35, TEAL)
    ellipse(504, 548, 14, 14, TEAL_HI)
    speckles(368, 546, 30, 26, 14, FLOUR, 0.9, 2, 5)
    speckles(512, 550, 30, 26, 14, FLOUR, 0.9, 2, 5)


def draw_head():
    cx, cy, rot = 400, 405, -10
    # antenna (behind head top), flour-dusted ball tip
    thick_line(bez((368, 300), (330, 258), (322, 216), 20), 11, TEAL_DK)
    thick_line(bez((368, 300), (330, 258), (322, 216), 20), 6, TEAL)
    ellipse(322, 204, 25, 25, CORAL)
    ellipse(314, 195, 15, 13, (255, 168, 140))
    soft_ellipse(318, 192, 20, 14, FLOUR, 0.75)
    speckles(322, 200, 20, 18, 12, FLOUR, 0.95, 2, 5)
    # ear caps
    ellipse(276, 432, 30, 34, TEAL_DK, rot=rot)
    ellipse(272, 428, 24, 28, TEAL, rot=rot)
    ellipse(266, 420, 10, 12, TEAL_HI)
    ellipse(522, 382, 30, 34, TEAL_DK, rot=rot)
    ellipse(518, 378, 24, 28, TEAL, rot=rot)
    ellipse(512, 370, 10, 12, TEAL_HI)
    # skull: shadow crescent, then gradient enamel
    ellipse(cx + 16, cy + 13, 132, 120, ENAMEL_SH, rot=rot)
    ellipse(cx, cy, 132, 120, ENAMEL_LO, rot=rot, grad=(ENAMEL_HI, ENAMEL_LO))
    thick_line(arc_pts(cx, cy, 126, 114, 118, 248, rot=rot), 11,
               (255, 255, 248), 0.8)                           # rim light
    # face screen
    ellipse(cx + 6, cy + 8, 100, 82, (14, 20, 28), rot=rot)
    ellipse(cx, cy + 2, 100, 82, FACE_LO, rot=rot, grad=(FACE_HI, FACE_LO))
    soft_ellipse(cx - 38, cy - 34, 58, 34, (190, 224, 238), 0.20, rot=rot)
    thick_line(arc_pts(cx, cy + 2, 94, 76, 128, 232, rot=rot), 6,
               (170, 214, 228), 0.45)
    # brow: raised in panic over the wide eye only; the squinting
    # crescent carries its own expression (no second brow line)
    thick_line(bez((338, 362), (364, 348), (392, 358), 14), 8, AMBER_HI, 0.9)
    # wide eye (left), pupil locked up-right on the loaf
    soft_ellipse(366, 398, 34, 34, AMBER, 0.45)
    ellipse(366, 398, 19, 21, AMBER)
    ellipse(366, 398, 19, 21, AMBER, grad=(AMBER_HI, (240, 140, 40)))
    ellipse(373, 390, 8, 9, (40, 26, 14))
    ellipse(376, 386, 3.5, 3.5, (255, 255, 250))
    # squinting eye (right): proud crescent, also aimed at the loaf
    soft_ellipse(456, 388, 38, 24, AMBER, 0.40)
    thick_line(bez((430, 384), (456, 402), (484, 376), 18), 13, AMBER)
    thick_line(bez((430, 384), (456, 402), (484, 376), 18), 6, AMBER_HI)
    # mouth: small strained grin, tongue peeking with effort
    thick_line(bez((388, 452), (410, 466), (436, 448), 16), 8, AMBER_HI, 0.95)
    ellipse(414, 462, 11, 7, CORAL, 0.9)
    # blush cheeks
    soft_ellipse(322, 452, 26, 16, BLUSH, 0.55, rot=rot)
    soft_ellipse(492, 434, 26, 16, BLUSH, 0.55, rot=rot)
    # flour dusting: cap on skull, patches, speckles
    soft_ellipse(cx - 30, cy - 92, 84, 40, FLOUR, 0.8, rot=rot)
    speckles(cx - 16, cy - 84, 104, 44, 70, FLOUR, 0.95, 2, 7, rot=rot)
    speckles(cx + 66, cy - 40, 46, 40, 26, FLOUR, 0.85, 2, 6)
    speckles(cx - 96, cy + 30, 30, 52, 22, FLOUR, 0.8, 2, 5)
    # strain marks near head
    for (mx, my, ma) in ((252, 330, -30), (238, 392, -8), (556, 316, 24)):
        thick_line([(mx, my), (mx + 26 * math.cos(math.radians(ma)),
                               my + 26 * math.sin(math.radians(ma)))],
                   7, (255, 244, 220), 0.75)


def loaf_points(cx, cy, scale=1.0):
    """Lopsided sourdough blob: huge bulge left, sagging droop right,
    tilted clockwise (opposite the robot's lean) so it nearly slides off."""
    rot = math.radians(16)
    cr, sr = math.cos(rot), math.sin(rot)
    pts = []
    for i in range(96):
        t = 2.0 * math.pi * i / 96
        x, y = 228 * math.cos(t), 124 * math.sin(t)
        if x < -60:                       # bulging proud side
            x *= 1.10
            y *= 1.12
        if x > 70 and y > 0:              # drooping, melting side
            y += (x - 70) * 0.30
            x *= 0.97
        if x > 120 and y < 0:             # flattened sagging top-right
            y *= 0.82
        if y > 0:                         # sagging belly bulge, lower-right
            y += 56.0 * math.exp(-((x - 105) / 96.0) ** 2) * (y / 124.0)
            y += 14.0 * math.exp(-((x + 150) / 70.0) ** 2) * (y / 124.0)
        # slightly irregular hand-shaped silhouette (no suitcase edges)
        wob = 1.0 + 0.020 * math.sin(3 * t + 1.2) + 0.013 * math.sin(5 * t + 0.4)
        x, y = x * wob, y * wob
        x, y = x * scale, y * scale
        pts.append((cx + x * cr - y * sr, cy + x * sr + y * cr))
    return pts


def lens_pts(cx, cy, length, width, angle_deg, n=24):
    """Tapered lens/leaf shape (sourdough score opening)."""
    cr = math.cos(math.radians(angle_deg))
    sr = math.sin(math.radians(angle_deg))
    top, bot = [], []
    for i in range(n + 1):
        u = -1.0 + 2.0 * i / n
        half = (width / 2.0) * (1.0 - u * u) ** 0.62
        along = u * length / 2.0
        top.append((cx + along * cr + half * sr, cy + along * sr - half * cr))
        bot.append((cx + along * cr - half * sr, cy + along * sr + half * cr))
    return top + bot[::-1]


def draw_loaf():
    cx, cy = 662, 202
    # shadow crescent under/right, then crust gradient
    poly([(x + 14, y + 16) for x, y in loaf_points(cx, cy)], CRUST_SH)
    poly(loaf_points(cx, cy), CRUST_LO, grad=(CRUST_HI, CRUST_LO))
    # warm sheen on the bulge + darker toasted bottom band
    soft_ellipse(548, 128, 128, 62, (255, 206, 130), 0.55, rot=18)
    soft_ellipse(700, 326, 195, 62, CRUST_SH, 0.58, rot=16)
    soft_ellipse(760, 352, 130, 40, (88, 42, 18), 0.45, rot=16)
    thick_line(arc_pts(cx, cy, 232, 128, 150, 262, rot=16), 10,
               (255, 220, 160), 0.65)                          # rim light
    # flour dusting across the top: small, soft, sparse (not sprinkles)
    soft_ellipse(600, 108, 150, 44, FLOUR, 0.38, rot=14)
    speckles(612, 116, 168, 46, 42, FLOUR, 0.55, 1.2, 3.6, rot=14)
    speckles(770, 196, 90, 40, 18, FLOUR, 0.45, 1.2, 3.0, rot=16)
    # scored slashes: three separate wide tapered-lens openings spaced
    # along the loaf's long axis with clear gaps, each over a darker
    # groove shadow (classic sourdough scoring, not one long line)
    for (sx, sy) in ((548, 138), (660, 170), (772, 202)):
        poly(lens_pts(sx, sy + 8, 134, 36, 40), CRUST_SH, 0.80)
        poly(lens_pts(sx, sy, 128, 31, 40), SCORE)
        poly(lens_pts(sx - 3, sy - 3, 102, 16, 40), (255, 240, 205), 0.55)
    # crackle speckles on crust
    speckles(cx, cy + 30, 205, 92, 90, CRUST_SH, 0.35, 2, 5, rot=16)
    speckles(cx - 60, cy - 20, 150, 70, 50, (255, 196, 116), 0.5, 2, 5, rot=16)


def draw_hands():
    # palms gripping the loaf, fingers splayed over its lower edge.
    # Back hand (smaller) grips the lower-left edge, clear of the head;
    # front hand supports the drooping side.
    for (hx, hy, spread, sc) in ((492, 292, -1, 0.82), (700, 378, 1, 1.0)):
        ellipse(hx + 6 * sc, hy + 8 * sc, 34 * sc, 28 * sc, ENAMEL_SH)
        ellipse(hx, hy, 34 * sc, 28 * sc, ENAMEL_LO,
                grad=(ENAMEL_HI, ENAMEL_LO))
        for k in range(4):
            ang = math.radians(-96 + spread * (k - 1.5) * 26)
            fx = hx + 46 * sc * math.cos(ang)
            fy = hy + 46 * sc * math.sin(ang)
            thick_line([(hx + 14 * sc * math.cos(ang),
                         hy + 12 * sc * math.sin(ang)), (fx, fy)],
                       15 * sc, ENAMEL_LO)
            thick_line([(hx + 14 * sc * math.cos(ang),
                         hy + 12 * sc * math.sin(ang)), (fx, fy)],
                       7 * sc, ENAMEL_HI, 0.8)
        ellipse(hx, hy, 30 * sc, 24 * sc, ENAMEL_LO,
                grad=(ENAMEL_HI, ENAMEL_LO))
        speckles(hx, hy, 30 * sc, 24 * sc, 18, FLOUR, 0.95, 2, 5)


def draw_flour_air():
    # puffs at hand/loaf contact and around the skid
    for (px, py, pr, pa) in ((520, 322, 52, 0.55), (706, 366, 58, 0.55),
                             (612, 300, 40, 0.4), (662, 820, 62, 0.6),
                             (596, 848, 44, 0.45), (428, 300, 36, 0.35)):
        soft_ellipse(px, py, pr, pr * 0.72, FLOUR, pa)
    speckles(612, 330, 190, 60, 70, FLOUR, 0.9, 2, 6)
    speckles(640, 812, 110, 52, 60, FLOUR, 0.9, 2, 6)
    # falling crumbs off the drooping side (no motion arcs)
    for (kx, ky, kr) in ((838, 402, 13), (786, 452, 10), (872, 478, 8),
                         (724, 496, 7)):
        ellipse(kx, ky, kr, kr * 0.8, CRUST_LO, rot=20)
        ellipse(kx - kr * 0.3, ky - kr * 0.35, kr * 0.55, kr * 0.4, CRUST_HI)
        speckles(kx, ky, kr, kr * 0.7, 5, FLOUR, 0.8, 1.5, 3)
    # (No arc-stamp vignette: overlapping round stamps left a visible
    # checker/diamond lattice in the corners. Corner darkening is baked
    # into the background gradient instead -- see draw_background.)


def render():
    draw_background()
    draw_shadow_and_skid()
    draw_apron_strings()
    draw_arms()
    draw_legs()
    draw_torso()
    draw_head()
    draw_loaf()
    draw_hands()
    draw_flour_air()


def downsample():
    """Box downsample 2048 -> 1024 (2x2 average)."""
    out = bytearray(OUT * OUT * 3)
    row = W * 3
    for y in range(OUT):
        r0 = (2 * y) * row
        r1 = r0 + row
        o = y * OUT * 3
        for x in range(OUT):
            i0 = r0 + x * 6
            i1 = r1 + x * 6
            j = o + x * 3
            out[j] = (buf[i0] + buf[i0 + 3] + buf[i1] + buf[i1 + 3] + 2) >> 2
            out[j + 1] = (buf[i0 + 1] + buf[i0 + 4] + buf[i1 + 1] + buf[i1 + 4] + 2) >> 2
            out[j + 2] = (buf[i0 + 2] + buf[i0 + 5] + buf[i1 + 2] + buf[i1 + 5] + 2) >> 2
    return out


def encode_png(pixels):
    raw = bytearray()
    stride = OUT * 3
    for y in range(OUT):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", OUT, OUT, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
            + chunk(b"IEND", b""))


def main():
    render()
    png = encode_png(downsample())
    dest = os.environ.get("ENTRY_OUT")
    if not dest:
        if os.path.isdir("/output") and os.access("/output", os.W_OK):
            dest = "/output/entry.png"
        else:
            dest = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "entry.png")
    parent = os.path.dirname(os.path.abspath(dest))
    if parent and not os.path.isdir(parent):
        os.makedirs(parent, exist_ok=True)
    with open(dest, "wb") as fh:
        fh.write(png)
    print("wrote %s %dx%d %d bytes" % (dest, OUT, OUT, len(png)))


if __name__ == "__main__":
    main()
