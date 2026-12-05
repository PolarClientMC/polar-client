"""ᴡιикк~ (Winkkk)  a husky in glasses giving a cheeky wink, from a photo (assets/winkkk.png, 400 x 640, the cape's 10:16).

An HD cape (8 texels per pixel, 80 x 128): the photo with a thin ice frame, a glint that sweeps across the glasses
and a sparkle that twinkles by the winking eye. Registered in capes.ITEMS from build.py.
"""
import os

import numpy as np
from PIL import Image

from lib import rgb, add_light

_HERE = os.path.dirname(os.path.abspath(__file__))
_PHOTO = Image.open(os.path.join(_HERE, 'assets', 'winkkk.png')).convert('RGB')


def _photo(W, H):
    img = np.asarray(_PHOTO.resize((W, H), Image.LANCZOS), np.float32) / 255
    # a touch more contrast and warmth, so it reads on a small cape
    img = np.clip((img - 0.5) * 1.12 + 0.52, 0, 1)
    img[..., 0] = np.clip(img[..., 0] * 1.03, 0, 1)
    return np.dstack([img, np.ones((H, W), np.float32)])


def front(W, H, f, N):
    img = _photo(W, H)
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    u, v = (x + 0.5) / W, (y + 0.5) / H
    t = f / N
    # a glint sweeping across the glasses (they sit at about 33..48 % of the height), once a loop
    band = np.exp(-((u + v * 0.6 - (-0.4 + 2.0 * t)) / 0.07) ** 2) * np.exp(-((v - 0.41) / 0.09) ** 2)
    img = add_light(img, np.broadcast_to(rgb('#ffffff'), (H, W, 3)), np.clip(band * 0.55, 0, 1))
    # the wink: a four-point sparkle by the winking eye, popping in and out
    cx, cy = 0.17 * W, 0.37 * H
    pulse = max(0.0, np.sin(np.pi * ((t * 2) % 1.0))) ** 2
    r = (0.07 + 0.06 * pulse) * W
    dx, dy = np.abs(x + 0.5 - cx), np.abs(y + 0.5 - cy)
    star = np.clip(1 - (dx * dy) ** 0.5 / (r * 0.18), 0, 1) * np.clip(1 - np.hypot(dx, dy) / r, 0, 1)
    img = add_light(img, np.broadcast_to(rgb('#e8f6ff'), (H, W, 3)), np.clip(star * (0.35 + 0.65 * pulse), 0, 1))
    # a thin ice frame
    edge = 2 if W >= 80 else 1
    frame = np.zeros((H, W), bool)
    frame[:edge], frame[-edge:], frame[:, :edge], frame[:, -edge:] = True, True, True, True
    img[frame, :3] = rgb('#8cc8ff')
    return img


def lining(W, H, f, N):
    img = front(W, H, f, N)
    img[..., :3] *= 0.35
    return img


CAPE = dict(id='cape_winkkk', name='ᴡιикк~', collection='cute', rarity='epic', paint=front, back=lining,
            description='A husky in glasses giving you a cheeky wink, with a glint across the lenses.',
            frames=16, frameTime=100, edge='#1c1f2a', hd=True)
