#!/usr/bin/env python3
"""The Thursday Ledger — a deterministic 1024x1024 news front page for
Thursday 26 November 2026 (UTC). Stdlib only; renders with a hand-built
stroke typeface and vector-style illustrations at 3x supersampling."""
import math
import os
import struct
import sys
import zlib

W = H = 1024
SS = 3  # supersampling factor

# ---------------------------------------------------------------- palette
PAPER = (247, 243, 234)
INK = (26, 28, 34)
MUTED = (96, 100, 110)
RULE = (196, 190, 174)
CARD_BG = (255, 253, 247)
NAVY = (24, 42, 74)
GOLD = (184, 134, 42)
RED = (178, 44, 40)
TEAL = (18, 116, 110)
GREEN = (52, 128, 62)
ORANGE = (206, 110, 34)
PURPLE = (104, 72, 150)
SKY = (196, 220, 238)
SAND = (238, 222, 184)

REGION_COLORS = {
    "N AMERICA": (52, 96, 168),
    "LATIN AM": (206, 110, 34),
    "EUROPE": (104, 72, 150),
    "AFRICA": (52, 128, 62),
    "MID EAST": (178, 44, 40),
    "ASIA": (184, 134, 42),
    "OCEANIA": (18, 116, 110),
}
BADGE_COLORS = {"CONFIRMED": GREEN, "REPORTED": (196, 128, 26), "CLAIM": (150, 60, 120)}


# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, w, h, bg):
        self.w, self.h = w, h
        self.px = bytearray(bg * (w * h))

    def set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.px[i:i + 3] = bytes(c)

    def blend(self, x, y, c, a):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            for k in range(3):
                self.px[i + k] = int(self.px[i + k] * (1 - a) + c[k] * a)

    def rect(self, x, y, w, h, c):
        x0, y0 = max(0, int(x)), max(0, int(y))
        x1, y1 = min(self.w, int(x + w)), min(self.h, int(y + h))
        row = bytes(c) * max(0, x1 - x0)
        for yy in range(y0, y1):
            i = (yy * self.w + x0) * 3
            self.px[i:i + len(row)] = row

    def stamp(self, cx, cy, r, c):
        r = max(0.6, r)
        x0, x1 = int(cx - r - 1), int(cx + r + 1)
        y0, y1 = int(cy - r - 1), int(cy + r + 1)
        for yy in range(y0, y1 + 1):
            for xx in range(x0, x1 + 1):
                if (xx - cx) ** 2 + (yy - cy) ** 2 <= r * r:
                    self.set(xx, yy, c)

    def line(self, x0, y0, x1, y1, c, width=1.0):
        dist = math.hypot(x1 - x0, y1 - y0)
        steps = max(1, int(dist * 1.6))
        r = width / 2.0
        for i in range(steps + 1):
            t = i / steps
            self.stamp(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, r, c)

    def polyline(self, pts, c, width=1.0, close=False):
        seq = list(pts) + ([pts[0]] if close else [])
        for a, b in zip(seq, seq[1:]):
            self.line(a[0], a[1], b[0], b[1], c, width)

    def circle(self, cx, cy, r, c, width=None):
        if width is None:
            self.stamp(cx, cy, r, c)
        else:
            steps = max(24, int(r * 6))
            pts = [(cx + r * math.cos(2 * math.pi * i / steps),
                    cy + r * math.sin(2 * math.pi * i / steps)) for i in range(steps)]
            self.polyline(pts, c, width, close=True)

    def ellipse_pts(self, cx, cy, rx, ry, a0=0.0, a1=2 * math.pi, n=40):
        return [(cx + rx * math.cos(a0 + (a1 - a0) * i / n),
                 cy + ry * math.sin(a0 + (a1 - a0) * i / n)) for i in range(n + 1)]

    def polygon(self, pts, c):
        ys = [p[1] for p in pts]
        y0, y1 = max(0, int(min(ys))), min(self.h - 1, int(max(ys)) + 1)
        n = len(pts)
        for yy in range(y0, y1 + 1):
            nodes = []
            for i in range(n):
                x_a, y_a = pts[i]
                x_b, y_b = pts[(i + 1) % n]
                if (y_a <= yy < y_b) or (y_b <= yy < y_a):
                    nodes.append(x_a + (yy - y_a) / (y_b - y_a) * (x_b - x_a))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                xa, xb = int(nodes[i]), int(nodes[i + 1])
                if xb >= xa:
                    self.rect(xa, yy, xb - xa + 1, 1, c)

    def downsample(self, factor):
        w, h = self.w // factor, self.h // factor
        out = Canvas(w, h, (0, 0, 0))
        src = self.px
        sw = self.w
        area = factor * factor
        for yy in range(h):
            for xx in range(w):
                r = g = b = 0
                base_y = yy * factor
                base_x = xx * factor
                for dy in range(factor):
                    i = ((base_y + dy) * sw + base_x) * 3
                    for dx in range(factor):
                        j = i + dx * 3
                        r += src[j]
                        g += src[j + 1]
                        b += src[j + 2]
                o = (yy * w + xx) * 3
                out.px[o] = r // area
                out.px[o + 1] = g // area
                out.px[o + 2] = b // area
        return out


def write_png(canvas, path):
    raw = bytearray()
    stride = canvas.w * 3
    for yy in range(canvas.h):
        raw.append(0)
        raw += canvas.px[yy * stride:(yy + 1) * stride]

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", canvas.w, canvas.h, 8, 2, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += chunk(b"IEND", b"")
    with open(path, "wb") as fh:
        fh.write(png)


# ---------------------------------------------------------------- typeface
# Stroke glyphs on a 4-wide x 6-tall grid (y down). Lowercase x-height 2..6.
def _g(*strokes):
    return [[tuple(map(float, p.split(","))) for p in s.split()] for s in strokes]


