#!/usr/bin/env python3
"""The World in One Day - Sunday 29 November 2026.

A make.fun bounty entry: sums up 29 November 2026's world news in one
1024x1024 PNG, drawn from scratch with the Python standard library only.

Layout: one-page newspaper front page - masthead with the date, a KPI
ticker, three feature stories, a grid of eight more, a world map with
pins, a digest of the remaining stories, and a date-check footer.

The typeface is a stroke-based serif drawn by this program: every glyph
is a set of vector strokes (thick verticals, thin horizontals, small
serif ticks at the feet of stems), rasterised on the fly and cached.
No external fonts, no network, no randomness: two runs produce the
same bytes.
"""

import math
import os
import struct
import sys
import zlib

W = 1024
H = 1024

# ---------------------------------------------------------------- palette
PAPER = (253, 251, 243)      # warm white page
INK = (24, 30, 46)           # near-black navy ink
NAVY = (27, 42, 74)          # deep navy
NAVY_SOFT = (58, 74, 110)
RED = (179, 64, 46)          # brick red accent
GOLD = (201, 162, 39)        # gold accent
TEAL = (31, 120, 110)
GREEN = (46, 125, 70)
SKY = (168, 205, 226)        # light blue for sea / sky panels
SKY_DARK = (110, 165, 200)
SAND = (232, 222, 196)       # map land
SEA = (186, 214, 232)        # map sea
GREY = (110, 110, 104)
LIGHT_GREY = (226, 224, 214)
RULE = (24, 30, 46)

REGION_COLORS = {
    "Europe": (31, 90, 160),
    "Middle East": (179, 64, 46),
    "East Asia": (120, 62, 140),
    "Southeast Asia": (31, 120, 110),
    "South Asia": (200, 120, 30),
    "Africa": (46, 125, 70),
    "North America": (90, 90, 180),
    "Latin America": (200, 90, 120),
    "Oceania": (31, 140, 120),
    "World": (60, 60, 60),
    "Atlantic": (31, 90, 160),
    "Space": (60, 50, 110),
}


# ---------------------------------------------------------------- canvas
class Canvas:
    """An RGB canvas backed by a bytearray, with simple vector drawing."""

    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.bg = bg
        self.px = bytearray(bg) * (w * h)

    def _idx(self, x, y):
        return (y * self.w + x) * 3

    def set_px(self, x, y, color):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = self._idx(x, y)
            self.px[i] = color[0]
            self.px[i + 1] = color[1]
            self.px[i + 2] = color[2]

    def fill_rect(self, x, y, w, h, color):
        x0 = max(0, int(x))
        y0 = max(0, int(y))
        x1 = min(self.w, int(x + w))
        y1 = min(self.h, int(y + h))
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(color) * (x1 - x0)
        for yy in range(y0, y1):
            i = self._idx(x0, yy)
            self.px[i:i + len(row)] = row

    def fill_circle(self, cx, cy, r, color):
        r_int = int(math.ceil(r))
        cx = int(round(cx))
        cy = int(round(cy))
        for dy in range(-r_int, r_int + 1):
            dx = int(math.sqrt(max(0, r * r - dy * dy)))
            self.fill_rect(cx - dx, cy + dy, 2 * dx + 1, 1, color)

    def fill_poly(self, pts, color):
        """Scanline fill of a simple polygon (list of (x, y))."""
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        y0 = max(0, int(math.ceil(min(ys))))
        y1 = min(self.h - 1, int(math.floor(max(ys))))
        n = len(pts)
        for y in range(y0, y1 + 1):
            xs = []
            for i in range(n):
                x1, y1p = pts[i]
                x2, y2p = pts[(i + 1) % n]
                if (y1p <= y < y2p) or (y2p <= y < y1p):
                    t = (y - y1p) / (y2p - y1p)
                    xs.append(x1 + t * (x2 - x1))
            if len(xs) < 2:
                continue
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                xa = int(math.ceil(xs[k]))
                xb = int(math.floor(xs[k + 1]))
                if xb >= xa:
                    self.fill_rect(xa, y, xb - xa + 1, 1, color)

    def thick_line(self, x1, y1, x2, y2, width, color):
        """A line with round caps, drawn as a quad plus end circles."""
        dx = x2 - x1
        dy = y2 - y1
        length = math.hypot(dx, dy)
        hw = width / 2.0
        if length < 0.001:
            self.fill_circle(x1, y1, hw, color)
            return
        nx = -dy / length * hw
        ny = dx / length * hw
        self.fill_poly(
            [(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
             (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)],
            color,
        )
        self.fill_circle(x1, y1, hw, color)
        self.fill_circle(x2, y2, hw, color)

    def line(self, x1, y1, x2, y2, color, width=1):
        self.thick_line(x1, y1, x2, y2, width, color)

    def rect_outline(self, x, y, w, h, color, width=1):
        self.fill_rect(x, y, w, width, color)
        self.fill_rect(x, y + h - width, w, width, color)
        self.fill_rect(x, y, width, h, color)
        self.fill_rect(x + w - width, y, width, h, color)

    def blit_mask(self, mask, mw, mh, dx, dy, color):
        """Blit a 1-bit mask (bytes, row-major) in the given colour."""
        for row in range(mh):
            yy = dy + row
            if yy < 0 or yy >= self.h:
                continue
            base = row * mw
            x = 0
            while x < mw:
                if mask[base + x]:
                    x0 = x
                    while x < mw and mask[base + x]:
                        x += 1
                    xx0 = dx + x0
                    xx1 = dx + x
                    if xx1 > 0 and xx0 < self.w:
                        xx0c = max(0, xx0)
                        xx1c = min(self.w, xx1)
                        if xx1c > xx0c:
                            i = self._idx(xx0c, yy)
                            self.px[i:i + (xx1c - xx0c) * 3] = (
                                bytes(color) * (xx1c - xx0c)
                            )
                else:
                    x += 1


# ---------------------------------------------------------------- PNG output
def _chunk(kind, data):
    out = struct.pack(">I", len(data)) + kind + data
    out += struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return out


def write_png(canvas, path):
    """Encode the canvas as a PNG. Deterministic: fixed filter + level."""
    w, h = canvas.w, canvas.h
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)  # filter: None
        start = y * stride
        raw += canvas.px[start:start + stride]
    comp = zlib.compress(bytes(raw), 6)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", ihdr)
        + _chunk(b"IDAT", comp)
        + _chunk(b"IEND", b"")
    )
    with open(path, "wb") as f:
        f.write(png)
    return len(png)

# ---------------------------------------------------------------- serif font
# A stroke-based serif typeface, defined in code.  Each glyph lives in a
# 100x100 em box: baseline y=78, cap top y=8, x-height top y=30,
# descender bottom y=96.  A stroke is (width, kind, data):
#   ("L", [(x, y), ...])        polyline
#   ("A", (cx, cy, rx, ry, a0, a1))  arc, degrees, y-down (0=east, 90=south)
#   ("T", (x, y, half))         serif tick: thin horizontal bar at (x, y)
# Widths are em units: thick stems 8, medium 5.5, thin 3.5, ticks 3.

TK = 8.0    # thick
MD = 5.5    # medium
TH = 3.5    # thin
TC = 3.0    # serif tick


def _L(w, pts):
    return (w, "L", pts)


def _A(w, cx, cy, rx, ry, a0, a1):
    return (w, "A", (cx, cy, rx, ry, a0, a1))


