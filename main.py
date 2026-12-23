#!/usr/bin/env python3
"""Shiba Barista Latte Art Sprint entry.

A focused Shiba Inu barista pours a rosetta into a big ceramic cup in a
warm little cafe. Pure standard library: a planar RGB canvas, scanline
shape fills, 2x supersampling for antialiasing, and a hand-written PNG
encoder. No network, no randomness -- two runs are byte-identical.
"""

import math
import os
import struct
import zlib

SS = 2                 # supersampling factor
SIZE = 1024            # output is SIZE x SIZE
W = SIZE * SS          # canvas width/height in device pixels

# ---------------------------------------------------------------- palette
OUTLINE = (74, 44, 23)        # warm dark brown used for every outline
FUR = (224, 138, 60)          # shiba orange
FUR_LIGHT = (237, 163, 84)
FUR_DARK = (196, 111, 42)
CREAM = (253, 243, 227)       # white muzzle / chest / paws
CREAM_SHADE = (238, 220, 192)
PINK = (244, 150, 150)
TONGUE = (240, 120, 138)
TONGUE_DARK = (205, 84, 106)
NOSE = (56, 36, 28)
EYE = (48, 30, 20)
TEAL = (47, 111, 104)         # apron
TEAL_DARK = (36, 88, 82)
TEAL_LIGHT = (70, 138, 130)
SHIRT = (247, 234, 210)
BOW = (192, 57, 43)
CAP = (138, 90, 52)
CAP_DARK = (110, 69, 37)
WOOD = (150, 94, 50)
WOOD_DARK = (110, 66, 34)
WOOD_LIGHT = (176, 116, 66)
SLATE = (47, 62, 54)          # menu board
CHALK = (245, 240, 225)
STEEL = (201, 206, 214)
STEEL_DARK = (154, 163, 174)
STEEL_LIGHT = (232, 236, 242)
COFFEE = (107, 66, 38)
COFFEE_DARK = (93, 58, 30)
CREMA = (160, 106, 59)
MILK = (250, 240, 220)
CERAMIC = (255, 246, 232)
CERAMIC_SHADE = (238, 222, 198)
GOLD = (240, 190, 80)
LEAF = (86, 140, 84)
LEAF_DARK = (62, 110, 64)
TERRA = (186, 96, 62)


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return tuple(int(round(lerp(c1[i], c2[i], t))) for i in range(3))


