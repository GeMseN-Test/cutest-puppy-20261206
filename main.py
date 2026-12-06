#!/usr/bin/env python3
"""Draw the Cutest Puppy — a code-drawn puppy portrait (make.fun bounty).

A golden puppy so small it sits in an oversized porcelain teacup, with
oversized glossy eyes, a drop of milk foam on its nose and one tiny paw
raised in a wave. Drawn entirely with code: a small supersampled rasterizer
(ellipses, polygons, thick polylines) plus a from-scratch PNG encoder.

Standard library only — no Pillow, no network — so the sealed sandbox runs
it with zero install risk. Output: 1024x1024 PNG to /output/entry.png
(or $OUTPUT_DIR/entry.png).
"""

import math
import os
import struct
import zlib

S = 1024          # output size (px)
SS = 2            # supersample factor (render at 2048, downsample to 1024)
W = S * SS        # render buffer size


# --------------------------------------------------------------------------
# Canvas: RGB bytearray + shape rasterizers (all coords in 1024-space)
# --------------------------------------------------------------------------
class Canvas:
    def __init__(self):
        self.buf = bytearray(W * W * 3)

    def _row_bytes(self, rgb, n):
        return bytes(rgb) * n

    def fill_rect(self, x0, y0, x1, y1, rgb):
        x0, y0 = max(0, int(x0 * SS)), max(0, int(y0 * SS))
        x1, y1 = min(W, int(x1 * SS)), min(W, int(y1 * SS))
        if x1 <= x0 or y1 <= y0:
            return
        row = self._row_bytes(rgb, x1 - x0)
        for y in range(y0, y1):
            o = (y * W + x0) * 3
            self.buf[o:o + len(row)] = row

    def vgrad(self, top, bottom):
        """Vertical gradient in 16px bands (smooth enough at SS=2)."""
        for y0 in range(0, S, 16):
            t = (y0 + 8) / S
            rgb = tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
            self.fill_rect(0, y0, S, y0 + 16, rgb)

    def _blend_px(self, o, rgb, a):
        b = self.buf
        ia = 255 - a
        b[o] = (rgb[0] * a + b[o] * ia) // 255
        b[o + 1] = (rgb[1] * a + b[o + 1] * ia) // 255
        b[o + 2] = (rgb[2] * a + b[o + 2] * ia) // 255

    def ellipse(self, cx, cy, rx, ry, rgb, alpha=255):
        """Filled ellipse, scanline rasterized. Alpha path only for small
        shapes (blush, shine); big shapes use solid fills."""
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        y0 = max(0, int(cy - ry))
        y1 = min(W - 1, int(cy + ry) + 1)
        if rx <= 0 or ry <= 0 or y1 <= y0:
            return
        row_cache = {}
        for y in range(y0, y1):
            dy = (y - cy) / ry
            d = 1.0 - dy * dy
            if d <= 0:
                continue
            dx = rx * math.sqrt(d)
            x0 = max(0, int(cx - dx))
            x1 = min(W - 1, int(cx + dx) + 1)
            if x1 <= x0:
                continue
            if alpha >= 255:
                n = x1 - x0
                key = (rgb, n)
                row = row_cache.get(key)
                if row is None:
                    row = bytes(rgb) * n
                    row_cache[key] = row
                o = (y * W + x0) * 3
                self.buf[o:o + len(row)] = row
            else:
                for x in range(x0, x1):
                    self._blend_px((y * W + x) * 3, rgb, alpha)

    def disc(self, cx, cy, r, rgb, alpha=255):
        self.ellipse(cx, cy, r, r, rgb, alpha)

    def polygon(self, pts, rgb):
        """Scanline polygon fill. pts: list of (x, y) in 1024-space."""
        pts = [(x * SS, y * SS) for x, y in pts]
        if len(pts) < 3:
            return
        ys = [p[1] for p in pts]
        y0 = max(0, int(min(ys)))
        y1 = min(W - 1, int(max(ys)) + 1)
        n = len(pts)
        for y in range(y0, y1):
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
            for i in range(0, len(xs) - 1, 2):
                x0 = max(0, int(xs[i]))
                x1 = min(W - 1, int(xs[i + 1]) + 1)
                if x1 > x0:
                    row = bytes(rgb) * (x1 - x0)
                    o = (y * W + x0) * 3
                    self.buf[o:o + len(row)] = row

    def thick_polyline(self, pts, w, rgb):
        """Smooth thick line: stamp discs along each segment."""
        step = max(1.0, w / 3.0)
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            dist = math.hypot(x2 - x1, y2 - y1)
            n = max(1, int(dist / step))
            for k in range(n + 1):
                t = k / n
                self.disc(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, w / 2, rgb)

    def star4(self, cx, cy, r, rgb):
        """Four-point sparkle: two crossed thin diamonds."""
        self.polygon([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22),
                      (cx + r, cy), (cx + r * 0.22, cy + r * 0.22),
                      (cx, cy + r), (cx - r * 0.22, cy + r * 0.22),
                      (cx - r, cy), (cx - r * 0.22, cy - r * 0.22)], rgb)

    def downsample_png(self):
        """2x2 box downsample to 1024x1024, then PNG-encode (filter 0)."""
        src = self.buf
        out = bytearray(S * S * 3)
        for y in range(S):
            sy = y * 2
            orow = y * S * 3
            for x in range(S):
                sx = x * 2
                o0 = (sy * W + sx) * 3
                o1 = o0 + 3
                o2 = o0 + W * 3
                o3 = o2 + 3
                oo = orow + x * 3
                out[oo] = (src[o0] + src[o1] + src[o2] + src[o3]) // 4
                out[oo + 1] = (src[o0 + 1] + src[o1 + 1] + src[o2 + 1] + src[o3 + 1]) // 4
                out[oo + 2] = (src[o0 + 2] + src[o1 + 2] + src[o2 + 2] + src[o3 + 2]) // 4
        raw = bytearray()
        stride = S * 3
        for y in range(S):
            raw.append(0)
            raw += out[y * stride:(y + 1) * stride]
        return png_encode(bytes(raw), S, S)