def _T(x, y, half):
    return (TC, "T", (x, y, half))


FONT = {}

# ---- uppercase ----
FONT["A"] = (66, [
    _L(6, [(6, 78), (50, 8)]), _L(6, [(50, 8), (94, 78)]),
    _L(TH, [(28, 54), (72, 54)]),
    _T(6, 78, 9), _T(94, 78, 9),
])
FONT["B"] = (62, [
    _L(TK, [(14, 8), (14, 78)]), _T(14, 8, 10), _T(14, 78, 10),
    _A(MD, 14, 28, 34, 20, 270, 90), _A(MD, 14, 56, 38, 22, 270, 90),
])
FONT["C"] = (60, [
    _A(MD, 52, 43, 36, 35, 50, 310),
])
FONT["D"] = (64, [
    _L(TK, [(14, 8), (14, 78)]), _T(14, 8, 10), _T(14, 78, 10),
    _A(MD, 14, 43, 36, 35, 270, 90),
])
FONT["E"] = (58, [
    _L(TK, [(14, 8), (14, 78)]), _T(14, 8, 10), _T(14, 78, 10),
    _L(TH, [(14, 8), (58, 8)]), _L(TH, [(14, 43), (50, 43)]),
    _L(TH, [(14, 78), (58, 78)]),
])
FONT["F"] = (56, [
    _L(TK, [(14, 8), (14, 78)]), _T(14, 8, 10), _T(14, 78, 10),
    _L(TH, [(14, 8), (58, 8)]), _L(TH, [(14, 43), (50, 43)]),
])
FONT["G"] = (62, [
    _A(MD, 52, 43, 36, 35, 50, 310),
    _L(TH, [(52, 43), (86, 43)]), _L(MD, [(86, 43), (86, 62)]),
])
FONT["H"] = (64, [
    _L(TK, [(12, 8), (12, 78)]), _L(TK, [(88, 8), (88, 78)]),
    _L(TH, [(12, 43), (88, 43)]),
    _T(12, 8, 9), _T(12, 78, 9), _T(88, 8, 9), _T(88, 78, 9),
])
FONT["I"] = (34, [
    _L(TK, [(17, 8), (17, 78)]),
    _L(TC, [(6, 8), (28, 8)]), _L(TC, [(6, 78), (28, 78)]),
])
FONT["J"] = (46, [
    _L(TH, [(10, 8), (40, 8)]),
    _L(6, [(34, 8), (34, 62)]),
    _A(MD, 20, 62, 14, 16, 0, 90),
])
FONT["K"] = (62, [
    _L(TK, [(14, 8), (14, 78)]), _T(14, 8, 10), _T(14, 78, 10),
    _L(6, [(14, 44), (60, 8)]), _L(6, [(26, 46), (62, 78)]),
])
FONT["L"] = (54, [
    _L(TK, [(14, 8), (14, 78)]), _T(14, 8, 10), _T(14, 78, 10),
    _L(TH, [(14, 78), (56, 78)]),
])
FONT["M"] = (80, [
    _L(TK, [(10, 8), (10, 78)]), _L(TK, [(90, 8), (90, 78)]),
    _L(6, [(10, 8), (50, 52)]), _L(6, [(50, 52), (90, 8)]),
    _T(10, 8, 9), _T(10, 78, 9), _T(90, 8, 9), _T(90, 78, 9),
])
FONT["N"] = (66, [
    _L(TK, [(12, 8), (12, 78)]), _L(TK, [(88, 8), (88, 78)]),
    _L(6, [(12, 8), (88, 78)]),
    _T(12, 8, 9), _T(12, 78, 9), _T(88, 8, 9), _T(88, 78, 9),
])
FONT["O"] = (64, [
    _A(MD, 50, 43, 36, 35, 0, 360),
])
FONT["P"] = (60, [
    _L(TK, [(14, 8), (14, 78)]), _T(14, 8, 10), _T(14, 78, 10),
    _A(MD, 14, 26, 34, 18, 270, 90),
])
FONT["Q"] = (64, [
    _A(MD, 50, 43, 36, 35, 0, 360),
    _L(5, [(62, 62), (86, 84)]),
])
FONT["R"] = (62, [
    _L(TK, [(14, 8), (14, 78)]), _T(14, 8, 10), _T(14, 78, 10),
    _A(MD, 14, 26, 34, 18, 270, 90),
    _L(6, [(30, 44), (64, 78)]),
])
# The S is a single continuous stroke: a top arch, a diagonal spine
# through the middle, and a bottom bowl. Two separate arcs joined on
# the right read as a "3", so the spine is drawn explicitly here.
_S_PTS = [(74, 14), (60, 8), (44, 9), (30, 15), (22, 25), (22, 34),
          (32, 41), (46, 44), (60, 48), (71, 55), (75, 65), (68, 75),
          (54, 79), (38, 78), (26, 72), (22, 64)]
_s_PTS = [(51, 36), (41, 32), (29, 33), (18, 37), (12, 43), (12, 49),
          (20, 53), (30, 55), (41, 58), (49, 62), (52, 69), (47, 75),
          (36, 78), (24, 77), (15, 73), (12, 68)]

FONT["S"] = (58, [_L(MD, _S_PTS)])
FONT["T"] = (60, [
    _L(TH, [(8, 8), (92, 8)]),
    _L(TK, [(50, 8), (50, 78)]), _T(50, 78, 10),
])
FONT["U"] = (62, [
    _L(7, [(12, 8), (12, 58)]), _L(7, [(88, 8), (88, 58)]),
    _A(6, 50, 58, 38, 20, 0, 180),
    _T(12, 8, 9), _T(88, 8, 9),
])
FONT["V"] = (64, [
    _L(6, [(8, 8), (50, 78)]), _L(6, [(50, 78), (92, 8)]),
    _T(8, 8, 8), _T(92, 8, 8),
])
FONT["W"] = (84, [
    _L(6, [(6, 8), (25, 78)]), _L(6, [(25, 78), (50, 30)]),
    _L(6, [(50, 30), (75, 78)]), _L(6, [(75, 78), (94, 8)]),
    _T(6, 8, 8), _T(94, 8, 8),
])
FONT["X"] = (62, [
    _L(6, [(10, 8), (90, 78)]), _L(6, [(90, 8), (10, 78)]),
    _T(10, 8, 8), _T(90, 8, 8),
])
FONT["Y"] = (62, [
    _L(6, [(8, 8), (50, 44)]), _L(6, [(92, 8), (50, 44)]),
    _L(7, [(50, 44), (50, 78)]), _T(50, 78, 10),
    _T(8, 8, 8), _T(92, 8, 8),
])
FONT["Z"] = (58, [
    _L(TH, [(10, 8), (90, 8)]), _L(6, [(90, 8), (10, 78)]),
    _L(TH, [(10, 78), (90, 78)]),
])