# ---------------------------------------------------------------- canvas
class Canvas:
    """Planar RGB canvas; shapes are given in 1024-space coordinates."""

    def __init__(self):
        self.planes = [bytearray(W * W) for _ in range(3)]
        self._lut_cache = {}

    # -- low level span fill, device pixels, half-open [x0, x1)
    def _span(self, y, x0, x1, color, alpha):
        if y < 0 or y >= W:
            return
        if x0 < 0:
            x0 = 0
        if x1 > W:
            x1 = W
        if x1 <= x0:
            return
        base = y * W
        n = x1 - x0
        if alpha >= 0.999:
            for c in range(3):
                self.planes[c][base + x0:base + x1] = bytes([color[c]]) * n
        else:
            a = int(alpha * 255 + 0.5)
            if a <= 0:
                return
            for c in range(3):
                key = (color[c], a)
                lut = self._lut_cache.get(key)
                if lut is None:
                    t = a / 255.0
                    lut = bytes(
                        min(255, int(v * (1.0 - t) + color[c] * t + 0.5))
                        for v in range(256)
                    )
                    self._lut_cache[key] = lut
                seg = bytes(self.planes[c][base + x0:base + x1]).translate(lut)
                self.planes[c][base + x0:base + x1] = seg

    def fill_all(self, color):
        for c in range(3):
            self.planes[c][:] = bytes([color[c]]) * (W * W)

    def vgradient(self, y0, y1, c_top, c_bot):
        """Vertical gradient band across the full width (1024-space y)."""
        dy0, dy1 = int(y0 * SS), int(y1 * SS)
        for y in range(max(0, dy0), min(W, dy1)):
            t = (y - dy0) / max(1, dy1 - dy0)
            self._span(y, 0, W, mix(c_top, c_bot, t), 1.0)

    def rect(self, x, y, w, h, color, alpha=1.0):
        x0, x1 = int(round(x * SS)), int(round((x + w) * SS))
        for yy in range(int(round(y * SS)), int(round((y + h) * SS))):
            self._span(yy, x0, x1, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        if rx <= 0 or ry <= 0:
            return
        y_lo = int(math.floor((cy - ry) * SS))
        y_hi = int(math.ceil((cy + ry) * SS))
        for y in range(y_lo, y_hi):
            fy = (y + 0.5) / SS
            d = (fy - cy) / ry
            if d <= -1.0 or d >= 1.0:
                continue
            dx = rx * math.sqrt(1.0 - d * d)
            self._span(y, int(round((cx - dx) * SS)),
                       int(round((cx + dx) * SS)), color, alpha)

    def rot_ellipse(self, cx, cy, rx, ry, deg, color, alpha=1.0):
        """Ellipse rotated by deg degrees (clockwise, screen coords)."""
        th = math.radians(deg)
        cos_t, sin_t = math.cos(th), math.sin(th)
        ext = math.sqrt((rx * cos_t) ** 2 + (ry * sin_t) ** 2)
        ext_y = math.sqrt((rx * sin_t) ** 2 + (ry * cos_t) ** 2)
        # (u/rx)^2 + (v/ry)^2 <= 1 with u = cos*x + sin*y, v = -sin*x + cos*y
        a_coef = (cos_t / rx) ** 2 + (sin_t / ry) ** 2
        for y in range(int(math.floor((cy - ext_y) * SS)),
                       int(math.ceil((cy + ext_y) * SS))):
            fy = (y + 0.5) / SS - cy
            b_coef = 2.0 * fy * cos_t * sin_t * (1.0 / rx ** 2 - 1.0 / ry ** 2)
            c_coef = fy * fy * ((sin_t / rx) ** 2 + (cos_t / ry) ** 2) - 1.0
            disc = b_coef * b_coef - 4.0 * a_coef * c_coef
            if disc < 0:
                continue
            root = math.sqrt(disc)
            x_lo = cx + (-b_coef - root) / (2.0 * a_coef)
            x_hi = cx + (-b_coef + root) / (2.0 * a_coef)
            self._span(y, int(round(x_lo * SS)), int(round(x_hi * SS)),
                       color, alpha)

    def polygon(self, points, color, alpha=1.0):
        """Even-odd scanline polygon fill; points in 1024-space."""
        if len(points) < 3:
            return
        ys = [p[1] for p in points]
        y_lo = int(math.floor(min(ys) * SS))
        y_hi = int(math.ceil(max(ys) * SS))
        edges = []
        n = len(points)
        for i in range(n):
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % n]
            if y1 != y2:
                edges.append((x1, y1, x2, y2))
        for y in range(y_lo, y_hi):
            fy = (y + 0.5) / SS
            xs = []
            for x1, y1, x2, y2 in edges:
                if (y1 <= fy < y2) or (y2 <= fy < y1):
                    xs.append(x1 + (fy - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self._span(y, int(round(xs[i] * SS)),
                           int(round(xs[i + 1] * SS)), color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def line(self, x1, y1, x2, y2, width, color, alpha=1.0):
        """Thick segment with round caps."""
        dx, dy = x2 - x1, y2 - y1
        length = math.hypot(dx, dy)
        if length < 0.001:
            self.circle(x1, y1, width / 2, color, alpha)
            return
        px, py = -dy / length * width / 2, dx / length * width / 2
        self.polygon([(x1 + px, y1 + py), (x2 + px, y2 + py),
                      (x2 - px, y2 - py), (x1 - px, y1 - py)], color, alpha)
        self.circle(x1, y1, width / 2, color, alpha)
        self.circle(x2, y2, width / 2, color, alpha)

    def polyline(self, points, width, color, alpha=1.0, closed=False):
        pts = list(points)
        if closed:
            pts.append(pts[0])
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                       width, color, alpha)

    def bezier_stroke(self, p0, p1, p2, p3, w0, w1, color, alpha=1.0):
        steps = 48
        for i in range(steps + 1):
            t = i / steps
            mt = 1.0 - t
            x = (mt ** 3 * p0[0] + 3 * mt * mt * t * p1[0]
                 + 3 * mt * t * t * p2[0] + t ** 3 * p3[0])
            y = (mt ** 3 * p0[1] + 3 * mt * mt * t * p1[1]
                 + 3 * mt * t * t * p2[1] + t ** 3 * p3[1])
            self.circle(x, y, lerp(w0, w1, t) / 2, color, alpha)

    def arc_stroke(self, cx, cy, rx, ry, a0, a1, width, color, alpha=1.0):
        """Elliptical arc stroke; angles in degrees, 0 = +x, clockwise."""
        sweep = abs(a1 - a0)
        steps = max(8, int(sweep / 4))
        prev = None
        for i in range(steps + 1):
            a = math.radians(lerp(a0, a1, i / steps))
            p = (cx + rx * math.cos(a), cy + ry * math.sin(a))
            if prev is not None:
                self.line(prev[0], prev[1], p[0], p[1], width, color, alpha)
            prev = p

    # -- outlined variants: dark silhouette first, fill on top
    def ellipse_o(self, cx, cy, rx, ry, color, ow=5.0, alpha=1.0):
        self.ellipse(cx, cy, rx + ow, ry + ow, OUTLINE, alpha)
        self.ellipse(cx, cy, rx, ry, color, alpha)

    def polygon_o(self, points, color, ow=5.0, alpha=1.0):
        self.polyline(points, ow * 2, OUTLINE, alpha, closed=True)
        self.polygon(points, color, alpha)

    def line_o(self, x1, y1, x2, y2, width, color, ow=5.0, alpha=1.0):
        self.line(x1, y1, x2, y2, width + ow * 2, OUTLINE, alpha)
        self.line(x1, y1, x2, y2, width, color, alpha)

    def rounded_rect(self, x, y, w, h, r, color, alpha=1.0):
        self.rect(x + r, y, w - 2 * r, h, color, alpha)
        self.rect(x, y + r, w, h - 2 * r, color, alpha)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color, alpha)

    def rounded_rect_o(self, x, y, w, h, r, color, ow=5.0, alpha=1.0):
        self.rounded_rect(x - ow, y - ow, w + 2 * ow, h + 2 * ow, r + ow,
                          OUTLINE, alpha)
        self.rounded_rect(x, y, w, h, r, color, alpha)

    def soft_shadow(self, cx, cy, rx, ry, strength=0.20):
        for i in range(4):
            t = i / 4
            self.ellipse(cx, cy, rx * (1.0 - 0.16 * i), ry * (1.0 - 0.16 * i),
                         (60, 34, 16), strength * (0.35 + 0.65 * t))

    def glow(self, cx, cy, r, color, strength=0.16):
        for i in range(5):
            t = i / 5
            self.circle(cx, cy, r * (1.0 - 0.18 * i), color,
                        strength * (0.3 + 0.7 * t))


# ---------------------------------------------------------------- text
# Tiny stroke font: each glyph is a list of polylines in a unit box
# (x right, y down, cap height 1). Only the letters the scene needs.
GLYPHS = {
    "A": [[(0, 1), (0.36, 0), (0.72, 1)], [(0.16, 0.66), (0.56, 0.66)]],
    "B": [[(0.05, 0), (0.05, 1)],
          [(0.05, 0), (0.42, 0), (0.58, 0.14), (0.58, 0.36), (0.42, 0.5),
           (0.05, 0.5)],
          [(0.05, 0.5), (0.46, 0.5), (0.64, 0.64), (0.64, 0.86),
           (0.46, 1), (0.05, 1)]],
    "C": [[(0.62, 0.18), (0.45, 0.02), (0.22, 0.05), (0.06, 0.28),
           (0.06, 0.72), (0.22, 0.95), (0.45, 0.98), (0.62, 0.82)]],
    "E": [[(0.6, 0), (0.05, 0), (0.05, 1), (0.6, 1)],
          [(0.05, 0.5), (0.48, 0.5)]],
    "F": [[(0.6, 0), (0.05, 0), (0.05, 1)], [(0.05, 0.48), (0.46, 0.48)]],
    "H": [[(0.05, 0), (0.05, 1)], [(0.67, 0), (0.67, 1)],
          [(0.05, 0.5), (0.67, 0.5)]],
    "I": [[(0.36, 0), (0.36, 1)], [(0.12, 0), (0.6, 0)],
          [(0.12, 1), (0.6, 1)]],
    "L": [[(0.05, 0), (0.05, 1), (0.6, 1)]],
    "M": [[(0.02, 1), (0.02, 0), (0.36, 0.55), (0.7, 0), (0.7, 1)]],
    "N": [[(0.05, 1), (0.05, 0), (0.67, 1), (0.67, 0)]],
    "O": [[(0.36, 0), (0.58, 0.08), (0.68, 0.3), (0.68, 0.7), (0.58, 0.92),
           (0.36, 1), (0.14, 0.92), (0.04, 0.7), (0.04, 0.3), (0.14, 0.08),
           (0.36, 0)]],
    "S": [[(0.6, 0.16), (0.42, 0.02), (0.18, 0.06), (0.08, 0.24),
           (0.16, 0.42), (0.52, 0.56), (0.62, 0.74), (0.52, 0.94),
           (0.26, 1), (0.08, 0.86)]],
    "T": [[(0.02, 0), (0.7, 0)], [(0.36, 0), (0.36, 1)]],
    "U": [[(0.05, 0), (0.05, 0.72), (0.18, 0.95), (0.54, 0.95),
           (0.67, 0.72), (0.67, 0)]],
}


def text_width(text, size):
    return len(text) * size * 0.82 - size * 0.1


def draw_text(cv, text, x, y, size, color, width, alpha=1.0):
    """Stroke-font text; (x, y) is the top-left of the cap box."""
    cx = x
    for ch in text:
        glyph = GLYPHS.get(ch)
        if glyph:
            for stroke in glyph:
                pts = [(cx + gx * size, y + gy * size) for gx, gy in stroke]
                cv.polyline(pts, width, color, alpha)
        cx += size * 0.82


def draw_text_centered(cv, text, cx, y, size, color, width, alpha=1.0):
    draw_text(cv, text, cx - text_width(text, size) / 2, y, size, color,
              width, alpha)


# ---------------------------------------------------------------- helpers
def quad_points(p0, p1, p2, steps=16):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        pts.append((mt * mt * p0[0] + 2 * mt * t * p1[0] + t * t * p2[0],
                    mt * mt * p0[1] + 2 * mt * t * p1[1] + t * t * p2[1]))
    return pts


def rotate(points, cx, cy, deg):
    th = math.radians(deg)
    cos_t, sin_t = math.cos(th), math.sin(th)
    out = []
    for x, y in points:
        dx, dy = x - cx, y - cy
        out.append((cx + dx * cos_t - dy * sin_t,
                    cy + dx * sin_t + dy * cos_t))
    return out


def ellipse_points(cx, cy, rx, ry, a0=0, a1=360, steps=48):
    return [(cx + rx * math.cos(math.radians(lerp(a0, a1, i / steps))),
             cy + ry * math.sin(math.radians(lerp(a0, a1, i / steps))))
            for i in range(steps + 1)]


def paw_print(cv, cx, cy, scale, color, alpha=1.0):
    cv.ellipse(cx, cy + 10 * scale, 17 * scale, 13 * scale, color, alpha)
    for dx, dy in ((-20, -8), (-7, -15), (7, -15), (20, -8)):
        cv.ellipse(cx + dx * scale, cy + dy * scale, 6.5 * scale,
                   8.5 * scale, color, alpha)


def sparkle(cv, cx, cy, r, color=GOLD, alpha=0.95):
    pts = []
    for i in range(8):
        ang = math.radians(i * 45 - 90)
        rad = r if i % 2 == 0 else r * 0.32
        pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
    cv.polygon(pts, color, alpha)


def coffee_bean(cv, cx, cy, deg):
    cv.rot_ellipse(cx, cy, 17, 12, deg, (96, 58, 32))
    th = math.radians(deg)
    dx, dy = math.cos(th), math.sin(th)
    px, py = -dy, dx
    pts = []
    for i in range(13):
        t = i / 12
        along = lerp(-13, 13, t)
        bend = math.sin(t * math.pi) * 4.5
        pts.append((cx + dx * along + px * bend, cy + dy * along + py * bend))
    cv.polyline(pts, 3.5, (58, 34, 18))


# ---------------------------------------------------------------- scene
def draw_background(cv):
    # warm cafe wall
    cv.vgradient(0, 762, (247, 227, 194), (236, 196, 148))
    # faint vertical wall stripes
    for x in range(30, 1024, 92):
        cv.rect(x, 0, 26, 762, (255, 240, 214), alpha=0.16)
    # pendant lamp glow (right)
    cv.glow(855, 300, 210, (255, 205, 130), strength=0.20)
    cv.glow(400, 330, 330, (255, 214, 150), strength=0.10)

    # ---- menu board, top left
    cv.rounded_rect_o(44, 58, 248, 256, 14, WOOD_DARK, ow=4)
    cv.rounded_rect(58, 72, 220, 228, 8, SLATE)
    draw_text_centered(cv, "MENU", 168, 90, 38, CHALK, 4.5, alpha=0.95)
    cv.line(92, 146, 244, 146, 3, CHALK, alpha=0.6)
    items = ["LATTE", "MOCHA", "TEA"]
    for i, item in enumerate(items):
        y = 164 + i * 38
        draw_text(cv, item, 84, y, 27, CHALK, 3.4, alpha=0.92)
        for d in range(4):
            cv.circle(212 + d * 13, y + 22, 2.2, CHALK, alpha=0.55)
    # chalk cup doodle under the items
    cv.polyline([(170, 284), (222, 284), (216, 306), (176, 306), (170, 284)],
                3.2, CHALK, alpha=0.8)
    cv.arc_stroke(228, 294, 11, 9, -80, 80, 3.2, CHALK, alpha=0.8)
    cv.bezier_stroke((188, 276), (181, 266), (195, 261), (188, 252),
                     3, 3, CHALK, alpha=0.7)

    # ---- hanging wooden sign, top right
    cv.line(648, 0, 664, 56, 5, WOOD_DARK)
    cv.line(938, 0, 922, 56, 5, WOOD_DARK)
    cv.rounded_rect_o(592, 52, 394, 92, 12, (122, 79, 44), ow=4)
    cv.line(600, 83, 978, 83, 3, WOOD_DARK, alpha=0.45)
    cv.line(600, 114, 978, 114, 3, WOOD_DARK, alpha=0.45)
    draw_text_centered(cv, "SHIBA CAFE", 791, 80, 44, (70, 42, 20), 7.5,
                       alpha=0.55)
    draw_text_centered(cv, "SHIBA CAFE", 789, 77, 44, (253, 238, 210), 7.5)

    # ---- pendant lamp under the sign
    cv.line(855, 144, 855, 198, 5, (60, 44, 30))
    cv.polygon_o([(812, 252), (898, 252), (876, 200), (834, 200)],
                 TEAL_DARK, ow=4)
    cv.ellipse(855, 252, 43, 10, (255, 214, 140))
    cv.circle(855, 262, 13, (255, 226, 160))
    cv.circle(855, 262, 7, (255, 244, 205))

    # ---- shelf with jars and cups, right wall
    cv.rect(796, 398, 196, 14, WOOD_DARK)
    cv.rect(796, 398, 196, 5, WOOD_LIGHT)
    cv.polygon([(812, 412), (812, 440), (838, 412)], WOOD_DARK)
    cv.polygon([(948, 412), (948, 440), (974, 412)], WOOD_DARK)
    # bean jar
    cv.rounded_rect_o(812, 330, 46, 68, 8, (226, 232, 230), ow=3.5)
    cv.rounded_rect(816, 356, 38, 38, 6, (110, 70, 40))
    cv.rect(808, 320, 54, 14, WOOD)
    # stacked cups
    for i in range(3):
        y = 372 - i * 20
        cv.polygon_o([(884, y), (928, y), (922, y + 24), (890, y + 24)],
                     CERAMIC, ow=3.5)
    # little plant
    cv.polygon_o([(946, 362), (984, 362), (978, 398), (952, 398)], TERRA,
                 ow=3.5)
    for dx, dy, deg in ((-14, -26, -35), (0, -36, 0), (14, -26, 35),
                        (-7, -16, -18), (8, -16, 18)):
        cv.rot_ellipse(965 + dx, 362 + dy, 9, 20, deg, LEAF)
    cv.circle(965, 330, 8, LEAF_DARK)


def draw_tail(cv):
    # curled shiba tail peeking out on the left: a ring with a visible
    # groove so the curl reads, cream on the underside and tip
    cv.arc_stroke(170, 606, 58, 58, 120, 480, 56, OUTLINE)
    cv.arc_stroke(170, 606, 58, 58, 120, 480, 44, FUR)
    cv.arc_stroke(170, 606, 58, 58, 40, 170, 20, CREAM, alpha=0.9)
    cv.arc_stroke(170, 606, 34, 34, 150, 490, 30, FUR_LIGHT)
    cv.arc_stroke(170, 606, 45, 45, 150, 480, 6, OUTLINE, alpha=0.5)
    tip = (170 + 34 * math.cos(math.radians(490)),
           606 + 34 * math.sin(math.radians(490)))
    cv.circle(tip[0], tip[1], 15, CREAM)


def draw_body(cv):
    # torso in a cream shirt (counter will hide everything below y=762)
    cv.ellipse_o(405, 700, 192, 185, SHIRT, ow=6)
    # shirt shading at the sides
    cv.ellipse(262, 700, 52, 130, CREAM_SHADE, alpha=0.55)
    cv.ellipse(552, 700, 46, 125, CREAM_SHADE, alpha=0.55)
    # sleeves
    cv.circle(272, 628, 60, OUTLINE)
    cv.circle(272, 628, 54, SHIRT)
    cv.circle(540, 618, 60, OUTLINE)
    cv.circle(540, 618, 54, SHIRT)

    # apron neck straps
    cv.line(336, 606, 374, 540, 17, TEAL_DARK)
    cv.line(482, 606, 448, 540, 17, TEAL_DARK)
    # apron bib
    bib = [(312, 598), (506, 598), (534, 800), (284, 800)]
    cv.polygon_o(bib, TEAL, ow=6)
    # apron side shade + top band
    cv.polygon([(506, 598), (534, 800), (486, 800), (466, 598)],
               TEAL_DARK, alpha=0.55)
    cv.polygon([(312, 598), (506, 598), (510, 632), (308, 632)], TEAL_LIGHT)
    cv.line(308, 632, 510, 632, 4, TEAL_DARK, alpha=0.6)
    # paw-print emblem on the bib
    paw_print(cv, 409, 672, 1.15, CREAM, alpha=0.95)
    # pocket with dashed stitching
    pocket = [(352, 700), (466, 700), (460, 772), (358, 772)]
    cv.polygon(pocket, TEAL_DARK, alpha=0.45)
    for i in range(9):
        x = lerp(360, 458, i / 8)
        cv.line(x, 710, x + 6, 710, 3.5, CREAM, alpha=0.8)
    # a spoon peeking out of the pocket
    cv.line(438, 708, 452, 672, 7, STEEL_DARK)
    cv.ellipse(454, 664, 10, 14, STEEL)

    # fluffy cream chest above the bib
    cv.ellipse(411, 552, 98, 56, CREAM)
    cv.ellipse(411, 540, 78, 42, CREAM)
    # bow tie sitting on the bib's top band, clear of the chin
    cv.polygon_o([(411, 600), (344, 570), (344, 630)], BOW, ow=4)
    cv.polygon_o([(411, 600), (478, 570), (478, 630)], BOW, ow=4)
    cv.circle(411, 600, 16, OUTLINE)
    cv.circle(411, 600, 12, (214, 76, 58))


def draw_head(cv):
    # ears first (cap and head overlap their bases)
    for ear, inner in (
        ([(252, 282), (262, 104), (356, 224)], [(278, 248), (284, 150),
                                                  (330, 222)]),
        ([(556, 276), (546, 98), (458, 220)], [(530, 244), (524, 146),
                                                (482, 220)]),
    ):
        cv.polygon_o(ear, FUR, ow=6)
        cv.polygon(inner, (250, 205, 170))
        cv.polygon(rotate(inner, inner[0][0], inner[0][1], 0), PINK,
                   alpha=0.35)

    # head silhouette: union of expanded shapes in outline colour,
    # then the same shapes at true size in fur -- no internal seams.
    shapes = [(400, 355, 188, 168),      # skull
              (292, 440, 92, 84),        # left cheek
              (516, 432, 88, 80),        # right cheek
              (404, 500, 120, 66)]       # jaw
    for cx, cy, rx, ry in shapes:
        cv.ellipse(cx, cy, rx + 6, ry + 6, OUTLINE)
    for cx, cy, rx, ry in shapes:
        cv.ellipse(cx, cy, rx, ry, FUR)
    # warm light on the forehead
    cv.ellipse(372, 272, 118, 74, FUR_LIGHT, alpha=0.65)
    # darker fur at the very sides
    cv.ellipse(238, 420, 34, 84, FUR_DARK, alpha=0.45)
    cv.ellipse(570, 412, 32, 80, FUR_DARK, alpha=0.45)

    # white urajiro: cheek patches + muzzle, soft-edged
    whites = [(296, 452, 82, 70), (528, 442, 74, 62), (440, 462, 112, 78)]
    for cx, cy, rx, ry in whites:
        cv.ellipse(cx, cy, rx + 4, ry + 4, (226, 180, 128))
    for cx, cy, rx, ry in whites:
        cv.ellipse(cx, cy, rx, ry, CREAM)

    # blush
    cv.ellipse(272, 430, 30, 16, PINK, alpha=0.4)
    cv.ellipse(558, 420, 28, 15, PINK, alpha=0.4)

    # concentrated brows, angled down toward the middle
    cv.line(292, 296, 372, 320, 17, (146, 84, 36))
    cv.line(528, 292, 452, 318, 17, (146, 84, 36))

    # eyes locked on the cup (down and to the right)
    for ex, ey in ((338, 370), (484, 364)):
        cv.ellipse(ex, ey, 25, 28, (255, 252, 246))
        cv.ellipse(ex + 7, ey + 8, 15, 18, EYE)
        cv.circle(ex + 12, ey + 2, 5, (255, 255, 255))
        cv.circle(ex + 2, ey + 14, 2.6, (255, 255, 255), alpha=0.85)
        # upper lid line
        cv.arc_stroke(ex, ey - 2, 25, 28, 195, 345, 6, OUTLINE)

    # nose
    cv.ellipse_o(472, 440, 31, 23, NOSE, ow=3)
    cv.ellipse(460, 431, 11, 6, (140, 110, 96), alpha=0.9)
    # mouth: small determined curve under the nose
    cv.bezier_stroke((472, 464), (470, 482), (448, 492), (428, 488),
                     6, 6, OUTLINE)
    cv.bezier_stroke((472, 464), (486, 480), (502, 484), (514, 478),
                     6, 6, OUTLINE)
    # tongue tip poking out in concentration (the joke)
    cv.rot_ellipse(404, 504, 21, 31, 24, OUTLINE)
    cv.rot_ellipse(404, 504, 16, 26, 24, TONGUE)
    cv.line(398, 486, 410, 518, 4, TONGUE_DARK, alpha=0.8)

    # flat cap, tilted, ears poking out beside it
    dome = ellipse_points(388, 214, 160, 82, 180, 360, steps=40)
    dome += [(548, 214), (228, 214)]
    cv.polygon_o(dome, CAP, ow=6)
    # cap panels
    for a in (215, 255, 295, 335):
        x = 388 + 152 * math.cos(math.radians(a))
        y = 214 + 76 * math.sin(math.radians(a))
        cv.bezier_stroke((388, 140), (lerp(388, x, 0.4), lerp(140, y, 0.4)),
                         (lerp(388, x, 0.8), lerp(140, y, 0.8)), (x, y),
                         4, 4, CAP_DARK, alpha=0.55)
    cv.circle(388, 138, 11, CAP_DARK)
    # cap band + brim toward the cup
    cv.polygon([(232, 196), (544, 196), (548, 226), (228, 226)], CAP_DARK)
    cv.rot_ellipse(520, 228, 82, 21, 7, OUTLINE)
    cv.rot_ellipse(520, 226, 78, 18, 7, CAP_DARK)
    cv.rot_ellipse(512, 220, 60, 12, 7, CAP, alpha=0.8)


def draw_counter(cv):
    # top surface
    cv.vgradient(762, 902, WOOD_LIGHT, WOOD)
    # plank seams + grain on the top
    for y in (800, 838, 874):
        cv.line(0, y, 1024, y, 4, WOOD_DARK, alpha=0.5)
    for x, y in ((120, 800), (430, 838), (760, 800), (250, 874), (640, 874)):
        cv.line(x, y, x, y + 36, 4, WOOD_DARK, alpha=0.45)
    for gx, gy, gl in ((60, 782, 180), (330, 820, 150), (90, 856, 200),
                       (820, 820, 140), (560, 856, 120)):
        cv.bezier_stroke((gx, gy), (gx + gl * 0.3, gy + 5),
                         (gx + gl * 0.7, gy - 5), (gx + gl, gy + 2),
                         3, 3, WOOD_DARK, alpha=0.35)
    # front edge + face
    cv.rect(0, 902, 1024, 20, WOOD_DARK)
    cv.vgradient(922, 1024, (140, 86, 46), (116, 68, 36))
    for x in range(86, 1024, 172):
        cv.rounded_rect(x, 940, 128, 66, 8, WOOD_DARK, alpha=0.35)
        cv.rounded_rect(x + 8, 948, 112, 50, 6, (150, 96, 54), alpha=0.5)
    # soft shadows cast on the counter top
    cv.soft_shadow(420, 792, 270, 30, strength=0.16)
    cv.soft_shadow(708, 916, 232, 34, strength=0.22)


def draw_counter_props(cv):
    # potted plant, far left
    for dx, dy, deg in ((-26, -52, -38), (-8, -72, -14), (12, -74, 12),
                        (30, -50, 38), (0, -44, 0)):
        cv.rot_ellipse(118 + dx, 806 + dy, 13, 34, deg, LEAF)
    cv.circle(118, 742, 12, LEAF_DARK)
    cv.polygon_o([(82, 806), (154, 806), (144, 868), (92, 868)], TERRA, ow=5)
    cv.rect(78, 796, 80, 18, (204, 112, 74))
    cv.line(78, 814, 158, 814, 4, OUTLINE, alpha=0.55)
    # scattered coffee beans
    for bx, by, deg in ((238, 862, 25), (282, 890, -30), (206, 898, 60),
                        (884, 856, -20), (928, 886, 35), (852, 902, 70),
                        (480, 906, 15)):
        coffee_bean(cv, bx, by, deg)
    # croissant on a small plate, left of the cup
    cv.ellipse_o(458, 894, 76, 20, CERAMIC, ow=4)
    cv.ellipse(458, 890, 58, 14, CERAMIC_SHADE)
    body = ellipse_points(458, 874, 52, 26, 180, 360, steps=24)
    body += [(510, 874), (406, 874)]
    cv.polygon_o(body, (216, 154, 78), ow=4)
    for dx in (-30, -10, 12, 32):
        cv.arc_stroke(458 + dx, 874, 12, 22, 200, 340, 4,
                      (170, 108, 48), alpha=0.8)


def latte_art(cv, cx, cy, rx, ry):
    """Rosetta in cup space: pattern coords (u, v) in a circle of radius
    ~120, squashed vertically onto the coffee ellipse."""
    squash = ry / rx * 0.94

    def pt(u, v):
        return (cx + u, cy + v * squash)

    # crema ring + coffee
    cv.ellipse(cx, cy, rx, ry, CREMA)
    cv.ellipse(cx, cy, rx * 0.9, ry * 0.88, COFFEE)
    cv.ellipse(cx - rx * 0.3, cy - ry * 0.25, rx * 0.42, ry * 0.4,
               COFFEE_DARK, alpha=0.5)
    # rosetta leaves: pairs sweeping out from the stem, big at the base
    for v, length in ((-78, 56), (-50, 74), (-20, 90), (12, 102),
                      (44, 108)):
        for side in (-1, 1):
            tip = (side * length, v - length * 0.62)
            leaf = []
            leaf += quad_points((0, v + 16),
                                (side * length * 0.55, v + 6), tip, steps=10)
            leaf += quad_points(tip, (side * length * 0.4, v - 26),
                                (0, v - 8), steps=10)
            cv.polygon([pt(u, w) for u, w in leaf], MILK, alpha=0.96)
    # stem
    stem = [pt(-5, -116), pt(5, -116), pt(3.5, 66), pt(-3.5, 66)]
    cv.polygon(stem, MILK, alpha=0.96)
    # heart at the base of the rosetta
    heart = []
    for i in range(41):
        t = i / 40 * 2 * math.pi
        u = 16 * math.sin(t) ** 3
        v = (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t)
             - math.cos(4 * t))
        heart.append(pt(u * 2.7, 92 - v * 2.7))
    cv.polygon(heart, MILK, alpha=0.97)
    # a few milk dots around the pattern
    for u, v in ((-126, -36), (126, -36), (-118, 52), (118, 52)):
        p = pt(u, v)
        cv.ellipse(p[0], p[1], 7, 7 * squash + 1.5, MILK, alpha=0.9)


