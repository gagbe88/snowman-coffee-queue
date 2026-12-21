#!/usr/bin/env python3
"""make.fun entry: a snowman waiting in line for hot coffee.

Contest: u-gemsen-one-image-a-snowman-waiting-in-line-for-hot-f65a6588
Standard library only. The scene is drawn with a small raster library, rendered
at 2x and downsampled for antialiasing, then encoded as one 1024x1024 PNG with
zlib and struct.
"""

import math
import os
import struct
import sys
import zlib
from pathlib import Path

SIZE = 1024
SS = 2
MAX_BYTES = 1024 * 1024


def rgb(value):
    return (int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


def mix(a, b, t):
    return (
        int(a[0] + (b[0] - a[0]) * t),
        int(a[1] + (b[1] - a[1]) * t),
        int(a[2] + (b[2] - a[2]) * t),
    )


class Canvas:
    def __init__(self, w, h, color):
        self.w = w
        self.h = h
        self.buf = bytearray(bytes(color) * (w * h))

    def span(self, y, x0, x1, color):
        if y < 0 or y >= self.h:
            return
        x0 = 0 if x0 < 0 else int(x0)
        x1 = self.w if x1 > self.w else int(x1)
        if x1 <= x0:
            return
        o = (y * self.w + x0) * 3
        self.buf[o:o + (x1 - x0) * 3] = bytes(color) * (x1 - x0)

    def rect(self, x0, y0, x1, y1, color):
        if y1 < y0:
            y0, y1 = y1, y0
        y0 = max(0, int(y0))
        y1 = min(self.h, int(y1))
        for y in range(y0, y1):
            self.span(y, x0, x1, color)

    def poly(self, pts, color):
        n = len(pts)
        if n < 3:
            return
        ys = [p[1] for p in pts]
        y0 = max(0, int(math.floor(min(ys))))
        y1 = min(self.h - 1, int(math.ceil(max(ys))))
        for y in range(y0, y1 + 1):
            yc = y + 0.5
            xs = []
            j = n - 1
            for i in range(n):
                ax, ay = pts[j]
                bx, by = pts[i]
                if (ay <= yc < by) or (by <= yc < ay):
                    xs.append(ax + (yc - ay) * (bx - ax) / (by - ay))
                j = i
            xs.sort()
            for k in range(0, len(xs) - 1, 2):
                self.span(y, xs[k], xs[k + 1], color)

    def ellipse(self, cx, cy, rx, ry, color, steps=None):
        if steps is None:
            steps = max(20, min(150, int(2 * math.pi * max(rx, ry) / 12) + 20))
        pts = [
            (cx + math.cos(2 * math.pi * i / steps) * rx,
             cy + math.sin(2 * math.pi * i / steps) * ry)
            for i in range(steps)
        ]
        self.poly(pts, color)

    def circle(self, cx, cy, r, color):
        self.ellipse(cx, cy, r, r, color)

    def capsule(self, x1, y1, x2, y2, r, color):
        dx = x2 - x1
        dy = y2 - y1
        length = math.hypot(dx, dy)
        if length < 1e-6:
            self.circle(x1, y1, r, color)
            return
        nx = -dy / length * r
        ny = dx / length * r
        self.poly(
            [(x1 + nx, y1 + ny), (x2 + nx, y2 + ny), (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)],
            color,
        )
        self.circle(x1, y1, r, color)
        self.circle(x2, y2, r, color)

    def arc(self, cx, cy, r, thickness, a0, a1, color, steps=28):
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + math.cos(a) * r, cy + math.sin(a) * r)
            if prev is not None:
                self.capsule(prev[0], prev[1], p[0], p[1], thickness / 2, color)
            prev = p

    def rrect(self, x0, y0, x1, y1, r, color):
        self.rect(x0 + r, y0, x1 - r, y1, color)
        self.rect(x0, y0 + r, x1, y1 - r, color)
        for cx, cy in ((x0 + r, y0 + r), (x1 - r, y0 + r), (x0 + r, y1 - r), (x1 - r, y1 - r)):
            self.circle(cx, cy, r, color)

    def vgrad(self, x0, y0, x1, y1, top, bottom):
        y0 = max(0, int(y0))
        y1 = min(self.h, int(y1))
        span = max(1, y1 - y0)
        for y in range(y0, y1):
            self.span(y, x0, x1, mix(top, bottom, (y - y0) / span))

    def blend(self, x, y, color, a):
        i = (y * self.w + x) * 3
        b = self.buf
        b[i] += (color[0] - b[i]) * a >> 8
        b[i + 1] += (color[1] - b[i + 1]) * a >> 8
        b[i + 2] += (color[2] - b[i + 2]) * a >> 8

    def soft_ellipse(self, cx, cy, rx, ry, color, strength, power=2.0, inner=0.0):
        table = [0] * 513
        for k in range(513):
            d = math.sqrt(k / 512)
            f = 1.0 if d <= inner else ((1.0 - d) / (1.0 - inner)) ** power
            table[k] = int(strength * max(0.0, f))
        x0 = max(0, int(cx - rx))
        x1 = min(self.w, int(cx + rx) + 1)
        y0 = max(0, int(cy - ry))
        y1 = min(self.h, int(cy + ry) + 1)
        for y in range(y0, y1):
            dy = (y + 0.5 - cy) / ry
            dy2 = dy * dy
            if dy2 >= 1.0:
                continue
            for x in range(x0, x1):
                dx = (x + 0.5 - cx) / rx
                d2 = dx * dx + dy2
                if d2 >= 1.0:
                    continue
                a = table[int(d2 * 512)]
                if a:
                    self.blend(x, y, color, a)