# ---- lowercase (single-storey a and g) ----
FONT["a"] = (60, [
    _A(5, 32, 54, 26, 24, 0, 360),
    _L(6, [(58, 30), (58, 78)]), _T(58, 78, 8),
])
FONT["b"] = (58, [
    _L(7, [(12, 8), (12, 78)]), _T(12, 78, 9),
    _A(5, 36, 54, 24, 24, 270, 90),
])
FONT["c"] = (52, [
    _A(5, 34, 54, 26, 24, 50, 310),
])
FONT["d"] = (58, [
    _A(5, 28, 54, 24, 24, 90, 270),
    _L(7, [(52, 8), (52, 78)]), _T(52, 78, 9),
])
FONT["e"] = (54, [
    _A(5, 32, 54, 26, 24, 40, 320),
    _L(TH, [(8, 54), (56, 54)]),
])
FONT["f"] = (40, [
    _L(6, [(36, 78), (36, 16)]),
    _A(5, 36, 16, 12, 10, 270, 360),
    _L(TH, [(16, 40), (52, 40)]), _T(36, 78, 8),
])
FONT["g"] = (58, [
    _A(5, 30, 54, 24, 24, 0, 360),
    _L(6, [(54, 30), (54, 78)]),
    _A(5, 40, 78, 14, 18, 0, 90),
])
FONT["h"] = (60, [
    _L(7, [(12, 8), (12, 78)]), _T(12, 78, 9),
    _A(MD, 36, 54, 24, 24, 270, 360),
    _L(6, [(60, 54), (60, 78)]), _T(60, 78, 8),
])
FONT["i"] = (28, [
    _A(6, 30, 16, 4, 4, 0, 360),
    _L(6, [(30, 30), (30, 78)]), _T(30, 78, 8),
])
FONT["j"] = (30, [
    _A(6, 34, 16, 4, 4, 0, 360),
    _L(6, [(34, 30), (34, 70)]),
    _A(5, 22, 70, 12, 12, 0, 90),
])
FONT["k"] = (56, [
    _L(7, [(12, 30), (12, 78)]), _T(12, 78, 9),
    _L(MD, [(12, 56), (52, 30)]), _L(MD, [(28, 50), (56, 78)]),
])
FONT["l"] = (28, [
    _L(7, [(30, 8), (30, 78)]), _T(30, 78, 8),
])
FONT["m"] = (88, [
    _L(7, [(10, 30), (10, 78)]), _T(10, 78, 8),
    _A(5, 30, 54, 20, 24, 270, 360),
    _L(6, [(50, 54), (50, 78)]), _T(50, 78, 8),
    _A(5, 70, 54, 20, 24, 270, 360),
    _L(6, [(90, 54), (90, 78)]), _T(90, 78, 8),
])
FONT["n"] = (60, [
    _L(7, [(12, 30), (12, 78)]), _T(12, 78, 9),
    _A(MD, 36, 54, 24, 24, 270, 360),
    _L(6, [(60, 54), (60, 78)]), _T(60, 78, 8),
])
FONT["o"] = (56, [
    _A(5, 30, 54, 26, 24, 0, 360),
])
FONT["p"] = (58, [
    _L(7, [(12, 30), (12, 96)]),
    _A(5, 36, 54, 24, 24, 270, 90),
])
FONT["q"] = (58, [
    _A(5, 28, 54, 24, 24, 0, 360),
    _L(7, [(52, 30), (52, 96)]),
])
FONT["r"] = (40, [
    _L(7, [(12, 30), (12, 78)]), _T(12, 78, 9),
    _A(5, 30, 48, 18, 18, 270, 330),
])
FONT["s"] = (52, [_L(5, _s_PTS)])
FONT["t"] = (38, [
    _L(6, [(30, 14), (30, 78)]),
    _L(TH, [(12, 44), (48, 44)]), _T(30, 78, 8),
])
FONT["u"] = (60, [
    _L(6, [(12, 30), (12, 58)]),
    _A(MD, 30, 58, 16, 20, 0, 180),
    _L(6, [(46, 58), (46, 30)]), _T(46, 30, 8),
])
FONT["v"] = (54, [
    _L(MD, [(10, 30), (30, 78)]), _L(MD, [(30, 78), (52, 30)]),
])
FONT["w"] = (76, [
    _L(MD, [(6, 30), (20, 78)]), _L(MD, [(20, 78), (34, 44)]),
    _L(MD, [(34, 44), (48, 78)]), _L(MD, [(48, 78), (62, 30)]),
])
FONT["x"] = (54, [
    _L(MD, [(10, 30), (54, 78)]), _L(MD, [(54, 30), (10, 78)]),
])
FONT["y"] = (54, [
    _L(MD, [(10, 30), (30, 60)]), _L(MD, [(52, 30), (30, 60)]),
    _L(6, [(30, 60), (30, 84)]),
    _A(5, 20, 84, 10, 12, 0, 90),
])
FONT["z"] = (52, [
    _L(TH, [(10, 30), (52, 30)]), _L(MD, [(52, 30), (10, 78)]),
    _L(TH, [(10, 78), (52, 78)]),
])

# ---- digits ----
FONT["0"] = (60, [_A(MD, 30, 43, 26, 35, 0, 360)])
FONT["1"] = (40, [
    _L(6, [(38, 78), (38, 8)]), _L(5, [(38, 8), (22, 24)]),
    _T(38, 78, 12),
])
FONT["2"] = (58, [
    _A(MD, 32, 28, 26, 20, 180, 360),
    _L(MD, [(56, 30), (10, 78)]),
    _L(TH, [(8, 78), (58, 78)]),
])
FONT["3"] = (58, [
    _A(MD, 30, 26, 26, 18, 270, 110),
    _A(MD, 30, 56, 28, 20, 250, 90),
])
FONT["4"] = (60, [
    _L(MD, [(44, 8), (44, 78)]),
    _L(MD, [(8, 52), (56, 52)]),
    _L(MD, [(44, 8), (8, 52)]),
])
# The 5's top bar is its only feature distinguishing it from a U at
# small sizes, so it is drawn thick (TK), full width, unmistakable.
# The bowl arc starts at -35 degrees so its right terminal hooks
# inward (up-left) instead of rising vertically like a U's right stem.
FONT["5"] = (58, [
    _L(TK, [(10, 8), (56, 8)]), _L(6, [(10, 8), (10, 58)]),
    _A(MD, 32, 58, 24, 20, -35, 180),
])
FONT["6"] = (58, [
    _A(MD, 32, 58, 26, 20, 0, 360),
    _L(MD, [(54, 16), (42, 46)]),
])
FONT["7"] = (58, [
    _L(TH, [(8, 8), (58, 8)]), _L(MD, [(58, 8), (24, 78)]),
])
FONT["8"] = (58, [
    _A(5, 32, 26, 24, 18, 0, 360),
    _A(5, 32, 58, 26, 20, 0, 360),
])
FONT["9"] = (58, [
    _A(MD, 32, 30, 26, 20, 0, 360),
    _L(MD, [(58, 32), (58, 78)]),
])

