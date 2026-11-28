"""VexCraft's cape (the item paints with front and lining below).

Neon pixel art in VexCraft's violets, after the design the founder picked. A crystal V floats in
the middle of a dark cape framed by glowing neon: brackets at the top corners, bars down the sides and a big
chevron across the bottom, with a sparkle above and below the V.

    the V        a crystal V (a lit pink blade and a shadowed purple one) that bobs, with a shine running down it and
                 a glow that breathes
    echoes       violet chevrons ripple out from the V and fade, twice a loop
    the neon     a pulse of light runs along the frame, from the top corners down the sides into the bottom chevron
    sparkles     the two four-point sparkles twinkle in turn; embers drift up

Pixel art at 2 texels per art pixel (40 x 64 art pixels on an HD cape of 80 x 128 texels), coloured from one
violet ramp so it keeps the chunky glow of the design. All code, no images.
"""
import math
import numpy as np
from PIL import Image

from lib import rgb, rgba, to_u8

AW, AH = 40, 64
# the glow ramp, dark to bright: every glowing thing is coloured from it in steps, for the pixel-art look
RAMP = [rgb(c) for c in ('#07030d', '#13051f', '#22083d', '#33095e', '#4b0b8a', '#6a0fc2', '#8f14f0', '#b51cff', '#d93bff',
                         '#f56bff', '#ffa8ff')]
OUTLINE = rgb('#07030d')


def _ramp(x):
    """Intensity 0..1 -> colour, in the ramp's steps."""
    i = np.clip((np.asarray(x) * (len(RAMP) - 1) + 0.25).astype(int), 0, len(RAMP) - 1)
    return np.stack(RAMP)[i]


def _grid():
    return np.meshgrid(np.arange(AW) + 0.5, np.arange(AH) + 0.5)


def _hash(x, y, s):
    v = np.sin(np.asarray(x, np.float32) * 12.9898 + np.asarray(y, np.float32) * 78.233 + s * 37.719) * 43758.5453
    return v - np.floor(v)


def _seg_dist(X, Y, a, b):
    """Distance from each pixel to the segment a-b, and how far along it (0..1)."""
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    s = np.clip(((X - ax) * dx + (Y - ay) * dy) / (dx * dx + dy * dy), 0, 1)
    return np.hypot(X - (ax + s * dx), Y - (ay + s * dy)), s


def _path(X, Y, pts):
    """Distance to a polyline and the position along it (0..1 over its whole length)."""
    lens = [math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:])]
    total = sum(lens)
    best = np.full(X.shape, 1e9, np.float32)
    along = np.zeros(X.shape, np.float32)
    acc = 0.0
    for (a, b), L in zip(zip(pts, pts[1:]), lens):
        d, s = _seg_dist(X, Y, a, b)
        closer = d < best
        best = np.where(closer, d, best)
        along = np.where(closer, (acc + s * L) / total, along)
        acc += L
    return best, along


def _chevron(X, Y, cx, top, bot, half, thick):
    """A V-shaped band: from (cx - half, top) down to (cx, bot) and up to (cx + half, top)."""
    d1, _ = _seg_dist(X, Y, (cx - half, top), (cx, bot))
    d2, _ = _seg_dist(X, Y, (cx + half, top), (cx, bot))
    return np.minimum(d1, d2) < thick


