"""Shard Hosting's cape: Shard's own crystal (their logo, assets/shard_logo.png) glowing over cracked dark glass,
light pulsing down the cracks, little shards drifting up past it and sparkles twinkling like the ones in their logo.
HD (8 texels per pixel), 20 frames. Part of Shard's set (shardhost.py).
"""
import math
import os

import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
LOGO = Image.open(os.path.join(HERE, 'assets', 'shard_logo.png')).convert('RGBA')   # 121 x 189, the logo's shard

CYAN = np.array((95, 225, 255)) / 255
LIGHT = np.array((138, 212, 255)) / 255
BG0, BG1 = np.array((3, 20, 42)) / 255, np.array((6, 10, 30)) / 255


def _voronoi_edges(W, H, n, seed):
    rng = np.random.default_rng(seed)
    pts = rng.random((n, 2)) * [W, H]
    y, x = np.mgrid[0:H, 0:W].astype(np.float32) + 0.5
    d = np.stack([np.hypot(x - px, y - py) for px, py in pts])
    d.sort(axis=0)
    return d[1] - d[0]


def _paste(img, sprite, cx, cy):
    """Alpha-composites an RGBA PIL sprite centred on (cx, cy) into img (H x W x 4 floats)."""
    H, W = img.shape[:2]
    s = np.asarray(sprite, np.float32) / 255
    h, w = s.shape[:2]
    x0, y0 = int(round(cx - w / 2)), int(round(cy - h / 2))
    xa, ya, xb, yb = max(0, x0), max(0, y0), min(W, x0 + w), min(H, y0 + h)
    if xa >= xb or ya >= yb:
        return
    part = s[ya - y0:yb - y0, xa - x0:xb - x0]
    a = part[..., 3:4]
    img[ya:yb, xa:xb, :3] = img[ya:yb, xa:xb, :3] * (1 - a) + part[..., :3] * a


def _sparkle(img, cx, cy, r, k):
    H, W = img.shape[:2]
    y, x = np.mgrid[0:H, 0:W].astype(np.float32) + 0.5
    dx, dy = np.abs(x - cx), np.abs(y - cy)
    star = np.clip(1 - (dx * dy) ** 0.5 / max(r * 0.2, 0.3), 0, 1) * np.clip(1 - np.hypot(dx, dy) / max(r, 0.5), 0, 1)
    img[..., :3] = np.clip(img[..., :3] + star[..., None] * k, 0, 1)


def front(W, H, f, N):
    t = f / N
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    v = (y + 0.5) / H
    img = np.zeros((H, W, 4), np.float32)
    img[..., :3] = BG0 * (1 - v[..., None]) + BG1 * v[..., None]
    img[..., 3] = 1
    # cracked glass with a pulse of light running down it
    e = _voronoi_edges(W, H, 14, 7)
    crack = np.clip(1 - e / (0.9 * W / 40), 0, 1) ** 2
    pulse = 0.3 + 0.7 * (np.cos(2 * np.pi * (v - t)) * 0.5 + 0.5) ** 4
    img[..., :3] = img[..., :3] * (1 - crack[..., None] * 0.8) + CYAN * (crack * 0.8 * pulse)[..., None]
    # small shards drifting up (the logo, small and turned), kept clear of the big one
    rng = np.random.default_rng(3)
    for i in range(8):
        x0, y0, s, sp = rng.random(), rng.random(), 0.12 + rng.random() * 0.08, 1 + (i % 2)
        yy = (y0 - sp * t) % 1.0
        xx = x0 + math.sin(2 * math.pi * (t + i / 8)) * 0.03
        if abs(xx - 0.5) < 0.24 and 0.12 < yy < 0.88:
            continue
        hh = max(3, int(H * s))
        sp_img = LOGO.resize((max(2, int(hh * LOGO.width / LOGO.height)), hh), Image.LANCZOS)
        sp_img = sp_img.rotate((t * 360 * (1 if i % 2 else -1) * 0.5 + i * 40) % 360, Image.BICUBIC, expand=True)
        a = np.asarray(sp_img, np.float32)
        a[..., 3] *= 0.8
        _paste(img, Image.fromarray(a.astype(np.uint8), 'RGBA'), xx * W, yy * H)
    # the glow behind the big shard, breathing
    bob = math.sin(2 * math.pi * t) * 0.012 * H
    big_h = int(H * 0.62)
    big = LOGO.resize((int(big_h * LOGO.width / LOGO.height), big_h), Image.LANCZOS if W < 80 else Image.NEAREST)
    canvas = Image.new('L', (W, H), 0)
    canvas.paste(big.split()[3], (int(W / 2 - big.width / 2), int(H * 0.5 + bob - big.height / 2)))
    gimg = np.asarray(canvas.filter(ImageFilter.GaussianBlur(W / 9)), np.float32) / 255
    gimg = np.clip(gimg * 1.6, 0, 1)
    amt = (0.55 + 0.3 * math.sin(2 * math.pi * t)) * gimg
    img[..., :3] = np.clip(img[..., :3] + amt[..., None] * LIGHT, 0, 1)
    _paste(img, big, W / 2, H * 0.5 + bob)
    # a shine sliding up the big shard
    band = np.exp(-(((x + 0.5) / W * 0.5 - (v - (1.2 - 1.6 * t))) / 0.05) ** 2) * (gimg > 0.9)
    img[..., :3] = np.clip(img[..., :3] + band[..., None] * 0.35, 0, 1)
    # sparkles like the logo's, twinkling in turn
    for i, (sx, sy) in enumerate(((0.2, 0.18), (0.82, 0.3), (0.16, 0.7), (0.78, 0.84), (0.5, 0.08))):
        k = max(0.0, math.sin(2 * math.pi * (t * 2 + i / 5))) ** 3
        _sparkle(img, sx * W, sy * H, W * 0.07 * (0.6 + 0.4 * k), 0.9 * k)
    # a thin cyan frame
    k = 2 if W >= 80 else 1
    img[:k, :, :3] = img[-k:, :, :3] = img[:, :k, :3] = img[:, -k:, :3] = CYAN
    return img


def lining(W, H, f, N):
    img = front(W, H, f, N)
    img[..., :3] *= 0.35
    return img


CAPE = dict(id='cape_shard', name='Shard Cape', collection='shard', rarity='mythic', paint=front, back=lining,
            description="Shard Hosting's partner cape: Shard's crystal glowing over cracked dark glass, light running down "
                        'the cracks, little shards drifting past and sparkles twinkling.',
            frames=20, frameTime=90, edge='#03142a', special=True, hd=True)
