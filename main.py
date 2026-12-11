#!/usr/bin/env python3
"""The Fridge at 3 A.M. -- one PNG, pure stdlib.

The door has just opened on the leftovers' secret party, frozen mid-dance:
a roast chicken in a party hat toasting with a tiny cup, Dad's forbidden
cake already bitten, string lights up, confetti still in the air, and the
human's silhouette looming in the doorway. Everyone is staring at you.

Rendered with a tiny built-in rasterizer (2x supersampled) and a hand-rolled
PNG encoder, so it runs anywhere Python 3 does. Deterministic, no network.
"""
import math
import os
import struct
import sys
import zlib

W = H = 1024
SS = 2                      # supersample factor for anti-aliasing
CW, CH = W * SS, H * SS
canvas = bytearray(CW * CH * 3)

OUT = (18, 32, 46)          # cartoon outline ink


def _span(y, x0, x1, color, alpha):
    """Fill one scanline span (canvas coords)."""
    if y < 0 or y >= CH:
        return
    x0 = max(0, x0)
    x1 = min(CW - 1, x1)
    if x1 < x0:
        return
    i = (y * CW + x0) * 3
    n = x1 - x0 + 1
    if alpha >= 255:
        canvas[i:i + n * 3] = bytes(color) * n
    else:
        r, g, b = color
        ia = 255 - alpha
        for k in range(i, i + n * 3, 3):
            canvas[k] = (r * alpha + canvas[k] * ia) // 255
            canvas[k + 1] = (g * alpha + canvas[k + 1] * ia) // 255
            canvas[k + 2] = (b * alpha + canvas[k + 2] * ia) // 255


def rect(x, y, w, h, color, alpha=255):
    for yy in range(int(y * SS), int((y + h) * SS)):
        _span(yy, int(x * SS), int((x + w) * SS) - 1, color, alpha)


def vgrad(x, y, w, h, top, bottom):
    """Vertical gradient rectangle."""
    y0, y1 = int(y * SS), int((y + h) * SS)
    for yy in range(y0, y1):
        t = (yy - y0) / max(1, y1 - y0 - 1)
        c = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        _span(yy, int(x * SS), int((x + w) * SS) - 1, c, 255)


def poly(points, color, alpha=255):
    """Scanline polygon fill. Points in image coords."""
    pts = [(px * SS, py * SS) for px, py in points]
    ys = [p[1] for p in pts]
    y0, y1 = int(min(ys)), int(max(ys))
    n = len(pts)
    for yy in range(y0, y1 + 1):
        yc = yy + 0.5
        xs = []
        for i in range(n):
            x1, y1e = pts[i]
            x2, y2e = pts[(i + 1) % n]
            if (y1e <= yc < y2e) or (y2e <= yc < y1e):
                xs.append(x1 + (yc - y1e) * (x2 - x1) / (y2e - y1e))
        xs.sort()
        for i in range(0, len(xs) - 1, 2):
            _span(yy, int(xs[i]), int(xs[i + 1]), color, alpha)


def ellipse(cx, cy, rx, ry, color, alpha=255, rot=0.0):
    if rot:
        pts = []
        ca, sa = math.cos(rot), math.sin(rot)
        for i in range(48):
            a = 2 * math.pi * i / 48
            ex, ey = rx * math.cos(a), ry * math.sin(a)
            pts.append((cx + ex * ca - ey * sa, cy + ex * sa + ey * ca))
        poly(pts, color, alpha)
        return
    y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
    for yy in range(y0, y1 + 1):
        dy = (yy / SS - cy) / ry
        if abs(dy) >= 1:
            continue
        dx = rx * math.sqrt(1 - dy * dy)
        _span(yy, int((cx - dx) * SS), int((cx + dx) * SS), color, alpha)


def circle(cx, cy, r, color, alpha=255):
    ellipse(cx, cy, r, r, color, alpha)


def rrect(x, y, w, h, r, color, alpha=255):
    rect(x + r, y, w - 2 * r, h, color, alpha)
    rect(x, y + r, w, h - 2 * r, color, alpha)
    for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                   (x + r, y + h - r), (x + w - r, y + h - r)):
        circle(cx, cy, r, color, alpha)