def downsample(src, factor):
    w = src.w // factor
    h = src.h // factor
    out = bytearray(w * h * 3)
    buf = src.buf
    sw = src.w
    row_bytes = sw * 3
    n = factor * factor
    for y in range(h):
        base = y * factor * row_bytes
        o = y * w * 3
        for x in range(w):
            r = g = b = 0
            i = base + x * factor * 3
            for dy in range(factor):
                j = i + dy * row_bytes
                for _ in range(factor):
                    r += buf[j]
                    g += buf[j + 1]
                    b += buf[j + 2]
                    j += 3
            out[o] = r // n
            out[o + 1] = g // n
            out[o + 2] = b // n
            o += 3
    return w, h, out


def write_png(path, w, h, pixels):
    raw = bytearray()
    stride = w * 3
    for y in range(h):
        raw.append(0)
        raw += pixels[y * stride:(y + 1) * stride]

    def chunk(kind, data):
        return (
            struct.pack(">I", len(data))
            + kind
            + data
            + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
        )

    header = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + chunk(b"IEND", b"")
    )
    path.write_bytes(png)


# ---------------------------------------------------------------- palette
OUT = rgb("2B2338")
WALL_TOP = rgb("F9E5C3")
WALL_BOT = rgb("E2B78D")
WAINSCOT = rgb("C08A5E")
WAINSCOT_D = rgb("A9714A")
WOOD_D = rgb("63351F")
WOOD_M = rgb("8B4C2A")
WOOD_L = rgb("B47444")
FLOOR_T = rgb("8B5735")
FLOOR_B = rgb("4B2717")
NIGHT_T = rgb("0E1A33")
NIGHT_B = rgb("2E4569")
SNOW = rgb("FDFEFF")
SNOW_SH = rgb("CBDDEF")
SNOW_DP = rgb("A9C6E4")
ICE = rgb("BFE0FF")
CARROT = rgb("F2842B")
CARROT_D = rgb("C96517")
COAL = rgb("2C2634")
SCARF_R = rgb("D8402F")
SCARF_Y = rgb("F2C14E")
TWIG = rgb("6B4327")
CREAM = rgb("FFF6E6")
COFFEE = rgb("5A3320")
GOLD = rgb("F5C242")
GOLD_D = rgb("C99A21")
PINK = rgb("F09A96")
SKIN = rgb("F0BE9A")


def draw_wall(c):
    c.vgrad(0, 0, c.w, 1210, WALL_TOP, WALL_BOT)
    c.rect(0, 1180, c.w, 1530, WAINSCOT)
    for x in range(0, c.w, 190):
        c.rect(x, 1180, x + 8, 1530, WAINSCOT_D)
    c.rect(0, 1170, c.w, 1196, WOOD_L)
    c.rect(0, 1170, c.w, 1180, WOOD_D)
    c.soft_ellipse(1740, 960, 760, 640, rgb("FFCE85"), 74, power=2.2)
    c.soft_ellipse(900, 210, 340, 280, rgb("FFE7B8"), 60, power=2.0)


