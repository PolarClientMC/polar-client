"""Shard Hosting's trail and aura (format: auras.py, layers: dev.polarclient.cosmetics.Aura). One sprite strip in
white and greys, tinted by each layer's colours; the crystals keep their own shading so they read as Shard's crystal.

Shard Trail - what you leave behind:
    burst     a ring of crystal points breaking out of the ground at every step, then fading
    shards    little crystals kicked up as you walk, tumbling back down
    sparkles  four-point sparkles (like the ones round Shard's logo) twinkling off your steps
    motes     crystal motes drifting up

Shard Orbit - round you:
    orbit     Shard's crystals circling you at chest height, turning as they go
    sparkles  sparkles flashing round you
    ring      a faint ring of crystal points slowly turning on the ground under you
    motes     crystal motes drifting up
"""
import math
import os

import numpy as np
from PIL import Image, ImageDraw

from lib import rgba

S = 32
SS = 4
HERE = os.path.dirname(os.path.abspath(__file__))
_LOGO = Image.open(os.path.join(HERE, 'assets', 'shard_logo.png')).convert('RGBA')


def _grid():
    y, x = np.mgrid[0:S, 0:S].astype(np.float32)
    return (x + 0.5) / S - 0.5, (y + 0.5) / S - 0.5


def _draw(fn):
    im = Image.new('L', (S * SS, S * SS), 0)
    fn(ImageDraw.Draw(im), S * SS)
    return np.asarray(im.resize((S, S), Image.LANCZOS), np.float32) / 255


def crystal(angle):
    """Shard's crystal (their logo) in greys, turned by angle degrees, so a layer's colours tint it blue."""
    h = int(S * 0.9)
    im = _LOGO.resize((max(2, int(h * _LOGO.width / _LOGO.height)), h), Image.LANCZOS).rotate(angle, Image.BICUBIC, expand=True)
    im.thumbnail((S, S), Image.LANCZOS)
    a = np.asarray(im, np.float32) / 255
    out = np.zeros((S, S, 4), np.float32)
    y0, x0 = (S - a.shape[0]) // 2, (S - a.shape[1]) // 2
    out[y0:y0 + a.shape[0], x0:x0 + a.shape[1]] = a
    grey = out[..., :3].max(-1, keepdims=True) * 0.6 + out[..., :3].mean(-1, keepdims=True) * 0.6
    out[..., :3] = np.clip(np.repeat(grey, 3, -1), 0, 1)
    return out


def sparkle(k):
    """A four-point sparkle, big (k = 0) or small (k = 1)."""
    x, y = _grid()
    r = 0.48 if k == 0 else 0.3
    dx, dy = np.abs(x), np.abs(y)
    star = np.clip(1 - (dx * dy) ** 0.5 / (r * 0.16), 0, 1) * np.clip(1 - np.hypot(dx, dy) / r, 0, 1)
    core = np.clip(1 - np.hypot(dx, dy) / 0.08, 0, 1)
    return rgba(np.ones((S, S, 3), np.float32), np.clip(star + core, 0, 1))


def burst(k):
    """A ring of crystal points breaking out of the ground (flat), frame k of 4: they grow, then crack and fade."""
    def draw(d, s):
        for i in range(7):
            t = i / 7 * 2 * math.pi + 0.3
            r0, r1 = s * (0.16 + 0.02 * k), s * (0.34 + 0.06 * min(k, 2))
            wdt = s * (0.06 - 0.01 * k)
            cx, cy = s / 2, s / 2
            p = [(cx + math.cos(t) * r0 - math.sin(t) * wdt, cy + math.sin(t) * r0 + math.cos(t) * wdt),
                 (cx + math.cos(t) * r1, cy + math.sin(t) * r1),
                 (cx + math.cos(t) * r0 + math.sin(t) * wdt, cy + math.sin(t) * r0 - math.cos(t) * wdt)]
            d.polygon(p, fill=int(255 * (1 - 0.2 * k)))
    a = _draw(draw)
    x, y = _grid()
    r = np.hypot(x, y) * 2
    flash = np.clip(1 - r / 0.5, 0, 1) ** 2 * (0.7 if k == 0 else 0.15)
    return rgba(np.ones((S, S, 3), np.float32), np.clip(a + flash, 0, 1))


def ground_ring():
    """A faint ring of small crystal points for the ground under you."""
    x, y = _grid()
    r = np.hypot(x, y) * 2
    a = np.clip(1 - np.abs(r - 0.9) / 0.035, 0, 1) * 0.8

    def pts(d, s):
        for i in range(10):
            t = i / 10 * 2 * math.pi
            cx, cy = s / 2 + math.cos(t) * s * 0.42, s / 2 + math.sin(t) * s * 0.42
            ln, wd = s * 0.07, s * 0.025
            p = [(cx - math.cos(t) * ln, cy - math.sin(t) * ln), (cx - math.sin(t) * wd, cy + math.cos(t) * wd),
                 (cx + math.cos(t) * ln, cy + math.sin(t) * ln), (cx + math.sin(t) * wd, cy - math.cos(t) * wd)]
            d.polygon(p, fill=255)
    return rgba(np.ones((S, S, 3), np.float32), np.clip(a + _draw(pts), 0, 1))


