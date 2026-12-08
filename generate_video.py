#!/usr/bin/env python3
"""Astral Age — pilot for an 80s New Age space magic fantasy series.

Generates video.mp4 (vertical 720x1280, 60 s, 24 fps) entirely from code:
every frame is drawn programmatically (nebulae, chrome geometry, glowing
sigils, crystals, a hooded traveller) and the soundtrack is a synthesized
synth-pad chord progression. No borrowed footage, art, music or characters.

Run:  python3 generate_video.py   (needs ffmpeg on PATH, PIL, numpy)
Output: video.mp4 in this directory, and prints its path.
"""

import math
import os
import random
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 720, 1280
FPS = 24
DURATION = 60
N_FRAMES = FPS * DURATION
SHOT_LEN = N_FRAMES // 8  # 180 frames = 7.5 s per shot

FONT_BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

rng = random.Random(1987)
np_rng = np.random.default_rng(1987)


# ---------------------------------------------------------------- helpers
def vgrad(top, bottom):
    """Vertical gradient as an RGB image."""
    t = np.linspace(0, 1, H)[:, None, None]
    top = np.array(top, dtype=np.float32)
    bot = np.array(bottom, dtype=np.float32)
    arr = top + (bot - top) * t
    arr = np.repeat(arr, W, axis=1)
    return Image.fromarray(arr.astype(np.uint8), "RGB")