def draw_window(c):
    c.rrect(96, 256, 604, 1150, 22, OUT)
    c.rrect(108, 268, 592, 1138, 18, WOOD_M)
    c.rrect(136, 296, 564, 1108, 8, NIGHT_T)
    c.vgrad(140, 300, 560, 1104, NIGHT_T, NIGHT_B)

    c.poly([(140, 1030), (250, 890), (352, 1030)], rgb("1B2A48"))
    c.poly([(330, 1030), (470, 850), (560, 1030)], rgb("223254"))
    c.poly([(238, 906), (250, 890), (264, 906)], SNOW_SH)
    c.poly([(456, 868), (470, 850), (486, 868)], SNOW_SH)
    c.rect(140, 1030, 560, 1104, rgb("243758"))

    flakes = [
        (176, 350, 7), (238, 430, 5), (320, 372, 8), (410, 470, 6), (498, 356, 7),
        (206, 560, 6), (300, 520, 9), (392, 596, 5), (472, 520, 7), (150, 690, 6),
        (262, 660, 8), (356, 720, 6), (446, 664, 5), (530, 700, 7), (188, 806, 7),
        (286, 800, 5), (380, 850, 8), (470, 800, 6), (534, 856, 5), (160, 930, 5),
        (250, 950, 7), (330, 930, 6), (430, 940, 8), (520, 966, 6), (352, 470, 4),
        (204, 372, 4), (444, 396, 4), (296, 640, 4), (500, 600, 4), (222, 880, 4),
    ]
    for x, y, r in flakes:
        c.circle(x, y, r + 2, rgb("4C6188"))
        c.circle(x, y, r, SNOW)

    c.rect(332, 296, 368, 1108, WOOD_M)
    c.rect(136, 690, 564, 726, WOOD_M)
    c.rect(332, 296, 342, 1108, WOOD_L)
    c.rect(136, 690, 564, 700, WOOD_L)
    c.rrect(76, 1120, 624, 1178, 16, OUT)
    c.rrect(88, 1128, 612, 1168, 12, WOOD_L)
    c.soft_ellipse(350, 1060, 230, 90, rgb("DCE9F7"), 40, power=2.0)


def draw_menu_board(c):
    c.rrect(1330, 288, 1924, 648, 18, OUT)
    c.rrect(1342, 300, 1912, 636, 14, rgb("2C2420"))
    c.rrect(1342, 300, 1912, 336, 14, rgb("40332B"))
    for i, y in enumerate((372, 428, 484, 540)):
        c.rrect(1386, y, 1700 + (i % 2) * 90, y + 20, 10, rgb("E8DEC9"))
        c.rrect(1386, y + 28, 1590 + (i % 2) * 130, y + 40, 6, rgb("B9AE99"))
    c.rrect(1760, 366, 1876, 470, 12, rgb("E4572E"))
    c.rrect(1760, 490, 1876, 594, 12, rgb("3E9C8F"))
    c.rrect(1760, 366, 1876, 386, 8, rgb("F2C14E"))
    c.rrect(1342, 610, 1912, 636, 12, rgb("4A3A30"))
    c.soft_ellipse(1620, 296, 300, 56, rgb("FFD79A"), 40, power=2.0)


def draw_counter(c):
    c.poly([(1196, 1140), (2048, 1102), (2048, 1216), (1196, 1252)], OUT)
    c.poly([(1208, 1152), (2040, 1116), (2040, 1204), (1208, 1240)], WOOD_L)
    c.poly([(1208, 1152), (2040, 1116), (2040, 1136), (1208, 1172)], rgb("CE8E58"))
    c.rect(1208, 1240, 2048, 1560, WOOD_M)
    for x in range(1210, 2048, 108):
        c.rect(x, 1244, x + 10, 1560, WOOD_D)
    c.rect(1208, 1300, 2048, 1322, WOOD_D)
    c.rect(1208, 1300, 2048, 1308, WOOD_L)
    c.rect(1196, 1240, 1212, 1560, WOOD_D)
    c.soft_ellipse(1520, 1252, 430, 40, rgb("FFDFA8"), 60, power=1.6)