GLYPHS = {
    "A": _g("0,6 2,0 4,6", "1,4 3,4"),
    "B": _g("0,0 0,6", "0,0 2.6,0 3.4,1 3.4,2 2.6,3 0,3", "0,3 3,3 3.8,4 3.8,5 3,6 0,6"),
    "C": _g("3.6,1 2.6,0.2 1.2,0.4 0.3,1.6 0.3,4.4 1.2,5.6 2.6,5.8 3.6,5"),
    "D": _g("0,0 0,6", "0,0 2.2,0 3.8,1.6 3.8,4.4 2.2,6 0,6"),
    "E": _g("3.6,0 0,0 0,6 3.6,6", "0,3 2.8,3"),
    "F": _g("3.6,0 0,0 0,6", "0,3 2.8,3"),
    "G": _g("3.6,1 2.6,0.2 1.2,0.4 0.3,1.6 0.3,4.4 1.2,5.6 2.8,5.8 4,5 4,3.4 2.2,3.4"),
    "H": _g("0,0 0,6", "4,0 4,6", "0,3 4,3"),
    "I": _g("2,0 2,6", "0.6,0 3.4,0", "0.6,6 3.4,6"),
    "J": _g("3.6,0 3.6,4.6 2.6,5.8 1,5.8 0.2,4.8"),
    "K": _g("0,0 0,6", "3.8,0 0,3.2", "1.1,2.5 3.8,6"),
    "L": _g("0,0 0,6 3.6,6"),
    "M": _g("0,6 0,0 2,3 4,0 4,6"),
    "N": _g("0,6 0,0 4,6 4,0"),
    "O": _g("2,0 3.2,0.5 4,2 4,4 3.2,5.5 2,6 0.8,5.5 0,4 0,2 0.8,0.5 2,0"),
    "P": _g("0,6 0,0 2.8,0 3.8,1.2 3.8,2.4 2.8,3.4 0,3.4"),
    "Q": _g("2,0 3.2,0.5 4,2 4,4 3.2,5.5 2,6 0.8,5.5 0,4 0,2 0.8,0.5 2,0", "2.6,4.2 4.2,6.2"),
    "R": _g("0,6 0,0 2.8,0 3.8,1.2 3.8,2.4 2.8,3.4 0,3.4", "2.2,3.4 3.9,6"),
    "S": _g("3.6,1 2.6,0.2 1,0.4 0.3,1.4 0.8,2.6 3.2,3.4 3.7,4.6 2.8,5.8 1,5.8 0.2,5"),
    "T": _g("0,0 4,0", "2,0 2,6"),
    "U": _g("0,0 0,4.4 1,5.8 3,5.8 4,4.4 4,0"),
    "V": _g("0,0 2,6 4,0"),
    "W": _g("0,0 1,6 2,2.6 3,6 4,0"),
    "X": _g("0,0 4,6", "4,0 0,6"),
    "Y": _g("0,0 2,2.8 4,0", "2,2.8 2,6"),
    "Z": _g("0,0 4,0 0,6 4,6"),
    "a": _g("3.4,2.6 2.2,2 0.8,2.4 0.2,3.6 0.2,4.8 0.8,5.8 2.2,6 3.4,5.4", "3.4,2 3.4,6"),
    "b": _g("0.4,0 0.4,6", "0.4,3 1.6,2.1 3,2.3 3.7,3.4 3.7,4.8 3,5.8 1.6,6 0.4,5.2"),
    "c": _g("3.4,2.8 2.4,2.1 1,2.3 0.2,3.4 0.2,4.8 1,5.8 2.4,5.9 3.4,5.2"),
    "d": _g("3.4,0 3.4,6", "3.4,3 2.2,2.1 0.8,2.3 0.1,3.4 0.1,4.8 0.8,5.8 2.2,6 3.4,5.2"),
    "e": _g("0.2,4 3.6,4 3.4,2.8 2.4,2.1 1,2.3 0.2,3.4 0.2,4.8 1,5.8 2.4,5.9 3.4,5.2"),
    "f": _g("3.2,0.4 2.2,0 1.4,0.8 1.4,6", "0.4,2.6 2.8,2.6"),
    "g": _g("3.4,2.6 2.2,2 0.8,2.4 0.2,3.6 0.2,4.8 0.8,5.8 2.2,6 3.4,5.4", "3.4,2 3.4,6.6 2.8,7.4 1.4,7.5 0.4,6.9"),
    "h": _g("0.4,0 0.4,6", "0.4,3.2 1.8,2.1 3.1,2.4 3.6,3.6 3.6,6"),
    "i": _g("1,2.2 1,6", "1,0.8 1,1"),
    "j": _g("2.4,2.2 2.4,6.6 1.8,7.4 0.6,7.4 0.1,6.8", "2.4,0.8 2.4,1"),
    "k": _g("0.4,0 0.4,6", "3.4,2.2 0.6,4.2", "1.4,3.6 3.4,6"),
    "l": _g("1,0 1,6"),
    "m": _g("0.2,6 0.2,2.2", "0.2,3.2 1.4,2.1 2.5,2.4 2.7,3.4 2.7,6", "2.7,3.2 3.9,2.2 4.9,2.5 5.1,3.6 5.1,6"),
    "n": _g("0.2,6 0.2,2.2", "0.2,3.2 1.7,2.1 3.1,2.4 3.6,3.6 3.6,6"),
    "o": _g("1.9,2 3,2.4 3.6,3.6 3.6,4.6 3,5.7 1.9,6 0.8,5.7 0.2,4.6 0.2,3.6 0.8,2.4 1.9,2"),
    "p": _g("0.4,2.2 0.4,7.4", "0.4,3 1.7,2.1 3,2.3 3.7,3.4 3.7,4.7 3,5.8 1.7,6 0.4,5.2"),
    "q": _g("3.4,2.2 3.4,7.4", "3.4,3 2.2,2.1 0.8,2.3 0.1,3.4 0.1,4.7 0.8,5.8 2.2,6 3.4,5.2"),
    "r": _g("0.3,6 0.3,2.2", "0.3,3.2 1.6,2.2 2.8,2.2 3.5,2.8"),
    "s": _g("3.3,2.7 2.4,2.1 1.1,2.2 0.4,3 0.8,3.9 3,4.5 3.5,5.1 2.7,5.9 1.2,5.9 0.3,5.3"),
    "t": _g("1.8,0.6 1.8,5.2 2.4,6 3.4,5.9", "0.4,2.4 3.2,2.4"),
    "u": _g("0.2,2.2 0.2,4.8 0.9,5.8 2.2,5.9 3.4,5.2", "3.4,2.2 3.4,6"),
    "v": _g("0,2.2 1.9,6 3.8,2.2"),
    "w": _g("0,2.2 0.9,6 1.9,3.2 2.9,6 3.8,2.2"),
    "x": _g("0.2,2.2 3.6,6", "3.6,2.2 0.2,6"),
    "y": _g("0.1,2.2 1.9,5.2 3.7,2.2", "1.9,5.2 1.4,7 0.4,7.5"),
    "z": _g("0.2,2.2 3.6,2.2 0.2,6 3.6,6"),
    "0": _g("2,0 3.2,0.5 3.8,2 3.8,4 3.2,5.5 2,6 0.8,5.5 0.2,4 0.2,2 0.8,0.5 2,0", "1,5 3,1"),
    "1": _g("1,1.4 2.4,0 2.4,6", "0.8,6 3.6,6"),
    "2": _g("0.4,1.2 1.2,0.2 2.8,0.2 3.6,1.2 3.4,2.6 0.2,6 3.8,6"),
    "3": _g("0.4,0.8 1.4,0.1 2.8,0.3 3.5,1.4 2.8,2.8 1.4,3", "1.4,3 2.9,3.1 3.6,4.2 3.1,5.5 1.6,6 0.4,5.4"),
    "4": _g("2.8,6 2.8,0 0.2,4.4 4,4.4"),
    "5": _g("3.6,0 0.6,0 0.4,2.6 1.6,2.2 3,2.6 3.6,3.8 3.2,5.4 1.8,6 0.4,5.5"),
    "6": _g("3.4,0.8 2.2,0.1 1,1 0.3,2.8 0.3,4.6 1,5.8 2.4,5.9 3.5,5 3.5,3.8 2.6,2.9 1.2,3 0.3,3.8"),
    "7": _g("0.2,0 3.8,0 1.8,6"),
    "8": _g("2,3 1,2.6 0.7,1.4 1.3,0.3 2.7,0.3 3.3,1.4 3,2.6 2,3", "2,3 3.1,3.5 3.5,4.8 2.8,5.8 1.2,5.8 0.5,4.8 0.9,3.5 2,3"),
    "9": _g("0.6,5.2 1.8,5.9 3,5 3.7,3.2 3.7,1.4 3,0.2 1.6,0.1 0.5,1 0.5,2.2 1.4,3.1 2.8,3 3.7,2.2"),
    ".": _g("1,5.7 1,6"),
    ",": _g("1,5.6 0.7,6.6"),
    ":": _g("1,2.4 1,2.7", "1,5.4 1,5.7"),
    ";": _g("1,2.4 1,2.7", "1,5.3 0.7,6.5"),
    "'": _g("1,0 0.8,1.4"),
    '"': _g("0.6,0 0.4,1.4", "1.8,0 1.6,1.4"),
    "!": _g("1,0 1,4", "1,5.7 1,6"),
    "?": _g("0.4,1 1.2,0.2 2.8,0.2 3.6,1.2 3.2,2.4 2,3.2 2,4.2", "2,5.7 2,6"),
    "-": _g("0.2,3 3.2,3"),
    "/": _g("3.4,0 0.4,6"),
    "(": _g("2.6,0 1.4,1.4 1.2,3 1.4,4.6 2.6,6"),
    ")": _g("0.8,0 2,1.4 2.2,3 2,4.6 0.8,6"),
    "&": _g("3.6,5.8 1.2,3.4 0.4,2.2 0.9,0.6 2.2,0.3 2.9,1.2 2.2,2.4 0.6,4.2 0.4,5.4 1.4,6 2.8,5.2 3.9,6"),
    "%": _g("0.4,1.2 1.2,0.4 2,1 1.4,2 0.6,1.8 0.4,1.2", "3.6,0 0.4,6", "2,5 2.8,4.2 3.6,4.8 3,5.8 2.2,5.6 2,5"),
    "$": _g("3.4,1 2.4,0.2 1.1,0.4 0.5,1.4 1,2.6 3.1,3.4 3.6,4.6 2.7,5.8 1.1,5.8 0.3,5", "2,0 2,6"),
    "+": _g("2,1 2,5", "0,3 4,3"),
    "=": _g("0.2,2.2 3.6,2.2", "0.2,3.8 3.6,3.8"),
    "*": _g("2,0.6 2,5.4", "0.5,1.6 3.5,4.4", "3.5,1.6 0.5,4.4"),
    "·": _g("1,3 1,3.3"),
    "—": _g("0,3 4,3"),
    "–": _g("0.4,3 3.2,3"),
    "×": _g("0.4,1.6 3.4,4.6", "3.4,1.6 0.4,4.6"),
}
WIDTHS = {" ": 2.4, "i": 2.0, "j": 2.8, "l": 2.0, ".": 2.0, ",": 2.0, ":": 2.0,
          ";": 2.0, "'": 1.8, "!": 2.0, "·": 2.0, "m": 5.6, "I": 4.0, "(": 3.2, ")": 3.2}


