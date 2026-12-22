"""Animated vertical shorts made from the game's own pictures and sounds: free, no footage.

Usage (from the project root):
  .venv\\Scripts\\python.exe -I tools\\video\\anim.py too_fast [--preview SECONDS ...]
        [--music FILE --music-at SECONDS --music-db -22]

How it works, for the curious:
  * The art comes from the user's own copy of the game, already unpacked in work/: the
    loading-screen paintings (DATA/PIC/IMAGE*.JPG), the title art and Crowley's eyes from the
    Windows setup screens (SPLASH/*.BMP). The logo is cut out of the title art by colour
    (red and white letters kept, the rest made transparent). Nothing is redrawn.
  * Each frame is composed by Pillow from the time t alone (no state): slow camera moves over
    the paintings, a glow on Crowley's eyes, rain, lightning, embers, fog, framed pictures that
    pop in, a CRT, a speed gauge, a calendar, typed code, a FIXED stamp, captions. It is drawn
    at 2x and halved (smooth edges), then given a vignette and film grain. Several CPU cores
    draw frames at once; ffmpeg encodes H.264, 1080 x 1920, 30 fps.
  * Sound: the game's own effects (work/viewers/sounds/pc/*.WAV: Crowley's laugh, the
    werewolf, thunder, rain, footsteps, flasks, hits), plus a few synthesised whooshes and
    clicks, over a quiet music bed. The default bed is a dark ambient drone generated here
    (original, so copyright-free); --music uses a track you supply instead (for example a
    Creative Commons one; credit it in the description as its licence asks).
  * --no-music writes <name>_nomusic.mp4 (game sounds only): add a sound from the app's own
    licensed library when posting (the usual way to use popular music on TikTok / Shorts).
  * --preview 3.0 9.5 writes single frames to work/video/anim/<name>_<t>.png to check by eye.
Output: work/video/anim/<name>.mp4. work/ is not in git: the output contains game art.
"""
import argparse, math, os, random, subprocess, sys, wave
from multiprocessing import Pool

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
OUT = os.path.join(ROOT, 'work', 'video', 'anim')
GAME = os.path.join(ROOT, 'work', 'win_iso', 'disc', 'fs')
SND = os.path.join(ROOT, 'work', 'viewers', 'sounds', 'pc')
W, H, S = 1080, 1920, 2                 # final size; drawing scale (supersampling)
IMPACT = 'C:/Windows/Fonts/impact.ttf'
SERIF_B = 'C:/Windows/Fonts/georgiab.ttf'
MONO = 'C:/Windows/Fonts/consolab.ttf'
_fonts = {}

# the game's pictures: (file, crop box in the 640x480 picture; loading screens lose their text)
PICS = {
    'eyes': ('SPLASH/EREG.BMP', (0, 0, 640, 480)),
    'splash': ('SPLASH/SP256/ISPLASHS.BMP', (0, 0, 640, 480)),
    'monsters': ('SPLASH/SP256/ISPLASHS.BMP', (0, 175, 640, 395)),   # under the logo, above the publisher logos
    'heroes': ('DATA/PIC/IMAGE0.JPG', (0, 80, 640, 375)),
    'wolf': ('DATA/PIC/IMAGE9.JPG', (0, 80, 640, 375)),
    'horde': ('DATA/PIC/IMAGE7.JPG', (0, 90, 640, 375)),
    'lab': ('DATA/PIC/IMAGE13.JPG', (0, 60, 640, 375)),
    'crowley': ('DATA/PIC/IMAGE14.JPG', (0, 60, 640, 375)),
    'cemetery': ('DATA/PIC/IMAGE4.JPG', (0, 100, 640, 375)),
    'roofs': ('DATA/PIC/IMAGE18.JPG', (0, 115, 640, 365)),
    'spider': ('DATA/PIC/IMAGE5.JPG', (0, 80, 640, 365)),
    'tunnel': ('DATA/PIC/IMAGE2.JPG', (0, 60, 640, 375)),
    'boat': ('DATA/PIC/IMAGE8.JPG', (0, 80, 640, 375)),
}
EYES = ((335, 243), (552, 245))          # Crowley's eyes in EREG.BMP
_pics = {}


def font(path, size):
    k = (path, int(size))
    if k not in _fonts:
        _fonts[k] = ImageFont.truetype(path, max(1, int(size)))
    return _fonts[k]


def pic(name):
    if name not in _pics:
        f, box = PICS[name]
        _pics[name] = Image.open(os.path.join(GAME, f)).convert('RGB').crop(box)
    return _pics[name]


# ---------- easing ----------

def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x

def ease_out(x):
    x = clamp(x); return 1 - (1 - x) ** 3

def ease_in_out(x):
    x = clamp(x); return 3 * x * x - 2 * x * x * x

def back_out(x, k=1.9):
    x = clamp(x) - 1; return 1 + (k + 1) * x ** 3 + k * x ** 2

def prog(t, a, b):
    return clamp((t - a) / (b - a)) if b > a else float(t >= a)

def lerp(a, b, x):
    return a + (b - a) * x


# ---------- shared layers (built once per worker) ----------