def draw_floor(c):
    c.vgrad(0, 1520, c.w, c.h, FLOOR_T, FLOOR_B)
    y = 1520
    step = 26
    while y < c.h:
        c.rect(0, y, c.w, y + 5, rgb("6B3F26"))
        y += step
        step += 6
    for x in range(0, c.w, 260):
        c.rect(x, 1520, x + 5, c.h, rgb("5C351F"))
    c.soft_ellipse(1580, 1720, 520, 230, rgb("FFC98A"), 58, power=1.8)


def draw_big_cup(c):
    c.ellipse(1420, 1164, 200, 32, OUT)
    c.ellipse(1420, 1156, 190, 26, CREAM)
    c.arc(1584, 1052, 54, 28, -1.25, 1.25, OUT)
    c.arc(1584, 1052, 54, 16, -1.25, 1.25, CREAM)
    c.poly([(1268, 946), (1572, 946), (1540, 1150), (1300, 1150)], OUT)
    c.poly([(1282, 960), (1558, 960), (1528, 1138), (1312, 1138)], CREAM)
    c.poly([(1312, 1138), (1528, 1138), (1522, 1160), (1318, 1160)], rgb("E7DCC7"))
    c.ellipse(1420, 956, 152, 36, rgb("E7DCC7"))
    c.ellipse(1420, 956, 138, 29, COFFEE)
    c.ellipse(1420, 952, 124, 23, rgb("7A4A2C"))
    c.ellipse(1386, 946, 44, 10, rgb("C98F5A"))
    c.rrect(1352, 1024, 1424, 1072, 12, SCARF_R)
    c.rrect(1352, 1024, 1424, 1034, 6, rgb("F07A63"))


def draw_steam(c):
    plume = [
        (1420, 898, 38, 30, 175),
        (1404, 856, 40, 32, 165),
        (1436, 812, 42, 34, 150),
        (1414, 762, 46, 38, 134),
        (1386, 708, 50, 42, 124),
        (1420, 650, 54, 46, 114),
        (1452, 590, 56, 48, 102),
        (1420, 526, 60, 52, 90),
        (1388, 460, 62, 54, 76),
        (1418, 392, 58, 52, 60),
        (1444, 328, 50, 44, 44),
    ]
    for x, y, rx, ry, a in plume:
        c.soft_ellipse(x, y, rx, ry, SNOW, a, power=1.45)
    for x, y, rx, ry, a in ((1494, 700, 30, 26, 54), (1516, 610, 34, 30, 44), (1530, 522, 30, 26, 32)):
        c.soft_ellipse(x, y, rx, ry, SNOW, a, power=1.4)


def draw_barista(c):
    c.capsule(1870, 906, 1870, 966, 40, OUT)
    c.capsule(1870, 906, 1870, 966, 33, SKIN)
    c.rrect(1726, 942, 1992, 1160, 46, OUT)
    c.rrect(1740, 956, 1978, 1160, 38, rgb("3E7D5A"))
    c.rrect(1772, 1002, 1948, 1160, 22, CREAM)
    c.rect(1772, 1002, 1798, 1160, rgb("E3D8C2"))
    c.capsule(1744, 986, 1814, 1112, 15, CREAM)
    c.capsule(1976, 986, 1916, 1112, 15, CREAM)
    c.rrect(1818, 1050, 1902, 1086, 12, rgb("E4572E"))
    c.capsule(1786, 996, 1742, 1058, 38, OUT)
    c.capsule(1786, 996, 1742, 1058, 29, rgb("3E7D5A"))
    c.circle(1728, 1068, 31, OUT)
    c.circle(1728, 1068, 23, SKIN)
    c.rrect(1652, 1004, 1740, 1088, 14, OUT)
    c.rrect(1660, 1012, 1732, 1080, 11, CREAM)
    c.rect(1660, 1024, 1732, 1040, rgb("E7DCC7"))
    c.rect(1660, 1056, 1732, 1066, SCARF_R)
    c.soft_ellipse(1696, 988, 26, 22, SNOW, 120, power=1.35)
    c.soft_ellipse(1692, 948, 32, 28, SNOW, 80, power=1.35)
    c.circle(1870, 846, 108, OUT)
    c.circle(1870, 846, 96, SKIN)
    c.ellipse(1870, 786, 100, 58, OUT)
    c.ellipse(1870, 782, 92, 52, rgb("3A2A24"))
    c.rrect(1782, 782, 1958, 828, 18, OUT)
    c.rrect(1790, 788, 1950, 822, 14, rgb("3A2A24"))
    c.circle(1780, 862, 17, OUT)
    c.circle(1780, 862, 12, SKIN)
    c.circle(1816, 856, 11, COAL)
    c.circle(1868, 854, 11, COAL)
    c.arc(1836, 888, 28, 8, 0.35, 2.0, COAL)
    c.soft_ellipse(1834, 896, 36, 24, PINK, 70, power=1.6)
    c.soft_ellipse(1912, 894, 36, 24, PINK, 70, power=1.6)
    c.rect(1850, 812, 1892, 820, rgb("8E6B4F"))


