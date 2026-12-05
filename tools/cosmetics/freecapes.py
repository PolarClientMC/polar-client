"""Free cape week (winter): capes made from players' suggestions.

- Sakura Ribbon: a dark plum cape with pink ribbon bows, a big sakura blossom, a branch in bloom and petals drifting down.
- Sunny Cub: a sunny yellow cape with a wavy blue and orange frame, a happy polar bear cub and twinkling stars.
- Peace & Smiles: a player's own photo (assets/peace.png, 400 x 640, the cape's 10:16) with a pink frame, floating
  hearts and a sparkle by the peace sign.

All HD (8 texels per pixel). The photo capes are code-only: a player's own photo goes to them with a code.
Only the photo capes are registered for now (SHIP); the other two are drafts. Shapes are drawn as distances, so they stay smooth at both sizes.
Registered in capes.ITEMS from build.py.
"""
import math
import os

import numpy as np
from PIL import Image

from lib import rgb, add_light

_HERE = os.path.dirname(os.path.abspath(__file__))


# ---------------------------------------------------------------- drawing helpers (normalised coordinates)

def _grid(W, H):
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    return (x + 0.5) / W, (y + 0.5) / H


def _cov(d, W):
    """Coverage of a shape from its signed distance d (in cape widths): soft by one texel."""
    return np.clip(0.5 - d * W, 0, 1)


def _paint(img, colour, a):
    a = np.clip(a, 0, 1)[..., None]
    img[..., :3] = img[..., :3] * (1 - a) + rgb(colour) * a
    return img


def _circle(u, v, cx, cy, r, aspect):
    # aspect: H / W, so circles stay round on the tall cape
    return np.hypot(u - cx, (v - cy) * aspect) - r


def _ellipse(u, v, cx, cy, rx, ry, aspect, angle=0.0):
    du, dv = u - cx, (v - cy) * aspect
    c, s = math.cos(angle), math.sin(angle)
    a, b = du * c + dv * s, -du * s + dv * c
    k = np.hypot(a / rx, b / ry)
    return (k - 1) * min(rx, ry)


def _heart(u, v, cx, cy, size, aspect):
    """A heart about 2 x size wide: two round lobes on top of a point."""
    lobes = np.minimum(_circle(u, v, cx - size * 0.48, cy - size * 0.2 / aspect, size * 0.55, aspect),
                       _circle(u, v, cx + size * 0.48, cy - size * 0.2 / aspect, size * 0.55, aspect))
    # the point: below the line through the lobes, inside two slanted edges
    x, y = u - cx, (v - cy) * aspect
    k = 1 / math.hypot(1, 0.95)
    tri = np.maximum(np.maximum((x * 0.95 + y - size * 0.95) * k, (-x * 0.95 + y - size * 0.95) * k), -(y + size * 0.15))
    return np.minimum(lobes, tri)


def _flower(img, u, v, cx, cy, r, aspect, W, petal, middle, spin=0.0, alpha=1.0):
    """A five-petal sakura blossom: notched petals and a darker middle with stamens."""
    a = np.zeros(u.shape, np.float32)
    for i in range(5):
        ang = spin + i * 2 * math.pi / 5 - math.pi / 2
        px, py = cx + math.cos(ang) * r * 0.55, cy + math.sin(ang) * r * 0.55 / aspect
        d = _ellipse(u, v, px, py, r * 0.5, r * 0.38, aspect, ang)
        # the notch at the petal's tip
        nx, ny = cx + math.cos(ang) * r * 1.02, cy + math.sin(ang) * r * 1.02 / aspect
        d = np.maximum(d, -_circle(u, v, nx, ny, r * 0.13, aspect))
        a = np.maximum(a, _cov(d, W))
    _paint(img, petal, a * alpha)
    # a lighter wash towards the tips, a darker heart
    rr = np.hypot(u - cx, (v - cy) * aspect) / max(r, 1e-6)
    _paint(img, '#ffe3ee', a * np.clip(rr - 0.55, 0, 0.45) * alpha)
    _paint(img, middle, _cov(_circle(u, v, cx, cy, r * 0.24, aspect), W) * alpha)
    _paint(img, '#ffd27a', _cov(_circle(u, v, cx, cy, r * 0.09, aspect), W) * alpha)
    return img