def draw_cup(cv):
    cx, rim_y = 708, 752
    # saucer
    cv.ellipse_o(cx, 884, 218, 40, CERAMIC, ow=5)
    cv.ellipse(cx, 878, 168, 29, CERAMIC_SHADE)
    cv.ellipse(cx, 876, 120, 20, CERAMIC)
    # handle (behind the cup body so the joint is covered)
    cv.arc_stroke(892, 812, 56, 64, -78, 78, 34, OUTLINE)
    cv.arc_stroke(892, 812, 56, 64, -78, 78, 24, CERAMIC)
    cv.arc_stroke(892, 812, 56, 64, -60, 60, 8, CERAMIC_SHADE, alpha=0.7)
    # cup body: curved trapezoid from rim to foot
    left = quad_points((cx - 178, rim_y), (cx - 168, 848), (cx - 104, 884),
                       steps=18)
    right = quad_points((cx + 104, 884), (cx + 168, 848), (cx + 178, rim_y),
                        steps=18)
    body = left + right
    cv.polyline(body + [body[0]], 11, OUTLINE)
    cv.polygon(body, CERAMIC)
    # ceramic shading + teal band + paw print
    shade = quad_points((cx + 96, 884), (cx + 168, 848), (cx + 178, rim_y),
                        steps=18)
    shade += [(cx + 128, rim_y), (cx + 118, 884)]
    cv.polygon(shade, CERAMIC_SHADE, alpha=0.65)
    band_top = quad_points((cx - 160, 820), (cx, 838), (cx + 160, 820),
                           steps=20)
    band_bot = quad_points((cx + 148, 852), (cx, 870), (cx - 148, 852),
                           steps=20)
    cv.polygon(band_top + band_bot, TEAL)
    paw_print(cv, cx, 850, 0.62, CREAM, alpha=0.95)
    # rim + coffee surface with the latte art
    cv.ellipse_o(cx, rim_y, 178, 50, CERAMIC, ow=5)
    latte_art(cv, cx, rim_y, 160, 43)