def front(W, H, f, N):
    """The outside of the cape (W x H texels), frame f of N."""
    t = f / N
    X, Y = _grid()
    cx = AW / 2
    # the background: near black, a little violet towards the edges and the bottom
    edge = np.minimum(X, AW - X) / (AW / 2)
    light = 0.12 * (1 - edge) + 0.08 * np.clip((Y / AH - 0.6) * 2.5, 0, 1)
    light = light + 0.05 * (_hash(np.floor(X / 2), np.floor(Y / 2), 3) > 0.7)
    # ---- the neon frame, with a pulse running from the top corners down the sides into the bottom chevron
    run = t % 1.0

    def neon(light, d, w, level, glow=0.45):
        """A neon line: a solid core of width w at `level`, and a glow falling off round it."""
        core = np.where(d < w, level, 0)
        halo = np.clip(1 - (d - w) / 3.2, 0, 1) * level * glow
        return np.maximum(light, np.maximum(core, halo))
    for side in (-1, 1):
        x_out = cx + side * (AW / 2 - 2.2)
        d, along = _path(X, Y, [(x_out, 3.0), (x_out, 8.0), (cx + side * 9.5, 16.0)])            # the top corner bracket
        light = neon(light, d, 1.9, 0.66 + 0.34 * np.clip(1 - along * 1.3, 0, 1))
        d, along = _path(X, Y, [(x_out, 19.0), (x_out, 31.0)])                                   # the upper side bar
        light = neon(light, d, 1.7, 0.5 + 0.12 * (1 - along))
        d, along = _path(X, Y, [(x_out, 37.0), (x_out, 52.5), (cx, 62.0)])                      # down into the bottom chevron
        light = neon(light, d, 2.2, 0.58 + 0.42 * np.clip((along - 0.45) * 2.2, 0, 1), 0.6)
        full = [(x_out, 3.0), (x_out, 8.0), (cx + side * 9.5, 16.0), (x_out, 19.0), (x_out, 31.0), (x_out, 37.0), (x_out, 52.5), (cx, 62.0)]
        d, along = _path(X, Y, full)
        pulse = np.clip(1 - np.abs(along - run) / 0.08, 0, 1)
        light = np.where((d < 2.3) & (light > 0.35), np.maximum(light, 0.5 + 0.5 * pulse), light)
    # the inner chevrons above the bottom one, fainter, breathing
    breathe = 0.5 + 0.5 * math.sin(2 * math.pi * t)
    for k, (tp, bt, hf) in enumerate(((46.0, 57.0, 14.0), (49.5, 53.5, 8.0))):
        d1, _ = _seg_dist(X, Y, (cx - hf, tp), (cx, bt))
        d2, _ = _seg_dist(X, Y, (cx + hf, tp), (cx, bt))
        light = neon(light, np.minimum(d1, d2), 1.1, (0.42 - 0.08 * k) + 0.18 * breathe, 0.5)
    # ---- echoes rippling out from the V: dim strokes either side, like the wings of the V
    vy = 24.0 + math.sin(2 * math.pi * t) * 1.0                      # the V's top edge (it bobs)
    for k in range(2):
        p = (t * 2 + k * 0.5) % 1.0
        grow = 1 + p * 0.5
        d1, _ = _seg_dist(X, Y, (cx - 15 * grow, vy - 1 - p * 4), (cx - 3, vy + 20 + p * 5))
        d2, _ = _seg_dist(X, Y, (cx + 15 * grow, vy - 1 - p * 4), (cx + 3, vy + 20 + p * 5))
        light = neon(light, np.minimum(d1, d2), 0.8, 0.5 * (1 - p), 0.4)
    halo = np.clip(1 - np.hypot((X - cx) / 14, (Y - (vy + 9)) / 12), 0, 1) ** 1.5
    light = np.maximum(light, halo * (0.22 + 0.12 * breathe))
    col = _ramp(light)
    # ---- the crystal V
    top, bot = vy, vy + 19
    shine = (t * 1.4) % 1.4
    for sign in (-1, 1):
        ot, it_ = cx + sign * 14.0, cx + sign * 8.0
        v = np.clip((Y - top) / (bot - top), 0, 1)
        a_edge = ot + (cx - ot) * v
        b_edge = it_ + (cx - it_) * v
        lo, hi = np.minimum(a_edge, b_edge), np.maximum(a_edge, b_edge)
        m = (Y >= top) & (Y <= bot) & (X >= lo - 0.5) & (X <= hi + 0.5)
        mid = (a_edge + b_edge) / 2
        outer = (X - mid) * sign > 0
        if sign < 0:
            c = np.where(outer[..., None], _ramp(0.7 + 0.2 * (1 - v)), _ramp(0.9 + 0.1 * (1 - v)))
        else:
            c = np.where(outer[..., None], _ramp(0.5 + 0.15 * (1 - v)), _ramp(0.68 + 0.1 * (1 - v)))
        sh = np.abs(v - (shine - 0.2)) < 0.09
        c = np.where((sh & m)[..., None], RAMP[-1], c)
        col = np.where(m[..., None], c, col)
        rim = m & (np.abs(X - b_edge) < 0.9) & (v < 0.85)          # a dark line inside each blade, so the two read apart
        col = np.where(rim[..., None], RAMP[3], col)
    # ---- the sparkles: small four-point stars, bright in the middle and fading along the arms, twinkling in turn
    for i, sy in enumerate((16.0, 49.0)):
        tw = max(0.0, math.sin(2 * math.pi * (t * 2 + i * 0.5)))
        arm = 1.0 + 2.0 * tw
        dx, dy = np.abs(X - cx), np.abs(Y - sy)
        glow = np.clip(1 - np.hypot(dx, dy) / (2.5 + 2 * tw), 0, 1)
        col = np.where((glow > 0)[..., None], np.maximum(col, _ramp(0.35 + 0.35 * glow * tw)), col)
        r = np.where(dx < 0.6, dy, np.where(dy < 0.6, dx, 99))
        star = r < arm + 0.5
        col = np.where(star[..., None], _ramp(np.clip(1.0 - r / (arm + 1.5) * 0.55, 0, 1) * (0.6 + 0.4 * tw)), col)
    # ---- embers drifting up
    for i in range(10):
        ex = 6 + _hash(i, 1, 2) * (AW - 12)
        ey = AH - 4 - ((t + _hash(i, 2, 3)) % 1.0) * 40
        m = (np.floor(X) == math.floor(ex)) & (np.floor(Y) == math.floor(ey))
        col = np.where(m[..., None], _ramp(0.8), col)
    e = np.minimum(np.minimum(X, AW - X), np.minimum(Y, AH - Y))
    col = np.where((e < 0.6)[..., None], OUTLINE, col)
    img = rgba(np.clip(col, 0, 1), 1.0)
    return np.asarray(Image.fromarray(to_u8(img), 'RGBA').resize((W, H), Image.NEAREST), np.float32) / 255


def lining(W, H, f, N):
    """The inside: the same cape, dark."""
    img = front(W, H, f, N)
    img[..., :3] *= 0.38
    return img


CAPE = dict(id='cape_vexcraft', name='VexCraft Cape', collection='vexcraft', rarity='mythic', paint=front, back=lining,
            description="VexCraft's partner cape: a crystal V floating in glowing neon, with echoes rippling out of it, light "
                        'running round the frame and sparkles twinkling above and below.',
            frames=24, frameTime=90, edge='#07030d', special=True, hd=True)