def _ring(u, v, cx, cy, rx, ry, aspect, width, angle=0.0):
    return np.abs(_ellipse(u, v, cx, cy, rx, ry, aspect, angle)) - width


def _seg(u, v, ax, ay, bx, by, aspect, width):
    pu, pv = u - ax, (v - ay) * aspect
    du, dv = bx - ax, (by - ay) * aspect
    t = np.clip((pu * du + pv * dv) / (du * du + dv * dv + 1e-9), 0, 1)
    return np.hypot(pu - du * t, pv - dv * t) - width


def _bow(img, u, v, cx, cy, s, aspect, W, colour):
    """A ribbon bow: two loops, a knot and two tails."""
    a = np.zeros(u.shape, np.float32)
    for side in (-1, 1):
        a = np.maximum(a, _cov(_ring(u, v, cx + side * s * 0.55, cy, s * 0.5, s * 0.3, aspect, s * 0.07, side * 0.35), W))
        a = np.maximum(a, _cov(_seg(u, v, cx + side * s * 0.08, cy + s * 0.12 / aspect, cx + side * s * 0.45, cy + s * 0.75 / aspect, aspect, s * 0.07), W))
    a = np.maximum(a, _cov(_circle(u, v, cx, cy, s * 0.14, aspect), W))
    return _paint(img, colour, a)


def _frame(img, u, v, aspect, W, inset, colour, width):
    # a rectangle outline 'inset' from the edges (in widths)
    du = np.minimum(u - inset, 1 - inset - u)
    dv = np.minimum(v - inset / aspect, 1 - inset / aspect - v) * aspect
    inside = np.minimum(du, dv)
    return _paint(img, colour, _cov(np.abs(inside) - width, W))


def _hash(i, k):
    return (math.sin(i * 12.9898 + k * 78.233) * 43758.5453) % 1.0


# ---------------------------------------------------------------- Sakura Ribbon

def sakura(W, H, f, N):
    u, v = _grid(W, H)
    A = H / W
    t = f / N
    img = np.zeros((H, W, 4), np.float32)
    img[..., 3] = 1
    # deep plum, a little lighter in the middle
    glow = np.exp(-(((u - 0.5) * 1.6) ** 2 + ((v - 0.52) * 1.2) ** 2) * 3)
    img[..., :3] = rgb('#160c13') * (1 - glow[..., None]) + rgb('#2e1726') * glow[..., None]
    # a double pink frame
    _frame(img, u, v, A, W, 0.06, '#e58fb0', 0.012)
    _frame(img, u, v, A, W, 0.1, '#7a3a57', 0.006)
    # a bow on the frame at the top and a small one at the bottom
    _bow(img, u, v, 0.5, 0.085, 0.16, A, W, '#f4a7c4')
    _bow(img, u, v, 0.5, 0.94, 0.09, A, W, '#e58fb0')
    # a branch in bloom from the lower left corner
    for (ax, ay, bx, by, wd) in ((0.08, 0.86, 0.3, 0.72, 0.022), (0.3, 0.72, 0.44, 0.7, 0.014), (0.3, 0.72, 0.36, 0.6, 0.012)):
        _paint(img, '#4a2533', _cov(_seg(u, v, ax, ay, bx, by, A, wd), W))
    for (cx, cy, r) in ((0.3, 0.72, 0.09), (0.44, 0.69, 0.065), (0.36, 0.59, 0.06), (0.16, 0.8, 0.07)):
        _flower(img, u, v, cx, cy, r, A, W, '#f6a8c4', '#c2457a', spin=cx * 7)
    # the big blossom, turning slowly, with a soft halo
    halo = np.exp(-(np.hypot(u - 0.56, (v - 0.4) * A) / 0.3) ** 2)
    img = add_light(img, np.broadcast_to(rgb('#ff8fb8'), (H, W, 3)), halo * 0.22)
    _flower(img, u, v, 0.56, 0.4, 0.27, A, W, '#f7b3cc', '#c2457a', spin=2 * math.pi / 5 * t)
    # a heart that beats in the upper right
    beat = 1 + 0.18 * max(0.0, math.sin(2 * math.pi * t * 2)) ** 4
    _paint(img, '#ff9cc2', _cov(_heart(u, v, 0.8, 0.2, 0.055 * beat, A), W))
    # petals drifting down and sideways (loop seamlessly)
    for i in range(14):
        px = (_hash(i, 1) + 0.15 * math.sin(2 * math.pi * (t + _hash(i, 2)))) % 1.0
        py = (_hash(i, 3) + t) % 1.0
        d = _ellipse(u, v, px, py, 0.028, 0.017, A, 2 * math.pi * (t + _hash(i, 4)))
        _paint(img, '#f6a8c4', _cov(d, W) * 0.9)
    return img