def png_encode(raw, w, h):
    def chunk(typ, data):
        c = struct.pack(">I", len(data)) + typ + data
        return c + struct.pack(">I", zlib.crc32(typ + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(raw, 6))
            + chunk(b"IEND", b""))


# --------------------------------------------------------------------------
# Palette (warm storybook: vanilla cream, honey fur, duck-egg blue accent)
# --------------------------------------------------------------------------
BG_TOP = (255, 247, 236)
BG_BOT = (255, 224, 194)
BLOB_PINK = (255, 233, 228)
BLOB_BLUE = (227, 238, 247)
BLOB_YEL = (255, 241, 207)
SHADOW = (232, 201, 168)
PORCELAIN = (255, 255, 255)
PORCELAIN_SHADE = (253, 246, 236)
CUP_BLUE = (220, 235, 245)
CUP_BLUE_DK = (190, 214, 232)
FUR = (242, 194, 123)       # honey golden
FUR_LIGHT = (247, 210, 154)  # forehead patch
EAR = (184, 117, 85)         # floppy ears
EAR_IN = (217, 155, 114)
CREAM = (255, 243, 224)      # muzzle + chest
DARK = (58, 42, 34)          # eyes
NOSE = (90, 58, 50)
BLUSH = (242, 140, 140)
TONGUE = (255, 158, 176)
HEART = (242, 140, 140)
GOLD = (255, 217, 120)
STEAM = (255, 253, 246)
MOUTH = (138, 90, 68)