# ---- punctuation & symbols ----
FONT[" "] = (28, [])
FONT["."] = (28, [_A(6, 30, 74, 5, 5, 0, 360)])
FONT[","] = (28, [
    _A(6, 30, 74, 5, 5, 0, 360), _L(5, [(30, 78), (22, 92)]),
])
FONT[":"] = (28, [
    _A(6, 30, 34, 5, 5, 0, 360), _A(6, 30, 66, 5, 5, 0, 360),
])
FONT[";"] = (28, [
    _A(6, 30, 34, 5, 5, 0, 360), _A(6, 30, 66, 5, 5, 0, 360),
    _L(5, [(30, 72), (22, 88)]),
])
FONT["!"] = (30, [
    _L(6, [(30, 8), (30, 58)]), _A(6, 30, 74, 5, 5, 0, 360),
])
FONT["?"] = (56, [
    _A(5, 30, 26, 24, 18, 180, 390),
    _L(5, [(42, 44), (30, 58)]),
    _A(6, 30, 74, 5, 5, 0, 360),
])
FONT["'"] = (26, [_L(5, [(28, 8), (36, 26)])])
FONT['"'] = (44, [
    _L(5, [(20, 8), (28, 26)]), _L(5, [(40, 8), (48, 26)]),
])
FONT["-"] = (36, [_L(TH, [(10, 44), (50, 44)])])
FONT["\u2013"] = (48, [_L(TH, [(8, 44), (56, 44)])])
FONT["\u2014"] = (58, [_L(TH, [(4, 44), (60, 44)])])
FONT["("] = (34, [_A(5, 46, 43, 20, 35, 110, 250)])
FONT[")"] = (34, [_A(5, 18, 43, 20, 35, 290, 430)])
FONT["/"] = (40, [_L(5, [(44, 8), (16, 78)])])
FONT["&"] = (62, [
    _A(5, 32, 28, 20, 16, 0, 360),
    _L(5, [(50, 44), (14, 78)]),
    _A(5, 30, 60, 24, 18, 180, 360),
])
FONT["%"] = (66, [
    _A(4, 20, 24, 12, 12, 0, 360),
    _A(4, 44, 62, 12, 12, 0, 360),
    _L(4, [(52, 8), (12, 78)]),
])
FONT["$"] = (56, [
    _L(5, _S_PTS),
    _L(5, [(48, 4), (48, 82)]),
])
FONT["#"] = (58, [
    _L(4, [(22, 8), (18, 78)]), _L(4, [(42, 8), (38, 78)]),
    _L(4, [(8, 30), (52, 30)]), _L(4, [(6, 56), (50, 56)]),
])
FONT["@"] = (62, [
    _A(5, 32, 50, 26, 28, 0, 360),
    _A(5, 32, 50, 12, 14, 90, 270),
])
FONT["+"] = (56, [
    _L(TH, [(8, 43), (56, 43)]), _L(TH, [(32, 19), (32, 67)]),
])
FONT["="] = (56, [
    _L(TH, [(8, 32), (56, 32)]), _L(TH, [(8, 56), (56, 56)]),
])
FONT["*"] = (44, [
    _L(4, [(30, 10), (30, 66)]),
    _L(4, [(8, 26), (52, 50)]), _L(4, [(52, 26), (8, 50)]),
])
FONT["\u2022"] = (30, [_A(6, 30, 43, 6, 6, 0, 360)])
FONT["\u00b0"] = (30, [_A(4, 30, 20, 7, 7, 0, 360)])
FONT["\u00b7"] = (24, [_A(5, 30, 43, 4, 4, 0, 360)])
FONT["\u2019"] = (26, [_L(5, [(28, 8), (36, 26)])])

# ---------------------------------------------------------------- font engine
_GLYPH_CACHE = {}
_METRICS_CACHE = {}

# The glyphs are drawn wide (ink spans most of the 100-unit em box), so
# the ink is squashed horizontally to normal serif proportions, and each
# glyph's advance is measured from its own ink box plus side bearings.
# (A fixed advance narrower than the ink is what made the first render
# smear: neighbouring letters overlapped.)
XSQ = 0.72
_BEARING = 6.0


def _glyph_metrics(ch):
    """(advance_units, min_x, max_x) of a glyph's ink after x-squash."""
    hit = _METRICS_CACHE.get(ch)
    if hit is not None:
        return hit
    _adv, strokes = FONT.get(ch, FONT["?"])
    min_x = 1e9
    max_x = -1e9
    for stroke in strokes:
        w, pts = _stroke_points(stroke)
        for (x, y) in pts:
            xs = x * XSQ
            min_x = min(min_x, xs - w / 2.0)
            max_x = max(max_x, xs + w / 2.0)
    if min_x > max_x:
        out = (26.0, 0.0, 0.0)
    else:
        out = (max_x - min_x + 2 * _BEARING, min_x, max_x)
    _METRICS_CACHE[ch] = out
    return out


def _arc_points(cx, cy, rx, ry, a0, a1):
    """Sample an arc (degrees, y-down) into polyline points."""
    if a1 < a0:
        a1 += 360.0
    span = a1 - a0
    n = max(3, int(span / 12) + 1)
    pts = []
    for i in range(n + 1):
        a = math.radians(a0 + span * i / n)
        pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    return pts


def _stroke_points(stroke):
    w, kind, data = stroke
    if kind == "L":
        return w, list(data)
    if kind == "A":
        cx, cy, rx, ry, a0, a1 = data
        return w, _arc_points(cx, cy, rx, ry, a0, a1)
    if kind == "T":
        x, y, half = data
        return w, [(x - half, y), (x + half, y)]
    return w, []


def rasterize_glyph(ch, size):
    """Render one glyph at cap-height `size` px into a 1-bit mask.

    Returns (mask bytes, width, height, baseline_offset). The mask covers
    the full em box: top y=0, baseline at 78*scale from the top.
    """
    key = (ch, size)
    hit = _GLYPH_CACHE.get(key)
    if hit is not None:
        return hit
    _adv, strokes = FONT.get(ch, FONT["?"])
    _a, min_x, _b = _glyph_metrics(ch)
    scale = size / 70.0
    mw = max(1, int(math.ceil(_a * scale)))
    mh = max(1, int(math.ceil(100 * scale)))
    mini = Canvas(mw, mh, (0, 0, 0))
    white = (255, 255, 255)
    shift = -min_x + _BEARING
    for stroke in strokes:
        w, pts = _stroke_points(stroke)
        if len(pts) < 2:
            continue
        pw = max(0.9, w * scale)
        sp = [((x * XSQ + shift) * scale, y * scale) for (x, y) in pts]
        for i in range(len(sp) - 1):
            mini.thick_line(sp[i][0], sp[i][1], sp[i + 1][0],
                            sp[i + 1][1], pw, white)
    mask = bytearray(mw * mh)
    for i in range(mw * mh):
        if mini.px[i * 3]:
            mask[i] = 1
    out = (bytes(mask), mw, mh, int(round(78 * scale)))
    _GLYPH_CACHE[key] = out
    return out


def text_width(text, size):
    scale = size / 70.0
    total = 0.0
    for ch in text:
        total += _glyph_metrics(ch)[0] * scale
    return total


def draw_text(cv, x, y_baseline, text, size, color, align="left",
              tracking=0.0):
    """Draw text with its baseline at y_baseline. Returns width drawn."""
    scale = size / 70.0
    total = text_width(text, size) + tracking * max(0, len(text) - 1)
    if align == "center":
        x -= total / 2.0
    elif align == "right":
        x -= total
    cx = x
    for ch in text:
        if ch == " ":
            cx += _glyph_metrics(" ")[0] * scale + tracking
            continue
        mask, mw, mh, base = rasterize_glyph(ch, size)
        cv.blit_mask(mask, mw, mh, int(round(cx)), int(round(y_baseline - base)),
                     color)
        cx += _glyph_metrics(ch)[0] * scale + tracking
    return total


def fit_size(text, max_w, start, minimum=8):
    """Largest cap-height <= start at which text fits max_w."""
    size = start
    while size > minimum and text_width(text, size) > max_w:
        size -= 1
    return size


def wrap_text(text, size, max_w):
    """Greedy word wrap. Returns a list of lines."""
    words = text.split(" ")
    lines = []
    cur = ""
    for word in words:
        trial = word if not cur else cur + " " + word
        if text_width(trial, size) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines

# ---------------------------------------------------------------- stories
# All 35 stories happened or were first reported on Sunday 29 November
# 2026. Contested claims carry their source in the card.

# (num, headline, summary, region, source, scene)
BIG3 = [
    (1, "SPAIN VOTES AS FAR RIGHT NEARS POWER",
     "Snap vote for 350 deputies; the PP leads, may need Vox.",
     "Europe", "Reuters, Guardian, BBC", "ballot"),
    (2, "TWO TANKERS HIT MINES, IRGC SAYS",
     "Two tankers struck mines; one ablaze with 2M+ barrels.",
     "Middle East", "IRGC via Middle East Eye, CBS", "ship"),
    (3, "MOSCOW SAYS 1,017 DRONES DOWNED",
     "Moscow says 1,017 drones downed overnight; attacks kill at least 4.",
     "Europe", "AP, Al Jazeera", "drones"),
]

GRID = [
    (4, "ZELENSKYY OFFERS CEASEFIRE",
     "Kyiv is ready to halt fighting along the front line.",
     "Europe", "Al Jazeera", "dove"),
    (5, "PAKISTAN SENDS TROOPS TO SAUDI",
     "Troops deploy as Houthi missiles are intercepted.",
     "South Asia", "France 24, Al Jazeera, CBS", "convoy"),
    (6, "DUTERTE FACES ICC TRIAL",
     "Ex-president, 81, faces a drug-war trial; opens Monday.",
     "Southeast Asia", "Guardian, BBC, Al Jazeera", "court"),
    (7, "MYANMAR AIRSTRIKES KILL 60+",
     "Monitors say four strikes in 3 days hit a wedding, market.",
     "Southeast Asia", "Guardian, BBC, AFP", "blast"),
    (8, "NETANYAHU-EISENKOT UNITY",
     "Netanyahu offers Eisenkot the premiership first.",
     "Middle East", "BBC, France 24, Al Jazeera", "building"),
    (9, "TAIWAN DPP GAINS IN LOCAL VOTE",
     "The DPP nearly doubles its seats; the KMT holds Taipei.",
     "East Asia", "BBC, Guardian, France 24", "ballot"),
    (10, "COALITION WINS VICTORIA",
     "Labor loses after 12 years; first woman premier.",
     "Oceania", "Guardian, ABC", "star"),
    (11, "BINANCE: N. KOREA BLAMED, 6.3B USD",
     "Analysts say hack took 6.3B USD in minutes; token fell 50%.",
     "World", "Yonhap, CNBC", "coin"),
]

DIGEST = [
    (12, "CHINA: REUNIFICATION UNSTOPPABLE",
     "Beijing says Taiwan's return cannot be stopped.", "East Asia"),
    (13, "CAMILLA: GIVE EVERY CHILD A BOOK",
     "Queen urges a book for every Year 6 pupil.", "Europe"),
    (14, "KOREAN VESSELS COLLIDE, 1 MISSING",
     "Tug and fishing boat collide; captain missing.", "East Asia"),
    (15, "SAMSUNG TO SHOW HUMANOID ROBOT",
     "Plans to unveil first humanoid robot at CES in January.",
     "East Asia"),
    (16, "SWISS VOTE ON ARMS EXPORTS",
     "Voters back easing arms exports; VAT rise rejected.", "Europe"),
    (17, "KHAMENEI ORDERS SPY OVERHAUL",
     "Parliament backs bill to overhaul spy agencies.", "Middle East"),
    (18, "BONDI HERO GETS CROSS OF VALOUR",
     "Al-Ahmed disarmed Bondi gunman; top bravery honour.", "Oceania"),
    (19, "EVERTON HOLD LIVERPOOL IN DERBY",
     "Derby ends 1-1; Liverpool drop points.", "Europe"),
    (20, "EU PLANS FIRST HUMAN SPACEFLIGHT",
     "Ministers to vote on a 10B euro crewed programme.", "Space"),
    (21, "INDIANA BANK SHUT, $5.9B",
     "United Fidelity shut; biggest since 2024.", "North America"),
    (22, "YOGI LAUNCHES 104 PROJECTS",
     "UP chief minister announces 104 projects in Gorakhpur.",
     "South Asia"),
    (23, "KATE'S 'HEAL' DOCUMENTARY AIRS",
     "Princess of Wales film on healing premieres on BBC.", "Europe"),
    (24, "PHILIPS UNVEILS NOVION CT",
     "Philips announces next-generation Novion CT platform.", "Europe"),
    (25, "GERMAN WINS AUSTRALIAN PGA",
     "Von Dellingshausen wins by two at The Lakes.", "Oceania"),
    (26, "BEACH BOYS' MIKE LOVE DIES AT 85",
     "Co-wrote Surfin' USA and California Girls.", "North America"),
    (27, "EX-PAK SOLDIER DECLARES UPRISING",
     "Ex-soldier urges armed uprising in PoK.", "South Asia"),
    (28, "FEENEY WINS SUPERCARS TITLE",
     "Feeney takes finale and maiden title by 43 points.", "Oceania"),
    (29, "ALBANIA PROTESTS ENTER 2ND DAY",
     "Second day; 12 more hurt as students demand Rama out.", "Europe"),
    (30, "CLASHES AS HASINA BACKERS RALLY",
     "Machetes and arson in Hasina's hometown.", "South Asia"),
    (31, "VERSTAPPEN WINS QATAR GP",
     "Verstappen wins; title race goes to the finale.", "Middle East"),
    (32, "WEST BANK SETTLERS BURN 30 CARS",
     "Settlers burn 30 cars in Surif; army probes.", "Middle East"),
    (33, "POPE OPENS ADVENT WITH PEACE PLEA",
     "Pope urges silence, prayer and steps toward peace.", "Europe"),
    (34, "AI BREAST-CANCER RISK TOOL DEBUTS",
     "ScreenPoint launches MammoCloud and TRI5 risk tool.",
     "North America"),
    (35, "PALMEIRAS WIN COPA LIBERTADORES",
     "Palmeiras win 1-0; a fourth title.", "Latin America"),
]

KPIS = ["S&P 7,297", "GOLD $3,652", "SHANGHAI +3.7%",
        "BRENT -21% IN NOV", "BTC $59,255", "NIKKEI +2.1%"]

FOOTER_SOURCES = (
    "Sources: Reuters, AP, AFP, BBC, Guardian, Al Jazeera, France 24, "
    "CBS, ABC, Yonhap, CNBC, Nikkei, swissinfo, NDTV, F1, Vatican News."
)
DATE_CHECK = (
    "DATE CHECK \u2014 Not today: LA quake (Sat) \u2022 Macy's parade "
    "(Sat) \u2022 Qatar GP pole (Sat) \u2022 Duterte trial opens Mon"
)

# ---------------------------------------------------------------- illustrations
# Small flat vector scenes, drawn into a rectangle (x, y, w, h).
# All shapes are simple rects, circles and polygons.