def sakura_lining(W, H, f, N):
    img = sakura(W, H, f, N)
    img[..., :3] *= 0.4
    return img


# ---------------------------------------------------------------- Sunny Cub

def sunny(W, H, f, N):
    u, v = _grid(W, H)
    A = H / W
    t = f / N
    img = np.zeros((H, W, 4), np.float32)
    img[..., 3] = 1
    # sunny yellow with soft rays turning behind the cub
    ang = np.arctan2((v - 0.45) * A, u - 0.5)
    rays = 0.5 + 0.5 * np.cos(ang * 12 + 2 * math.pi * t)
    img[..., :3] = rgb('#ffd83a') * (1 - 0.12 * rays[..., None]) + rgb('#fff3a6') * (0.12 * rays[..., None])
    # a wavy frame: blue outside, orange inside, a white line between
    wave = 0.012 * np.sin((u + v) * 60)
    edge = np.minimum(np.minimum(u, 1 - u), np.minimum(v, 1 - v) * A) + wave
    _paint(img, '#ff9a2e', _cov(edge - 0.12, W))
    _paint(img, '#ffffff', _cov(np.abs(edge - 0.075) - 0.008, W))
    _paint(img, '#3fa9e6', _cov(edge - 0.06, W))
    # stars that twinkle in turn
    for i, (sx, sy) in enumerate(((0.22, 0.14), (0.78, 0.13), (0.2, 0.8), (0.8, 0.79), (0.36, 0.89), (0.64, 0.9), (0.5, 0.12), (0.5, 0.78))):
        tw = 0.5 + 0.5 * math.sin(2 * math.pi * (t * 2 + i / 8))
        r = 0.06 + 0.035 * tw
        du, dv = np.abs(u - sx), np.abs(v - sy) * A
        star = np.clip(1 - (du * dv) ** 0.5 / (r * 0.22), 0, 1) * np.clip(1 - np.hypot(du, dv) / r, 0, 1)
        _paint(img, '#ff8a1f' if i % 2 else '#ffffff', np.clip(star * 2.2, 0, 1) * (0.5 + 0.5 * tw))
    # the cub, bobbing gently
    cy = 0.47 + 0.012 * math.sin(2 * math.pi * t)
    cx = 0.5
    outline = '#6b7c93'
    for side in (-1, 1):  # ears
        ex, ey = cx + side * 0.26, cy - 0.17
        _paint(img, outline, _cov(_circle(u, v, ex, ey, 0.105, A), W))
        _paint(img, '#ffffff', _cov(_circle(u, v, ex, ey, 0.085, A), W))
        _paint(img, '#ffb3c7', _cov(_circle(u, v, ex, ey, 0.045, A), W))
    _paint(img, outline, _cov(_ellipse(u, v, cx, cy, 0.36, 0.3, A), W))
    _paint(img, '#ffffff', _cov(_ellipse(u, v, cx, cy, 0.34, 0.28, A), W))
    # muzzle
    _paint(img, '#f1f4f8', _cov(_ellipse(u, v, cx, cy + 0.07, 0.15, 0.11, A), W))
    # happy closed eyes (little arcs), a blink of sparkle between them
    for side in (-1, 1):
        ex, ey = cx + side * 0.13, cy - 0.03
        arc = _ring(u, v, ex, ey + 0.015, 0.06, 0.045, A, 0.013)
        arc = np.maximum(arc, -((ey - v) * A))  # only the top half
        _paint(img, '#2a2f3a', _cov(arc, W))
        _paint(img, '#ff9db5', _cov(_ellipse(u, v, cx + side * 0.21, cy + 0.06, 0.055, 0.03, A), W) * 0.8)
    # nose and an open smile with its tongue out
    _paint(img, '#2a2f3a', _cov(_ellipse(u, v, cx, cy + 0.035, 0.045, 0.03, A), W))
    mouth = _ellipse(u, v, cx, cy + 0.1, 0.075, 0.05, A)
    mouth = np.maximum(mouth, -((v - (cy + 0.095)) * A))  # the lower half
    _paint(img, '#3a1f2a', _cov(mouth, W))
    tongue = np.maximum(_ellipse(u, v, cx, cy + 0.13, 0.045, 0.035, A), _ellipse(u, v, cx, cy + 0.1, 0.075, 0.05, A))
    _paint(img, '#ff7a9a', _cov(tongue, W))
    return img