def nebula_layer(colors, blobs=46, small=(180, 320), blur=14):
    """Soft coloured gas clouds: draw blobs small, blur, upscale."""
    img = Image.new("RGB", small, (0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    sw, sh = small
    for _ in range(blobs):
        c = rng.choice(colors)
        x, y = rng.uniform(0, sw), rng.uniform(0, sh)
        rx, ry = rng.uniform(18, 70), rng.uniform(12, 46)
        a = rng.randint(28, 70)
        d.ellipse([x - rx, y - ry, x + rx, y + ry], fill=c + (a,))
    img = img.filter(ImageFilter.GaussianBlur(blur))
    return img.resize((W, H), Image.BICUBIC)


def stars_layer(n=260, bright=12):
    """Starfield on a transparent layer."""
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for _ in range(n):
        x, y = rng.uniform(0, W), rng.uniform(0, H)
        r = rng.choice([1, 1, 1, 2, 2, 3])
        b = rng.randint(140, 255)
        col = (b, b, min(255, b + 20), rng.randint(150, 255))
        d.ellipse([x - r, y - r, x + r, y + r], fill=col)
    for _ in range(bright):  # a few sparkle crosses
        x, y = rng.uniform(30, W - 30), rng.uniform(30, H - 30)
        L = rng.uniform(7, 15)
        col = (255, 255, 255, 230)
        d.line([x - L, y, x + L, y], fill=col, width=1)
        d.line([x, y - L, x, y + L], fill=col, width=1)
    return img


def glow_spot(layer, cx, cy, radius, color, alpha=160):
    """Soft radial glow on an RGBA layer."""
    size = radius * 2
    g = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(g)
    steps = 24
    for i in range(steps, 0, -1):
        r = radius * i / steps
        a = int(alpha * (1 - i / steps) ** 2)
        gd.ellipse([radius - r, radius - r, radius + r, radius + r],
                   fill=color + (a,))
    g = g.filter(ImageFilter.GaussianBlur(6))
    layer.alpha_composite(g, (int(cx - radius), int(cy - radius)))


def chrome_poly(base, pts, light=(235, 240, 255), mid=(150, 160, 190),
                dark=(40, 45, 70)):
    """A polygon filled with a vertical chrome gradient, bright rim."""
    mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(mask).polygon(pts, fill=255)
    grad = np.zeros((H, W, 3), dtype=np.uint8)
    band = np.linspace(0, 1, H)
    # chrome bands: bright-dark-bright-dark-bright
    prof = (np.sin(band * math.pi * 3.2) * 0.5 + 0.5)
    prof = 0.25 + 0.75 * prof
    for ch, (lo, hi) in enumerate(zip(dark, light)):
        grad[:, :, ch] = (lo + (hi - lo) * prof)[:, None]
    gimg = Image.fromarray(grad, "RGB")
    base.paste(gimg, (0, 0), mask)
    d = ImageDraw.Draw(base)
    d.line(pts + [pts[0]], fill=(240, 245, 255), width=3, joint="curve")
    return base


def draw_crystal(d, cx, base_y, w, h, color, edge=(230, 240, 255)):
    pts = [(cx - w / 2, base_y), (cx - w * 0.28, base_y - h * 0.72),
           (cx, base_y - h), (cx + w * 0.28, base_y - h * 0.72),
           (cx + w / 2, base_y)]
    d.polygon(pts, fill=color)
    d.polygon([(cx - w * 0.28, base_y - h * 0.72), (cx, base_y - h),
               (cx, base_y)], fill=tuple(min(255, c + 45) for c in color))
    d.line(pts + [pts[0]], fill=edge, width=2, joint="curve")


def draw_traveller(layer, cx, ground_y, s=1.0, orb=True, facing=1):
    """The hooded traveller: dark cloak silhouette, glowing eyes, staff."""
    d = ImageDraw.Draw(layer)
    hgt = 300 * s
    top_y = ground_y - hgt
    # cloak: flared robe
    cloak = [(cx - 52 * s, ground_y), (cx - 30 * s, top_y + 118 * s),
             (cx - 20 * s, top_y + 62 * s), (cx + 20 * s, top_y + 62 * s),
             (cx + 30 * s, top_y + 118 * s), (cx + 52 * s, ground_y)]
    d.polygon(cloak, fill=(12, 10, 26))
    # hood
    d.ellipse([cx - 34 * s, top_y, cx + 34 * s, top_y + 78 * s],
              fill=(16, 13, 32))
    # face shadow with glowing eyes
    d.ellipse([cx - 22 * s, top_y + 26 * s, cx + 22 * s, top_y + 62 * s],
              fill=(4, 3, 10))
    eye_y = top_y + 44 * s
    for ex in (-9 * s, 9 * s):
        d.ellipse([cx + ex - 3.5 * s, eye_y - 3 * s,
                   cx + ex + 3.5 * s, eye_y + 3 * s],
                  fill=(150, 240, 255))
    # staff
    sx = cx + 58 * s * facing
    d.line([sx, ground_y, sx, top_y + 30 * s], fill=(30, 26, 48), width=int(7 * s))
    if orb:
        glow_spot(layer, sx, top_y + 18 * s, int(46 * s),
                  (120, 220, 255), alpha=170)
        d.ellipse([sx - 13 * s, top_y + 5 * s, sx + 13 * s, top_y + 31 * s],
                  fill=(190, 240, 255))
        d.ellipse([sx - 6 * s, top_y + 11 * s, sx + 6 * s, top_y + 23 * s],
                  fill=(255, 255, 255))


def draw_sigil(layer, cx, cy, r, rot_deg, color=(140, 230, 255),
               alpha=220):
    """Glowing magic circle: rings, spokes, tick-runes."""
    sg = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(sg)
    for rr, wdt in ((r, 4), (r * 0.82, 2), (r * 0.55, 2)):
        d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr],
                  outline=color + (alpha,), width=wdt)
    for k in range(12):
        a = math.radians(k * 30)
        x1, y1 = cx + math.cos(a) * r * 0.55, cy + math.sin(a) * r * 0.55
        x2, y2 = cx + math.cos(a) * r * 0.82, cy + math.sin(a) * r * 0.82
        d.line([x1, y1, x2, y2], fill=color + (alpha,), width=3)
    for k in range(24):
        a = math.radians(k * 15 + 7)
        x1 = cx + math.cos(a) * r * 0.86
        y1 = cy + math.sin(a) * r * 0.86
        x2 = cx + math.cos(a) * r * 0.97
        y2 = cy + math.sin(a) * r * 0.97
        d.line([x1, y1, x2, y2], fill=color + (int(alpha * 0.8),), width=2)
    # inner star
    pts = []
    for k in range(10):
        rr = r * 0.45 if k % 2 == 0 else r * 0.18
        a = math.radians(k * 36 - 90)
        pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
    d.polygon(pts, outline=color + (alpha,), width=3)
    sg = sg.rotate(rot_deg, resample=Image.BICUBIC, center=(cx, cy))
    glow_spot(layer, cx, cy, int(r * 1.15), (90, 180, 255), alpha=70)
    layer.alpha_composite(sg)