def draw_human(c, cx, feet, scale, coat, coat_d, hat, scarf, skin, pom):
    s = scale
    c.soft_ellipse(cx, feet + 8, 130 * s, 26 * s, rgb("241309"), 120, power=1.5)

    leg_top = feet - 250 * s
    for dx in (-44, 44):
        c.capsule(cx + dx * s, leg_top, cx + dx * s, feet - 24 * s, 40 * s, OUT)
        c.capsule(cx + dx * s, leg_top, cx + dx * s, feet - 24 * s, 33 * s, rgb("3B3346"))
        c.ellipse(cx + dx * s + 6 * s, feet - 18 * s, 52 * s, 24 * s, OUT)
        c.ellipse(cx + dx * s + 6 * s, feet - 21 * s, 46 * s, 19 * s, rgb("4A3B33"))

    hem = feet - 196 * s
    shoulder = feet - 560 * s
    c.poly(
        [(cx - 118 * s, shoulder), (cx + 118 * s, shoulder),
         (cx + 142 * s, hem), (cx - 142 * s, hem)],
        OUT,
    )
    c.poly(
        [(cx - 108 * s, shoulder + 8 * s), (cx + 108 * s, shoulder + 8 * s),
         (cx + 132 * s, hem), (cx - 132 * s, hem)],
        coat,
    )
    c.poly(
        [(cx - 108 * s, shoulder + 8 * s), (cx + 30 * s, shoulder + 8 * s),
         (cx + 40 * s, hem), (cx - 132 * s, hem)],
        coat_d,
    )
    c.capsule(cx, shoulder + 20 * s, cx, hem - 10 * s, 12 * s, OUT)
    c.rrect(cx - 92 * s, feet - 330 * s, cx - 26 * s, feet - 250 * s, 16 * s, rgb("4A4152"))

    neck = feet - 566 * s
    c.capsule(cx - 96 * s, neck, cx + 104 * s, neck - 6 * s, 30 * s, OUT)
    c.capsule(cx - 92 * s, neck, cx + 100 * s, neck - 6 * s, 23 * s, scarf)
    c.capsule(cx - 58 * s, neck + 8 * s, cx - 66 * s, neck + 120 * s, 22 * s, OUT)
    c.capsule(cx - 56 * s, neck + 10 * s, cx - 64 * s, neck + 116 * s, 15 * s, scarf)

    hx = cx + 12 * s
    hy = feet - 636 * s
    c.circle(hx, hy, 82 * s, OUT)
    c.circle(hx, hy, 74 * s, skin)
    c.ellipse(hx - 8 * s, hy - 30 * s, 78 * s, 54 * s, OUT)
    c.ellipse(hx - 8 * s, hy - 32 * s, 70 * s, 48 * s, hat)
    c.rrect(hx - 84 * s, hy - 46 * s, hx + 74 * s, hy - 8 * s, 16 * s, OUT)
    c.rrect(hx - 78 * s, hy - 42 * s, hx + 68 * s, hy - 12 * s, 13 * s, hat)
    c.circle(hx - 8 * s, hy - 86 * s, 26 * s, OUT)
    c.circle(hx - 8 * s, hy - 86 * s, 20 * s, pom)

    c.circle(hx + 46 * s, hy + 2 * s, 10 * s, COAL)
    c.poly([(hx + 70 * s, hy + 12 * s), (hx + 96 * s, hy + 24 * s), (hx + 70 * s, hy + 30 * s)], rgb("D89A72"))
    c.arc(hx + 44 * s, hy + 44 * s, 26 * s, 7 * s, 0.4, 2.0, COAL)
    c.soft_ellipse(hx + 60 * s, hy + 38 * s, 26 * s, 18 * s, PINK, 80, power=1.5)

    sx = cx + 86 * s
    sy = shoulder + 40 * s
    hxx = cx + 150 * s
    hyy = feet - 404 * s
    c.capsule(sx, sy, hxx, hyy, 36 * s, OUT)
    c.capsule(sx, sy, hxx, hyy, 28 * s, coat)
    c.circle(hxx + 4 * s, hyy + 6 * s, 32 * s, OUT)
    c.circle(hxx + 4 * s, hyy + 6 * s, 24 * s, rgb("6E5B72"))
    c.rrect(hxx - 30 * s, hyy - 96 * s, hxx + 56 * s, hyy - 6 * s, 14 * s, OUT)
    c.rrect(hxx - 22 * s, hyy - 88 * s, hxx + 48 * s, hyy - 14 * s, 11 * s, CREAM)
    c.rect(hxx - 22 * s, hyy - 66 * s, hxx + 48 * s, hyy - 56 * s, rgb("E4572E"))
    c.ellipse(hxx + 13 * s, hyy - 88 * s, 30 * s, 9 * s, rgb("E7DCC7"))
    c.soft_ellipse(hxx + 14 * s, hyy - 130 * s, 30 * s, 38 * s, SNOW, 95, power=1.3)
    c.soft_ellipse(hxx + 22 * s, hyy - 190 * s, 36 * s, 44 * s, SNOW, 62, power=1.3)