def draw_pitcher_and_arms(cv):
    # left arm resting on the counter, bent at the elbow
    cv.line_o(288, 646, 306, 716, 58, FUR, ow=6)
    cv.line_o(306, 716, 356, 800, 54, FUR, ow=6)
    # rolled shirt cuff as a short band across the forearm
    cv.line(322, 738, 338, 766, 58, SHIRT)
    cv.line(297, 752, 347, 724, 4, OUTLINE, alpha=0.55)
    cv.line(313, 780, 363, 752, 4, OUTLINE, alpha=0.55)
    cv.ellipse_o(368, 820, 46, 30, CREAM, ow=5)     # paw on the counter
    for dx in (-24, 0, 24):
        cv.line(368 + dx, 802, 368 + dx, 820, 4, CREAM_SHADE)

    # right arm reaching up to the pitcher handle
    cv.line_o(548, 612, 612, 548, 58, FUR, ow=6)
    cv.line(566, 590, 584, 572, 60, SHIRT)
    cv.line(544, 568, 588, 612, 4, OUTLINE, alpha=0.55)
    cv.line(562, 550, 606, 594, 4, OUTLINE, alpha=0.55)

    # milk pitcher, tilted clockwise so the spout dips toward the cup.
    # Built upright around (648, 578), then rotated +36 degrees.
    cx, cy, tilt = 648, 578, 36
    body = [(596, 512), (700, 512), (688, 648), (608, 648)]
    cv.polygon_o(rotate(body, cx, cy, tilt), STEEL, ow=5)
    shade = [(664, 512), (700, 512), (688, 648), (656, 648)]
    cv.polygon(rotate(shade, cx, cy, tilt), STEEL_DARK, alpha=0.8)
    shine = [(610, 520), (630, 520), (624, 640), (612, 640)]
    cv.polygon(rotate(shine, cx, cy, tilt), STEEL_LIGHT, alpha=0.85)
    # base rim
    base = ellipse_points(cx, 648, 42, 10, steps=24)
    cv.polygon(rotate(base, cx, cy, tilt), STEEL_DARK)
    # mouth: steel rim, milk surface inside, spout lip on the right
    mouth = ellipse_points(cx, 512, 54, 15, steps=32)
    cv.polygon_o(rotate(mouth, cx, cy, tilt), STEEL_DARK, ow=4)
    milk_top = ellipse_points(cx + 6, 512, 44, 11, steps=32)
    cv.polygon(rotate(milk_top, cx, cy, tilt), MILK)
    spout = [(694, 500), (726, 516), (700, 530)]
    cv.polygon_o(rotate(spout, cx, cy, tilt), STEEL, ow=4)
    # handle on the left, paw gripping it
    handle = ellipse_points(588, 566, 30, 44, 90, 270, steps=24)
    cv.polyline(rotate(handle, cx, cy, tilt), 17, OUTLINE)
    cv.polyline(rotate(handle, cx, cy, tilt), 10, STEEL_DARK)
    paw = rotate([(574, 552)], cx, cy, tilt)[0]
    cv.ellipse_o(paw[0], paw[1], 34, 28, CREAM, ow=5)
    for dx in (-16, 2, 18):
        cv.line(paw[0] + dx, paw[1] - 16, paw[0] + dx + 4, paw[1] + 2, 4,
                CREAM_SHADE)

    # the pour: a fine stream from spout tip to the coffee surface
    tip = rotate([(724, 518)], cx, cy, tilt)[0]
    land = (708, 736)
    stream = []
    for i in range(21):
        t = i / 20
        x = lerp(tip[0], land[0], t) + math.sin(t * math.pi) * 3
        y = lerp(tip[1], land[1], t)
        w = lerp(4.2, 2.4, t)
        stream.append((x - w, y))
    for i in range(20, -1, -1):
        t = i / 20
        x = lerp(tip[0], land[0], t) + math.sin(t * math.pi) * 3
        y = lerp(tip[1], land[1], t)
        w = lerp(4.2, 2.4, t)
        stream.append((x + w, y))
    cv.polygon(stream, MILK, alpha=0.95)
    cv.circle(tip[0], tip[1], 5, MILK)
    # ripple where the stream lands
    cv.arc_stroke(land[0], land[1] + 2, 20, 6, 0, 360, 3.5, MILK, alpha=0.85)
    cv.arc_stroke(land[0], land[1] + 2, 34, 10, 0, 360, 3, MILK, alpha=0.5)