def spaced_text(layer, cx, y, text, font, fill, spacing=10, glow=None,
                max_width=660):
    """Centre text with letter spacing and optional glow; shrink to fit."""
    d = ImageDraw.Draw(layer)
    widths = [d.textlength(ch, font=font) for ch in text]
    total = sum(widths) + spacing * (len(text) - 1)
    if total > max_width and hasattr(font, "path"):
        new_size = max(20, int(font.size * max_width / total))
        font = ImageFont.truetype(font.path, new_size)
        widths = [d.textlength(ch, font=font) for ch in text]
        total = sum(widths) + spacing * (len(text) - 1)
    x = cx - total / 2
    for ch, wch in zip(text, widths):
        if glow is not None:
            tmp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            ImageDraw.Draw(tmp).text((x, y), ch, font=font, fill=glow)
            tmp = tmp.filter(ImageFilter.GaussianBlur(6))
            layer.alpha_composite(tmp)
        d.text((x, y), ch, font=font, fill=fill)
        x += wch + spacing


def ridge(base, y, color=(8, 8, 20)):
    d = ImageDraw.Draw(base)
    pts = [(0, H), (0, y + 40)]
    x = 0
    while x < W:
        pts.append((x, y + rng.uniform(-26, 26)))
        x += rng.uniform(60, 140)
    pts += [(W, y + 30), (W, H)]
    d.polygon(pts, fill=color)


def synthwave_sun(layer, cx, cy, r):
    sun = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(sun)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(255, 120, 90, 255))
    # horizontal slits, wider toward the bottom
    for i, yy in enumerate(range(int(cy - r * 0.1), int(cy + r), 26)):
        wdt = 3 + i
        d.rectangle([cx - r, yy, cx + r, yy + wdt], fill=(0, 0, 0, 255))
    sun = sun.filter(ImageFilter.GaussianBlur(1))
    glow_spot(layer, cx, cy, int(r * 1.5), (255, 110, 120), alpha=90)
    layer.alpha_composite(sun)