def mote(k):
    x, y = _grid()
    s = 0.22 if k else 0.15
    dia = np.abs(x) / (s * 0.7) + np.abs(y) / s < 1
    glint = np.clip(1 - np.hypot(x, y) / (s * 0.5), 0, 1)
    return rgba(np.ones((S, S, 3), np.float32) * np.where(x < 0, 1.0, 0.7)[..., None], np.clip(dia + glint, 0, 1))


FRAMES = ([burst(k) for k in range(4)]                  # 0..3   the step burst (a flipbook)
          + [crystal(a) for a in (0, 35, -40, 80)]     # 4..7   crystals at four angles
          + [sparkle(0), sparkle(1)]                    # 8..9   sparkles
          + [ground_ring()]                             # 10     the ground ring
          + [mote(0), mote(1)])                         # 11..12 motes


def sprites():
    return np.concatenate(FRAMES, 1)


BLUES = ['#8ad4ff', '#5fe1ff', '#3fa9ff', '#d6f3ff']
CRYSTAL = ['#4fb0ff', '#3fa9ff', '#6cc4ff']

TRAIL_PARTICLES = dict(
    rate=1, glow=False, shrink=False,
    layers=[
        dict(frame=[0, 4], anim=True, flat=True, glow=True, rate=0.4, perBlock=1.2, life=[0.8, 1.1], size=[0.3, 0.38], grow=1.4,
             radius=[0.0, 0.08], height=[0.03, 0.04], spin=[-20, 20], fade=[0.03, 0.55], colors=['#5fe1ff', '#8ad4ff', '#3fa9ff']),
        dict(frame=[4, 4], rate=0.5, perBlock=3.0, life=[0.7, 1.1], size=[0.07, 0.11], radius=[0.05, 0.35], height=[0.02, 0.15],
             vx=[-0.6, 0.6], vy=[1.4, 2.2], vz=[-0.6, 0.6], gravity=6.5, spin=[-360, 360], fade=[0.0, 0.25], colors=CRYSTAL),
        dict(frame=[8, 2], glow=True, rate=2, perBlock=3, life=[0.4, 0.8], size=[0.08, 0.15], radius=[0.1, 0.5], height=[0.05, 0.6],
             spin=[-60, 60], fade=[0.2, 0.5], colors=['#ffffff', '#d6f3ff', '#5fe1ff']),
        dict(frame=[11, 2], glow=True, rate=2, perBlock=3, life=[1.0, 1.8], size=[0.04, 0.07], radius=[0.05, 0.45], height=[0.05, 0.5],
             vx=[-0.05, 0.05], vy=[0.45, 0.85], vz=[-0.05, 0.05], spin=[-120, 120], wobble=[0.04, 1.8], shrink=True, colors=BLUES),
    ])

AURA_PARTICLES = dict(
    rate=1, glow=False, shrink=False,
    layers=[
        dict(frame=[4, 4], rate=2.2, life=[2.6, 3.4], size=[0.12, 0.16], radius=[0.72, 0.85], height=[0.9, 1.5],
             vy=[-0.03, 0.03], swirl=[1.0, 1.3], spin=[-90, 90], fade=[0.15, 0.2], colors=CRYSTAL),
        dict(frame=[8, 2], glow=True, rate=5, life=[0.3, 0.7], size=[0.1, 0.18], radius=[0.3, 0.8], height=[0.2, 1.9],
             spin=[-60, 60], fade=[0.2, 0.5], colors=['#ffffff', '#d6f3ff', '#5fe1ff']),
        dict(frame=[10, 1], flat=True, glow=True, rate=0.45, life=[2.6, 3.0], size=[0.8, 0.85], grow=1.1, radius=[0.0, 0.0],
             height=[0.03, 0.03], spin=[24, 30], fade=[0.3, 0.35], colors=['#5fe1ff', '#8ad4ff', '#3fa9ff']),
        dict(frame=[11, 2], glow=True, rate=6, life=[1.6, 2.4], size=[0.04, 0.07], radius=[0.2, 0.85], height=[0.0, 1.2],
             vx=[-0.04, 0.04], vy=[0.3, 0.55], vz=[-0.04, 0.04], spin=[-120, 120], shrink=True, colors=BLUES),
    ])

TRAIL = dict(id='aura_shard_trail', name='Shard Trail', collection='shard', rarity='mythic', sprites=sprites, special=True,
             description="Shard Hosting's partner trail: crystal points break out of the ground at every step, little "
                         'shards fly up, sparkles twinkle and crystal motes drift up behind you.',
             particles=TRAIL_PARTICLES)

AURA = dict(id='aura_shard_orbit', name='Shard Orbit', collection='shard', rarity='mythic', sprites=sprites, special=True,
            description="Shard Hosting's partner aura: Shard's crystals circle you at chest height, sparkles flash round "
                        'you and a ring of crystal points turns under your feet.',
            particles=AURA_PARTICLES)