def draw_shelf(c):
    for x in (716, 1076):
        c.poly([(x, 690), (x + 48, 690), (x, 764)], OUT)
        c.poly([(x + 8, 694), (x + 36, 694), (x + 8, 746)], WOOD_D)
    c.rrect(646, 652, 1152, 694, 12, OUT)
    c.rrect(656, 660, 1142, 686, 8, WOOD_L)
    c.rect(656, 660, 1142, 668, rgb("CE8E58"))
    for x, col in ((700, CREAM), (816, rgb("3E9C8F")), (932, SCARF_R)):
        c.arc(x + 84, 618, 20, 12, -1.3, 1.3, OUT)
        c.arc(x + 84, 618, 20, 6, -1.3, 1.3, col)
        c.rrect(x, 576, x + 82, 654, 12, OUT)
        c.rrect(x + 7, 583, x + 75, 650, 8, col)
        c.rect(x + 7, 583, x + 75, 594, rgb("E7DCC7"))
    c.poly([(1030, 596), (1096, 596), (1084, 654), (1042, 654)], OUT)
    c.poly([(1038, 602), (1088, 602), (1078, 648), (1048, 648)], rgb("C9713F"))
    c.capsule(1062, 600, 1036, 546, 9, OUT)
    c.capsule(1062, 600, 1036, 546, 5, rgb("3E7D5A"))
    c.capsule(1062, 600, 1092, 552, 9, OUT)
    c.capsule(1062, 600, 1092, 552, 5, rgb("3E7D5A"))
    c.capsule(1062, 600, 1064, 536, 9, OUT)
    c.capsule(1062, 600, 1064, 536, 5, rgb("3E7D5A"))
    c.ellipse(1030, 548, 20, 26, OUT)
    c.ellipse(1030, 548, 14, 20, rgb("4E9B62"))
    c.ellipse(1098, 554, 20, 26, OUT)
    c.ellipse(1098, 554, 14, 20, rgb("4E9B62"))
    c.ellipse(1064, 528, 18, 24, OUT)
    c.ellipse(1064, 528, 12, 18, rgb("5CB073"))