# ---------------------------------------------------------------- shot backgrounds
def build_backgrounds():
    """Pre-render one static background per shot."""
    bgs = []

    # Shot 1 — ridge under a ringed planet, traveller's home ground
    bg = vgrad((8, 8, 34), (64, 22, 78))
    bg = Image.blend(bg, nebula_layer(
        [(150, 60, 200), (70, 110, 230), (230, 90, 170)]), 0.85)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    layer.alpha_composite(stars_layer(300))
    # ringed planet
    glow_spot(layer, 520, 300, 190, (150, 120, 255), alpha=110)
    d = ImageDraw.Draw(layer)
    d.ellipse([420, 200, 620, 400], fill=(196, 170, 235, 255))
    d.ellipse([440, 215, 560, 330], fill=(150, 120, 210, 255))
    d.ellipse([360, 285, 680, 335], outline=(230, 210, 255, 220), width=7)
    d.ellipse([385, 300, 655, 325], outline=(180, 150, 240, 160), width=3)
    bg = Image.alpha_composite(bg.convert("RGBA"), layer).convert("RGB")
    ridge(bg, 1010)
    bgs.append(bg)

    # Shot 2 — chrome pyramid over a nebula sea
    bg = vgrad((16, 6, 44), (120, 30, 90))
    bg = Image.blend(bg, nebula_layer(
        [(200, 70, 160), (80, 90, 220), (240, 140, 90)]), 0.9)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    layer.alpha_composite(stars_layer(280))
    bg = Image.alpha_composite(bg.convert("RGBA"), layer).convert("RGB")
    chrome_poly(bg, [(360, 330), (150, 760), (570, 760)])
    chrome_poly(bg, [(360, 330), (150, 760), (360, 760)])
    d = ImageDraw.Draw(bg)
    d.ellipse([330, 300, 390, 360], fill=(255, 240, 255))
    ridge(bg, 1080)
    bgs.append(bg)

    # Shot 3 — sigil sky over crystal field
    bg = vgrad((6, 10, 40), (40, 60, 110))
    bg = Image.blend(bg, nebula_layer(
        [(60, 200, 220), (120, 80, 220), (230, 100, 180)]), 0.9)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    layer.alpha_composite(stars_layer(300))
    bg = Image.alpha_composite(bg.convert("RGBA"), layer).convert("RGB")
    d = ImageDraw.Draw(bg)
    for cx, w, h, c in [(120, 90, 190, (90, 200, 230)),
                        (240, 70, 260, (150, 110, 240)),
                        (600, 100, 210, (230, 110, 190)),
                        (480, 60, 150, (90, 200, 230))]:
        draw_crystal(d, cx, 1180, w, h, c)
    bgs.append(bg)

    # Shot 4 — chrome gate / arch, traveller walks through
    bg = vgrad((10, 8, 36), (90, 26, 80))
    bg = Image.blend(bg, nebula_layer(
        [(170, 80, 220), (60, 140, 220), (220, 120, 90)]), 0.85)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    layer.alpha_composite(stars_layer(260))
    bg = Image.alpha_composite(bg.convert("RGBA"), layer).convert("RGB")
    d = ImageDraw.Draw(bg)
    # twin chrome pillars + arch
    chrome_poly(bg, [(150, 420), (210, 420), (210, 1000), (150, 1000)])
    chrome_poly(bg, [(510, 420), (570, 420), (570, 1000), (510, 1000)])
    d.ellipse([150, 330, 570, 560], outline=(235, 240, 255), width=10)
    d.ellipse([170, 350, 550, 540], outline=(160, 170, 210), width=4)
    ridge(bg, 1060)
    bgs.append(bg)

    # Shot 5 — crystal field, magenta nebula, floating chrome spheres
    bg = vgrad((30, 8, 50), (110, 30, 80))
    bg = Image.blend(bg, nebula_layer(
        [(230, 80, 170), (140, 60, 220), (80, 120, 230)]), 0.9)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    layer.alpha_composite(stars_layer(320))
    bg = Image.alpha_composite(bg.convert("RGBA"), layer).convert("RGB")
    d = ImageDraw.Draw(bg)
    for cx, w, h, c in [(90, 80, 170, (230, 110, 190)),
                        (200, 110, 300, (140, 100, 240)),
                        (360, 70, 180, (90, 210, 230)),
                        (540, 120, 320, (230, 110, 190)),
                        (650, 80, 200, (150, 110, 240))]:
        draw_crystal(d, cx, 1200, w, h, c)
    # chrome spheres
    for cx, cy, r in [(180, 480, 46), (540, 380, 60), (380, 620, 34)]:
        d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(210, 220, 245))
        d.ellipse([cx - r * 0.55, cy - r * 0.6, cx - r * 0.1, cy - r * 0.15],
                  fill=(255, 255, 255))
        d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=(240, 245, 255), width=3)
    bgs.append(bg)

    # Shot 6 — portal: bright sigil ring, light beam
    bg = vgrad((8, 8, 40), (70, 20, 90))
    bg = Image.blend(bg, nebula_layer(
        [(120, 90, 230), (230, 90, 170), (70, 180, 220)]), 0.9)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    layer.alpha_composite(stars_layer(280))
    bg = Image.alpha_composite(bg.convert("RGBA"), layer).convert("RGB")
    ridge(bg, 1080)
    bgs.append(bg)

    # Shot 7 — synthwave sun + star warp
    bg = vgrad((12, 6, 40), (90, 20, 70))
    bg = Image.blend(bg, nebula_layer(
        [(220, 90, 140), (90, 90, 220), (240, 150, 80)]), 0.8)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    layer.alpha_composite(stars_layer(340))
    synthwave_sun(layer, 360, 480, 210)
    bg = Image.alpha_composite(bg.convert("RGBA"), layer).convert("RGB")
    # chrome horizon grid
    d = ImageDraw.Draw(bg)
    for i in range(9):
        y = 900 + i * i * 4
        d.line([0, y, W, y], fill=(255, 120, 180), width=2)
    for k in range(-4, 5):
        d.line([360, 900, 360 + k * 260, H], fill=(255, 120, 180), width=2)
    bgs.append(bg)

    # Shot 8 — closing ridge, planet rising, traveller with orb
    bg = vgrad((8, 8, 34), (64, 22, 78))
    bg = Image.blend(bg, nebula_layer(
        [(150, 60, 200), (70, 110, 230), (230, 90, 170)]), 0.85)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    layer.alpha_composite(stars_layer(300))
    glow_spot(layer, 520, 330, 190, (150, 120, 255), alpha=110)
    d = ImageDraw.Draw(layer)
    d.ellipse([420, 230, 620, 430], fill=(196, 170, 235, 255))
    d.ellipse([440, 245, 560, 360], fill=(150, 120, 210, 255))
    d.ellipse([360, 315, 680, 365], outline=(230, 210, 255, 220), width=7)
    bg = Image.alpha_composite(bg.convert("RGBA"), layer).convert("RGB")
    ridge(bg, 1010)
    bgs.append(bg)

    return bgs