def text_width(s, size, tracking=0.0):
    scale = size / 6.0
    w = 0.0
    for ch in s:
        w += (WIDTHS.get(ch, 4.2) + 1.1 + tracking) * scale
    return w - 1.1 * scale if s else 0.0


def draw_text(cv, x, y, s, size, color, weight=0.17, tracking=0.0, align="left"):
    """y is the top of the cap-height box."""
    scale = size / 6.0
    lw = max(1.0, size * weight) * SS
    total = text_width(s, size, tracking)
    if align == "center":
        x -= total / 2
    elif align == "right":
        x -= total
    cx = x
    for ch in s:
        glyph = GLYPHS.get(ch)
        if glyph:
            for stroke in glyph:
                pts = [((cx + gx * scale) * SS, (y + gy * scale) * SS) for gx, gy in stroke]
                if len(pts) == 1:
                    cv.stamp(pts[0][0], pts[0][1], lw / 2, color)
                else:
                    cv.polyline(pts, color, lw)
        cx += (WIDTHS.get(ch, 4.2) + 1.1 + tracking) * scale
    return total


def wrap(s, size, max_w, tracking=0.0):
    words = s.split()
    lines, cur = [], ""
    for wd in words:
        trial = (cur + " " + wd).strip()
        if text_width(trial, size, tracking) <= max_w or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = wd
    if cur:
        lines.append(cur)
    return lines


def draw_wrapped(cv, x, y, s, size, color, max_w, line_h=None, weight=0.17, max_lines=None):
    line_h = line_h or size * 1.32
    lines = wrap(s, size, max_w)
    if max_lines:
        lines = lines[:max_lines]
    for i, ln in enumerate(lines):
        draw_text(cv, x, y + i * line_h, ln, size, color, weight)
    return y + len(lines) * line_h