def sunny_lining(W, H, f, N):
    img = sunny(W, H, f, N)
    img[..., :3] *= 0.45
    return img


# ---------------------------------------------------------------- Peace & Smiles (from a photo)

_PHOTO = Image.open(os.path.join(_HERE, 'assets', 'peace.png')).convert('RGB')


def peace(W, H, f, N):
    u, v = _grid(W, H)
    A = H / W
    t = f / N
    img = np.asarray(_PHOTO.resize((W, H), Image.LANCZOS), np.float32) / 255
    img = np.clip((img - 0.5) * 1.08 + 0.52, 0, 1)
    img = np.dstack([img, np.ones((H, W), np.float32)])
    # a sparkle by the peace sign (about 12 %, 22 % of the photo), popping in and out
    sx, sy = 0.2, 0.18
    pulse = max(0.0, math.sin(math.pi * ((t * 2) % 1.0))) ** 2
    r = 0.07 + 0.05 * pulse
    du, dv = np.abs(u - sx), np.abs(v - sy) * A
    star = np.clip(1 - (du * dv) ** 0.5 / (r * 0.2), 0, 1) * np.clip(1 - np.hypot(du, dv) / r, 0, 1)
    img = add_light(img, np.broadcast_to(rgb('#fff0f6'), (H, W, 3)), np.clip(star * (0.4 + 0.6 * pulse), 0, 1))
    # little hearts floating up the edges
    for i in range(5):
        side = 0.1 if i % 2 == 0 else 0.9
        hy = 1.05 - ((t + i / 5) % 1.0) * 1.1
        hx = side + 0.025 * math.sin(2 * math.pi * (t * 2 + i / 5))
        fade = min(1.0, (1.05 - hy) * 4) * min(1.0, (hy + 0.05) * 4)
        if side > 0.5:  # on the right they pass by her face: keep clear of it
            fade *= min(1.0, abs(hy - 0.3) / 0.08) if abs(hy - 0.3) < 0.2 else 1.0
        _paint(img, '#ff8fb8', _cov(_heart(u, v, hx, hy, 0.045, A), W) * max(0.0, fade))
    # a pink frame
    _frame(img, u, v, A, W, 0.012, '#ff9cc2', 0.012)
    return img


def peace_lining(W, H, f, N):
    img = peace(W, H, f, N)
    img[..., :3] *= 0.35
    return img