# ---------------------------------------------------------------- audio
def make_audio(path):
    sr = 44100
    t = np.arange(int(sr * DURATION)) / sr
    # Chord progression, one chord per 15 s: Am9, Fmaj7, Cmaj7, G6
    chords = [
        [110.00, 164.81, 196.00, 246.94, 293.66],   # A2 C#? no: A C E G B -> Am9
        [87.31, 174.61, 220.00, 261.63, 329.63],    # F2 F A C E -> Fmaj7
        [130.81, 196.00, 246.94, 293.66, 329.63],   # C3 G B D E -> Cmaj9
        [98.00, 196.00, 246.94, 293.66, 369.99],    # G2 G B D F# -> G6
    ]
    chords[0] = [110.00, 164.81, 196.00, 246.94, 293.66]
    sig = np.zeros_like(t)
    for ci, freqs in enumerate(chords):
        seg = (t >= ci * 15) & (t < (ci + 1) * 15)
        tt = t[seg]
        env = np.minimum(1.0, (tt - ci * 15) / 3.0)  # slow attack
        env *= 0.7 + 0.3 * np.sin(2 * np.pi * 0.08 * tt)  # slow swell
        pad = np.zeros_like(tt)
        for f in freqs:
            pad += 0.20 * np.sin(2 * np.pi * f * tt)
            pad += 0.10 * np.sin(2 * np.pi * f * 2.005 * tt)  # detuned shimmer
            pad += 0.06 * np.sin(2 * np.pi * f * 0.5 * tt)
        sig[seg] += pad * env
    # Gentle pentatonic pluck melody, one note per 1.5 s
    scale = [440.00, 523.25, 587.33, 659.25, 783.99, 880.00]
    notes = [0, 2, 4, 3, 5, 4, 2, 1, 0, 2, 3, 4, 5, 3, 2, 4,
             0, 3, 5, 4, 2, 1, 2, 3, 4, 5, 4, 2, 1, 0, 2, 4,
             5, 4, 3, 2, 1, 2, 3, 5]
    for ni, deg in enumerate(notes):
        start = ni * 1.5
        seg = (t >= start) & (t < start + 1.5)
        tt = t[seg] - start
        f = scale[deg]
        env = np.exp(-tt * 2.2)
        sig[seg] += 0.16 * env * np.sin(2 * np.pi * f * tt)
        sig[seg] += 0.05 * env * np.sin(2 * np.pi * f * 2 * tt)
    # Master: soft fade in/out, light stereo width via delay
    sig *= np.minimum(1.0, t / 1.0) * np.minimum(1.0, (DURATION - t) / 2.0)
    sig = np.tanh(sig * 0.9) * 0.8
    left = sig
    right = np.roll(sig, int(sr * 0.012))
    stereo = np.stack([left, right], axis=1)
    pcm = (np.clip(stereo, -1, 1) * 32767).astype(np.int16)
    import wave
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