# scaled primitive helpers (coordinates in final 1024 space)
def R(cv, x, y, w, h, c):
    cv.rect(x * SS, y * SS, w * SS, h * SS, c)


def LN(cv, x0, y0, x1, y1, c, width=1.0):
    cv.line(x0 * SS, y0 * SS, x1 * SS, y1 * SS, c, width * SS)


def PL(cv, pts, c, width=1.0, close=False):
    cv.polyline([(x * SS, y * SS) for x, y in pts], c, width * SS, close)


def PG(cv, pts, c):
    cv.polygon([(x * SS, y * SS) for x, y in pts], c)


def CI(cv, cx, cy, r, c, width=None):
    cv.circle(cx * SS, cy * SS, r * SS, c, None if width is None else width * SS)


def frame(cv, x, y, w, h, c=INK, width=1.2):
    PL(cv, [(x, y), (x + w, y), (x + w, y + h), (x, y + h)], c, width, close=True)


# ---------------------------------------------------------------- scenes
def scene_base(cv, x, y, w, h, sky=SKY, ground=SAND):
    R(cv, x, y, w, h, sky)
    R(cv, x, y + h * 0.72, w, h * 0.28, ground)
    CI(cv, x + w * 0.84, y + h * 0.2, min(w, h) * 0.09, (246, 205, 92))


def buildings(cv, x, y, w, h, c=(90, 104, 128), lit=(250, 220, 140)):
    specs = [(0.04, 0.34, 0.16), (0.22, 0.5, 0.15), (0.4, 0.28, 0.17), (0.6, 0.56, 0.16), (0.79, 0.4, 0.17)]
    for fx, fh, fw in specs:
        bx, bw = x + fx * w, fw * w
        by = y + h * 0.72 - fh * h
        R(cv, bx, by, bw, fh * h, c)
        for r in range(3):
            for col in range(2):
                R(cv, bx + bw * (0.18 + col * 0.42), by + fh * h * (0.14 + r * 0.28), bw * 0.2, fh * h * 0.13, lit)


def burst(cv, cx, cy, r, c=(240, 160, 60)):
    pts = []
    for i in range(16):
        ang = math.pi * i / 8
        rr = r if i % 2 == 0 else r * 0.45
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    PG(cv, pts, c)
    CI(cv, cx, cy, r * 0.3, (250, 220, 120))