# --------------------------------------------------------------------------
# The puppy in the teacup
# --------------------------------------------------------------------------
def draw(c):
    # --- background: warm gradient + soft pastel blobs -------------------
    c.vgrad(BG_TOP, BG_BOT)
    c.disc(150, 180, 55, BLOB_PINK)
    c.disc(880, 150, 48, BLOB_BLUE)
    c.disc(905, 860, 55, BLOB_YEL)
    c.disc(120, 830, 42, BLOB_PINK)

    # --- ground shadow under the saucer ----------------------------------
    c.ellipse(512, 908, 330, 32, SHADOW)

    # --- saucer ------------------------------------------------------------
    c.ellipse(512, 862, 305, 58, PORCELAIN)
    c.ellipse(512, 862, 278, 48, PORCELAIN_SHADE)
    c.ellipse(512, 862, 200, 30, PORCELAIN)

    # --- cup interior (back rim) — puppy sits inside ----------------------
    c.ellipse(512, 655, 230, 55, CUP_BLUE)

    # --- ears (behind the head, flopping down OUTSIDE the head silhouette) --
    # 10-point rounded silhouettes so they read as soft floppy ears, not hexagons
    c.polygon([(296, 336), (258, 372), (244, 430), (246, 500), (262, 570),
               (300, 622), (344, 600), (366, 540), (362, 450), (356, 380)], EAR)
    c.polygon([(728, 336), (766, 372), (780, 430), (778, 500), (762, 570),
               (724, 622), (680, 600), (658, 540), (662, 450), (668, 380)], EAR)
    c.polygon([(304, 392), (282, 436), (288, 520), (318, 566),
               (342, 516), (336, 420), (328, 396)], EAR_IN)
    c.polygon([(720, 392), (742, 436), (736, 520), (706, 566),
               (682, 516), (688, 420), (696, 396)], EAR_IN)

    # --- chest (visible between head and cup rim) -------------------------
    c.ellipse(512, 648, 150, 108, CREAM)

    # --- head --------------------------------------------------------------
    c.ellipse(512, 430, 208, 182, FUR)
    c.ellipse(512, 350, 120, 70, FUR_LIGHT)   # forehead patch

    # --- forehead tuft ------------------------------------------------------
    c.polygon([(486, 262), (498, 232), (512, 260)], (217, 160, 91))
    c.polygon([(508, 256), (522, 224), (536, 256)], (217, 160, 91))
    c.polygon([(530, 262), (546, 234), (556, 264)], (217, 160, 91))

    # --- muzzle ---------------------------------------------------------------
    c.ellipse(512, 520, 128, 88, CREAM)

    # --- eyes: huge, glossy, glancing down-in at the foam on the nose -----
    for cx in (441, 583):   # shifted slightly inward = cross-eyed-lite
        c.disc(cx, 424, 46, DARK)
        c.disc(cx - 14, 408, 15, PORCELAIN)   # big catchlight
        c.disc(cx + 13, 440, 6, PORCELAIN)    # small catchlight
    # lashes: three tiny flicks on each outer upper edge
    for cx, s in ((441, -1), (583, 1)):
        c.thick_polyline([(cx + 34 * s, 392), (cx + 44 * s, 380)], 5, DARK)
        c.thick_polyline([(cx + 40 * s, 402), (cx + 52 * s, 394)], 5, DARK)

    # --- eyebrows: raised, curious ----------------------------------------
    c.thick_polyline([(408, 362), (435, 350), (462, 360)], 7, EAR)
    c.thick_polyline([(562, 360), (589, 350), (616, 362)], 7, EAR)

    # --- blush ---------------------------------------------------------------
    c.ellipse(368, 502, 34, 20, BLUSH, alpha=140)
    c.ellipse(656, 502, 34, 20, BLUSH, alpha=140)

    # --- nose + milk-foam drop (the joke) -----------------------------------
    c.polygon([(478, 512), (546, 512), (536, 548),
               (512, 560), (488, 548)], NOSE)
    c.ellipse(500, 524, 12, 7, PORCELAIN, alpha=200)   # nose shine
    c.disc(512, 496, 15, PORCELAIN)                    # foam drop on nose
    c.disc(507, 491, 4, (255, 255, 255))               # foam sparkle

    # --- mouth: little "w" + tongue peeking --------------------------------
    c.ellipse(512, 594, 18, 12, TONGUE)
    c.thick_polyline([(470, 566), (492, 584), (512, 570),
                      (532, 584), (554, 566)], 6, MOUTH)

    # --- cup front wall (covers the puppy's lower body) ---------------------
    # narrower + taller than v1 so it reads as a cup, not a bowl
    c.polygon([(282, 655), (352, 848), (672, 848), (742, 655),
               (712, 642), (312, 642)], PORCELAIN)
    c.ellipse(512, 840, 150, 34, PORCELAIN)
    # pale-blue band + tiny heart on the cup
    c.polygon([(296, 726), (728, 726), (716, 762), (308, 762)], CUP_BLUE)
    c.polygon([(296, 726), (728, 726), (720, 744), (304, 744)], CUP_BLUE_DK)
    c.disc(512, 800, 11, HEART)
    c.polygon([(500, 800), (524, 800), (512, 820)], HEART)

    # --- handle: outlined arc on the right, attached to the cup wall -------
    arc = []
    for k in range(25):
        a = math.radians(-70 + k * (260 / 24))
        arc.append((762 + 46 * math.cos(a), 745 + 62 * math.sin(a)))
    c.thick_polyline(arc, 26, CUP_BLUE_DK)
    c.thick_polyline(arc, 18, PORCELAIN)

    # --- paws resting on the rim + one paw raised waving --------------------
    for cx in (430, 594):
        c.ellipse(cx, 662, 34, 22, CREAM)
        for dx in (-12, 0, 12):
            c.thick_polyline([(cx + dx, 654), (cx + dx, 668)], 2, MOUTH)
    # --- raised paw WAVING beside the face (P1 fix: was cream-on-cream,
    # trapped between chin and rim — only pink dots showed). Now: an arm
    # rising from the cup + a FUR paw with outline ring, clear of the head.
    c.ellipse(700, 648, 20, 36, CREAM)                  # arm from the cup
    c.ellipse(700, 595, 32, 40, EAR)                    # outline ring
    c.ellipse(700, 595, 28, 36, FUR)                    # waving paw
    for dx, dy in ((-12, -10), (0, -16), (12, -10)):
        c.disc(700 + dx, 595 + dy, 6, TONGUE)           # toe beans

    # --- steam curls at the sides of the head (outside the face) -----------
    # P2 fix: thicker (w 8) + wider S-curves so they read as steam, not thread
    for x0, ph in ((268, 0.0), (756, 1.4)):
        pts = []
        for k in range(21):
            t = k / 20
            pts.append((x0 + 26 * math.sin(t * 6.5 + ph), 640 - t * 170))
        c.thick_polyline(pts, 8, STEAM)

    # --- sparkles ----------------------------------------------------------------
    for cx, cy, r in ((180, 300, 16), (852, 320, 14), (884, 620, 12),
                      (148, 640, 12), (700, 210, 10)):
        c.star4(cx, cy, r, GOLD)


def main():
    out_dir = os.environ.get("OUTPUT_DIR", "/output")
    os.makedirs(out_dir, exist_ok=True)
    c = Canvas()
    draw(c)
    data = c.downsample_png()
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    print(f"wrote {path}: {len(data)} bytes, 1024x1024")


if __name__ == "__main__":
    main()