CAPES = [
    dict(id='cape_sakura_ribbon', name='Sakura Ribbon', collection='cute', rarity='epic', paint=sakura, back=sakura_lining,
         description='Pink ribbon bows, a blossom in bloom and sakura petals drifting down a dark plum cape.',
         frames=20, frameTime=100, edge='#160c13', hd=True),
    dict(id='cape_sunny_cub', name='Sunny Cub', collection='cute', rarity='epic', paint=sunny, back=sunny_lining,
         description='A happy polar bear cub on a sunny cape, with a wavy frame and twinkling stars.',
         frames=16, frameTime=100, edge='#3fa9e6', hd=True),
    dict(id='cape_peace', name='Peace & Smiles', collection='cute', rarity='epic', paint=peace, back=peace_lining,
         description='A peace sign and a smile, with hearts floating up the sides.',
         frames=16, frameTime=100, edge='#1c1418', hd=True, special=True),
]


SHIP = [c for c in CAPES if c['id'] in ('cape_peace',)]


# ---------------------------------------------------------------- Sunset Falls (from a suggested pixel painting)

_FALLS = Image.open(os.path.join(_HERE, 'assets', 'sunsetfalls.png')).convert('RGB')
_FALLS_PX = 40, 64  # its own pixel grid, kept crisp
_FALLS_BASE = np.asarray(_FALLS.resize(_FALLS_PX, Image.BOX), np.float32) / 255


def _region(x0, x1, y0, y1):
    W, H = _FALLS_PX
    return slice(int(y0 * H), int(y1 * H)), slice(int(x0 * W), int(x1 * W))


def sunsetfalls(W, H, f, N):
    t = f / N
    px = _FALLS_BASE.copy()
    gw, gh = _FALLS_PX
    # the waterfall flows: its pixels move down a row at a time and wrap
    ys, xs = _region(0.2, 0.37, 0.64, 0.99)
    fall = px[ys, xs]
    lum = fall.mean(2)
    water = (fall[..., 2] > fall[..., 0] + 0.08) | (lum > 0.62)
    shift = int(round(t * fall.shape[0])) % fall.shape[0]
    rolled = np.roll(fall, shift, axis=0)
    fall[water & np.roll(water, shift, axis=0)] = rolled[water & np.roll(water, shift, axis=0)]
    px[ys, xs] = fall
    # the lake shimmers: each row of the reflection slides a pixel back and forth
    ys, xs = _region(0.62, 1.0, 0.86, 1.0)
    lake = px[ys, xs].copy()
    for r in range(lake.shape[0]):
        k = int(round(math.sin(2 * math.pi * (t * 2 + r / 3))))
        px[ys.start + r, xs] = np.roll(lake[r], k, axis=0)
    # the stars twinkle in turn (the brightest pixels of the upper sky)
    sky = px[:int(gh * 0.28)]
    bright = np.argwhere(sky.mean(2) > 0.72)
    for i, (y, x) in enumerate(bright):
        tw = 0.5 + 0.5 * math.sin(2 * math.pi * (t * 2 + _hash(int(x) * 31 + int(y), 5)))
        sky[y, x] = np.clip(sky[y, x] * (0.55 + 0.6 * tw), 0, 1)
    img = np.asarray(Image.fromarray((np.clip(px, 0, 1) * 255).astype(np.uint8)).resize((W, H), Image.NEAREST), np.float32) / 255
    img = np.dstack([img, np.ones((H, W), np.float32)])
    # the sun glows a little stronger and softer
    u, v = _grid(W, H)
    A = H / W
    glow = np.exp(-(np.hypot(u - 0.62, (v - 0.53) * A) / 0.22) ** 2) * (0.18 + 0.1 * math.sin(2 * math.pi * t))
    img = add_light(img, np.broadcast_to(rgb('#ffb347'), (H, W, 3)), glow)
    return img


def sunsetfalls_lining(W, H, f, N):
    img = sunsetfalls(W, H, f, N)
    img[..., :3] *= 0.4
    return img