def draw_scene(cv, kind, x, y, w, h, accent):
    scene_base(cv, x, y, w, h)
    gy = y + h * 0.72
    if kind == "strike":
        buildings(cv, x, y, w, h)
        burst(cv, x + w * 0.62, y + h * 0.3, min(w, h) * 0.2)
        PL(cv, [(x + w * 0.1, y + h * 0.1), (x + w * 0.5, y + h * 0.24)], INK, 1.6)
    elif kind == "drone":
        buildings(cv, x, y, w, h, (110, 96, 84))
        dx, dy = x + w * 0.5, y + h * 0.3
        R(cv, dx - w * 0.13, dy - h * 0.05, w * 0.26, h * 0.1, INK)
        for sx, sy in [(-0.2, -0.12), (0.2, -0.12), (-0.2, 0.1), (0.2, 0.1)]:
            CI(cv, dx + sx * w, dy + sy * h, min(w, h) * 0.07, accent, 1.4)
            LN(cv, dx, dy, dx + sx * w, dy + sy * h, INK, 1.4)
        burst(cv, x + w * 0.78, gy - h * 0.08, min(w, h) * 0.13, (220, 120, 70))
    elif kind == "virus":
        R(cv, x, y, w, h, (214, 232, 214))
        cx, cy, r = x + w * 0.42, y + h * 0.46, min(w, h) * 0.24
        for i in range(12):
            ang = math.pi * i / 6
            LN(cv, cx + r * 0.8 * math.cos(ang), cy + r * 0.8 * math.sin(ang),
               cx + r * 1.35 * math.cos(ang), cy + r * 1.35 * math.sin(ang), GREEN, 2.2)
            CI(cv, cx + r * 1.4 * math.cos(ang), cy + r * 1.4 * math.sin(ang), r * 0.12, GREEN)
        CI(cv, cx, cy, r, (120, 190, 120))
        for fx, fy in [(0.3, 0.4), (0.55, 0.55), (0.42, 0.68)]:
            CI(cv, x + fx * w, y + fy * h, r * 0.13, (60, 130, 70))
        R(cv, x + w * 0.78, y + h * 0.3, w * 0.07, h * 0.34, RED)
        R(cv, x + w * 0.68, y + h * 0.42, w * 0.27, h * 0.1, RED)
    elif kind == "storm":
        R(cv, x, y, w, h, (178, 200, 222))
        for fx, fy, fr in [(0.3, 0.3, 0.2), (0.48, 0.24, 0.24), (0.66, 0.3, 0.2)]:
            CI(cv, x + fx * w, y + fy * h, min(w, h) * fr, (240, 244, 248))
        R(cv, x + w * 0.14, y + h * 0.3, w * 0.68, h * 0.14, (240, 244, 248))
        for i in range(7):
            rx = x + w * (0.16 + i * 0.11)
            LN(cv, rx, y + h * 0.5, rx - w * 0.04, y + h * 0.66, (52, 96, 168), 2.0)
        bx, by = x + w * 0.8, y + h * 0.52
        CI(cv, bx, by, min(w, h) * 0.13, RED)
        PL(cv, [(bx - w * 0.05, by + h * 0.1), (bx, gy), (bx + w * 0.05, by + h * 0.1)], INK, 1.2)
        PG(cv, [(x, h + y), (x + w * 0.3, gy + h * 0.1), (x + w * 0.55, h + y), (x + w * 0.8, gy + h * 0.08), (x + w, h + y)], (120, 170, 210))
    elif kind == "fire":
        buildings(cv, x, y, w, h, (120, 110, 100))
        tx, ty = x + w * 0.3, gy - h * 0.2
        R(cv, tx, ty, w * 0.42, h * 0.16, (200, 200, 205))
        R(cv, tx + w * 0.42, ty + h * 0.03, w * 0.13, h * 0.13, (70, 90, 120))
        CI(cv, tx + w * 0.1, gy - h * 0.02, min(w, h) * 0.06, INK)
        CI(cv, tx + w * 0.46, gy - h * 0.02, min(w, h) * 0.06, INK)
        for fx, fh in [(0.36, 0.34), (0.48, 0.44), (0.6, 0.3)]:
            PG(cv, [(x + fx * w, ty), (x + (fx + 0.05) * w, ty - fh * h), (x + (fx + 0.1) * w, ty)], (232, 120, 40))
        burst(cv, x + w * 0.5, ty - h * 0.2, min(w, h) * 0.12, (246, 180, 70))
    elif kind == "ballot":
        bx, by = x + w * 0.3, y + h * 0.42
        R(cv, bx, by, w * 0.4, h * 0.34, (240, 238, 230))
        frame(cv, bx, by, w * 0.4, h * 0.34, INK, 1.4)
        R(cv, bx + w * 0.08, by + h * 0.06, w * 0.24, h * 0.05, INK)
        PL(cv, [(bx + w * 0.1, by + h * 0.2), (bx + w * 0.17, by + h * 0.27), (bx + w * 0.3, by + h * 0.12)], accent, 2.4)
        PG(cv, [(x + w * 0.44, y + h * 0.16), (x + w * 0.58, y + h * 0.16), (x + w * 0.54, y + h * 0.42), (x + w * 0.47, y + h * 0.42)], (255, 255, 255))
        LN(cv, x + w * 0.82, y + h * 0.14, x + w * 0.82, gy, INK, 1.6)
        PG(cv, [(x + w * 0.82, y + h * 0.14), (x + w * 0.97, y + h * 0.2), (x + w * 0.82, y + h * 0.27)], accent)
    elif kind == "gavel":
        R(cv, x, y, w, h, (226, 216, 196))
        cx, cy = x + w * 0.5, y + h * 0.42
        LN(cv, cx, y + h * 0.16, cx, cy, INK, 2.0)
        LN(cv, cx - w * 0.3, y + h * 0.2, cx + w * 0.3, y + h * 0.2, INK, 2.0)
        for sx in (-0.3, 0.3):
            PL(cv, [(cx + sx * w, y + h * 0.2), (cx + (sx - 0.08) * w, cy), (cx + (sx + 0.08) * w, cy)], INK, 1.2, close=True)
            PL(cv, [(cx + (sx - 0.1) * w, cy), (cx + (sx + 0.1) * w, cy)], accent, 2.2)
        R(cv, x + w * 0.34, gy - h * 0.06, w * 0.32, h * 0.06, (120, 84, 48))
        LN(cv, x + w * 0.62, gy - h * 0.06, x + w * 0.78, gy - h * 0.2, (120, 84, 48), 3.0)
        R(cv, x + w * 0.72, gy - h * 0.27, w * 0.14, h * 0.08, (150, 104, 58))
    elif kind == "cyber":
        R(cv, x, y, w, h, (34, 44, 66))
        cx, cy = x + w * 0.5, y + h * 0.48
        PG(cv, [(cx - w * 0.2, cy - h * 0.3), (cx + w * 0.2, cy - h * 0.3), (cx + w * 0.2, cy + h * 0.05),
                (cx, cy + h * 0.32), (cx - w * 0.2, cy + h * 0.05)], (70, 140, 200))
        PL(cv, [(cx - w * 0.09, cy), (cx - w * 0.02, cy + h * 0.09), (cx + w * 0.11, cy - h * 0.12)], (255, 255, 255), 2.6)
        for fx, fy in [(0.14, 0.2), (0.86, 0.24), (0.18, 0.78), (0.84, 0.8)]:
            CI(cv, x + fx * w, y + fy * h, 2.2, (140, 200, 240))
            LN(cv, x + fx * w, y + fy * h, cx, cy, (90, 140, 190), 1.0)
    elif kind == "train":
        R(cv, x, y, w, h, (206, 220, 232))
        tx, ty = x + w * 0.14, y + h * 0.34
        R(cv, tx, ty, w * 0.62, h * 0.3, (60, 110, 170))
        PG(cv, [(tx + w * 0.62, ty), (tx + w * 0.78, ty + h * 0.14), (tx + w * 0.78, ty + h * 0.3), (tx + w * 0.62, ty + h * 0.3)], (44, 84, 134))
        for i in range(4):
            R(cv, tx + w * (0.05 + i * 0.14), ty + h * 0.07, w * 0.09, h * 0.1, (220, 238, 250))
        LN(cv, x, gy + h * 0.06, x + w, gy + h * 0.06, INK, 2.0)
        for i in range(8):
            LN(cv, x + w * (0.06 + i * 0.12), gy + h * 0.02, x + w * (0.06 + i * 0.12), gy + h * 0.1, (120, 90, 60), 1.6)
    elif kind == "chart":
        R(cv, x, y, w, h, (246, 244, 238))
        LN(cv, x + w * 0.14, y + h * 0.12, x + w * 0.14, gy, INK, 1.6)
        LN(cv, x + w * 0.14, gy, x + w * 0.9, gy, INK, 1.6)
        pts = [(x + w * 0.18, gy - h * 0.1), (x + w * 0.36, gy - h * 0.2), (x + w * 0.52, gy - h * 0.16),
               (x + w * 0.68, gy - h * 0.34), (x + w * 0.84, gy - h * 0.46)]
        PL(cv, pts, accent, 2.6)
        for px_, py_ in pts:
            CI(cv, px_, py_, 2.4, accent)
        PL(cv, [(x + w * 0.84, gy - h * 0.46), (x + w * 0.76, gy - h * 0.44), (x + w * 0.84, gy - h * 0.46), (x + w * 0.82, gy - h * 0.36)], accent, 2.2)
    elif kind == "satellite":
        R(cv, x, y, w, h, (26, 34, 58))
        for fx, fy in [(0.12, 0.18), (0.3, 0.7), (0.88, 0.16), (0.7, 0.82), (0.5, 0.12)]:
            CI(cv, x + fx * w, y + fy * h, 1.6, (230, 238, 250))
        cx, cy = x + w * 0.5, y + h * 0.46
        R(cv, cx - w * 0.07, cy - h * 0.09, w * 0.14, h * 0.18, (200, 208, 220))
        R(cv, cx - w * 0.34, cy - h * 0.06, w * 0.24, h * 0.12, (70, 120, 200))
        R(cv, cx + w * 0.1, cy - h * 0.06, w * 0.24, h * 0.12, (70, 120, 200))
        CI(cv, cx, cy + h * 0.2, min(w, h) * 0.16, (90, 150, 210), 2.0)
        PL(cv, [(cx - w * 0.2, cy + h * 0.34), (cx + w * 0.2, cy + h * 0.34)], (140, 190, 230), 1.4)
    elif kind == "bank":
        R(cv, x, y, w, h, (238, 230, 210))
        PG(cv, [(x + w * 0.12, y + h * 0.3), (x + w * 0.5, y + h * 0.12), (x + w * 0.88, y + h * 0.3)], (150, 120, 70))
        R(cv, x + w * 0.12, y + h * 0.3, w * 0.76, h * 0.05, (150, 120, 70))
        for i in range(5):
            R(cv, x + w * (0.18 + i * 0.15), y + h * 0.38, w * 0.07, h * 0.3, (200, 180, 140))
        R(cv, x + w * 0.1, gy - h * 0.04, w * 0.8, h * 0.05, (150, 120, 70))
        CI(cv, x + w * 0.5, y + h * 0.22, min(w, h) * 0.05, (250, 240, 210))
    elif kind == "datacenter":
        R(cv, x, y, w, h, (210, 226, 238))
        for i in range(3):
            bx = x + w * (0.14 + i * 0.26)
            R(cv, bx, y + h * 0.2, w * 0.2, h * 0.52, (70, 90, 120))
            for r in range(4):
                CI(cv, bx + w * 0.05, y + h * (0.3 + r * 0.1), 1.8, (120, 230, 160))
                R(cv, bx + w * 0.09, y + h * (0.29 + r * 0.1), w * 0.08, h * 0.02, (160, 190, 220))
        LN(cv, x + w * 0.5, y + h * 0.2, x + w * 0.5, y + h * 0.08, INK, 1.6)
        PL(cv, [(x + w * 0.4, y + h * 0.12), (x + w * 0.6, y + h * 0.12)], accent, 2.0)
    elif kind == "cricket":
        R(cv, x, y, w, h, (170, 215, 170))
        R(cv, x + w * 0.42, y + h * 0.2, w * 0.16, h * 0.56, (232, 220, 180))
        for i in range(3):
            LN(cv, x + w * (0.46 + i * 0.04), y + h * 0.3, x + w * (0.46 + i * 0.04), y + h * 0.42, (250, 240, 200), 2.0)
        CI(cv, x + w * 0.3, y + h * 0.44, min(w, h) * 0.07, RED)
        LN(cv, x + w * 0.66, y + h * 0.3, x + w * 0.76, y + h * 0.58, (160, 110, 60), 3.2)
        CI(cv, x + w * 0.64, y + h * 0.28, min(w, h) * 0.05, (240, 220, 190))
    else:
        buildings(cv, x, y, w, h)
    frame(cv, x, y, w, h, INK, 1.1)