def draw_steam_and_sparkles(cv):
    for x0, sway in ((636, -26), (782, 26)):
        cv.bezier_stroke((x0, 706), (x0 + sway, 664), (x0 - sway, 624),
                         (x0 + sway * 0.6, 578), 11, 5, (255, 252, 246),
                         alpha=0.42)
    sparkle(cv, 612, 300, 17)
    sparkle(cv, 168, 392, 14)
    sparkle(cv, 938, 540, 15)
    sparkle(cv, 566, 168, 11, alpha=0.8)


def render():
    cv = Canvas()
    cv.fill_all((247, 227, 194))
    draw_background(cv)
    draw_tail(cv)
    draw_body(cv)
    draw_head(cv)
    draw_counter(cv)
    draw_counter_props(cv)
    draw_cup(cv)
    draw_pitcher_and_arms(cv)
    draw_steam_and_sparkles(cv)
    return cv


# ---------------------------------------------------------------- output
def downsample(cv):
    """2x2 box downsample of the planar canvas to 1024x1024 RGB rows.

    Each byte is widened to a 16-bit lane by strided slice assignment,
    then the four neighbours are summed with big-int adds -- no carries
    can cross lanes because a lane sum is at most 4*255+2 < 65536.
    """
    lanes = W  # 2048 lanes per row
    round_bits = int.from_bytes(b"\x02\x00" * lanes, "little")
    mask = int.from_bytes(b"\xff\x00" * lanes, "little")

    def widen(row):
        out = bytearray(lanes * 2)
        out[0::2] = row
        return out

    rows = []
    for y in range(SIZE):
        chans = []
        for c in range(3):
            plane = cv.planes[c]
            top = widen(plane[(2 * y) * W:(2 * y + 1) * W])
            bot = widen(plane[(2 * y + 1) * W:(2 * y + 2) * W])
            a = int.from_bytes(top, "little")
            b = int.from_bytes(bot, "little")
            total = a + b + (a >> 16) + (b >> 16) + round_bits
            packed = ((total >> 2) & mask).to_bytes(lanes * 2, "little")
            chans.append(packed[0::4])   # low byte of every even lane
        row = bytearray(SIZE * 3)
        row[0::3] = chans[0]
        row[1::3] = chans[1]
        row[2::3] = chans[2]
        rows.append(bytes(row))
    return rows


def png_bytes(rows):
    raw = b"".join(b"\x00" + row for row in rows)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    data = png_bytes(downsample(render()))
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    try:
        with open(os.path.join(out_dir, "entry.png"), "wb") as fh:
            fh.write(data)
    except OSError:
        with open(os.path.join(".", "entry.png"), "wb") as fh:
            fh.write(data)


if __name__ == "__main__":
    main()