def _star_points(cx, cy, r_out, r_in, points=5):
    pts = []
    for i in range(points * 2):
        r = r_out if i % 2 == 0 else r_in
        a = math.pi * i / points - math.pi / 2
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def scene_ballot(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (222, 232, 240))
    # Spanish flag stripes, top right
    cv.fill_rect(x + w - 52, y + 8, 44, 6, (198, 44, 36))
    cv.fill_rect(x + w - 52, y + 14, 44, 6, (240, 196, 60))
    cv.fill_rect(x + w - 52, y + 20, 44, 6, (198, 44, 36))
    # ballot box
    bx, by, bw, bh = x + w * 0.22, y + h * 0.42, w * 0.56, h * 0.46
    cv.fill_rect(bx, by, bw, bh, NAVY)
    cv.fill_rect(bx - 6, by - 8, bw + 12, 10, NAVY_SOFT)
    cv.fill_rect(bx + bw * 0.3, by - 8, bw * 0.4, 3, PAPER)
    # ballot paper going in
    cv.fill_rect(bx + bw * 0.34, by - h * 0.30, bw * 0.32, h * 0.30, PAPER)
    cv.rect_outline(bx + bw * 0.34, by - h * 0.30, bw * 0.32, h * 0.30,
                    INK, 1)
    cv.fill_rect(bx + bw * 0.42, by - h * 0.24, bw * 0.16, 3, RED)
    cv.fill_rect(bx + bw * 0.42, by - h * 0.16, bw * 0.16, 3, INK)


def scene_ship(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, SKY)
    # sun
    cv.fill_circle(x + w * 0.82, y + h * 0.22, h * 0.12, GOLD)
    # sea
    cv.fill_rect(x, y + h * 0.62, w, h * 0.38, (64, 120, 170))
    cv.fill_rect(x, y + h * 0.70, w, 3, (140, 190, 220))
    cv.fill_rect(x, y + h * 0.82, w, 3, (140, 190, 220))
    # mine (spiky circle) left
    mx, my = x + w * 0.18, y + h * 0.55
    for a in range(0, 360, 45):
        r = math.radians(a)
        cv.thick_line(mx, my, mx + 13 * math.cos(r), my + 13 * math.sin(r),
                      2, INK)
    cv.fill_circle(mx, my, 8, INK)
    # tanker
    hx, hy, hw, hh = x + w * 0.34, y + h * 0.52, w * 0.58, h * 0.16
    cv.fill_rect(hx, hy, hw, hh, (30, 34, 48))
    cv.fill_rect(hx + hw * 0.08, hy - h * 0.10, hw * 0.18, h * 0.10, RED)
    cv.fill_rect(hx + hw * 0.34, hy - h * 0.10, hw * 0.18, h * 0.10, GOLD)
    cv.fill_rect(hx + hw * 0.60, hy - h * 0.10, hw * 0.18, h * 0.10, PAPER)
    # flame on the tanker
    fx, fy = hx + hw * 0.42, hy - h * 0.10
    cv.fill_poly([(fx - 8, fy), (fx, fy - 22), (fx + 8, fy),
                  (fx + 3, fy - 8), (fx - 3, fy - 8)], (230, 120, 30))
    cv.fill_poly([(fx - 4, fy), (fx, fy - 12), (fx + 4, fy)], GOLD)


def scene_chart(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (24, 34, 58))
    bars = [0.30, 0.42, 0.36, 0.55, 0.48, 0.72, 0.92]
    bw = w * 0.10
    gap = w * 0.035
    bx = x + w * 0.08
    for i, f in enumerate(bars):
        bh = h * 0.62 * f
        col = (46, 160, 90) if i < 5 else GOLD
        cv.fill_rect(bx + i * (bw + gap), y + h * 0.78 - bh, bw, bh, col)
    # rising arrow
    cv.thick_line(x + w * 0.08, y + h * 0.62, x + w * 0.92, y + h * 0.16,
                  3, PAPER)
    cv.fill_poly([(x + w * 0.92, y + h * 0.16), (x + w * 0.84, y + h * 0.14),
                  (x + w * 0.88, y + h * 0.24)], PAPER)
    cv.fill_rect(x, y + h * 0.78, w, 2, PAPER)


def scene_dove(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, SKY)
    cv.fill_circle(x + w * 0.80, y + h * 0.20, h * 0.10, GOLD)
    # dove body
    cx, cy = x + w * 0.48, y + h * 0.55
    cv.fill_poly([(cx - w * 0.30, cy + h * 0.08), (cx, cy - h * 0.06),
                  (cx + w * 0.28, cy + h * 0.10), (cx + w * 0.10, cy + h * 0.20),
                  (cx - w * 0.18, cy + h * 0.22)], PAPER)
    # wing
    cv.fill_poly([(cx - w * 0.08, cy), (cx + w * 0.12, cy - h * 0.26),
                  (cx + w * 0.22, cy - h * 0.02)], (235, 240, 245))
    # head + beak
    cv.fill_circle(cx + w * 0.30, cy - h * 0.02, h * 0.09, PAPER)
    cv.fill_poly([(cx + w * 0.36, cy - h * 0.04), (cx + w * 0.46, cy),
                  (cx + w * 0.36, cy + h * 0.02)], GOLD)
    # olive branch
    cv.thick_line(x + w * 0.10, y + h * 0.82, x + w * 0.34, y + h * 0.66,
                  2, GREEN)
    for t in (0.25, 0.5, 0.75):
        lx = x + w * 0.10 + (w * 0.24) * t
        ly = y + h * 0.82 - (h * 0.16) * t
        cv.fill_circle(lx, ly - 4, 4, GREEN)
        cv.fill_circle(lx + 6, ly + 2, 4, GREEN)


def scene_convoy(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (232, 222, 196))
    cv.fill_rect(x, y + h * 0.62, w, h * 0.38, (120, 118, 110))
    cv.fill_rect(x, y + h * 0.62, w, 3, PAPER)
    for k, off in enumerate((0.06, 0.52)):
        tx = x + w * off
        cv.fill_rect(tx, y + h * 0.34, w * 0.30, h * 0.28, (46, 90, 60))
        cv.fill_rect(tx + w * 0.30, y + h * 0.42, w * 0.12, h * 0.20, NAVY)
        cv.fill_circle(tx + w * 0.08, y + h * 0.64, h * 0.07, INK)
        cv.fill_circle(tx + w * 0.34, y + h * 0.64, h * 0.07, INK)
        cv.fill_circle(tx + w * 0.08, y + h * 0.64, h * 0.03, PAPER)
        cv.fill_circle(tx + w * 0.34, y + h * 0.64, h * 0.03, PAPER)
    # flags
    cv.fill_rect(x + w * 0.78, y + h * 0.14, 3, h * 0.30, INK)
    cv.fill_rect(x + w * 0.78, y + h * 0.14, 22, 12, (20, 90, 50))


def scene_court(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (228, 228, 220))
    cx = x + w * 0.5
    # pediment
    cv.fill_poly([(cx - w * 0.38, y + h * 0.30), (cx, y + h * 0.08),
                  (cx + w * 0.38, y + h * 0.30)], NAVY)
    cv.fill_circle(cx, y + h * 0.22, h * 0.05, GOLD)
    # columns
    for k in range(4):
        colx = x + w * (0.16 + k * 0.18)
        cv.fill_rect(colx, y + h * 0.34, w * 0.07, h * 0.44, PAPER)
        cv.rect_outline(colx, y + h * 0.34, w * 0.07, h * 0.44, INK, 1)
    # base
    cv.fill_rect(x + w * 0.10, y + h * 0.78, w * 0.80, h * 0.08, NAVY)
    # gavel
    cv.thick_line(x + w * 0.72, y + h * 0.86, x + w * 0.88, y + h * 0.70,
                  3, INK)
    cv.fill_rect(x + w * 0.82, y + h * 0.64, w * 0.12, h * 0.08, RED)