# ---------------------------------------------------------------- world map
# Simplified continent outlines in unit space (x: -180..180 lon, y: lat flipped).
CONTINENTS = [
    # North America
    [(0.03, 0.30), (0.07, 0.20), (0.13, 0.14), (0.20, 0.12), (0.25, 0.16), (0.27, 0.22), (0.25, 0.28),
     (0.27, 0.33), (0.24, 0.38), (0.22, 0.42), (0.19, 0.40), (0.17, 0.45), (0.15, 0.42), (0.12, 0.40),
     (0.09, 0.36), (0.05, 0.34)],
    # South America
    [(0.20, 0.48), (0.26, 0.46), (0.31, 0.52), (0.30, 0.60), (0.27, 0.72), (0.25, 0.82), (0.23, 0.80),
     (0.22, 0.66), (0.20, 0.56)],
    # Europe
    [(0.44, 0.24), (0.46, 0.17), (0.50, 0.14), (0.55, 0.15), (0.58, 0.20), (0.57, 0.26), (0.53, 0.30),
     (0.50, 0.29), (0.48, 0.33), (0.46, 0.30), (0.44, 0.28)],
    # Africa
    [(0.46, 0.36), (0.52, 0.34), (0.58, 0.36), (0.61, 0.42), (0.59, 0.52), (0.56, 0.64), (0.53, 0.72),
     (0.50, 0.70), (0.48, 0.58), (0.45, 0.46)],
    # Asia
    [(0.58, 0.16), (0.68, 0.10), (0.80, 0.10), (0.90, 0.16), (0.92, 0.24), (0.86, 0.30), (0.84, 0.38),
     (0.80, 0.44), (0.77, 0.38), (0.74, 0.46), (0.71, 0.40), (0.68, 0.44), (0.66, 0.36), (0.62, 0.30),
     (0.59, 0.24)],
    # SE Asia / Indonesia hint
    [(0.76, 0.50), (0.82, 0.50), (0.84, 0.55), (0.78, 0.56), (0.75, 0.53)],
    # Australia / NZ
    [(0.80, 0.60), (0.88, 0.58), (0.92, 0.64), (0.90, 0.72), (0.83, 0.73), (0.79, 0.67)],
    [(0.93, 0.78), (0.96, 0.80), (0.94, 0.85), (0.92, 0.82)],
]


def draw_map(cv, x, y, w, h, pins):
    R(cv, x, y, w, h, (214, 230, 240))
    for frac in (0.25, 0.5, 0.75):
        LN(cv, x + w * frac, y, x + w * frac, y + h, (190, 210, 226), 0.7)
        LN(cv, x, y + h * frac, x + w, y + h * frac, (190, 210, 226), 0.7)
    for cont in CONTINENTS:
        pts = [(x + px * w, y + py * h) for px, py in cont]
        PG(cv, pts, (196, 214, 176))
        PL(cv, pts, (120, 150, 110), 0.9, close=True)
    for num, fx, fy in pins:
        px, py = x + fx * w, y + fy * h
        CI(cv, px, py, 8.5, RED)
        CI(cv, px, py, 8.5, (255, 255, 255), 1.2)
        draw_text(cv, px, py - 5.5, str(num), 10, (255, 255, 255), 0.22, align="center")
    frame(cv, x, y, w, h, INK, 1.2)


# ---------------------------------------------------------------- content
# (region, source, badge, headline, sub, number, scene, pin x, pin y)
LEADS = [
    ("MID EAST", "AP", "REPORTED", "Strikes kill 10 in Gaza, 2 in Kuwait",
     "Health officials report 10 dead in Gaza; Italy says 2 technicians died in a drone attack in Kuwait.",
     "10 + 2 dead", "strike", 0.596, 0.33),
    ("AFRICA", "AP", "CONFIRMED", "Congo Ebola cases pass 12,000",
     "Thursday government data tops 12,000 confirmed cases; fighting forces evacuations.",
     "12,000 cases", "virus", 0.53, 0.52),
    ("N AMERICA", "AP", "CONFIRMED", "Thanksgiving storms halt the parade",
     "Floods and wind cut power to 900,000+; the Macy's parade is postponed a first time.",
     "900,000 outages", "storm", 0.225, 0.26),
]