# ---------------------------------------------------------------- frames
def render_frame(bgs, idx):
    shot = idx // SHOT_LEN
    local = idx % SHOT_LEN
    p = local / SHOT_LEN  # 0..1 within shot
    bg = bgs[shot]
    frame = bg.copy().convert("RGBA")
    d = ImageDraw.Draw(frame)

    if shot == 0:
        # traveller centre on ridge; title fades in
        draw_traveller(frame, 360, 1010, s=1.0)
        a = int(max(0, min(255, (p - 0.25) * 500)))
        if a > 0:
            f_big = ImageFont.truetype(FONT_BOLD, 92)
            f_sub = ImageFont.truetype(FONT_REG, 34)
            spaced_text(frame, 360, 180, "ASTRAL AGE", f_big,
                        (255, 240, 255, a), spacing=14,
                        glow=(180, 120, 255, a // 2))
            spaced_text(frame, 360, 300, "a pilot in star magic", f_sub,
                        (200, 220, 255, a), spacing=4)
        # slow star twinkle
        for _ in range(6):
            x, y = rng.uniform(40, W - 40), rng.uniform(40, 500)
            b = int(120 + 120 * math.sin(idx * 0.15 + x))
            d.ellipse([x - 2, y - 2, x + 2, y + 2], fill=(255, 255, 255, max(0, b)))

    elif shot == 1:
        # pyramid bobs gently; orb light pulses
        bob = int(10 * math.sin(p * math.pi * 2))
        glow_spot(frame, 360, 330 + bob, 130,
                  (255, 200, 240), alpha=60 + int(40 * math.sin(p * 6.28)))
        d = ImageDraw.Draw(frame)
        d.ellipse([330, 300 + bob, 390, 360 + bob], fill=(255, 245, 255, 255))

    elif shot == 2:
        draw_sigil(frame, 360, 560, 250, rot_deg=p * 120, alpha=230)
        glow_spot(frame, 360, 560, 120, (120, 220, 255),
                  alpha=50 + int(50 * math.sin(p * 12.5)))

    elif shot == 3:
        # traveller walks left -> right through the gate
        x = 120 + p * 480
        draw_traveller(frame, x, 1060, s=0.85, facing=1)
        # light inside the gate brightens as they pass
        a = int(40 + 90 * abs(math.sin(p * math.pi)))
        glow_spot(frame, 360, 700, 210, (150, 210, 255), alpha=a)

    elif shot == 4:
        # chrome spheres drift up slowly
        for cx, cy, r, ph in [(180, 480, 46, 0), (540, 380, 60, 2), (380, 620, 34, 4)]:
            yy = cy - int(26 * p) + int(6 * math.sin(p * 6.28 + ph))
            d.ellipse([cx - r, yy - r, cx + r, yy + r], fill=(215, 225, 245, 255))
            d.ellipse([cx - r * 0.55, yy - r * 0.6, cx - r * 0.1, yy - r * 0.15],
                      fill=(255, 255, 255, 255))
            d.ellipse([cx - r, yy - r, cx + r, yy + r],
                      outline=(240, 245, 255, 255), width=3)

    elif shot == 5:
        # portal opens: sigil grows and spins faster, beam of light
        r = 120 + int(160 * p)
        draw_sigil(frame, 360, 620, r, rot_deg=p * 260, alpha=235)
        beam_w = int(30 + 90 * p)
        d.polygon([(360 - beam_w, 620), (360 + beam_w, 620),
                   (360 + beam_w + 60, H), (360 - beam_w - 60, H)],
                  fill=(150, 220, 255, int(14 + 34 * p)))
        draw_traveller(frame, 300, 1080, s=0.8)

    elif shot == 6:
        # star warp: streaks radiating from the sun
        for _ in range(26):
            ang = rng.uniform(0, math.tau)
            rr = rng.uniform(60, 420) * (0.4 + 0.6 * p)
            x = 360 + math.cos(ang) * rr
            y = 480 + math.sin(ang) * rr * 1.4
            L = 8 + 26 * p
            d.line([x, y, x + math.cos(ang) * L, y + math.sin(ang) * L * 1.4],
                   fill=(255, 220, 240, 200), width=2)

    elif shot == 7:
        # closing: traveller returns, orb raised, title
        draw_traveller(frame, 360, 1010, s=1.0)
        glow_spot(frame, 418, 1010 - 282, 90, (140, 230, 255),
                  alpha=120 + int(60 * math.sin(idx * 0.2)))
        a = int(max(0, min(255, (p - 0.2) * 420)))
        if a > 0:
            f_big = ImageFont.truetype(FONT_BOLD, 92)
            f_sub = ImageFont.truetype(FONT_REG, 34)
            spaced_text(frame, 360, 180, "ASTRAL AGE", f_big,
                        (255, 240, 255, a), spacing=14,
                        glow=(180, 120, 255, a // 2))
            spaced_text(frame, 360, 300, "the journey begins", f_sub,
                        (200, 220, 255, a), spacing=4)

    # gentle push-in zoom across the whole shot
    z = 1.0 + 0.05 * p
    zw, zh = int(W / z), int(H / z)
    x0, y0 = (W - zw) // 2, (H - zh) // 2
    frame = frame.crop((x0, y0, x0 + zw, y0 + zh)).resize((W, H), Image.LANCZOS)
    return frame.convert("RGB")


def main():
    here = os.path.dirname(os.path.abspath(__file__))
    out_mp4 = os.path.join(here, "video.mp4")
    audio_path = os.path.join(here, "audio.wav")

    print("building backgrounds ...", flush=True)
    bgs = build_backgrounds()
    print("synthesising audio ...", flush=True)
    make_audio(audio_path)

    cmd = ["ffmpeg", "-y", "-v", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-",
           "-i", audio_path,
           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20",
           "-preset", "medium",
           "-c:a", "aac", "-b:a", "128k",
           "-shortest", out_mp4]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(N_FRAMES):
        frame = render_frame(bgs, i)
        try:
            proc.stdin.write(frame.tobytes())
        except BrokenPipeError:
            print("ffmpeg died early", file=sys.stderr)
            sys.exit(1)
        if i % 240 == 0:
            print(f"frame {i}/{N_FRAMES}", flush=True)
    proc.stdin.close()
    proc.wait()
    if proc.returncode != 0:
        print("ffmpeg failed", file=sys.stderr)
        sys.exit(1)
    os.remove(audio_path)
    print(out_mp4)


if __name__ == "__main__":
    main()