def line(x1, y1, x2, y2, width, color, alpha=255):
    dx, dy = x2 - x1, y2 - y1
    ln = math.hypot(dx, dy) or 1
    nx, ny = -dy / ln * width / 2, dx / ln * width / 2
    poly([(x1 + nx, y1 + ny), (x2 + nx, y2 + ny),
          (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)], color, alpha)
    circle(x1, y1, width / 2, color, alpha)
    circle(x2, y2, width / 2, color, alpha)


def polyline(points, width, color, alpha=255, close=False):
    seq = list(points) + ([points[0]] if close else [])
    for a, b in zip(seq, seq[1:]):
        line(a[0], a[1], b[0], b[1], width, color, alpha)


def arc(cx, cy, r, a0, a1, width, color, alpha=255):
    steps = max(8, int(abs(a1 - a0) * r / 6))
    pts = [(cx + r * math.cos(a0 + (a1 - a0) * i / steps),
            cy + r * math.sin(a0 + (a1 - a0) * i / steps))
           for i in range(steps + 1)]
    polyline(pts, width, color, alpha)


# ---------------------------------------------------------------- text (5x7)
FONT = {
    'A': [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    'D': ["####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."],
    'E': ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    'I': ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    'K': ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    'L': ["#....", "#....", "#....", "#....", "#....", "#....", "#####"],
    'M': ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    'N': ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    'O': [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    'S': [".####", "#....", "#....", ".###.", "....#", "....#", "####."],
    'T': ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "..#.."],
    "'": ["..#..", "..#..", ".#...", ".....", ".....", ".....", "....."],
    '!': ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    ' ': ["....."] * 7,
}


def text(cx, cy, s, size, color, rot=0.0):
    """Centered bitmap text; size = pixel height of a glyph cell."""
    cw = size * 6 / 7
    total = cw * len(s) - size / 7
    ca, sa = math.cos(rot), math.sin(rot)
    for i, ch in enumerate(s):
        glyph = FONT.get(ch, FONT[' '])
        gx = -total / 2 + i * cw
        for row in range(7):
            for col in range(5):
                if glyph[row][col] != '#':
                    continue
                lx = gx + col * size / 7
                ly = -size / 2 + row * size / 7
                px = cx + lx * ca - ly * sa
                py = cy + lx * sa + ly * ca
                pts = []
                for ox, oy in ((0, 0), (size / 7, 0), (size / 7, size / 7),
                               (0, size / 7)):
                    qx, qy = lx + ox, ly + oy
                    pts.append((cx + qx * ca - qy * sa, cy + qx * sa + qy * ca))
                poly(pts, color)


# ------------------------------------------------------------------- helpers
def eyes(cx, cy, gap, r, look_x=0.45, look_y=0.0, lid=0.0):
    """A pair of big cartoon eyes, pupils slid toward the intruder."""
    for sgn in (-1, 1):
        ex = cx + sgn * gap
        ellipse(ex, cy, r * 0.82, r, OUT)
        ellipse(ex, cy, r * 0.72, r * 0.9, (255, 255, 255))
        px, py = ex + look_x * r * 0.42, cy + look_y * r * 0.42
        circle(px, py, r * 0.34, OUT)
        circle(px - r * 0.12, py - r * 0.14, r * 0.11, (255, 255, 255))
        if lid:
            rect(ex - r * 0.8, cy - r, r * 1.6, r * lid, OUT)


def party_hat(cx, cy, w, h, color, tilt=0.25):
    ca, sa = math.cos(tilt), math.sin(tilt)
    def tr(x, y):
        return (cx + x * ca - y * sa, cy + x * sa + y * ca)
    poly([tr(-w / 2, 0), tr(w / 2, 0), tr(0, -h)], OUT)
    poly([tr(-w / 2 + 5, -3), tr(w / 2 - 5, -3), tr(0, -h + 8)], color)
    for t in (0.3, 0.55, 0.8):                       # polka dots
        for fx in (-0.5, 0.0, 0.5):
            px, py = tr(fx * w * (1 - t), -h * t)
            circle(px, py, 6, (255, 255, 255))
    px, py = tr(0, -h)
    circle(px, py, 13, OUT)
    circle(px, py, 10, (255, 209, 66))


def blush(cx, cy, gap):
    for sgn in (-1, 1):
        ellipse(cx + sgn * gap, cy, 17, 10, (255, 120, 130), 130)


# --------------------------------------------------------------------- scene
def draw():
    # ---- dark kitchen wall
    vgrad(0, 0, W, H, (16, 24, 48), (6, 10, 24))
    for i in range(70):                              # faint wall sparkle
        x = (i * 173) % 1024
        y = (i * 291) % 700
        circle(x, y, 2, (120, 150, 200), 60)
    ellipse(512, 1010, 560, 60, (0, 0, 0), 120)      # floor shadow

    # ---- wall clock: 3:00 sharp
    circle(80, 150, 62, OUT)
    circle(80, 150, 55, (240, 244, 248))
    for i in range(12):
        a = i * math.pi / 6
        circle(80 + 45 * math.sin(a), 150 - 45 * math.cos(a), 3.5, OUT)
    line(80, 150, 112, 150, 9, OUT)                  # hour hand -> 3
    line(80, 150, 80, 108, 7, (220, 60, 70))         # minute hand -> 12
    circle(80, 150, 7, OUT)

    # ---- fridge body + glowing interior
    rrect(150, 46, 660, 940, 34, OUT)
    rrect(158, 54, 644, 924, 28, (58, 92, 108))
    vgrad(188, 86, 584, 858, (238, 252, 253), (158, 210, 224))
    rect(188, 86, 26, 858, (90, 150, 170), 90)       # side-wall shading
    rect(746, 86, 26, 858, (90, 150, 170), 90)
    rrect(430, 92, 100, 20, 9, (255, 246, 190))      # fridge light
    poly([(400, 112), (560, 112), (720, 700), (240, 700)],
         (255, 250, 205), 42)                        # light spill

    # shelves
    for sy in (362, 682):
        rect(188, sy, 584, 13, (244, 254, 255))
        rect(188, sy + 13, 584, 7, (150, 195, 208))
    rect(188, 924, 584, 20, (244, 254, 255))         # crisper floor

    # ---- string lights (the party is ON)
    bulb_cols = [(255, 90, 90), (255, 190, 60), (90, 220, 140),
                 (90, 170, 255), (255, 120, 210)]
    for swag, (x0, x1, sag) in enumerate(((205, 480, 52), (480, 758, 52))):
        pts = []
        for i in range(25):
            t = i / 24
            pts.append((x0 + (x1 - x0) * t,
                        118 + sag * 4 * t * (1 - t)))
        polyline(pts, 3.5, (40, 60, 70))
        for i in range(1, 8):
            t = i / 8
            bx = x0 + (x1 - x0) * t
            by = 118 + sag * 4 * t * (1 - t)
            c = bulb_cols[(i + swag * 3) % len(bulb_cols)]
            circle(bx, by + 13, 20, c, 70)
            circle(bx, by + 13, 10, OUT)
            circle(bx, by + 13, 7.5, c)
            circle(bx - 2.5, by + 10, 2.5, (255, 255, 255))

    # ================= top shelf ============================================
    # milk carton, hands up: "it wasn't me"
    mx, my = 292, 362
    line(mx - 52, my - 95, mx - 96, my - 168, 17, OUT)   # arms up
    line(mx + 52, my - 95, mx + 96, my - 168, 17, OUT)
    circle(mx - 98, my - 172, 13, OUT)
    circle(mx + 98, my - 172, 13, OUT)
    poly([(mx - 58, my), (mx + 58, my), (mx + 58, my - 140),
          (mx, my - 196), (mx - 58, my - 140)], OUT)
    poly([(mx - 50, my - 4), (mx + 50, my - 4), (mx + 50, my - 138),
          (mx, my - 186), (mx - 50, my - 138)], (250, 252, 255))
    poly([(mx - 50, my - 138), (mx + 50, my - 138), (mx, my - 186)],
         (70, 140, 220))
    rect(mx - 50, my - 52, 100, 48, (70, 140, 220))
    text(mx, my - 28, "MILK", 25, (255, 255, 255))
    eyes(mx, my - 102, 24, 17)
    arc(mx, my - 58, 13, math.pi * 1.15, math.pi * 1.85, 6, OUT)  # worried
    ellipse(mx + 74, my - 150, 8, 13, (110, 190, 255))            # sweat
    blush(mx, my - 76, 40)

    # cheese wedge in sunglasses, holding pea poker chips
    cx0, cy0 = 478, 362
    poly([(cx0 - 88, cy0), (cx0 + 80, cy0), (cx0 + 80, cy0 - 132)], OUT)
    poly([(cx0 - 78, cy0 - 6), (cx0 + 72, cy0 - 6), (cx0 + 72, cy0 - 122)],
         (255, 196, 52))
    for hx, hy, hr in ((30, -34, 15), (-28, -18, 11), (52, -72, 10),
                       (-2, -52, 8)):
        circle(cx0 + hx, cy0 + hy, hr, (232, 158, 30))
        circle(cx0 + hx - 2, cy0 + hy - 2, hr - 4, (244, 176, 44))
    line(cx0 - 60, cy0 - 30, cx0 - 104, cy0 - 66, 15, OUT)        # arm out
    for i in range(4):                                            # pea chips
        circle(cx0 - 112 + (i % 2) * 17, cy0 - 76 - (i // 2) * 16, 11, OUT)
        circle(cx0 - 112 + (i % 2) * 17, cy0 - 76 - (i // 2) * 16, 8,
               (86, 196, 92))
    rrect(cx0 - 14, cy0 - 92, 88, 30, 13, OUT)                     # shades
    line(cx0 - 14, cy0 - 80, cx0 - 62, cy0 - 58, 7, OUT)
    line(cx0 + 4, cy0 - 86, cx0 + 26, cy0 - 68, 6, (200, 230, 255))
    line(cx0 + 40, cy0 - 86, cx0 + 58, cy0 - 70, 6, (200, 230, 255))
    arc(cx0 + 34, cy0 - 44, 17, math.pi * 0.15, math.pi * 0.85, 7, OUT)
    party_hat(cx0 + 52, cy0 - 126, 54, 64, (40, 190, 190), tilt=0.3)

    # eggs in their carton, one still dancing
    ex0, ey0 = 664, 362
    for i, dx in enumerate((-58, 0, 58)):
        ey = ey0 - 78 - (16 if i == 1 else 0)
        ellipse(ex0 + dx, ey, 40, 48, OUT)
        ellipse(ex0 + dx, ey, 34, 42, (255, 248, 232))
        eyes(ex0 + dx, ey - 4, 13, 11)
        arc(ex0 + dx, ey + 14, 8, math.pi * 0.1, math.pi * 0.9, 5, OUT)
    party_hat(ex0, ey0 - 132, 52, 60, (90, 200, 255), tilt=-0.22)
    poly([(ex0 - 104, ey0), (ex0 + 104, ey0), (ex0 + 88, ey0 - 58),
          (ex0 - 88, ey0 - 58)], OUT)
    poly([(ex0 - 95, ey0 - 5), (ex0 + 95, ey0 - 5), (ex0 + 80, ey0 - 54),
          (ex0 - 80, ey0 - 54)], (196, 154, 104))
    for dx in (-58, 0, 58):
        arc(ex0 + dx, ey0 - 54, 30, 0, math.pi, 6, (160, 118, 74))

    # ================= main shelf ===========================================
    # Dad's cake: note says DO NOT EAT. Somebody already did.
    kx, ky = 318, 682
    ellipse(kx, ky - 6, 132, 24, OUT)
    ellipse(kx, ky - 10, 124, 20, (235, 244, 248))
    rrect(kx - 108, ky - 128, 216, 118, 16, OUT)
    rrect(kx - 100, ky - 120, 200, 106, 13, (255, 214, 150))     # sponge
    rect(kx - 100, ky - 78, 200, 15, (255, 130, 165))            # jam layer
    rrect(kx - 108, ky - 152, 216, 52, 22, OUT)                  # frosting
    rrect(kx - 100, ky - 144, 200, 40, 18, (255, 130, 165))
    for i in range(7):                                           # drips
        dx = kx - 84 + i * 28
        ellipse(dx, ky - 102, 13, 17 + (i % 3) * 6, (255, 130, 165))
    for dx, dy in ((-70, -138), (-24, -146), (30, -140), (74, -146)):
        circle(kx + dx, ky + dy, 5, (255, 255, 255))             # sprinkles
    circle(kx - 62, ky - 162, 17, OUT)                           # cherry
    circle(kx - 62, ky - 162, 13.5, (226, 40, 70))
    circle(kx - 67, ky - 168, 4.5, (255, 255, 255))
    arc(kx - 62, ky - 176, 12, math.pi * 1.1, math.pi * 1.9, 5, (90, 60, 40))
    # the bite, taken out of the right side
    for bx, by, br in ((108, -140, 34), (116, -104, 30), (108, -70, 30)):
        circle(kx + bx, ky + by, br, (205, 233, 240))
    for bx, by in ((86, -124), (92, -92), (84, -62), (96, -108), (90, -76)):
        circle(kx + bx, ky + by, 4, (214, 160, 92))
    for bx, by in ((96, -96), (88, -70), (100, -128)):
        circle(kx + bx, ky + by, 5, (255, 214, 150))            # crumbs
    eyes(kx - 8, ky - 96, 30, 20, look_x=0.85)                   # guilty side-eye
    arc(kx + 2, ky - 44, 15, math.pi * 1.2, math.pi * 1.8, 6, OUT)
    blush(kx - 8, ky - 68, 52)
    # sticky note
    note = [(kx - 104, ky - 72), (kx + 16, ky - 84), (kx + 24, ky + 10),
            (kx - 96, ky + 20)]
    poly([(x + 4, y + 5) for x, y in note], (0, 0, 0), 60)
    poly(note, OUT)
    poly([(x + (4 if i in (0, 3) else -4), y + (4 if i < 2 else -4))
          for i, (x, y) in enumerate(note)], (255, 224, 84))
    text(kx - 42, ky - 50, "DAD'S", 21, (160, 40, 40), rot=-0.1)
    text(kx - 42, ky - 24, "DO NOT", 21, (160, 40, 40), rot=-0.1)
    text(kx - 42, ky + 2, "EAT!", 21, (160, 40, 40), rot=-0.1)
    # candle, still lit from the party
    rect(kx + 44, ky - 196, 15, 48, OUT)
    rect(kx + 47, ky - 193, 9, 42, (90, 200, 255))
    ellipse(kx + 51, ky - 212, 20, 26, (255, 190, 60), 90)
    ellipse(kx + 51, ky - 210, 9, 15, (255, 150, 40))
    ellipse(kx + 51, ky - 206, 4.5, 8, (255, 240, 180))

    # ---- the roast chicken, mid-toast, caught red-handed
    hx, hy = 592, 682
    ellipse(hx, hy - 4, 138, 22, (0, 0, 0), 55)                  # shadow
    # two drumsticks kicked out front, bones up -- mid dance-move
    for sgn in (-1, 1):
        line(hx + sgn * 52, hy - 66, hx + sgn * 118, hy - 30, 52, OUT)
        line(hx + sgn * 52, hy - 66, hx + sgn * 118, hy - 30, 41,
             (206, 122, 50))
        line(hx + sgn * 118, hy - 30, hx + sgn * 152, hy - 16, 15,
             (255, 250, 238))
        circle(hx + sgn * 160, hy - 22, 14, (255, 250, 238))
        circle(hx + sgn * 158, hy - 4, 13, (255, 250, 238))
    # body
    ellipse(hx, hy - 150, 128, 142, OUT)
    ellipse(hx, hy - 150, 118, 132, (222, 138, 58))
    ellipse(hx - 34, hy - 196, 62, 78, (240, 170, 92))           # breast sheen
    ellipse(hx - 52, hy - 232, 26, 38, (255, 205, 140), 160)
    for i in range(26):                                          # crispy speckles
        a = i * 2.39996
        rr = 34 + (i * 37) % 78
        sx = hx + rr * math.cos(a) * 1.05
        sy = hy - 150 + rr * math.sin(a) * 1.18
        circle(sx, sy, 3.2, (176, 96, 36), 150)
    # wing raised, toasting with a tiny cup
    ellipse(hx + 128, hy - 228, 34, 74, OUT, rot=-0.62)
    ellipse(hx + 128, hy - 228, 26, 66, (206, 122, 50), rot=-0.62)
    line(hx + 104, hy - 196, hx + 168, hy - 286, 34, OUT)
    line(hx + 104, hy - 196, hx + 168, hy - 286, 25, (206, 122, 50))
    poly([(hx + 146, hy - 330), (hx + 196, hy - 330), (hx + 188, hy - 282),
          (hx + 154, hy - 282)], OUT)
    poly([(hx + 152, hy - 324), (hx + 190, hy - 324), (hx + 184, hy - 288),
          (hx + 158, hy - 288)], (150, 220, 255))
    ellipse(hx + 171, hy - 324, 19, 6, (210, 245, 255))
    line(hx + 186, hy - 322, hx + 206, hy - 356, 7, (255, 90, 120))  # straw
    circle(hx + 208, hy - 360, 9, (255, 90, 120))
    # other wing flung out in the dance
    ellipse(hx - 126, hy - 168, 30, 76, OUT, rot=0.55)
    ellipse(hx - 126, hy - 168, 22, 68, (206, 122, 50), rot=0.55)
    for t in (-26, 0, 26):
        line(hx - 118 + t * 0.5, hy - 196 + t, hx - 146 + t * 0.5,
             hy - 140 + t, 5, (176, 96, 36))
    # face: wide eyes, open beak
    eyes(hx, hy - 226, 40, 27, look_x=0.55)
    poly([(hx - 26, hy - 178), (hx + 26, hy - 178), (hx, hy - 138)], OUT)
    poly([(hx - 18, hy - 174), (hx + 18, hy - 174), (hx, hy - 146)],
         (255, 170, 40))
    ellipse(hx, hy - 160, 10, 12, (140, 60, 30))                  # open mouth
    ellipse(hx - 16, hy - 128, 11, 20, OUT)                       # wattle
    ellipse(hx - 16, hy - 128, 8, 16, (226, 40, 70))
    ellipse(hx + 16, hy - 128, 11, 20, OUT)
    ellipse(hx + 16, hy - 128, 8, 16, (226, 40, 70))
    blush(hx, hy - 186, 74)
    for sx, sy in ((-96, -262), (104, -300)):
        ellipse(hx + sx, hy + sy, 9, 14, (110, 190, 255))
        ellipse(hx + sx - 3, hy + sy - 4, 3, 5, (255, 255, 255))
    # pink frosting smear on the cheek -- evidence!
    ellipse(hx + 66, hy - 176, 20, 13, (255, 130, 165))
    ellipse(hx + 80, hy - 164, 11, 8, (255, 130, 165))
    for dx, dy, r in ((-40, -284, 22), (-6, -306, 27), (30, -290, 21)):
        circle(hx + dx, hy + dy, r, OUT)                          # comb
    for dx, dy, r in ((-40, -284, 16), (-6, -306, 21), (30, -290, 15)):
        circle(hx + dx, hy + dy, r, (226, 40, 70))
    party_hat(hx + 74, hy - 262, 84, 100, (255, 90, 120), tilt=0.38)

    # ================= crisper ==============================================
    # broccoli, still dancing
    bx, by = 308, 924
    line(bx - 16, by - 70, bx - 78, by - 128, 20, OUT)
    line(bx + 16, by - 70, bx + 82, by - 118, 20, OUT)
    poly([(bx - 30, by), (bx + 30, by), (bx + 16, by - 96),
          (bx - 16, by - 96)], OUT)
    poly([(bx - 22, by - 4), (bx + 22, by - 4), (bx + 12, by - 92),
          (bx - 12, by - 92)], (150, 205, 110))
    for dx, dy, r in ((-52, -118, 46), (0, -146, 54), (52, -118, 46),
                      (-26, -96, 40), (28, -96, 40)):
        circle(bx + dx, by + dy, r, OUT)
    for dx, dy, r in ((-52, -118, 40), (0, -146, 48), (52, -118, 40),
                      (-26, -96, 34), (28, -96, 34)):
        circle(bx + dx, by + dy, r, (52, 168, 84))
    for i in range(30):
        a = i * 2.39996
        rr = 12 + (i * 29) % 62
        circle(bx + rr * math.cos(a) * 1.25, by - 122 + rr * math.sin(a) * 0.72,
               5, (34, 132, 62), 170)
    eyes(bx, by - 128, 24, 18)
    arc(bx, by - 100, 14, math.pi * 0.1, math.pi * 0.9, 6, OUT)
    party_hat(bx + 34, by - 168, 58, 68, (255, 190, 60), tilt=0.35)

    # carrot, leaning in like it owns the place
    rx, ry = 500, 924
    poly([(rx - 44, ry - 168), (rx + 44, ry - 168), (rx + 6, ry)], OUT)
    poly([(rx - 35, ry - 160), (rx + 35, ry - 160), (rx + 5, ry - 10)],
         (248, 128, 44))
    for i, yy in enumerate((-128, -96, -62)):
        line(rx - 26 + i * 5, ry + yy, rx + 4, ry + yy + 7, 6, (206, 96, 28))
    for dx, tilt in ((-26, -0.5), (0, 0.0), (26, 0.5)):
        line(rx + dx * 0.4, ry - 166, rx + dx * 1.7, ry - 232, 15, OUT)
        line(rx + dx * 0.4, ry - 166, rx + dx * 1.7, ry - 232, 10,
             (52, 168, 84))
    line(rx + 30, ry - 110, rx + 88, ry - 140, 16, OUT)           # arm point
    eyes(rx, ry - 132, 20, 16, look_x=0.8)
    arc(rx + 4, ry - 104, 13, math.pi * 0.05, math.pi * 0.75, 6, OUT)

    # pickle jar: one pickle pressed to the glass
    jx, jy = 664, 924
    rrect(jx - 74, jy - 196, 148, 196, 26, OUT)
    rrect(jx - 66, jy - 188, 132, 180, 20, (196, 238, 220))
    for dx, dy, rot in ((-34, -70, 0.25), (30, -62, -0.2), (-6, -128, 0.1)):
        ellipse(jx + dx, jy + dy, 26, 58, OUT, rot=rot)
        ellipse(jx + dx, jy + dy, 20, 52, (74, 170, 92), rot=rot)
    eyes(jx + 30, jy - 86, 14, 14)
    ellipse(jx + 30, jy - 58, 8, 10, OUT)                         # "o" mouth
    rrect(jx - 80, jy - 228, 160, 40, 12, OUT)                    # lid ajar
    rrect(jx - 72, jy - 221, 144, 27, 9, (220, 70, 80))
    line(jx - 52, jy - 206, jx + 52, jy - 206, 5, (255, 180, 190))
    ellipse(jx - 44, jy - 120, 12, 62, (255, 255, 255), 110)      # glass shine
    rect(188, 838, 584, 106, (210, 240, 248), 70)                 # crisper glass
    rect(188, 838, 584, 8, (255, 255, 255), 120)

    for nx, ny, nc in ((402, 252, (255, 90, 120)), (742, 300, (90, 170, 255))):
        ellipse(nx, ny, 13, 10, nc, rot=-0.35)
        line(nx + 12, ny - 2, nx + 12, ny - 44, 6, nc)
        poly([(nx + 12, ny - 44), (nx + 34, ny - 36), (nx + 34, ny - 20),
              (nx + 12, ny - 28)], nc)
    # ---- confetti, frozen mid-air
    conf_cols = [(255, 90, 120), (255, 190, 60), (90, 220, 140),
                 (90, 170, 255), (255, 255, 255)]
    for i in range(34):
        x = 215 + (i * 137) % 535
        y = 205 + (i * 211) % 640
        a = i * 0.83
        ca, sa = math.cos(a), math.sin(a)
        pts = [(x + ox * ca - oy * sa, y + ox * sa + oy * ca)
               for ox, oy in ((-7, -3), (7, -3), (7, 3), (-7, 3))]
        poly(pts, conf_cols[i % len(conf_cols)])

    # ---- open door (right), jars in silhouette
    poly([(802, 66), (986, 138), (986, 916), (802, 972)], OUT)
    poly([(810, 76), (976, 146), (976, 908), (810, 960)], (44, 74, 90))
    poly([(832, 130), (952, 182), (952, 856), (832, 904)], (66, 104, 122))
    for sy in (330, 540, 750):
        poly([(832, sy + 60), (952, sy + 92), (952, sy + 112),
              (832, sy + 80)], (150, 195, 208))
    for jx2, jy2, jw, jh, jc in ((856, 330, 40, 92, (226, 90, 90)),
                                 (908, 318, 34, 104, (250, 200, 90)),
                                 (862, 540, 36, 100, (120, 210, 150)),
                                 (912, 552, 32, 88, (240, 240, 240)),
                                 (868, 750, 38, 96, (150, 180, 255))):
        rrect(jx2, jy2 - jh + 62, jw, jh, 9, OUT)
        rrect(jx2 + 4, jy2 - jh + 66, jw - 8, jh - 8, 7, jc)
        rect(jx2 + 3, jy2 - jh + 52, jw - 6, 14, OUT)
    line(818, 470, 818, 620, 13, (200, 225, 235))                 # handle

    # ---- the human: silhouette in the doorway, back of head + shoulders
    hx2, hy2 = 884, 748
    ellipse(hx2 + 30, 1052, 215, 168, (8, 13, 26))                # shoulders
    rect(hx2 - 26, hy2 + 78, 62, 70, (8, 13, 26))                 # neck
    circle(hx2 - 8, hy2, 102, (140, 200, 225))                    # rim light
    circle(hx2 + 4, hy2, 100, (8, 13, 26))                        # head
    ellipse(hx2 + 18, hy2 - 58, 88, 56, (8, 13, 26))              # hair mass
    ellipse(hx2 - 90, hy2 + 30, 15, 24, (8, 13, 26))              # ear
    poly([(hx2 - 52, hy2 + 128), (hx2 + 8, hy2 + 196), (hx2 + 68, hy2 + 128),
          (hx2 + 40, hy2 + 118), (hx2 + 8, hy2 + 162), (hx2 - 24, hy2 + 118)],
         (44, 68, 110))                                           # pajama V collar
    for i in range(5):                                            # pajama dots
        circle(hx2 - 60 + i * 44, 968 + (i % 2) * 30, 6, (60, 90, 140))


# ------------------------------------------------------------------ PNG out
def downsample():
    rows = []
    for y in range(H):
        row = bytearray(W * 3)
        top = (2 * y) * CW * 3
        bot = (2 * y + 1) * CW * 3
        for x in range(W):
            i = top + 6 * x
            j = bot + 6 * x
            o = 3 * x
            # gentle vignette so the fridge glow pops
            dx = (x - 470) / 720.0
            dy = (y - 500) / 720.0
            f = 1.0 - 0.34 * min(1.0, dx * dx + dy * dy)
            row[o] = int((canvas[i] + canvas[i + 3] + canvas[j] +
                          canvas[j + 3]) * 0.25 * f)
            row[o + 1] = int((canvas[i + 1] + canvas[i + 4] + canvas[j + 1] +
                              canvas[j + 4]) * 0.25 * f)
            row[o + 2] = int((canvas[i + 2] + canvas[i + 5] + canvas[j + 2] +
                              canvas[j + 5]) * 0.25 * f)
        rows.append(bytes(row))
    return rows


def write_png(path, rows):
    raw = bytearray()
    prev = bytes(W * 3)
    for row in rows:
        # pick the cheapest of None/Sub/Up filters for this row
        sub = bytearray(W * 3)
        up = bytearray(W * 3)
        for i in range(W * 3):
            left = row[i - 3] if i >= 3 else 0
            sub[i] = (row[i] - left) & 255
            up[i] = (row[i] - prev[i]) & 255
        def cost(b):
            return sum(v if v < 128 else 256 - v for v in b)
        best = min(((cost(row), 0, row), (cost(sub), 1, bytes(sub)),
                    (cost(up), 2, bytes(up))))
        raw.append(best[1])
        raw += best[2]
        prev = row

    def chunk(tag, data):
        c = struct.pack(">I", len(data)) + tag + data
        return c + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    return len(png)


def main():
    draw()
    path = sys.argv[1] if len(sys.argv) > 1 else "/output/entry.png"
    folder = os.path.dirname(path)
    if folder:
        os.makedirs(folder, exist_ok=True)
    size = write_png(path, downsample())
    print(f"wrote {path} ({W}x{H}, {size} bytes)")


if __name__ == "__main__":
    main()