CARDS = [
    ("AFRICA", "AP/AFP", "CONFIRMED", "Cairo toll final: 31 dead",
     "31 dead, 26 hurt; driver held.", "31 dead", "fire", 0.56, 0.38),
    ("AFRICA", "REUTERS", "CONFIRMED", "Guinea-Bissau vote delayed",
     "Junta delays vote to Nov 2028.", "Nov 2028", "ballot", 0.46, 0.44),
    ("AFRICA", "REUTERS", "CONFIRMED", "Cult leader guilty again",
     "Kenya's Mackenzie jailed 200 years.", "200 years", "gavel", 0.57, 0.54),
    ("EUROPE", "REUTERS", "CONFIRMED", "Serbia sets Dec 27 election",
     "After October student poll win.", "Dec 27", "ballot", 0.546, 0.25),
    ("EUROPE", "REUTERS", "CONFIRMED", "5 Swiss attacks used AI agents",
     "Bern: firms, infrastructure targeted.", "5 attacks", "cyber", 0.499, 0.235),
    ("EUROPE", "AP", "CONFIRMED", "Guilty over 14 train victims",
     "10 attacked on London-bound train.", "14 victims", "train", 0.466, 0.20),
    ("N AMERICA", "REUTERS", "CLAIM", "Trump wants GDP probe",
     "Calls figures fake; growth at 4.3%.", "4.3%", "chart", 0.185, 0.31),
    ("N AMERICA", "AP", "CONFIRMED", "SpaceX cleared: 1M satellites",
     "FCC okays orbital data-center fleet.", "1,000,000", "satellite", 0.14, 0.36),
    ("LATIN AM", "REUTERS", "REPORTED", "Venezuela seeks loans",
     "US, Qatar talks on $1.423B arrears.", "$1.423B", "bank", 0.24, 0.48),
    ("LATIN AM", "REUTERS", "CONFIRMED", "Brazil prices cool 0.22%",
     "IPCA-15 eases to 4.64% yearly.", "0.22%", "chart", 0.29, 0.60),
    ("ASIA", "REUTERS", "REPORTED", "JERA in data-center talks",
     "Nikkei: talks with Anthropic, Meta.", "2 US giants", "datacenter", 0.86, 0.30),
    ("OCEANIA", "REUTERS", "CONFIRMED", "India bowl first, 2nd Test",
     "Gill wins toss; Fri NZ = Thu UTC.", "2nd Test", "cricket", 0.94, 0.82),
]

# (region, source, badge, text with number embedded)
ALSO = [
    ("EUROPE", "AP", "CONFIRMED", "Spain's Hernandez de Cos picked as next ECB chief"),
    ("EUROPE", "AP", "CONFIRMED", "Depardieu to stand trial on rape, assault charges"),
    ("N AMERICA", "AP", "CONFIRMED", "FedEx jet overruns Miami runway; 1 runway stays open"),
    ("N AMERICA", "AP", "CONFIRMED", "Wright is 1st American to win World Cup biathlon"),
    ("N AMERICA", "AP", "CONFIRMED", "Devils' Dillon banned 4 games for hit to the head"),
    ("N AMERICA", "AP", "REPORTED", "Gausman to Tigers: 1 year, $25M, AP source says"),
    ("N AMERICA", "AP", "CONFIRMED", "LeBron's 1st triple-double for 76ers beats Heat"),
    ("N AMERICA", "AP", "CONFIRMED", "Rams top Packers 26-13, a 5th straight win"),
    ("MID EAST", "AP", "REPORTED", "Activist Mahmoudian arrested in Tehran"),
    ("ASIA", "AP", "REPORTED", "China, Japan hit back at new US tariff plans"),
    ("LATIN AM", "PRESS", "REPORTED", "Ecuador floods hit 22 polling sites; 10 moved"),
    ("ASIA", "PRESS", "REPORTED", "1 worker killed in Punjab rally coffee blast"),
    ("AFRICA", "REUTERS", "CONFIRMED", "South Africa lose 2 bowlers for Bangladesh tour"),
    ("N AMERICA", "REUTERS", "CONFIRMED", "IOC pioneer Anita DeFrantz dies at 74"),
    ("AFRICA", "PRESS", "REPORTED", "Nigeria probes AI fakes in 2027 voter register"),
]

DATE_CHECK = [
    "Cairo: Wed crash; Thu toll + detention counted.",
    "Tariffs: Wed plan; Thu reaction counted.",
    "Christchurch: Fri NZ = Thu UTC; kept.",
    "Excluded: ABC ruling (Wed), NZ result,",
    "Korea handover, CPTPP talks (all Fri).",
]

STATS = [("30", "stories tracked"), ("7", "regions"), ("12,000", "Ebola cases"), ("900K+", "US outages")]


def badge_chip(cv, x, y, badge, source, num=None):
    col = BADGE_COLORS[badge]
    bw = text_width(badge, 9.5) + 12
    R(cv, x, y, bw, 15, col)
    draw_text(cv, x + bw / 2, y + 2.6, badge, 9.5, (255, 255, 255), 0.2, align="center")
    tx = x + bw + 7
    draw_text(cv, tx, y + 2.6, source, 9.5, MUTED, 0.2)
    if num:
        draw_text(cv, tx + text_width(source, 9.5) + 8, y + 2.6, num, 9.5, INK, 0.22)


def number_bubble(cv, cx, cy, num, col):
    CI(cv, cx, cy, 11, col)
    draw_text(cv, cx, cy - 6, str(num), 11, (255, 255, 255), 0.22, align="center")


def lead_card(cv, x, y, w, h, idx, story):
    region, source, badge, head, sub, num, scene, px, py = story
    col = REGION_COLORS[region]
    R(cv, x, y, w, h, CARD_BG)
    R(cv, x, y, w, 5, col)
    frame(cv, x, y, w, h, RULE, 1.0)
    draw_scene(cv, scene, x + 10, y + 12, w - 20, 92, col)
    number_bubble(cv, x + 22, y + 24, idx, col)
    yy = draw_wrapped(cv, x + 12, y + 112, head, 18, INK, w - 24, 24, 0.2, max_lines=2)
    yy = draw_wrapped(cv, x + 12, yy + 4, sub, 11.5, (52, 56, 64), w - 24, 14, 0.16, max_lines=3)
    badge_chip(cv, x + 12, y + h - 24, badge, source, num)


