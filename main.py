#!/usr/bin/env python3
"""The Penguin on the Night Shift at the Tiny Lighthouse.

A lone, very sleepy penguin -- taller than the lighthouse itself -- cranks
the lamp by flipper through the night, cocoa in the other flipper, so two
dozing sailboats can sleep safely in the beam.

Stdlib only. Draws at 2x supersampling, downsamples to 1024x1024 and
writes a PNG to /output/entry.png (or $OUTPUT_PATH when set).
"""
import math
import os
import random
import struct
import zlib

SS = 2                 # supersampling factor
SIZE = 1024
W = SIZE * SS


class Canvas:
    def __init__(self):
        self.rows = [bytearray(W * 3) for _ in range(W)]

    def span(self, y, x0, x1, color, alpha=255):
        if y < 0 or y >= W:
            return
        x0 = max(0, int(round(x0)))
        x1 = min(W - 1, int(round(x1)))
        if x1 < x0:
            return
        row = self.rows[y]
        if alpha >= 255:
            row[x0 * 3:(x1 + 1) * 3] = bytes(color) * (x1 - x0 + 1)
        elif alpha > 0:
            inv = 255 - alpha
            r, g, b = color
            for x in range(x0, x1 + 1):
                i = x * 3
                row[i] = (r * alpha + row[i] * inv) // 255
                row[i + 1] = (g * alpha + row[i + 1] * inv) // 255
                row[i + 2] = (b * alpha + row[i + 2] * inv) // 255

    # -- primitives, all in 1024-space coordinates -------------------------
    def rect(self, x, y, w, h, color, alpha=255):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, x * SS, (x + w) * SS - 1, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=255):
        for yy in range(int((cy - ry) * SS), int((cy + ry) * SS) + 1):
            dy = (yy / SS - cy) / ry
            if abs(dy) >= 1:
                continue
            dx = rx * math.sqrt(1 - dy * dy)
            self.span(yy, (cx - dx) * SS, (cx + dx) * SS, color, alpha)

    def rot_ellipse(self, cx, cy, rx, ry, deg, color, alpha=255):
        th = math.radians(deg)
        c, s = math.cos(th), math.sin(th)
        ext = math.sqrt((rx * c) ** 2 + (ry * s) ** 2)
        exty = math.sqrt((rx * s) ** 2 + (ry * c) ** 2)
        # u = dx*c + dy*s ; v = -dx*s + dy*c ; (u/rx)^2 + (v/ry)^2 <= 1
        A = (c / rx) ** 2 + (s / ry) ** 2
        for yy in range(int((cy - exty) * SS), int((cy + exty) * SS) + 1):
            dy = yy / SS - cy
            B = 2 * dy * (c * s / rx ** 2 - s * c / ry ** 2)
            C = (dy * s / rx) ** 2 + (dy * c / ry) ** 2 - 1
            disc = B * B - 4 * A * C
            if disc < 0:
                continue
            root = math.sqrt(disc)
            x0 = cx + (-B - root) / (2 * A)
            x1 = cx + (-B + root) / (2 * A)
            self.span(yy, x0 * SS, x1 * SS, color, alpha)

    def poly(self, pts, color, alpha=255):
        ys = [p[1] for p in pts]
        n = len(pts)
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            y = yy / SS
            xs = []
            for i in range(n):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, xs[i] * SS, xs[i + 1] * SS, color, alpha)

    def circle(self, cx, cy, r, color, alpha=255):
        self.ellipse(cx, cy, r, r, color, alpha)

    def line(self, p1, p2, width, color, alpha=255):
        dist = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
        steps = max(2, int(dist / max(1.0, width / 3)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(p1[0] + (p2[0] - p1[0]) * t,
                        p1[1] + (p2[1] - p1[1]) * t, width / 2, color, alpha)

    def polyline(self, pts, width, color, alpha=255):
        for i in range(len(pts) - 1):
            self.line(pts[i], pts[i + 1], width, color, alpha)

    def arc(self, cx, cy, r, a0, a1, width, color, alpha=255):
        steps = max(8, int(abs(a1 - a0) * r / max(1.0, width / 3)))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + r * math.cos(a), cy + r * math.sin(a))
            if prev:
                self.line(prev, p, width, color, alpha)
            prev = p

    def zzz(self, x, y, s, color, alpha=255):
        """A sleepy 'Z' of size s with top-left at (x, y)."""
        self.polyline([(x, y), (x + s, y), (x, y + s), (x + s, y + s)],
                      max(4.0, s * 0.16), color, alpha)


def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# palette
SKY_TOP = (9, 16, 52)
SKY_MID = (25, 44, 96)
SKY_LOW = (58, 92, 132)
SEA_TOP = (20, 62, 96)
SEA_BOT = (7, 30, 60)
CREAM = (247, 240, 226)
BODY = (34, 41, 64)
BODY_DARK = (24, 29, 48)
RIM = (126, 186, 224)
ORANGE = (246, 152, 52)
RED = (212, 62, 70)
RED_DARK = (168, 42, 54)
LAMP = (255, 206, 92)
LAMP_HOT = (255, 244, 196)
TEAL = (38, 128, 134)


def draw():
    cv = Canvas()
    rng = random.Random(20261228)

    # ---- sky -------------------------------------------------------------
    for y in range(0, 712):
        t = y / 712
        col = lerp(SKY_TOP, SKY_MID, t * 1.6) if t < 0.62 else \
            lerp(SKY_MID, SKY_LOW, (t - 0.62) / 0.38)
        cv.rect(0, y, SIZE, 1.6, col)
    # stars
    for _ in range(190):
        x, y = rng.uniform(0, SIZE), rng.uniform(0, 640)
        r = rng.choice([1.4, 1.8, 2.4, 3.2])
        cv.circle(x, y, r, (255, 250, 225), rng.randint(90, 235))
    for _ in range(7):  # a few sparkly ones
        x, y = rng.uniform(30, 990), rng.uniform(30, 480)
        cv.line((x - 7, y), (x + 7, y), 2.0, (255, 250, 225), 110)
        cv.line((x, y - 7), (x, y + 7), 2.0, (255, 250, 225), 110)
    # crescent moon, top left
    pts = []
    for i in range(41):
        a = math.radians(-115 + 230 * i / 40)
        pts.append((148 + 64 * math.cos(a), 138 + 64 * math.sin(a)))
    for i in range(41):
        a = math.radians(115 - 230 * i / 40)
        pts.append((182 + 54 * math.cos(a), 138 + 54 * math.sin(a)))
    cv.poly(pts, (252, 238, 192))

    # ---- sea -------------------------------------------------------------
    for y in range(700, SIZE):
        cv.rect(0, y, SIZE, 1.6, lerp(SEA_TOP, SEA_BOT, (y - 700) / 324))
    cv.rect(0, 698, SIZE, 3, (140, 190, 220), 120)  # horizon glint

    # ---- lighthouse beams (behind everything solid) ----------------------
    for shrink, alpha in [(0, 26), (40, 30), (84, 36), (132, 42)]:
        cv.poly([(662, 428 + shrink * 0.12), (1024, 545 + shrink),
                 (1024, 795 - shrink), (662, 478 - shrink * 0.12)],
                LAMP, alpha)
    cv.poly([(618, 432), (0, 362), (0, 502), (618, 474)], LAMP, 13)
    # warm halo around the lamp, many faint rings so no hard disc edge
    for i in range(16):
        cv.circle(640, 452, 238 - i * 13, LAMP, 6)

    # ---- rocky island with snow ------------------------------------------
    cv.poly([(70, 1024), (96, 884), (210, 812), (400, 772), (610, 772),
             (742, 822), (796, 910), (820, 1024)], (44, 56, 84))
    cv.poly([(150, 842), (210, 812), (400, 772), (610, 772), (742, 822),
             (706, 848), (560, 818), (420, 830), (280, 824), (186, 858)],
            (226, 238, 248))
    cv.poly([(150, 930), (330, 886), (560, 890), (730, 934), (700, 980),
             (380, 952), (190, 972)], (58, 74, 104), 160)  # rock shading
    # ice floes
    for cx, cy, rx in [(905, 955, 105), (90, 985, 120), (800, 1010, 90)]:
        cv.ellipse(cx, cy, rx, 20, (214, 232, 246))
        cv.ellipse(cx - 12, cy - 6, rx * 0.72, 13, (238, 247, 253))

    # ---- tiny lighthouse (the penguin is taller) -------------------------
    lx, base, top = 640, 818, 502      # tower base / gallery height
    bands = 6
    for i in range(bands):
        y1 = base - (base - top) * i / bands
        y0 = base - (base - top) * (i + 1) / bands
        hw1 = 80 - 26 * i / bands
        hw0 = 80 - 26 * (i + 1) / bands
        cv.poly([(lx - hw1, y1), (lx + hw1, y1), (lx + hw0, y0),
                 (lx - hw0, y0)], CREAM if i % 2 == 0 else RED)
    # tower shading: cool right side, warm kiss on the left
    cv.poly([(lx + 6, base), (lx + 80, base), (lx + 54, top), (lx + 6, top)],
            (30, 44, 84), 74)
    cv.poly([(lx - 80, base), (lx - 34, base), (lx - 30, top), (lx - 54, top)],
            LAMP, 36)
    # door + window
    cv.rect(lx - 27, 748, 54, 70, (26, 70, 84))
    cv.ellipse(lx, 748, 27, 27, (26, 70, 84))
    cv.circle(lx + 15, 788, 5, LAMP)
    cv.rect(lx + 4, 586, 34, 46, LAMP)
    cv.ellipse(lx + 21, 586, 17, 17, LAMP)
    cv.line((lx + 21, 570), (lx + 21, 632), 5, BODY_DARK)
    cv.line((lx + 4, 606), (lx + 38, 606), 5, BODY_DARK)
    # gallery platform + railing posts at the edges only, clear of the lamp
    cv.rect(lx - 82, 490, 164, 16, BODY_DARK)
    cv.ellipse(lx, 506, 82, 12, BODY_DARK)
    for dx in (-76, -64, 64, 76):
        cv.line((lx + dx, 490), (lx + dx, 460), 4.5, BODY_DARK)
    cv.line((lx - 78, 460), (lx - 58, 460), 5, BODY_DARK)
    cv.line((lx + 58, 460), (lx + 78, 460), 5, BODY_DARK)
    # lamp room
    cv.poly([(lx - 56, 492), (lx + 56, 492), (lx + 48, 406), (lx - 48, 406)],
            LAMP)
    cv.poly([(lx - 56, 492), (lx - 8, 492), (lx - 10, 406), (lx - 48, 406)],
            (255, 226, 140))
    for dx in (-32, 0, 32):
        cv.line((lx + dx * 0.92, 406), (lx + dx, 492), 6, BODY_DARK)
    cv.circle(lx, 450, 27, LAMP_HOT)
    cv.circle(lx, 450, 15, (255, 255, 240))
    # dome + finial: a half-dome sitting on top of the lamp room
    dome = [(lx + 70 * math.cos(math.radians(180 - 180 * i / 24)),
             408 - 62 * math.sin(math.radians(180 - 180 * i / 24)))
            for i in range(25)]
    cv.poly(dome, RED_DARK)
    cv.ellipse(lx - 24, 374, 30, 20, RED, 150)     # dome highlight
    cv.rect(lx - 72, 402, 144, 13, BODY_DARK)
    cv.line((lx, 350), (lx, 322), 6, BODY_DARK)
    cv.circle(lx, 316, 10, LAMP)
    cv.poly([(lx, 322), (lx + 34, 330), (lx, 338)], RED)  # pennant

    # crank wheel on the tower's left flank (the penguin's job)
    wx, wy = 578, 648
    for a in (0.4, 2.5, 4.6):                       # motion arcs
        cv.arc(wx, wy, 64, a, a + 0.85, 6, CREAM, 100)
    cv.arc(wx, wy, 45, 0, math.tau, 11, (52, 60, 88))
    for a in (0.5, 2.07, 3.64, 5.21):
        cv.line((wx, wy), (wx + 42 * math.cos(a), wy + 42 * math.sin(a)),
                8, (52, 60, 88))
    cv.circle(wx, wy, 13, ORANGE)

    # ---- the penguin ------------------------------------------------------
    px = 352
    # feet
    for fx in (px - 86, px + 86):
        cv.ellipse(fx, 858, 56, 19, ORANGE)
        cv.ellipse(fx, 852, 45, 12, (252, 176, 84))
        for tx in (-26, 0, 26):
            cv.line((fx + tx, 850), (fx + tx, 864), 3.5, (206, 116, 36), 120)
    # body with moonlit rim
    cv.ellipse(px + 9, 566, 182, 272, RIM, 120)
    cv.ellipse(px, 572, 180, 272, BODY)
    cv.ellipse(px - 66, 500, 92, 190, (52, 62, 92), 130)   # soft sheen
    # belly
    cv.ellipse(px + 16, 656, 116, 188, (214, 226, 240))
    cv.ellipse(px - 4, 648, 116, 188, CREAM)
    cv.ellipse(px - 34, 600, 62, 120, (255, 252, 244), 160)
    # emperor ear patches
    cv.rot_ellipse(px - 128, 438, 20, 52, 14, ORANGE, 190)
    cv.rot_ellipse(px + 128, 438, 20, 52, -14, ORANGE, 190)
    # sleepy eyes: big whites, pupils drifting to the boats, heavy lids
    for ex in (px - 58, px + 58):
        cv.circle(ex, 408, 35, (255, 255, 252))
        cv.circle(ex + 11, 418, 16, (18, 20, 34))
        cv.circle(ex + 16, 411, 5.5, (255, 255, 255))
        cv.ellipse(ex, 380, 37, 22, BODY)                  # drooping lid
        cv.arc(ex, 396, 34, math.radians(200), math.radians(340), 4.5,
               BODY_DARK)
    # rosy cheeks
    cv.ellipse(px - 102, 468, 26, 15, (248, 150, 150), 130)
    cv.ellipse(px + 102, 468, 26, 15, (248, 150, 150), 130)
    # beak, mid-yawn smile
    cv.ellipse(px, 470, 44, 24, ORANGE)
    cv.ellipse(px, 462, 36, 16, (252, 176, 84))
    cv.arc(px, 466, 30, math.radians(25), math.radians(155), 5,
           (176, 96, 28))
    # scarf
    cv.rot_ellipse(px + 96, 592, 30, 74, 12, RED_DARK)     # tail behind
    cv.ellipse(px, 540, 132, 34, RED)
    cv.ellipse(px - 30, 530, 84, 20, (228, 92, 98), 170)
    for dx in (-88, -44, 0, 44, 88):
        cv.line((px + dx, 516), (px + dx + 8, 562), 8, RED_DARK, 130)
    cv.poly([(px + 74, 548), (px + 128, 560), (px + 118, 676),
             (px + 66, 664)], RED)
    for i in range(4):
        cv.line((px + 72 + i * 14, 668), (px + 70 + i * 14, 692), 6,
                RED_DARK)
    # left flipper cradling the cocoa mug
    cv.rot_ellipse(px - 112, 660, 88, 31, 46, BODY)
    cv.rot_ellipse(px - 122, 648, 80, 24, 46, RIM, 55)
    # mug of cocoa with a heart
    mx, my = px - 52, 700
    cv.arc(mx + 52, my + 34, 26, -1.25, 1.25, 11, TEAL)
    cv.rect(mx - 46, my, 96, 74, TEAL)
    cv.ellipse(mx + 2, my + 74, 48, 12, TEAL)
    cv.ellipse(mx + 2, my, 48, 13, (96, 62, 40))           # cocoa surface
    cv.ellipse(mx - 8, my - 2, 22, 7, (140, 96, 62))
    cv.circle(mx - 12, my + 34, 13, CREAM)
    cv.circle(mx + 16, my + 34, 13, CREAM)
    cv.poly([(mx - 24, my + 40), (mx + 28, my + 40), (mx + 2, my + 66)],
            CREAM)
    for sx in (mx - 20, mx + 16):                          # steam curls
        pts = [(sx + 13 * math.sin(t * 2.6), my - 16 - t * 62)
               for t in [i / 16 for i in range(17)]]
        cv.polyline(pts, 6, (255, 255, 255), 150)
    # right flipper stretched out to the crank, drawn over the body so the
    # night-shift duty reads at a glance; red knob gripped at its tip
    cv.rot_ellipse(515, 612, 106, 25, -15, RIM, 80)
    cv.rot_ellipse(515, 618, 106, 25, -15, BODY)
    cv.circle(613, 598, 13, RED)
    cv.circle(609, 594, 5, (240, 120, 124))
    # nightcap, flopped over with a pompom
    cv.poly([(px - 102, 342), (px + 102, 328), (px + 34, 202),
             (px - 66, 186), (px - 148, 234), (px - 180, 302),
             (px - 126, 324)], (44, 84, 140))
    cv.poly([(px - 76, 336), (px + 26, 328), (px - 18, 228),
             (px - 88, 252)], (66, 112, 170), 150)
    for sx, sy in [(-40, 268), (28, 292), (-96, 300), (6, 238), (-128, 262)]:
        cv.circle(px + sx, sy, 6, LAMP, 220)               # cap stars
        cv.line((px + sx - 10, sy), (px + sx + 10, sy), 3, LAMP, 160)
        cv.line((px + sx, sy - 10), (px + sx, sy + 10), 3, LAMP, 160)
    cv.rot_ellipse(px, 334, 112, 27, -4, CREAM)            # cap band
    cv.rot_ellipse(px, 342, 112, 20, -4, (228, 216, 196))
    cv.circle(px - 180, 310, 30, CREAM)                    # pompom
    cv.circle(px - 192, 296, 16, (255, 252, 244))
    # the penguin's own sleepy Zzz drifting up
    cv.zzz(px + 168, 300, 30, CREAM, 200)
    cv.zzz(px + 206, 252, 42, CREAM, 230)

    # alarm clock at its feet -- set for dawn, snoozed twice already
    ax, ay = 512, 846
    cv.circle(ax - 26, ay - 34, 13, ORANGE)
    cv.circle(ax + 26, ay - 34, 13, ORANGE)
    cv.circle(ax, ay, 36, CREAM)
    cv.arc(ax, ay, 36, 0, math.tau, 9, RED)
    cv.line((ax, ay), (ax, ay - 22), 6, BODY_DARK)
    cv.line((ax, ay), (ax + 17, ay + 8), 6, BODY_DARK)
    cv.circle(ax, ay, 5, RED)
    # little lantern warming the snow
    for i in range(7):
        cv.circle(158, 836, 88 - i * 11, LAMP, 9)
    cv.rect(136, 812, 44, 52, BODY_DARK)
    cv.rect(144, 820, 28, 36, LAMP)
    cv.circle(158, 838, 10, LAMP_HOT)
    cv.arc(158, 812, 17, math.pi, math.tau, 6, BODY_DARK)

    # ---- sleepy boats in the beam ----------------------------------------
    def boat(cx, cy, s, sail_col, hull_col, zsize):
        # reflection dashes
        for i in range(5):
            wdt = (46 - i * 6) * s
            cv.line((cx - wdt, cy + 52 * s + i * 15 * s),
                    (cx + wdt, cy + 52 * s + i * 15 * s), 5 * s, LAMP, 110)
        # sails
        cv.poly([(cx + 6 * s, cy - 178 * s), (cx + 6 * s, cy - 6 * s),
                 (cx + 98 * s, cy - 6 * s)], sail_col)
        cv.poly([(cx - 8 * s, cy - 150 * s), (cx - 8 * s, cy - 6 * s),
                 (cx - 78 * s, cy - 6 * s)], TEAL)
        cv.line((cx, cy - 192 * s), (cx, cy + 8 * s), 7 * s, (92, 62, 40))
        cv.poly([(cx, cy - 192 * s), (cx + 34 * s, cy - 182 * s),
                 (cx, cy - 170 * s)], RED)
        # sleeping face on the big sail: closed eye + cheek
        cv.arc(cx + 44 * s, cy - 74 * s, 17 * s, math.radians(15),
               math.radians(165), 6 * s, BODY_DARK)
        cv.ellipse(cx + 66 * s, cy - 44 * s, 13 * s, 8 * s,
                   (248, 150, 150), 150)
        # hull
        cv.poly([(cx - 108 * s, cy), (cx + 108 * s, cy),
                 (cx + 76 * s, cy + 44 * s), (cx - 76 * s, cy + 44 * s)],
                hull_col)
        cv.rect(cx - 108 * s, cy - 9 * s, 216 * s, 13 * s, (92, 62, 40))
        cv.circle(cx + 96 * s, cy - 18 * s, 9 * s, LAMP)   # stern lantern
        cv.zzz(cx + 16 * s, cy - 206 * s, zsize, CREAM, 235)
        cv.zzz(cx + 16 * s + zsize * 1.2, cy - 206 * s - zsize * 1.25,
               zsize * 1.45, CREAM, 235)

    boat(778, 740, 0.62, (238, 230, 210), (128, 82, 52), 24)
    boat(872, 826, 1.0, CREAM, (150, 94, 56), 34)

    # ---- sea sparkle, waves, falling snow --------------------------------
    for _ in range(40):
        x, y = rng.uniform(700, 990), rng.uniform(862, 992)
        cv.line((x, y), (x + rng.uniform(14, 42), y), 4, LAMP,
                rng.randint(50, 130))
    for _ in range(30):
        zone = rng.random()
        if zone < 0.55:      # open sea on the right, below the boats
            x, y = rng.uniform(818, 1000), rng.uniform(884, 1006)
        elif zone < 0.8:     # bottom strip below the island
            x, y = rng.uniform(0, 1000), rng.uniform(962, 1012)
        else:                # far-left water
            x, y = rng.uniform(6, 84), rng.uniform(724, 900)
        cv.arc(x, y, rng.uniform(15, 30), math.radians(200),
               math.radians(340), 4.5, (150, 200, 228), rng.randint(50, 115))
    for _ in range(120):
        cv.circle(rng.uniform(0, SIZE), rng.uniform(0, SIZE),
                  rng.choice([2.0, 2.8, 3.8]), (255, 255, 255),
                  rng.randint(50, 140))
    return cv


def encode_png(cv):
    raw = bytearray()
    for oy in range(SIZE):
        raw.append(0)
        r0, r1 = cv.rows[oy * SS], cv.rows[oy * SS + 1]
        for ox in range(SIZE):
            i = ox * SS * 3
            for ch in range(3):
                raw.append((r0[i + ch] + r0[i + 3 + ch] +
                            r1[i + ch] + r1[i + 3 + ch] + 2) // 4)

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    out = os.environ.get("OUTPUT_PATH", "/output/entry.png")
    data = encode_png(draw())
    try:
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        with open(out, "wb") as f:
            f.write(data)
    except OSError:
        with open("entry.png", "wb") as f:
            f.write(data)


if __name__ == "__main__":
    main()