CAPES.append(dict(id='cape_sunset_falls', name='Sunset Falls', collection='nature', rarity='epic', paint=sunsetfalls,
                  back=sunsetfalls_lining, description='A waterfall pouring off a cliff at sunset, with twinkling stars and a shimmering lake.',
                  frames=16, frameTime=110, edge='#2a1838', hd=True))
SHIP.append(CAPES[-1])


# ---------------------------------------------------------------- Silver Crown (a player's suggestion, drawn as pixel art)

_CROWN = [
    'X....X....X',
    'XX..X.X..XX',
    'X.XX...XX.X',
    'X.........X',
    'XXXXXXXXXXX',
]

def _crown_grid():
    """The design on a 20 x 32 pixel grid (vanilla x2): RGB 0..1, plus where the crown and sparkles sit."""
    gw, gh = 20, 32
    rng = np.random.RandomState(41)
    shades = np.array([rgb('#0d0d10'), rgb('#141418'), rgb('#1b1b20'), rgb('#111114')], np.float32)
    px = shades[rng.randint(0, 4, (gh, gw))]
    silver, light = rgb('#c9c9cf'), rgb('#ececf0')
    # the collar band: a V that dips in the middle, light on top
    for x in range(gw):
        y = 2 + max(0, 3 - abs(x - 9.5) // 2) if abs(x - 9.5) < 6 else 2
        y = int(y)
        px[y, x] = light
        px[y + 1, x] = silver
    # the crown in the middle
    cx, cy = 4, 13
    crown = np.zeros((gh, gw), bool)
    for r, row in enumerate(_CROWN):
        for c, ch in enumerate(row):
            if ch == 'X':
                px[cy + r, cx + c] = light
                crown[cy + r, cx + c] = True
    # the hem: a checked silver edge
    for x in range(gw):
        px[gh - 1, x] = silver if x % 2 == 0 else light
        px[gh - 2, x] = light
        px[gh - 3, x] = silver if x % 2 == 1 else px[gh - 3, x]
    for y in (22, 23):  # little silver ticks on the sides
        px[y, 0] = silver
        px[y, gw - 1] = silver
    return px, crown, [(14, 9), (4, 23)]


_CROWN_PX, _CROWN_MASK, _SPARKLES = _crown_grid()


def silvercrown(W, H, f, N):
    t = f / N
    px = _CROWN_PX.copy()
    gh, gw = px.shape[:2]
    # the two sparkles: a plus that grows and fades in turn
    for i, (x, y) in enumerate(_SPARKLES):
        tw = 0.5 + 0.5 * math.sin(2 * math.pi * (t + i / 2))
        px[y, x] = rgb('#ffffff') * (0.6 + 0.4 * tw)
        if tw > 0.35:
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                px[y + dy, x + dx] = rgb('#d8d8de') * (0.5 + 0.5 * tw)
    img = np.asarray(Image.fromarray((np.clip(px, 0, 1) * 255).astype(np.uint8)).resize((W, H), Image.NEAREST), np.float32) / 255
    img = np.dstack([img, np.ones((H, W), np.float32)])
    # a shine sliding across the crown, once a loop
    u, v = _grid(W, H)
    mask = np.asarray(Image.fromarray(_CROWN_MASK.astype(np.uint8) * 255).resize((W, H), Image.NEAREST), np.float32) / 255
    band = np.exp(-((u + v * 0.5 - (-0.3 + 1.9 * t)) / 0.06) ** 2) * mask
    img = add_light(img, np.broadcast_to(rgb('#ffffff'), (H, W, 3)), np.clip(band, 0, 1))
    return img


def silvercrown_lining(W, H, f, N):
    img = silvercrown(W, H, f, N)
    img[..., :3] *= 0.6
    return img


CAPES.append(dict(id='cape_silver_crown', name='Silver Crown', collection='royal', rarity='epic', paint=silvercrown,
                  back=silvercrown_lining, description='A black cape with a silver collar and hem, a crown that catches the light and two sparkles.',
                  frames=12, frameTime=110, edge='#0d0d10', hd=True))
SHIP.append(CAPES[-1])