def draw_snowman(c):
    cx = 1180
    c.soft_ellipse(cx, 1888, 356, 66, rgb("B9D3EA"), 150, power=1.4)
    c.ellipse(cx, 1886, 334, 56, rgb("9FBDD9"))
    c.ellipse(cx, 1878, 310, 46, rgb("C7DDEF"))
    c.ellipse(cx - 132, 1874, 66, 17, rgb("E7F1FA"))
    c.ellipse(cx + 152, 1880, 46, 13, rgb("E7F1FA"))

    for bx, by, rx, ry in ((cx, 1700, 208, 188), (cx, 1442, 158, 148), (cx, 1222, 124, 118)):
        c.ellipse(bx, by, rx + 13, ry + 13, OUT)
        c.ellipse(bx, by, rx, ry, SNOW_SH)
        c.ellipse(bx + 10, by - 12, rx - 14, ry - 16, SNOW)
        c.ellipse(bx - rx * 0.42, by + ry * 0.34, rx * 0.3, ry * 0.22, rgb("DDEBF8"))

    for bx, by, r in ((cx - 4, 1392, 20), (cx - 4, 1452, 20), (cx - 2, 1628, 22), (cx - 2, 1712, 22)):
        c.circle(bx, by, r + 4, OUT)
        c.circle(bx, by, r, COAL)
        c.circle(bx - 6, by - 6, r * 0.34, rgb("6B6478"))

    c.capsule(cx - 150, 1444, cx - 254, 1238, 20, OUT)
    c.capsule(cx - 150, 1444, cx - 254, 1238, 13, TWIG)
    c.capsule(cx - 250, 1242, cx - 306, 1172, 12, OUT)
    c.capsule(cx - 250, 1242, cx - 306, 1172, 7, TWIG)
    c.capsule(cx - 250, 1242, cx - 272, 1332, 12, OUT)
    c.capsule(cx - 250, 1242, cx - 272, 1332, 7, TWIG)
    c.capsule(cx - 272, 1276, cx - 316, 1262, 8, TWIG)

    c.capsule(cx + 130, 1462, cx + 250, 1400, 15, OUT)
    c.capsule(cx + 130, 1462, cx + 250, 1400, 10, TWIG)
    c.capsule(cx + 248, 1400, cx + 288, 1374, 8, TWIG)

    c.rrect(cx + 214, 1296, cx + 334, 1392, 14, OUT)
    c.rrect(cx + 222, 1304, cx + 326, 1384, 11, CREAM)
    c.rect(cx + 222, 1322, cx + 326, 1332, SCARF_R)
    c.rect(cx + 222, 1348, cx + 296, 1356, rgb("9DB6CF"))
    for dy in (0, 14, 28):
        c.ellipse(cx + 286, 1298 - dy, 36, 13, OUT)
        c.ellipse(cx + 286, 1300 - dy, 31, 10, GOLD)
    c.circle(cx + 276, 1274, 7, rgb("FFE9A8"))

    c.capsule(cx - 118, 1336, cx + 120, 1328, 38, OUT)
    c.capsule(cx - 114, 1334, cx + 116, 1326, 30, SCARF_R)
    for x in (cx - 86, cx - 22, cx + 42, cx + 100):
        c.capsule(x, 1308, x - 6, 1356, 9, SCARF_Y)
    c.capsule(cx - 100, 1348, cx - 152, 1424, 28, OUT)
    c.capsule(cx - 98, 1350, cx - 148, 1420, 21, SCARF_R)
    for x, y in ((cx - 122, 1382), (cx - 138, 1404)):
        c.capsule(x, y, x - 6, y + 26, 8, SCARF_Y)
    for dx in (-16, 0, 16):
        c.capsule(cx - 150 + dx, 1416, cx - 158 + dx, 1462, 8, SCARF_R)

    c.circle(cx - 40, 1198, 20, OUT)
    c.circle(cx - 40, 1198, 15, COAL)
    c.circle(cx - 33, 1190, 6, rgb("FFFFFF"))
    c.circle(cx + 40, 1196, 20, OUT)
    c.circle(cx + 40, 1196, 15, COAL)
    c.circle(cx + 47, 1188, 6, rgb("FFFFFF"))

    c.capsule(cx - 86, 1170, cx - 26, 1148, 10, OUT)
    c.capsule(cx - 86, 1168, cx - 26, 1146, 6, COAL)
    c.capsule(cx + 2, 1146, cx + 62, 1168, 10, OUT)
    c.capsule(cx + 2, 1144, cx + 62, 1166, 6, COAL)

    c.poly([(cx + 66, 1178), (cx + 74, 1238), (cx + 292, 1204)], OUT)
    c.poly([(cx + 74, 1186), (cx + 82, 1230), (cx + 284, 1204)], CARROT)
    c.capsule(cx + 140, 1200, cx + 134, 1220, 5, CARROT_D)
    c.capsule(cx + 196, 1204, cx + 190, 1222, 5, CARROT_D)

    c.ellipse(cx + 10, 1248, 25, 18, OUT)
    c.ellipse(cx + 10, 1246, 18, 12, rgb("7B3348"))
    c.soft_ellipse(cx - 66, 1238, 32, 22, PINK, 95, power=1.5)
    c.soft_ellipse(cx + 78, 1242, 28, 20, PINK, 95, power=1.5)

    c.circle(cx + 92, 1112, 17, OUT)
    c.circle(cx + 92, 1114, 12, ICE)
    c.poly([(cx + 92, 1082), (cx + 105, 1114), (cx + 79, 1114)], ICE)
    c.circle(cx + 88, 1110, 4, rgb("FFFFFF"))

    c.poly([(cx + 296, 1266), (cx + 312, 1302), (cx + 280, 1302)], SNOW_DP)
    c.circle(cx + 296, 1302, 18, OUT)
    c.circle(cx + 296, 1304, 13, SNOW_DP)
    c.circle(cx + 290, 1300, 4, rgb("F2FAFF"))
    c.circle(cx + 302, 1374, 11, OUT)
    c.circle(cx + 302, 1376, 8, SNOW_DP)

    for dx, y0, y1, w in ((cx - 168, 1806, 1872, 20), (cx + 42, 1832, 1894, 16), (cx + 178, 1822, 1888, 18)):
        c.ellipse(dx, y1, w, w * 0.7, SNOW_DP)
        c.capsule(dx, y0, dx, y1, w * 0.7, SNOW_DP)
        c.ellipse(dx - w * 0.3, y1 - 4, w * 0.3, w * 0.22, rgb("E4F1FC"))

    c.capsule(cx - 96, 1546, cx - 96, 1574, 10, SNOW_DP)
    c.ellipse(cx - 96, 1576, 14, 10, SNOW_DP)
    c.capsule(cx + 108, 1560, cx + 108, 1586, 9, SNOW_DP)
    c.ellipse(cx + 108, 1588, 12, 9, SNOW_DP)

    c.ellipse(cx - 206, 1856, 40, 22, rgb("D9E9F6"))
    c.ellipse(cx + 216, 1860, 34, 20, rgb("D9E9F6"))