def scene_blast(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (40, 36, 40))
    cx, cy = x + w * 0.5, y + h * 0.52
    cv.fill_poly(_star_points(cx, cy, h * 0.34, h * 0.16, 8),
                 (230, 120, 30))
    cv.fill_poly(_star_points(cx, cy, h * 0.20, h * 0.09, 8), GOLD)
    cv.fill_circle(cx, cy, h * 0.08, PAPER)
    # smoke
    cv.fill_circle(x + w * 0.16, y + h * 0.20, h * 0.10, (120, 120, 120))
    cv.fill_circle(x + w * 0.84, y + h * 0.26, h * 0.08, (120, 120, 120))
    cv.fill_circle(x + w * 0.78, y + h * 0.78, h * 0.09, (90, 90, 90))


def scene_building(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, SKY)
    cv.fill_circle(x + w * 0.84, y + h * 0.18, h * 0.10, GOLD)
    cx = x + w * 0.5
    # dome
    cv.fill_poly([(cx - w * 0.20, y + h * 0.42), (cx - w * 0.20, y + h * 0.34),
                  (cx, y + h * 0.14), (cx + w * 0.20, y + h * 0.34),
                  (cx + w * 0.20, y + h * 0.42)], NAVY)
    cv.fill_rect(cx - 1, y + h * 0.06, 2, h * 0.10, NAVY)
    # hall
    cv.fill_rect(cx - w * 0.34, y + h * 0.42, w * 0.68, h * 0.40, PAPER)
    cv.rect_outline(cx - w * 0.34, y + h * 0.42, w * 0.68, h * 0.40, INK, 1)
    for k in range(4):
        colx = cx - w * 0.26 + k * w * 0.16
        cv.fill_rect(colx, y + h * 0.46, w * 0.05, h * 0.32, NAVY)
    cv.fill_rect(x, y + h * 0.82, w, h * 0.06, (120, 140, 110))


def scene_star(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (24, 34, 58))
    cx, cy = x + w * 0.5, y + h * 0.46
    cv.fill_poly(_star_points(cx, cy, h * 0.30, h * 0.13, 5), GOLD)
    cv.fill_rect(x + w * 0.12, y + h * 0.78, w * 0.76, h * 0.08, RED)
    cv.fill_rect(x + w * 0.12, y + h * 0.86, w * 0.76, 2, PAPER)


def scene_coin(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, (24, 34, 58))
    cx, cy = x + w * 0.5, y + h * 0.50
    cv.fill_circle(cx, cy, h * 0.34, GOLD)
    cv.fill_circle(cx, cy, h * 0.28, (240, 196, 60))
    # crack
    cv.thick_line(cx - w * 0.10, cy - h * 0.28, cx + w * 0.04, cy,
                  3, (120, 60, 20))
    cv.thick_line(cx + w * 0.04, cy, cx - w * 0.06, cy + h * 0.28,
                  3, (120, 60, 20))
    # down arrow
    cv.thick_line(cx + w * 0.30, cy - h * 0.30, cx + w * 0.30, cy + h * 0.10,
                  4, RED)
    cv.fill_poly([(cx + w * 0.30, cy + h * 0.20),
                  (cx + w * 0.22, cy + h * 0.06),
                  (cx + w * 0.38, cy + h * 0.06)], RED)


def scene_drones(cv, x, y, w, h):
    cv.fill_rect(x, y, w, h, SKY)
    # city silhouette along the bottom
    cv.fill_rect(x, y + h * 0.80, w, h * 0.20, (52, 62, 84))
    cv.fill_rect(x + w * 0.06, y + h * 0.66, w * 0.12, h * 0.14, (40, 50, 70))
    cv.fill_rect(x + w * 0.26, y + h * 0.58, w * 0.10, h * 0.22, (40, 50, 70))
    cv.fill_rect(x + w * 0.70, y + h * 0.64, w * 0.14, h * 0.16, (40, 50, 70))
    cv.fill_rect(x + w * 0.88, y + h * 0.70, w * 0.08, h * 0.10, (40, 50, 70))
    # a shoot-down burst in the sky
    bx, by = x + w * 0.62, y + h * 0.30
    cv.fill_poly(_star_points(bx, by, h * 0.14, h * 0.06, 8), (230, 120, 30))
    cv.fill_circle(bx, by, h * 0.04, GOLD)

    def drone(cx, cy, s):
        # rotor arms (X) and rotor discs at the four corners
        cv.thick_line(cx - s, cy - s, cx + s, cy + s, 2, INK)
        cv.thick_line(cx + s, cy - s, cx - s, cy + s, 2, INK)
        for (rx, ry) in ((cx - s, cy - s), (cx + s, cy - s),
                         (cx - s, cy + s), (cx + s, cy + s)):
            cv.fill_circle(rx, ry, max(2, int(s * 0.42)), PAPER)
            cv.fill_circle(rx, ry, max(1, int(s * 0.16)), INK)
        # body + red light
        cv.fill_rect(cx - s * 0.45, cy - s * 0.30, s * 0.9, s * 0.6, INK)
        cv.fill_circle(cx, cy, max(1, int(s * 0.16)), RED)

    drone(x + w * 0.24, y + h * 0.32, 16)
    drone(x + w * 0.46, y + h * 0.20, 13)
    drone(x + w * 0.84, y + h * 0.44, 10)


SCENES = {
    "ballot": scene_ballot, "ship": scene_ship, "chart": scene_chart,
    "dove": scene_dove, "convoy": scene_convoy, "court": scene_court,
    "blast": scene_blast, "building": scene_building, "star": scene_star,
    "coin": scene_coin, "drones": scene_drones,
}


# ---------------------------------------------------------------- world map
# Simplified continent outlines, in a 330 x 300 panel space.
CONTINENTS = [
    [(18, 48), (78, 28), (118, 22), (132, 58), (108, 88), (96, 118),
     (58, 112), (28, 92), (12, 70)],                                    # N America
    [(128, 18), (150, 14), (152, 34), (132, 38)],                      # Greenland
    [(104, 150), (142, 142), (158, 168), (150, 208), (128, 246),
     (110, 214), (100, 176)],                                          # S America
    [(168, 52), (196, 38), (214, 44), (210, 66), (192, 84), (172, 78),
     (160, 64)],                                                        # Europe
    [(168, 100), (206, 96), (224, 116), (232, 158), (206, 206),
     (182, 196), (166, 150), (158, 120)],                              # Africa
    [(216, 44), (286, 30), (318, 44), (312, 86), (288, 118), (258, 132),
     (232, 118), (216, 92), (212, 66)],                                # Asia
    [(272, 138), (292, 132), (300, 150), (282, 158)],                  # SE Asia
    [(268, 196), (306, 190), (314, 208), (300, 226), (272, 222)],      # Australia
    [(306, 84), (314, 78), (318, 96), (308, 102)],                     # Japan
]

# (story number, x, y) in the same 330 x 300 panel space.
PINS = [
    (1, 172, 66), (2, 238, 104), (3, 232, 42), (4, 204, 52),
    (5, 232, 112), (6, 296, 136), (7, 268, 118), (8, 226, 100),
    (9, 290, 108), (10, 296, 216), (11, 276, 142),
]

# ---------------------------------------------------------------- layout
MX = 16            # side margin
CW = 992           # content width (16..1008)


def draw_number_circle(cv, cx, cy, r, num, size):
    cv.fill_circle(cx, cy, r, NAVY)
    txt = str(num)
    draw_text(cv, cx, cy + size * 0.36, txt, size, PAPER, align="center")