def small_card(cv, x, y, w, h, idx, story):
    region, source, badge, head, sub, num, scene, px, py = story
    col = REGION_COLORS[region]
    R(cv, x, y, w, h, CARD_BG)
    R(cv, x, y, 5, h, col)
    frame(cv, x, y, w, h, RULE, 0.9)
    draw_scene(cv, scene, x + 11, y + 10, 74, h - 20, col)
    number_bubble(cv, x + 21, y + 20, idx, col)
    tx = x + 94
    yy = draw_wrapped(cv, tx, y + 8, head, 12.5, INK, w - 104, 15.5, 0.2, max_lines=2)
    yy = draw_wrapped(cv, tx, yy + 2, sub, 9.5, (52, 56, 64), w - 104, 12, 0.15, max_lines=2)
    badge_chip(cv, tx, y + h - 20, badge, source, None)


def render():
    cv = Canvas(W * SS, H * SS, PAPER)
    m = 24  # page margin

    # masthead
    draw_text(cv, W / 2, 16, "THE THURSDAY LEDGER", 40, NAVY, 0.24, tracking=0.35, align="center")
    LN(cv, m, 66, W - m, 66, GOLD, 2.2)
    draw_text(cv, m, 72, "THURSDAY 26 NOVEMBER 2026 · UTC EDITION", 12.5, MUTED, 0.18)
    draw_text(cv, W - m, 72, "30 STORIES · 7 REGIONS", 12.5, MUTED, 0.18, align="right")

    # region bar (equal segments, story count in label)
    regions = list(REGION_COLORS.items())
    counts = {"N AMERICA": 10, "LATIN AM": 3, "EUROPE": 5, "AFRICA": 6, "MID EAST": 2, "ASIA": 3, "OCEANIA": 1}
    bx = m
    seg = (W - 2 * m) / len(regions)
    for name, col in regions:
        R(cv, bx, 92, seg - 2, 20, col)
        draw_text(cv, bx + seg / 2 - 1, 97, name + " " + str(counts[name]), 10, (255, 255, 255), 0.2, align="center")
        bx += seg

    # lead cards
    ly, lh = 122, 232
    lw = (W - 2 * m - 16) / 3
    for i, story in enumerate(LEADS):
        lead_card(cv, m + i * (lw + 8), ly, lw, lh, i + 1, story)

    # stat strip
    sy = ly + lh + 10
    R(cv, m, sy, W - 2 * m, 40, NAVY)
    for i, (big, small) in enumerate(STATS):
        cx = m + (i + 0.5) * (W - 2 * m) / 4
        draw_text(cv, cx, sy + 6, big, 19, (246, 205, 92), 0.22, align="center")
        draw_text(cv, cx, sy + 27, small.upper(), 9, (220, 228, 240), 0.18, align="center")

    # small cards grid 4 x 3
    gy = sy + 50
    gw = (W - 2 * m - 24) / 4
    gh = 88
    for i, story in enumerate(CARDS):
        cx = m + (i % 4) * (gw + 8)
        cy = gy + (i // 4) * (gh + 8)
        small_card(cv, cx, cy, gw, gh, i + 4, story)

    # bottom band: map + date check (left) | also list in two columns (right)
    by = gy + 3 * (gh + 8) + 2
    bh = 272
    pins = [(i + 1, s[7], s[8]) for i, s in enumerate(LEADS + CARDS)]
    draw_text(cv, m, by, "WHERE IT HAPPENED — PINS MATCH CARDS", 11.5, NAVY, 0.2)
    draw_map(cv, m, by + 20, 372, 138, pins)

    dy0 = by + 166
    R(cv, m, dy0, 372, bh - 166, (250, 246, 232))
    frame(cv, m, dy0, 372, bh - 166, GOLD, 1.2)
    draw_text(cv, m + 10, dy0 + 7, "DATE CHECK", 12, (140, 100, 30), 0.22)
    dy = dy0 + 26
    for item in DATE_CHECK:
        dy = draw_wrapped(cv, m + 10, dy, item, 10, (70, 62, 40), 352, 13.5, 0.15)
        dy += 3

    ax = m + 386
    draw_text(cv, ax, by, "ALSO ON THURSDAY", 11.5, NAVY, 0.2)
    col_w = (W - m - ax - 12) / 2
    for i, (region, source, badge, text) in enumerate(ALSO):
        col = REGION_COLORS[region]
        num = 16 + i
        cx = ax + (i // 8) * (col_w + 12)
        cy = by + 18 + (i % 8) * 32.5
        draw_text(cv, cx, cy, str(num), 10, col, 0.22)
        draw_text(cv, cx + 20, cy, region + " · " + source + " · " + badge, 7.5, MUTED, 0.16)
        lines = wrap(text, 8.5, col_w - 20)
        draw_text(cv, cx + 20, cy + 10, lines[0], 8.5, INK, 0.15)
        if len(lines) > 1:
            draw_text(cv, cx + 20, cy + 21, lines[1], 8.5, INK, 0.15)

    # footer
    fy = by + bh + 8
    LN(cv, m, fy, W - m, fy, RULE, 1.2)
    fx = m
    for badge, meaning in [("CONFIRMED", "verified"), ("REPORTED", "named source"), ("CLAIM", "unproven")]:
        col = BADGE_COLORS[badge]
        R(cv, fx, fy + 8, 10, 10, col)
        label = badge + " = " + meaning
        draw_text(cv, fx + 15, fy + 8, label, 10, INK, 0.16)
        fx += 15 + text_width(label, 10) + 22
    draw_text(cv, W - m, fy + 8, "Sources: Reuters · AP · AFP", 10, MUTED, 0.16, align="right")
    draw_text(cv, W - m, fy + 22, "Rendered deterministically · stdlib Python", 9, MUTED, 0.14, align="right")

    return cv.downsample(SS)


def main():
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "./output"
    os.makedirs(out_dir, exist_ok=True)
    img = render()
    path = os.path.join(out_dir, "news-image-20261126.png")
    write_png(img, path)
    print(path)


if __name__ == "__main__":
    main()