def draw_scene(c):
    draw_wall(c)
    draw_window(c)
    draw_menu_board(c)
    draw_shelf(c)
    draw_floor(c)
    draw_counter(c)
    draw_big_cup(c)
    draw_barista(c)
    draw_human(c, 240, 1862, 0.82, rgb("2F7F8C"), rgb("23606B"), rgb("E4572E"), rgb("F2C14E"), SKIN, rgb("FFE7B8"))
    draw_human(c, 500, 1894, 0.89, rgb("7B4B8A"), rgb("5E3769"), rgb("3D6B8C"), rgb("D8402F"), rgb("C98B62"), rgb("FFE7B8"))
    draw_human(c, 745, 1910, 0.94, rgb("C8563C"), rgb("9C3C29"), rgb("2F7F8C"), rgb("F2C14E"), SKIN, rgb("FFE7B8"))
    draw_snowman(c)
    draw_steam(c)
    c.soft_ellipse(150, 1990, 300, 140, rgb("1A0E07"), 70, power=1.8)
    c.soft_ellipse(1970, 1990, 300, 140, rgb("1A0E07"), 70, power=1.8)


def output_path():
    for candidate in (os.environ.get("MAKEFUN_OUTPUT_DIR"), "/output", "output"):
        if not candidate:
            continue
        path = Path(candidate)
        try:
            path.mkdir(parents=True, exist_ok=True)
        except OSError:
            continue
        if os.access(path, os.W_OK):
            return path / "entry.png"
    raise RuntimeError("no writable output directory available")


def main():
    canvas = Canvas(SIZE * SS, SIZE * SS, WALL_TOP)
    draw_scene(canvas)
    w, h, pixels = downsample(canvas, SS)
    path = output_path()
    write_png(path, w, h, pixels)

    data = path.read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "bad png signature"
    assert data[12:16] == b"IHDR", "missing IHDR"
    width, height = struct.unpack(">II", data[16:24])
    assert (width, height) == (SIZE, SIZE), f"unexpected size {width}x{height}"
    assert len(data) < MAX_BYTES, f"png is {len(data)} bytes, limit is {MAX_BYTES}"

    print(f"png: {width}x{height}")
    print(f"bytes: {len(data)} ({len(data) / 1024:.1f} KiB)")
    print(f"written to: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