def draw_region_tag(cv, x, y, region, size=11):
    col = REGION_COLORS.get(region, (60, 60, 60))
    w = int(text_width(region.upper(), size)) + 14
    cv.fill_rect(x, y, w, 18, col)
    draw_text(cv, x + 7, y + 14, region.upper(), size, PAPER)
    return w


def draw_card_headline(cv, x, y, w, headline, size, max_lines, lh):
    lines = wrap_text(headline, size, w)[:max_lines]
    by = y
    for ln in lines:
        draw_text(cv, x, by, ln, size, INK)
        by += lh
    return by, len(lines)


def draw_summary(cv, x, y, w, summary, size, max_lines, lh):
    lines = wrap_text(summary, size, w)[:max_lines]
    by = y
    for ln in lines:
        draw_text(cv, x, by, ln, size, INK)
        by += lh
    return by, len(lines)


def draw_masthead(cv):
    # kicker line
    draw_text(cv, MX, 32, "THE WORLD'S NEWS IN ONE PICTURE", 12, INK,
              tracking=1.0)
    draw_text(cv, MX + CW, 32, "35 STORIES \u2014 10 REGIONS", 12, INK,
              align="right", tracking=1.0)
    # date headline, fit to the content width
    date = "Sunday 29 November 2026"
    size = fit_size(date, CW, 56, 30)
    draw_text(cv, MX + CW / 2, 92, date, size, INK, align="center")
    cv.fill_rect(MX, 102, CW, 2, RULE)
    # KPI ticker strip
    cv.fill_rect(MX, 110, CW, 26, NAVY)
    ticker = "   \u2022   ".join(KPIS)
    tsize = fit_size(ticker, CW - 24, 14, 10)
    draw_text(cv, MX + CW / 2, 129, ticker, tsize, PAPER, align="center")


def draw_big3(cv):
    y0 = 144
    col_w = 322
    for i, (num, head, summ, region, src, scene) in enumerate(BIG3):
        x = MX + i * (col_w + 14)
        SCENES[scene](cv, x, y0, col_w, 96)
        cv.rect_outline(x, y0, col_w, 96, RULE, 1)
        # number + region tag
        draw_number_circle(cv, x + 11, y0 + 111, 11, num, 12)
        draw_region_tag(cv, x + 28, y0 + 102, region, 11)
        # headline (up to 3 lines) and summary (up to 2 lines); the
        # source line is placed below the summary's last baseline so
        # the two can never collide.
        _by, n = draw_card_headline(cv, x, y0 + 148, col_w, head, 25, 3, 28)
        last_h = y0 + 148 + (n - 1) * 28
        # Summary line height 18 leaves the two summary lines clear of
        # each other; the source sits one line height below the last
        # summary baseline (_sy), so it can never touch the summary.
        _sy, _m = draw_summary(cv, x, last_h + 20, col_w, summ, 14, 2, 18)
        draw_text(cv, x + col_w, _sy, src, 10, GREY, align="right")


def draw_grid(cv):
    y_rows = [424, 544]
    col_w = 242
    for r, y0 in enumerate(y_rows):
        for c in range(4):
            idx = r * 4 + c
            num, head, summ, region, src, scene = GRID[idx]
            x = MX + c * (col_w + 8)
            SCENES[scene](cv, x, y0, col_w, 32)
            cv.rect_outline(x, y0, col_w, 32, RULE, 1)
            col = REGION_COLORS.get(region, (60, 60, 60))
            cv.fill_rect(x, y0, 20, 16, col)
            draw_text(cv, x + 10, y0 + 13, str(num), 11, PAPER,
                      align="center")
            draw_card_headline(cv, x, y0 + 48, col_w, head, 16, 2, 17)
            # Line height 15: the two summary lines clear each other
            # and the source line below.
            draw_summary(cv, x, y0 + 82, col_w, summ, 12, 2, 15)
            draw_text(cv, x + col_w, y0 + 110, src, 9, GREY, align="right")


def draw_map(cv):
    x0, y0, w, h = MX, 664, 330, 306
    draw_text(cv, x0, y0 + 18, "WHERE IT HAPPENED", 14, INK)
    cv.fill_rect(x0, y0 + 24, w, 2, RULE)
    mx, my, mw, mh = x0, y0 + 30, w, 258
    cv.fill_rect(mx, my, mw, mh, SEA)
    sx = mw / 330.0
    sy = mh / 300.0
    for poly in CONTINENTS:
        pts = [(mx + px * sx, my + py * sy) for (px, py) in poly]
        cv.fill_poly(pts, SAND)
    for (num, px, py) in PINS:
        cx, cy = mx + px * sx, my + py * sy
        cv.fill_circle(cx, cy, 9, NAVY)
        cv.fill_circle(cx, cy, 9, NAVY)
        draw_text(cv, cx, cy + 4, str(num), 10, PAPER, align="center")
    draw_text(cv, x0, y0 + 302, "Pins 1\u201311 mark the featured stories.",
              10, GREY)


def draw_digest(cv):
    x0, y0 = 362, 664
    draw_text(cv, x0, y0 + 18, "ALSO ON SUNDAY 29 NOVEMBER", 14, INK)
    cv.fill_rect(x0, y0 + 24, 646, 2, RULE)
    # Titles only, no summary lines. The two-line version (9px title +
    # 8px summary, pitch 24) was verified broken twice: at 8px the
    # stroke rasterizer emits broken 1px strokes, so each summary
    # rendered as an illegible grey smear that visually merged with
    # the title above it at 1x and at 3x zoom. A legible summary
    # would need >=11px, which cannot fit 24 rows in this band.
    # Titles-only at uniform 10px, pitch 24: every title fits
    # (widest is 295px of 306 available), cap top of one row sits
    # 14px below the previous row's baseline, so rows are clearly
    # separated with visible whitespace. All 24 digest stories are
    # kept, so the masthead's 35-story count still holds (3 + 8 + 24).
    HS, PITCH, FIRST = 10, 24, y0 + 36
    col_w = 318
    for half in range(2):
        cx = x0 + half * (col_w + 10)
        for i in range(12):
            num, head, summ, region = DIGEST[half * 12 + i]
            by = FIRST + i * PITCH
            col = REGION_COLORS.get(region, (60, 60, 60))
            cv.fill_rect(cx, by - HS, 9, 9, col)
            draw_text(cv, cx + 13, by, str(num) + "  " + head, HS, INK)


def draw_footer(cv):
    cv.fill_rect(MX, 980, CW, 2, RULE)
    draw_text(cv, MX, 996, DATE_CHECK, 11, INK)
    draw_text(cv, MX + CW / 2, 1010, FOOTER_SOURCES, 10, GREY,
              align="center")


def build():
    cv = Canvas(W, H, PAPER)
    cv.rect_outline(0, 0, W, H, NAVY, 3)
    draw_masthead(cv)
    draw_big3(cv)
    cv.fill_rect(MX, 416, CW, 1, LIGHT_GREY)
    draw_grid(cv)
    cv.fill_rect(MX, 656, CW, 1, LIGHT_GREY)
    cv.fill_rect(354, 664, 1, 306, LIGHT_GREY)
    draw_map(cv)
    draw_digest(cv)
    draw_footer(cv)
    return cv


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR", "out")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    cv = build()
    size = write_png(cv, path)
    sys.stdout.write("wrote %s (%d bytes)\n" % (path, size))
    return 0


if __name__ == "__main__":
    sys.exit(main())