class World:
    def __init__(self):
        rnd = random.Random(7)
        w, h = W * S, H * S
        fog = np.zeros((h // 8, w // 8), np.float32)
        yy, xx = np.ogrid[:h // 8, :w // 8]
        for _ in range(50):
            cx, cy, r = rnd.random() * w / 8, (0.35 + rnd.random() * 0.65) * h / 8, rnd.uniform(20, 70)
            fog += np.exp(-(((xx - cx) / (r * 2.5)) ** 2 + ((yy - cy) / r) ** 2)) * 0.5
        fog = np.clip(fog * 90, 0, 90).astype(np.uint8)
        self.fog = Image.fromarray(fog, 'L').resize((w, h), Image.BILINEAR).filter(ImageFilter.GaussianBlur(10 * S))
        yy, xx = np.mgrid[0:H, 0:W]
        d = np.sqrt(((xx - W / 2) / (W * 0.62)) ** 2 + ((yy - H / 2) / (H * 0.62)) ** 2)
        self.vignette = np.clip(1.15 - d ** 2 * 0.75, 0.25, 1.0).astype(np.float32)[..., None]
        self.grain = [np.random.default_rng(k).normal(0, 7, (H // 2, W // 2, 1)).astype(np.float32) for k in range(6)]
        g = Image.new('L', (200 * S, 200 * S), 0)
        ImageDraw.Draw(g).ellipse((60 * S, 60 * S, 140 * S, 140 * S), fill=255)
        g = g.filter(ImageFilter.GaussianBlur(30 * S))
        self.glow = Image.merge('RGBA', (Image.new('L', g.size, 255), Image.new('L', g.size, 120),
                                         Image.new('L', g.size, 30), g))
        self.logo = cut_logo()

    def fog_layer(self, img, t, speed=40, color=(120, 110, 130), amount=1.0):
        w, h = img.size
        shift = int(t * speed * S) % w
        f = Image.new('L', (w, h))
        f.paste(self.fog, (shift, 0)); f.paste(self.fog, (shift - w, 0))
        if amount != 1.0:
            f = f.point(lambda v: int(v * amount))
        return Image.composite(Image.new('RGBA', (w, h), color + (255,)), img, f)


def cut_logo():
    """The NIGHTMARE CREATURES logo from the title art, with a transparent background."""
    im = pic('splash').crop((60, 10, 580, 178))
    a = np.asarray(im).astype(np.int32)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    red = np.clip((r - 2.2 * g - 20) * 4, 0, 255)
    lum = (r + g + b) / 3
    white = np.clip((lum - 120) * 3, 0, 255) * (np.arange(a.shape[0])[:, None] < 62)
    alpha = np.maximum(red, white).astype(np.uint8)
    out = im.convert('RGBA')
    out.putalpha(Image.fromarray(alpha, 'L').filter(ImageFilter.GaussianBlur(0.6)))
    return out


# ---------- picture helpers ----------

def kb(name, cx, cy, zoom, size=(W * S, H * S)):
    """Camera on a game picture: centre (cx, cy) as 0..1 of the picture; zoom 1 = full height."""
    im = pic(name)
    iw, ih = im.size
    ow, oh = size
    h = ih / zoom
    w = h * ow / oh
    if w > iw:
        w = iw; h = w * oh / ow
    x0 = clamp(cx * iw - w / 2, 0, iw - w)
    y0 = clamp(cy * ih - h / 2, 0, ih - h)
    return im.resize((int(ow), int(oh)), Image.BICUBIC, box=(x0, y0, x0 + w, y0 + h)).convert('RGBA')


def band(img, name, cy, width, scale=1.0, cx_pic=0.5, fade=180, dim=1.0):
    """The whole picture, full width (x scale), centred at height cy, edges fading to black."""
    im = pic(name)
    iw, ih = im.size
    tw = int(width * scale * S)
    th = int(ih * tw / iw)
    p = im.resize((tw, th), Image.BICUBIC).convert('RGBA')
    m = Image.new('L', (tw, th), 255)
    md = ImageDraw.Draw(m)
    for k in range(int(fade * S)):
        v = int(255 * k / (fade * S))
        md.line((0, k, tw, k), fill=v)
        md.line((0, th - 1 - k, tw, th - 1 - k), fill=v)
    if dim != 1.0:
        p = Image.blend(Image.new('RGBA', p.size, (0, 0, 0, 255)), p, dim)
    x = int(W * S / 2 - tw * cx_pic)
    y = int(cy * S - th / 2)
    img.paste(p, (x, y), m)
    return (x, y, tw / iw)


def backdrop(name, t, cx0, cx1, zoom0, zoom1, t0, t1, blur=0, dim=1.0, cy=0.5):
    x = ease_in_out(prog(t, t0, t1))
    img = kb(name, lerp(cx0, cx1, x), cy, lerp(zoom0, zoom1, x))
    if blur:
        img = img.filter(ImageFilter.GaussianBlur(blur * S))
    if dim != 1.0:
        img = Image.blend(Image.new('RGBA', img.size, (0, 0, 0, 255)), img, dim)
    return img


def framed(img, name, cx, cy, w, h, t_in, t, label='', zoom=1.25, pan=0.5, t_out=None, tilt=0):
    """A game picture in a frame that pops in, slowly zooming inside, with a label under it."""
    p = back_out(prog(t, t_in, t_in + 0.4))
    if t_out is not None:
        p *= 1 - ease_in_out(prog(t, t_out, t_out + 0.3))
    if p <= 0.02:
        return
    zin = zoom + 0.15 * prog(t, t_in, t_in + 6)
    inner = kb(name, pan, 0.5, zin, size=(int(w * S), int(h * S)))
    tile = Image.new('RGBA', (int((w + 24) * S), int((h + 24) * S)), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    td.rounded_rectangle((0, 0, tile.width - 1, tile.height - 1), radius=14 * S, fill=(18, 10, 12, 255),
                         outline=(150, 20, 20, 255), width=5 * S)
    tile.paste(inner, (12 * S, 12 * S))
    if label:
        f = font(IMPACT, 58 * S)
        td.text((tile.width / 2, tile.height - 30 * S), label, font=f, fill=(255, 255, 255, 255), anchor='ms',
                stroke_width=6 * S, stroke_fill=(0, 0, 0, 255))
    if tilt:
        tile = tile.rotate(tilt, expand=True, resample=Image.BICUBIC)
    sw, sh = max(1, int(tile.width * p)), max(1, int(tile.height * p))
    tile = tile.resize((sw, sh), Image.BILINEAR)
    img.alpha_composite(tile, (int(cx * S - sw / 2), int(cy * S - sh / 2)))


def logo(img, world, cx, cy, width, t_in, t, t_out=None, slam=True):
    p = prog(t, t_in, t_in + 0.22)
    if p <= 0:
        return
    sc = (2.2 - 1.2 * ease_out(p)) if slam else back_out(prog(t, t_in, t_in + 0.4))
    if t_out is not None:
        sc *= 1 - ease_in_out(prog(t, t_out, t_out + 0.3))
    if sc <= 0.02:
        return
    lw = int(width * S * sc)
    lh = int(world.logo.height * lw / world.logo.width)
    lg = world.logo.resize((lw, lh), Image.BICUBIC)
    if p < 1:
        lg.putalpha(lg.getchannel('A').point(lambda v: int(v * p)))
    img.alpha_composite(lg, (int(cx * S - lw / 2), int(cy * S - lh / 2)))


def eye_glow(img, world, band_xy, t, strength):
    if strength <= 0:
        return
    x0, y0, sc = band_xy
    for k, (ex, ey) in enumerate(EYES):
        a = strength * (0.75 + 0.25 * math.sin(t * 7 + k))
        g = world.glow.resize((int(world.glow.width * sc * 0.9), int(world.glow.height * sc * 0.6)), Image.BILINEAR)
        g.putalpha(g.getchannel('A').point(lambda v: int(v * a)))
        img.alpha_composite(g, (int(x0 + ex * sc - g.width / 2), int(y0 + ey * sc - g.height / 2)))


def rain(img, t, amount=1.0):
    d = ImageDraw.Draw(img)
    rnd = random.Random(int(t * 30))
    for _ in range(int(140 * amount)):
        x = rnd.random() * W * S
        y = rnd.random() * H * S
        d.line((x, y, x - 14 * S, y + 70 * S), fill=(190, 200, 230, 110), width=2 * S)


def embers(img, t, n=70):
    d = ImageDraw.Draw(img)
    for k in range(n):
        rnd = random.Random(k)
        sp = rnd.uniform(60, 160)
        x = (rnd.random() * W + math.sin(t * rnd.uniform(1, 2) + k) * 30) * S
        y = (H - ((t * sp + rnd.random() * H) % (H + 100))) * S
        r = rnd.uniform(3, 7) * S
        c = (255, rnd.randint(110, 190), 40, rnd.randint(140, 230))
        d.ellipse((x - r, y - r, x + r, y + r), fill=c)


def flash_at(t, times, length=0.35):
    v = 0.0
    for a in times:
        if a <= t < a + length:
            x = (t - a) / length
            v = max(v, (1 - x) * (0.6 + 0.4 * math.sin(x * 40)))
    return v


# ---------- props ----------

def text_pop(img, text, cx, cy, size, t_in, t, path=IMPACT, fill=(255, 255, 255), stroke=10, maxw=0.9, t_out=None):
    """A caption that pops in (overshoot) at t_in and optionally shrinks away at t_out."""
    p = back_out(prog(t, t_in, t_in + 0.35))
    if t_out is not None:
        p *= 1 - ease_out(prog(t, t_out, t_out + 0.25))
    if p <= 0.01:
        return
    f = font(path, size * S)
    dd = ImageDraw.Draw(img)
    words, lines, cur = text.split(), [], ''
    for wd in words:
        tt = (cur + ' ' + wd).strip()
        if dd.textlength(tt, font=f) <= W * S * maxw:
            cur = tt
        else:
            lines.append(cur); cur = wd
    lines.append(cur)
    lh = size * S * 1.1
    bw = int(W * S * 0.98)
    bh = int(lh * len(lines) + size * S)
    layer = Image.new('RGBA', (bw, bh), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    for i, ln in enumerate(lines):
        ld.text((bw / 2, size * S * 0.95 + i * lh), ln, font=f, fill=fill + (255,), anchor='ms',
                stroke_width=stroke * S, stroke_fill=(0, 0, 0, 255))
    sw, sh = max(1, int(bw * p)), max(1, int(bh * p))
    layer = layer.resize((sw, sh), Image.BILINEAR)
    img.alpha_composite(layer, (int(cx * S - sw / 2), int(cy * S - sh / 2)))


def rrect(d, box, r, **kw):
    d.rounded_rectangle([v * S for v in box], radius=r * S, **kw)


def crt(img, cx, cy, sw, sh, t, speed, glitch=0.0, name='heroes'):
    """A CRT monitor playing a game picture in fast-forward (shaking, ghosting, speed lines)."""
    d = ImageDraw.Draw(img)
    x0, y0 = cx - sw / 2, cy - sh / 2
    rrect(d, (x0 - 40, y0 - 40, x0 + sw + 40, y0 + sh + 110), 40, fill=(58, 52, 50, 255), outline=(16, 12, 12, 255), width=6)
    rrect(d, (cx - 90, y0 + sh + 110, cx + 90, y0 + sh + 150), 10, fill=(40, 36, 34, 255))
    rrect(d, (cx - 180, y0 + sh + 145, cx + 180, y0 + sh + 175), 14, fill=(32, 28, 28, 255))
    d.ellipse(((x0 + sw - 20) * S, (y0 + sh + 45) * S, (x0 + sw + 10) * S, (y0 + sh + 75) * S), fill=(200, 40, 40, 255))
    pos = 0.5 + 0.45 * math.sin(t * speed * 0.35)
    jit = (math.sin(t * 50) * 0.01 * speed / 12)
    scr = kb(name, pos + jit, 0.5 + jit, 1.15, size=(int(sw * S), int(sh * S)))
    if speed > 4:                       # ghost of the previous frame: motion smear
        ghost = kb(name, 0.5 + 0.45 * math.sin((t - 0.05) * speed * 0.35), 0.5, 1.15, size=scr.size)
        scr = Image.blend(scr, ghost, 0.45)
    sd = ImageDraw.Draw(scr)
    if speed > 4:
        for k in range(9):
            ly = (sh * 0.15 + k * sh * 0.08 + (t * 300) % 30) * S
            lx = ((k * 137 - t * 2600) % (sw + 300) - 150) * S
            sd.line((lx, ly, lx + 160 * S, ly), fill=(255, 255, 255, 150), width=3 * S)
        sd.text((sw * 0.93 * S, sh * 0.14 * S), '>> x3', font=font(IMPACT, 60 * S), fill=(255, 255, 255, 255),
                anchor='rs', stroke_width=5 * S, stroke_fill=(0, 0, 0, 255))
    for yy in range(0, int(sh * S), 6 * S):
        sd.line((0, yy, sw * S, yy), fill=(0, 0, 0, 60), width=S)
    if glitch > 0:
        arr = np.array(scr)
        for k in range(int(6 * glitch)):
            y = random.randint(0, arr.shape[0] - 20 * S)
            arr[y:y + 14 * S] = np.roll(arr[y:y + 14 * S], random.randint(-40, 40) * S, axis=1)
        scr = Image.fromarray(arr)
    mask = Image.new('L', scr.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, scr.size[0], scr.size[1]), radius=30 * S, fill=255)
    img.paste(scr, (int(x0 * S), int(y0 * S)), mask)


def gauge(img, cx, cy, r, value, t):
    """A speedometer: green, yellow, red; value 0..1 (shakes in the red)."""
    d = ImageDraw.Draw(img)
    box = [(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S]
    d.pieslice(box, 180, 360, fill=(24, 16, 18, 235), outline=(10, 8, 12, 255), width=6 * S)
    for a0, a1, col in ((180, 270, (60, 150, 70, 255)), (270, 315, (210, 170, 50, 255)), (315, 360, (200, 30, 30, 255))):
        d.arc([v + (22 * S if i < 2 else -22 * S) for i, v in enumerate(box)], a0, a1, fill=col, width=26 * S)
    v = value + (math.sin(t * 60) * 0.03 if value > 0.95 else 0)
    ang = math.radians(180 + 180 * clamp(v, 0, 1.05))
    d.line((cx * S, cy * S, (cx + math.cos(ang) * r * 0.8) * S, (cy + math.sin(ang) * r * 0.8) * S), fill=(240, 240, 240, 255), width=10 * S)
    d.ellipse(((cx - 18) * S, (cy - 18) * S, (cx + 18) * S, (cy + 18) * S), fill=(240, 240, 240, 255))
    d.text((cx * S, (cy + 70) * S), f'{int(100 + 200 * clamp(value, 0, 1.0))}% SPEED', font=font(IMPACT, 54 * S),
           fill=(255, 255, 255, 255), anchor='ms', stroke_width=6 * S, stroke_fill=(0, 0, 0, 255))


def panel(img, box, alpha=225):
    d = ImageDraw.Draw(img)
    rrect(d, box, 28, fill=(10, 6, 8, alpha), outline=(150, 20, 20, 255), width=5)


def stamp(img, text, cx, cy, t_in, t, col=(220, 30, 30)):
    p = prog(t, t_in, t_in + 0.18)
    if p <= 0:
        return
    sc = 2.6 - 1.6 * ease_out(p)
    f = font(IMPACT, 190 * S)
    lw = int(ImageDraw.Draw(img).textlength(text, font=f) + 120 * S)
    layer = Image.new('RGBA', (lw, int(300 * S)), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    ld.rounded_rectangle((10 * S, 10 * S, lw - 10 * S, 290 * S), radius=30 * S, outline=col + (255,), width=18 * S)
    ld.text((lw / 2, 225 * S), text, font=f, fill=col + (255,), anchor='ms')
    layer = layer.rotate(-8, expand=True, resample=Image.BICUBIC)
    a = clamp(p * 1.5)
    layer.putalpha(layer.getchannel('A').point(lambda v: int(v * a)))
    sw, sh = int(layer.width * sc), int(layer.height * sc)
    layer = layer.resize((sw, sh), Image.BILINEAR)
    img.alpha_composite(layer, (int(cx * S - sw / 2), int(cy * S - sh / 2)))


def shake(t, at, amount=26, length=0.35):
    p = prog(t, at, at + length)
    if p <= 0 or p >= 1:
        return 0, 0
    k = (1 - p) * amount
    return math.sin(t * 90) * k, math.cos(t * 77) * k


def calendar(img, t, t0, t1, y0=1997, y1=2026, cy=1000):
    lt = t - t0
    yr = int(y0 + (y1 - y0) * ease_in_out(prog(lt, 0.2, 2.6)))
    d = ImageDraw.Draw(img)
    sc = back_out(prog(lt, 0, 0.4)) * (1 - ease_out(prog(t, t1 - 0.4, t1)))
    if sc <= 0.02:
        return
    bw, bh = 520 * sc, 600 * sc
    rrect(d, (540 - bw / 2, cy - bh / 2, 540 + bw / 2, cy + bh / 2), 30 * sc, fill=(225, 214, 190, 255))
    rrect(d, (540 - bw / 2, cy - bh / 2, 540 + bw / 2, cy - bh / 2 + 150 * sc), 30 * sc, fill=(140, 16, 16, 255))
    flip = (lt * 11) % 1
    if lt < 2.6:
        top = cy - bh / 2 + 150 * sc
        d.polygon([((540 - bw / 2) * S, top * S), ((540 + bw / 2) * S, top * S),
                   ((540 + bw / 2) * S, (top + bh * 0.8 * (1 - flip)) * S),
                   ((540 - bw / 2) * S, (top + bh * 0.8 * (1 - flip)) * S)], fill=(240, 232, 212, 255))
    d.text((540 * S, (cy + 120 * sc) * S), str(yr), font=font(IMPACT, 220 * S * sc), fill=(30, 14, 14, 255), anchor='ms')


# ---------- the short: "too fast" ----------

CODE = ['loop:', '  read_input()', '  update_monsters()', '  move_hero()', '  draw_frame()', '  ???', '  goto loop']


def too_fast(world, t):
    flash = 0.0
    # 0-3.4: Crowley's eyes in the dark, the logo slams down, the hook
    if t < 3.5:
        img = Image.new('RGBA', (W * S, H * S), (0, 0, 0, 255))
        z = 1.25 + 0.35 * ease_in_out(prog(t, 0, 3.4))
        bxy = band(img, 'eyes', 1060, W, scale=z, cx_pic=443 / 640, fade=220)
        eye_glow(img, world, bxy, t, 0.4 + 0.6 * prog(t, 0.2, 1.0))
        img = world.fog_layer(img, t, amount=0.6)
        sx, sy = shake(t, 1.0)
        logo(img, world, 540 + sx, 380 + sy, 980, 1.0, t, t_out=3.15)
        text_pop(img, 'THIS 1997 HORROR GAME HAD ONE JOB', 540, 1560, 96, 1.7, t, t_out=3.15)
        flash = 0.5 * flash_at(t, [1.0], 0.25)
    # 3.4-8.4: it ran too fast on PC
    elif t < 8.4:
        sx, sy = shake(t, 5.6, 10, 2.0)
        img = backdrop('wolf', t, 0.35, 0.65, 1.0, 1.15, 3.4, 8.4, blur=6, dim=0.45)
        img = world.fog_layer(img, t, amount=0.5)
        lt = t - 3.4
        cy = 1960 - 1060 * ease_out(prog(lt, 0, 0.6)) + 900 * ease_in_out(prog(t, 7.9, 8.4))
        crt(img, 540 + sx, cy + sy, 820, 600, t, 2 + 12 * ease_in_out(prog(lt, 0.8, 1.8)), glitch=prog(lt, 1.6, 2.5))
        gauge(img, 540, cy + 650, 230, ease_out(prog(lt, 0.8, 1.9)), t)
        text_pop(img, 'ON PC IT RAN WAY TOO FAST', 540, 330, 100, 3.7, t, t_out=8.0)
    # 8.4-11.6: years of complaints, a storm over the cemetery
    elif t < 11.6:
        img = backdrop('cemetery', t, 0.3, 0.6, 1.05, 1.25, 8.4, 11.6, dim=0.6)
        img = world.fog_layer(img, t, amount=0.8)
        rain(img, t)
        calendar(img, t, 8.4, 11.6, cy=1080)
        text_pop(img, 'PLAYERS COMPLAINED FOR DECADES', 540, 330, 96, 8.6, t, t_out=11.3)
        flash = flash_at(t, [8.55, 10.3])
    # 11.6-19.6: Crowley's lab burns; the code, the missing line, the fix
    elif t < 19.6:
        sx, sy = shake(t, 15.8)
        img = backdrop('lab', t, 0.6, 0.45, 1.1, 1.3, 11.6, 19.6, blur=5, dim=0.42)
        embers(img, t)
        lt = t - 11.6
        sc = ease_out(prog(lt, 0, 0.4)) * (1 - ease_out(prog(t, 19.2, 19.6)))
        if sc > 0.02:
            top = 700 + 400 * (1 - sc)
            panel(img, (110 + sx, top + sy, 970 + sx, top + 760 + sy))
            d = ImageDraw.Draw(img)
            f = font(MONO, 54 * S)
            shown = lt * 32
            for i, ln in enumerate(CODE):
                fixed = i == 5 and t > 15.6
                if i == 5:
                    txt = '  wait(1/30 second)' if fixed else ln
                    col = (90, 230, 110) if fixed else ((255, 70, 70) if int(t * 4) % 2 else (120, 30, 30))
                else:
                    txt, col = ln, (205, 200, 195)
                n = len(txt) if fixed else int(clamp(shown - sum(len(x) for x in CODE[:i]), 0, len(txt)))
                d.text(((170 + sx) * S, (top + 110 + i * 95 + sy) * S), txt[:n], font=f, fill=col + (255,))
            if 13.6 < t < 15.6:
                p = ease_in_out(prog(t, 13.6, 14.6))
                mx, my = 760 - 380 * p, 900 + (top + 110 + 5 * 95 - 900 - 15) * p
                d.ellipse(((mx - 90) * S, (my - 90) * S, (mx + 90) * S, (my + 90) * S), outline=(230, 220, 200, 255), width=14 * S)
                d.line(((mx + 64) * S, (my + 64) * S, (mx + 150) * S, (my + 150) * S), fill=(230, 220, 200, 255), width=22 * S)
        text_pop(img, 'THE BUG? NOTHING SLOWED IT DOWN', 540, 330, 96, 12.0, t, t_out=15.5)
        stamp(img, 'FIXED', 540 + sx, 1660 + sy, 15.8, t)
        text_pop(img, 'INSIDE THE ORIGINAL GAME', 540, 330, 100, 16.0, t, t_out=19.3)
        flash = 0.6 * flash_at(t, [15.8], 0.3)
    # 19.6-24: what came next, each on one of the game's paintings
    elif t < 24.0:
        img = backdrop('roofs', t, 0.4, 0.6, 1.0, 1.15, 19.6, 24, blur=8, dim=0.35)
        img = world.fog_layer(img, t, amount=0.5)
        text_pop(img, 'THEN I KEPT GOING...', 540, 300, 110, 19.7, t, t_out=23.7)
        tiles = (('roofs', 'WIDESCREEN', 300, 700, -3), ('horde', '8X SHARPER', 780, 700, 3),
                 ('wolf', 'GAMEPAD', 300, 1280, 2), ('spider', 'CUT CONTENT', 780, 1280, -2))
        for k, (name, lab, cx, cy, tilt) in enumerate(tiles):
            framed(img, name, cx, cy, 420, 470, 20.2 + k * 0.6, t, label=lab, t_out=23.6, tilt=tilt)
    # 24-28: the whole cast of monsters, the logo, the follow
    else:
        x = prog(t, 24, 28)
        img = kb('monsters', lerp(0.3, 0.7, ease_in_out(x)), 0.5, lerp(1.0, 1.1, x))
        img = Image.blend(Image.new('RGBA', img.size, (0, 0, 0, 255)), img, 0.8)
        img = world.fog_layer(img, t, amount=0.6)
        logo(img, world, 540, 330, 980, 24.05, t)
        text_pop(img, "I'M FIXING THE WHOLE GAME", 540, 1330, 104, 24.6, t)
        text_pop(img, 'FOLLOW FOR PART 2', 540, 1560, 96, 25.4, t, fill=(230, 40, 40))
        flash = 0.5 * flash_at(t, [24.05], 0.25)
    img.info['flash'] = flash
    return img


SHORTS = {'too_fast': (too_fast, 28.0)}

# sound: (time, kind, gain[, rate]); kind 'g:NAME' is a game WAV, else a synthesised effect
SFX = {'too_fast': (
    [(0.0, 'g:ADAMLAF', 1.0), (1.0, 'g:BOUM', 1.0), (1.0, 'g:THUNDER', 0.5), (1.7, 'pop', 0.8),
     (3.4, 'whoosh', 0.8), (3.7, 'pop', 0.8), (4.2, 'rev', 0.6), (6.6, 'g:LUGARU2', 0.9),
     (8.4, 'whoosh', 0.8), (8.5, 'g:THUNDER', 1.0), (8.6, 'pop', 0.8), (8.7, 'flips', 0.8),
     (10.25, 'g:THUNDER', 0.7), (11.6, 'whoosh', 0.8), (11.6, 'g:_FIRE', 0.6), (13.6, 'g:_FIRE', 0.6),
     (11.8, 'typing', 0.9), (12.0, 'pop', 0.8), (14.6, 'beep', 0.6), (15.8, 'g:FIOLBOUM', 1.0),
     (15.8, 'g:BOUM', 0.9), (16.0, 'pop', 0.8), (19.6, 'whoosh', 0.8), (19.7, 'pop', 0.8),
     (20.2, 'g:IMPACT', 0.9), (20.8, 'g:IMPACT2', 0.9), (21.4, 'g:CUTBODY', 0.9), (22.0, 'g:IMPACT3', 0.9),
     (22.3, 'g:HOMSPID2', 0.7), (23.6, 'whoosh', 0.8), (24.0, 'g:BOUM', 0.9), (24.1, 'g:WOLF', 1.0),
     (24.6, 'pop', 0.8), (25.4, 'pop', 0.8)]
    # footsteps on cobbles, faster and faster as the game "speeds up" (3.6 s to 8 s)
    + [(3.6 + sum(max(0.07, 0.36 - 0.05 * j) for j in range(i)), 'g:PASPAVE%d' % (1 + i % 2), 0.9)
       for i in range(48) if 3.6 + sum(max(0.07, 0.36 - 0.05 * j) for j in range(i)) < 8.0]
    + [(8.4 + k * 2.4, 'g:__RAIN', 0.5) for k in range(2)]
)}


# ---------- rendering ----------

_world = None


def _init():
    global _world
    _world = World()


def finish(img, t):
    """Halve to the final size, then vignette, film grain and lightning flash."""
    a = np.asarray(img.convert('RGB').reduce(S)).astype(np.float32)
    a *= _world.vignette
    g = _world.grain[int(t * 24) % len(_world.grain)]
    a += np.repeat(np.repeat(g, 2, 0), 2, 1)
    f = img.info.get('flash', 0.0)
    if f > 0:
        a += f * 130
    return np.clip(a, 0, 255).astype(np.uint8)


def _frame(args):
    name, t = args
    random.seed(int(t * 1000))
    return finish(SHORTS[name][0](_world, t), t).tobytes()


def load_wav(name, sr=48000):
    with wave.open(os.path.join(SND, name + '.WAV')) as w_:
        n, ch, sw, rate = w_.getnframes(), w_.getnchannels(), w_.getsampwidth(), w_.getframerate()
        raw = w_.readframes(n)
    if sw == 1:
        x = (np.frombuffer(raw, np.uint8).astype(np.float32) - 128) / 128
    else:
        x = np.frombuffer(raw, np.int16).astype(np.float32) / 32768
    x = x.reshape(-1, ch).mean(1)
    return np.interp(np.arange(int(len(x) * sr / rate)) * rate / sr, np.arange(len(x)), x).astype(np.float32)


def synth_sfx(events, length, sr=48000):
    rng = np.random.default_rng(3)
    out = np.zeros(int(length * sr) + sr, np.float32)

    def add(at, sig):
        i = int(at * sr)
        if i < len(out):
            out[i:i + len(sig)] += sig[:len(out) - i]

    def env(n, a=0.005, r=0.2):
        x = np.arange(n) / sr
        return np.minimum(1, x / a) * np.exp(-x / r)

    for ev in events:
        at, kind, gain = ev[:3]
        if kind.startswith('g:'):
            add(at, load_wav(kind[2:]) * gain)
        elif kind == 'whoosh':
            n = int(0.6 * sr); x = rng.standard_normal(n)
            add(at, np.convolve(x, np.ones(40) / 40, 'same') * np.sin(np.linspace(0, math.pi, n)) ** 2 * 0.5 * gain)
        elif kind == 'pop':
            n = int(0.12 * sr); tt = np.arange(n) / sr
            add(at, np.sin(2 * math.pi * (300 + 500 * tt / 0.12) * tt) * env(n, 0.002, 0.04) * 0.25 * gain)
        elif kind == 'beep':
            n = int(0.5 * sr); tt = np.arange(n) / sr
            add(at, np.sign(np.sin(2 * math.pi * 660 * tt)) * ((tt * 6) % 1 < 0.5) * 0.08 * gain)
        elif kind == 'rev':
            n = int(2.5 * sr); tt = np.arange(n) / sr
            f = 50 + 200 * np.minimum(1, tt / 1.2)
            sig = np.sign(np.sin(2 * math.pi * np.cumsum(f) / sr)) * 0.08 * np.minimum(1, tt / 0.3) * np.minimum(1, (2.5 - tt) / 0.4)
            add(at, np.convolve(sig, np.ones(24) / 24, 'same') * gain)
        elif kind == 'flips':
            for k in range(26):
                n = int(0.05 * sr)
                add(at + k * 0.09, rng.standard_normal(n) * env(n, 0.001, 0.015) * 0.2 * gain)
        elif kind == 'typing':
            for k in range(40):
                n = int(0.03 * sr)
                add(at + k * 0.07 + rng.random() * 0.03, rng.standard_normal(n) * env(n, 0.0005, 0.006) * 0.25 * gain)
    return out[:int(length * sr)]


def synth_music(length, sr=48000):
    """An original dark ambient bed: a low D drone, a slow heartbeat, a distant bell. Quiet."""
    tt = np.arange(int(length * sr)) / sr
    drone = sum(np.sin(2 * math.pi * f * tt + k) * a for k, (f, a) in
                enumerate(((36.7, 0.5), (55.0, 0.3), (73.4, 0.25), (110.0, 0.08), (146.8, 0.05))))
    drone *= 0.6 + 0.4 * np.sin(2 * math.pi * 0.11 * tt)
    beat = np.zeros_like(tt)
    for k in np.arange(0.4, length, 0.95):
        for off, a in ((0, 1.0), (0.22, 0.6)):
            i = int((k + off) * sr); n = int(0.25 * sr)
            if i + n < len(beat):
                x = np.arange(n) / sr
                beat[i:i + n] += np.sin(2 * math.pi * 48 * x) * np.exp(-x / 0.07) * a
    bell = np.zeros_like(tt)
    for k, f in zip(np.arange(1.0, length, 3.4), (293.7, 349.2, 220.0, 311.1, 261.6, 233.1, 293.7, 196.0, 349.2)):
        i = int(k * sr); n = min(int(3.0 * sr), len(bell) - i)
        x = np.arange(n) / sr
        bell[i:i + n] += (np.sin(2 * math.pi * f * x) + 0.4 * np.sin(2 * math.pi * f * 2.76 * x)) * np.exp(-x / 0.9) * 0.25
    m = drone * 0.5 + beat * 0.5 + bell * 0.35
    m *= np.minimum(1, tt / 1.5) * np.minimum(1, (length - tt) / 2.0)
    return (m / np.abs(m).max() * 0.12).astype(np.float32)


def write_wav(path, x, sr=48000):
    x = np.clip(x, -1, 1)
    with wave.open(path, 'wb') as w_:
        w_.setnchannels(1); w_.setsampwidth(2); w_.setframerate(sr)
        w_.writeframes((x * 32767).astype(np.int16).tobytes())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('name', choices=list(SHORTS))
    ap.add_argument('--preview', type=float, nargs='*')
    ap.add_argument('--fps', type=int, default=30)
    ap.add_argument('--jobs', type=int, default=max(1, (os.cpu_count() or 2) - 1))
    ap.add_argument('--music', help='a music file of your own (e.g. Creative Commons) instead of the generated bed')
    ap.add_argument('--music-at', type=float, default=0.0, help='start the music file at this second')
    ap.add_argument('--music-db', type=float, default=-22.0, help='music level (LUFS) under the effects')
    ap.add_argument('--no-music', action='store_true', help='effects only (<name>_nomusic.mp4), to add a sound in TikTok or YouTube')
    ap.add_argument('--audio-only', action='store_true', help='redo the sound over the last rendered picture')
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    fn, length = SHORTS[a.name]
    if a.preview:
        _init()
        for t in a.preview:
            p = os.path.join(OUT, f'{a.name}_{t:05.2f}.png')
            random.seed(int(t * 1000))
            Image.fromarray(finish(fn(_world, t), t)).save(p)
            print(p)
        return
    silent = os.path.join(OUT, a.name + '_video.mp4')
    if not a.audio_only:
        enc = subprocess.Popen(['ffmpeg', '-y', '-v', 'error', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
                                '-r', str(a.fps), '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18',
                                '-pix_fmt', 'yuv420p', silent], stdin=subprocess.PIPE)
        n = int(length * a.fps)
        with Pool(a.jobs, initializer=_init) as pool:
            for i, buf in enumerate(pool.imap(_frame, [(a.name, k / a.fps) for k in range(n)], chunksize=4)):
                enc.stdin.write(buf)
                if i % 150 == 0:
                    print(f'frame {i}/{n}', flush=True)
        enc.stdin.close(); enc.wait()
    sfx = os.path.join(OUT, a.name + '_sfx.wav')
    write_wav(sfx, synth_sfx(SFX.get(a.name, []), length) * 0.8)
    final = os.path.join(OUT, a.name + ('_nomusic.mp4' if a.no_music else '.mp4'))
    if a.no_music:
        subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', silent, '-i', sfx, '-filter_complex',
                        '[1:a]aresample=48000,pan=stereo|c0=c0|c1=c0,loudnorm=I=-14:TP=-1.5[a]', '-map', '0:v', '-map', '[a]',
                        '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-t', f'{length:.2f}', '-movflags', '+faststart', final],
                       check=True)
        print(final)
        return
    if a.music:
        mus_in = ['-ss', str(a.music_at), '-i', a.music]
    else:
        bed = os.path.join(OUT, a.name + '_bed.wav')
        write_wav(bed, synth_music(length))
        mus_in = ['-i', bed]
    # effects normalised to -16 LUFS, music to --music-db (well under them), then mixed and limited
    fc = (f'[1:a]aresample=48000,pan=stereo|c0=c0|c1=c0,loudnorm=I=-16:TP=-2[s];'
          f'[2:a]aresample=48000,aformat=channel_layouts=stereo,loudnorm=I={a.music_db}:TP=-6,'
          f'afade=t=in:d=1,afade=t=out:st={length - 2:.2f}:d=2[m];'
          f'[s][m]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.89[a]')
    subprocess.run(['ffmpeg', '-y', '-v', 'error', '-i', silent, '-i', sfx] + mus_in +
                   ['-filter_complex', fc, '-map', '0:v', '-map', '[a]', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
                    '-t', f'{length:.2f}', '-movflags', '+faststart', final], check=True)
    print(final)


if __name__ == '__main__':
    main()
