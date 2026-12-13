"""Companions: small pets that follow their owner, look at them and react (walk, run, hop, sleep, get happy).

Built like detailed Minecraft mob models: many small boxes for the silhouette, and hand-shaded pixel art on every face
(four or five tones per colour, fur strands, rim light on top edges, shade along the bottom). Two texels per model
pixel, so the art is twice as fine as a vanilla mob's.

Models are written in absolute entity pixels (y down, feet on y = 24, the face at -z, +x the pet's left) and turned
into the bone-relative format by relative().

Each model's "companion" block says how it moves (launcher/src/renderer/companion.js, the mod's Companion.java):
kind "walk" or "fly", speed, height, bob, side, back, head (the bone that looks at you), hop.

Clips (ANIMATIONS.md): idle, walk, sprint (catching up), fall (in the air), fly (flyers moving), sleep (its owner
stood still a while), happy (its owner crouched twice quickly).

    python tools/cosmetics/build.py companion_snow_owl companion_polar_cub
"""
import json
import math
import os
import zlib

import numpy as np
from PIL import Image

from lib import Bone, Cube, Model, rgb, fbm, to_u8
from keyframes import clip, curve, key, beat

D = 2  # texels per model pixel


# ---------------------------------------------------------------- pixel art

def palette(*hexes):
    return np.array([rgb(h) for h in hexes], np.float32)


def shaded(pal, seed, strands=True, rim=True, cell=3, marks=None, top=-1, bottom=1, spread=(0.4, 0.53, 0.66)):
    """Pixel-art surface: tones picked from pal (lightest first) by soft noise plus per-texel jitter, vertical strands
    on the sides, a lighter top edge and darker bottom edge, lighter tops and darker undersides.
    marks(face, w, h, rng) may return a mask of texels to paint with the marking colours (pal rows 5 and 6)."""
    def paint(face, w, h, f):
        s = (seed * 7919 + zlib.crc32(face.encode()) + w * 31 + h * 17) % 100003
        rng = np.random.default_rng(s)
        low = fbm(w, h, max(2, cell), s, octaves=2)
        r = rng.random((h, w))
        if strands and face not in ('top', 'bottom'):
            r = 0.45 * r + 0.35 * np.roll(r, 1, 0) + 0.2 * np.roll(r, 2, 0)
        v = 0.68 * low + 0.32 * r
        idx = 3 - np.digitize(v, spread)                    # 0 = lightest
        if face == 'top':
            idx = idx + top
        elif face == 'bottom':
            idx = idx + bottom
        elif rim and h >= 3:
            idx[0] -= 1
            idx[-1] += 1
            if h >= 8:
                idx[-2] += (rng.random(w) < 0.5)
        idx = np.clip(idx, 0, 4)
        img = np.ones((h, w, 4), np.float32)
        img[..., :3] = pal[idx]
        if marks is not None:
            m = marks(face, w, h, rng)
            if m is not None:
                m = m.astype(bool)
                img[m, :3] = pal[5 + (rng.random(m.shape) < 0.35).astype(int)][m]
        return img
    return paint


def solid(*hexes):
    """A small part in one colour with a highlight row on top and a shaded bottom row (beak, nose, claws)."""
    pal = palette(*hexes)

    def paint(face, w, h, f):
        img = np.ones((h, w, 4), np.float32)
        img[..., :3] = pal[1]
        if face == 'top':
            img[..., :3] = pal[0]
        elif face == 'bottom':
            img[..., :3] = pal[2]
        elif h >= 2:
            img[0, :, :3] = pal[0]
            img[-1, :, :3] = pal[2]
        return img
    return paint


def on(base, **faces):
    """base everywhere, then faces[name](img) draws details on that face (texel coordinates)."""
    def paint(face, w, h, f):
        img = base(face, w, h, f)
        if face in faces:
            img = img.copy()
            faces[face](img)
        return img
    return paint


def put(img, x, y, colour):
    h, w = img.shape[:2]
    if 0 <= x < w and 0 <= y < h:
        img[y, x, :3] = rgb(colour) if isinstance(colour, str) else colour
        img[y, x, 3] = 1


def fill(img, x0, y0, x1, y1, colour):
    for y in range(y0, y1):
        for x in range(x0, x1):
            put(img, x, y, colour)


def mirrored(img, x, y, colour):
    """Put a texel and its mirror image across the face's centre."""
    w = img.shape[1]
    put(img, x, y, colour)
    put(img, w - 1 - x, y, colour)


def relative(bone, parent=(0, 0, 0)):
    """Absolute coordinates -> the format's: pivots relative to the parent's, boxes relative to their own pivot."""
    p = bone.pivot
    for c in bone.cubes:
        c.frm = tuple(c.frm[i] - p[i] for i in range(3))
    for ch in bone.children:
        relative(ch, p)
    bone.pivot = tuple(p[i] - parent[i] for i in range(3))
    return bone


def C(frm, size, paint, glow=None):
    return Cube(frm, size, paint, glow=glow)


def lit(**faces):
    """A glow layer: transparent except what faces[name](img) draws (eyes, lights)."""
    def paint(face, w, h, f):
        img = np.zeros((h, w, 4), np.float32)
        if face in faces:
            faces[face](img)
        return img
    return paint


def lit_all(colour):
    """A glow layer covering every face."""
    c = rgb(colour)

    def paint(face, w, h, f):
        img = np.ones((h, w, 4), np.float32)
        img[..., :3] = c
        return img
    return paint


def spin(length, turns=1, axis=1):
    """Keys for a steady spin about one axis (degrees), linear so it never eases."""
    out = {}
    for i in range(9):
        v = [0, 0, 0]
        v[axis] = 360 * turns * i / 8
        out[f'{length * i / 8:.4f}'.rstrip('0').rstrip('.') or '0'] = key(v, smooth=False)
    return out


def sine(length, amp, axis=0, phase=0.0, offset=0.0, keys=12):
    def f(t):
        v = [0, 0, 0]
        v[axis] = offset + amp * math.sin(2 * math.pi * (t / length + phase))
        return v
    return curve(f, length, keys)


def mirror_x(frm, size):
    """The same box on the other side (x mirrored)."""
    return (-frm[0] - size[0], frm[1], frm[2]), size


# ---------------------------------------------------------------- Polar Cub (walker)

CUB = palette('#ffffff', '#f9f7f1', '#f0ece2', '#e3ddd0', '#cfc7b6', '#a39377', '#8d7e66')
MUZZLE = palette('#ffffff', '#fcfbf7', '#f5f2ea', '#ebe6db', '#d9d2c3', '#a39377', '#8d7e66')


def polar_cub():
    coat = shaded(CUB, 11)
    belly = shaded(CUB, 12, top=0, bottom=2)
    muzzle = shaded(MUZZLE, 13, strands=False)

    def skull_front(img):
        # eyes: dark brown with a catch-light, a soft shadow under each, brows a tone darker
        x0 = 2
        for (x, y, c) in ((x0, 4, '#3a2a22'), (x0 + 1, 4, '#ffffff'), (x0, 5, '#1b1311'), (x0 + 1, 5, '#2e211b'),
                          (x0, 6, '#140e0c'), (x0 + 1, 6, '#1b1311'),
                          (x0, 7, '#e3ddd0'), (x0 + 1, 7, '#e9e4d9'), (x0 - 1, 3, '#e3ddd0'), (x0, 3, '#e6e0d4')):
            mirrored(img, x, y, c)

    def snout_front(img):
        w = img.shape[1]          # 8 x 6
        cx = w // 2
        for y in (2, 3):
            put(img, cx - 1 + (y == 3), y, '#7d7068')
        for x, y in ((cx - 3, 3), (cx - 2, 4), (cx - 1, 4), (cx, 4), (cx + 1, 4), (cx + 2, 3)):
            put(img, x, y, '#8f8379')
        mirrored(img, 0, 5, '#d8cbb0')

    def ear_front(img):
        fill(img, 1, 1, 3, 4, '#d7b3a8')
        put(img, 1, 1, '#c79f94')

    def paw_front(img):
        h, w = img.shape[:2]
        for x in range(1, w - 1, 2):
            put(img, x, h - 1, '#4b403a')         # claws peeking out
        for x in range(2, w - 1, 2):
            put(img, x, h - 2, '#cbbd9f')         # toe gaps

    def paw_bottom(img):
        h, w = img.shape[:2]
        fill(img, 1, 2, w - 1, h - 1, '#3b3332')
        for x in range(1, w - 1, 2):
            put(img, x, 0, '#3b3332')

    closed = lambda im: fill(im, 0, 2, 3, 3, '#5a4c44')
    head = Bone('head', (0, 17, -4.5), (0, 0, 0), [
        C((-3, 12, -10), (6, 6, 5.5), on(coat, front=skull_front)),
        C((-3.5, 12.5, -9.5), (7, 5, 4.5), coat),                                 # rounding the sides
        C((-2.5, 11.5, -9.5), (5, 0.5, 4.5), coat),                               # rounded crown
        C((-3.75, 15, -9.25), (7.5, 2.5, 3), coat),                               # cheek ruff
        C((-2, 15, -12), (4, 3, 2), on(muzzle, front=snout_front)),               # snout
        C((-1.5, 14.5, -11.5), (3, 0.5, 1.5), muzzle),                            # bridge of the nose
        C((-1, 15, -12.5), (2, 1, 0.5), solid('#4a4241', '#231e1e', '#141111')),  # nose
        C((-3.75, 10.5, -8), (2, 2, 1), on(coat, front=ear_front)),
        C(*mirror_x((-3.75, 10.5, -8), (2, 2, 1)), on(coat, front=ear_front)),
    ], [Bone('lids', (0, 0, 0), (0, 0, 0), [
        C((-2.25, 13.9, -9.9), (1.5, 2, 0), on(coat, front=closed)),
        C((0.75, 13.9, -9.9), (1.5, 2, 0), on(coat, front=closed)),
    ])])
    body = [
        C((-3.5, 15.5, -4.5), (7, 5, 9.5), coat),                                 # torso
        C((-3, 15, -4), (6, 0.5, 8.5), coat),                                     # rounded back
        C((-2.5, 14.5, -3.5), (5, 0.5, 4), coat),                                 # shoulder hump
        C((-3, 15.5, -5.5), (6, 5, 1), shaded(MUZZLE, 14)),                       # chest fluff
        C((-3, 20.5, -3.5), (6, 1, 7.5), belly),                                  # belly
        C((-3, 15.5, 5), (6, 5, 0.5), coat),                                      # rump
    ]
    legs = []
    for name, x, z, back in (('leg_fl', 1.25, -2.5, False), ('leg_fr', -3.75, -2.5, False),
                             ('leg_bl', 1.25, 3, True), ('leg_br', -3.75, 3, True)):
        cubes = [C((x, 20, z - 1.25), (2.5, 3, 2.5), coat),
                 C((x - 0.125, 23, z - 1.75), (2.75, 1, 3), on(coat, front=paw_front, bottom=paw_bottom))]
        if back:
            cubes.append(C((x - 0.25, 18.5, z - 1.5), (3, 2.5, 3), coat))          # thigh
        legs.append(Bone(name, (x + 1.25, 20, z), (0, 0, 0), cubes))
    tail = Bone('tail', (0, 16, 5.5), (0, 0, 0), [C((-1, 15.5, 5.5), (2, 2, 1.5), coat)])
    root = Bone('body', (0, 18.5, 0), (0, 0, 0), body, [head, tail] + legs)
    return Model('companion', [relative(root)], density=D)


# ---------------------------------------------------------------- Snow Owl (flyer)

OWL = palette('#ffffff', '#f4f6f9', '#e4e8ee', '#cfd5de', '#b5bcc8', '#3e3631', '#5e524a')
OWL_FACE = palette('#ffffff', '#fbfcfd', '#f2f4f7', '#e6e9ee', '#d2d7df', '#3e3631', '#5e524a')
OWL_TIPS = palette('#e9edf2', '#dde2e9', '#cdd3dc', '#b6bdc8', '#9aa2ae', '#3e3631', '#5e524a')


def bars(every=4, chance=0.55, length=(2, 4), side_only=False):
    """Snowy-owl markings: short dark dashes (crescents when long enough) in staggered rows."""
    def marks(face, w, h, rng):
        if side_only and face in ('top', 'bottom', 'front'):
            return None
        m = np.zeros((h, w), bool)
        for row in range(int(rng.integers(0, every)), h, every):
            x = int(rng.integers(-2, 2))
            while x < w:
                n = int(rng.integers(length[0], length[1] + 1))
                if rng.random() < chance:
                    m[row, max(0, x):max(0, x + n)] = True
                x += n + int(rng.integers(2, 4))
        return m
    return marks


def snow_owl():
    plumage = shaded(OWL, 21, marks=bars(every=4, chance=0.45, side_only=True))
    back = shaded(OWL, 22, marks=bars(every=3, chance=0.65))
    chest = shaded(OWL_FACE, 23, marks=bars(every=5, chance=0.12, length=(1, 2)))
    crown = shaded(OWL, 24, marks=bars(every=3, chance=0.35, length=(1, 2)))
    face = shaded(OWL_FACE, 25, strands=False, rim=False)
    wing = shaded(OWL, 26, marks=bars(every=3, chance=0.7, length=(2, 4)))
    tips = shaded(OWL_TIPS, 27, marks=bars(every=2, chance=0.8, length=(2, 3)))

    def disc_front(img):
        h, w = img.shape[:2]          # 14 x 10
        for x, y in ((0, 0), (1, 0), (0, 1), (0, h - 1), (0, h - 2), (1, h - 1)):
            mirrored(img, x, y, '#dfe3ea')       # round the facial disc's corners
        # big yellow eyes: dark ring, two-tone iris, pupil, catch-light
        ring, iris_hi, iris, iris_lo, pupil = '#2b2420', '#ffd84a', '#f7bd16', '#dc9a0c', '#0d0b0a'
        x0, y0 = 1, 1
        for dy in range(6):
            for dx in range(6):
                if dx in (0, 5) and dy in (0, 5):
                    continue
                edge = dx in (0, 5) or dy in (0, 5)
                mirrored(img, x0 + dx, y0 + dy, ring if edge else (iris_hi if dy == 1 else iris_lo if dy == 4 else iris))
        for dx, dy in ((2, 2), (3, 2), (2, 3), (3, 3)):
            mirrored(img, x0 + dx, y0 + dy, pupil)
        put(img, x0 + 2, y0 + 2, '#ffffff')                    # catch-lights, same side on both eyes
        put(img, w - 1 - x0 - 3, y0 + 2, '#ffffff')
        mirrored(img, x0 + 1, y0 + 6, '#e3e7ed')               # soft shadow under the eyes

    def feet_front(img):
        h, w = img.shape[:2]
        fill(img, 0, h - 1, w, h, '#e4e8ee')

    closed = lambda im: fill(im, 1, 3, 5, 4, '#8a8f98')
    head = Bone('head', (0, 14, -0.5), (0, 0, 0), [
        C((-4, 8.5, -3), (8, 5, 6), crown),
        C((-3.5, 8, -3.5), (7, 6, 7), crown),
        C((-3, 7.5, -2.5), (6, 0.5, 5), crown),                                   # rounded crown
        C((-4, 9, -4), (8, 5, 0.5), on(face, front=disc_front)),                  # facial disc
        C((-4.5, 10.5, -3), (0.5, 3, 5), plumage),                                # cheek ruff
        C((4, 10.5, -3), (0.5, 3, 5), plumage),
        C((-0.5, 11.75, -4.6), (1, 1.25, 0.6), solid('#55504e', '#2c2827', '#1a1716')),   # beak
        C((-1, 11.25, -4.25), (2, 0.75, 0.25), face),                             # feathers over the beak
    ], [Bone('lids', (0, 0, 0), (0, 0, 0), [
        C((-3.5, 9.5, -3.9), (3, 3, 0), on(face, front=closed)),
        C((0.5, 9.5, -3.9), (3, 3, 0), on(face, front=closed)),
    ])])

    def wing_bone(side):
        sx = 1 if side > 0 else -1

        def X(x0, w):
            return x0 if side > 0 else -x0 - w
        return Bone('wing_l' if side > 0 else 'wing_r', (3.5 * sx, 14.5, 0), (0, 0, -4 * sx), [
            C((X(3.5, 1), 14.5, -2.5), (1, 6.5, 6), wing),                         # wing
            C((X(3.75, 0.5), 14.5, -2), (0.5, 3, 5), plumage),                     # coverts
            C((X(3.25, 1), 20.5, -0.5), (1, 2.5, 5), tips),                         # primaries
            C((X(3.25, 1), 22.5, 1.5), (1, 1, 3), tips),                            # primary tips
        ])

    tail = Bone('tail', (0, 20, 2.5), (-15, 0, 0), [C((-2, 20, 2.5), (4, 1, 3.5), wing)])
    body = [
        C((-3.5, 14.5, -3), (7, 7, 6), back),                                     # body
        C((-3, 14, -2.5), (6, 8, 5.5), back),                                     # rounding it
        C((-3, 15, 3), (6, 6, 0.5), back),
        C((-3, 14.5, -3.75), (6, 6.5, 0.75), chest),                              # chest
        C((-3, 21.5, -2.5), (6, 1, 5), chest),                                    # belly
        C((-2.5, 22.5, -2.25), (2, 1.25, 2), on(chest, front=feet_front)),        # feathered feet
        C((0.5, 22.5, -2.25), (2, 1.25, 2), on(chest, front=feet_front)),
    ]
    talons = solid('#4a4544', '#211d1c', '#121010')
    for x in (-2.4, -1.7, -1.0, 0.6, 1.3, 2.0):
        body.append(C((x, 23.5, -2.75), (0.5, 0.5, 1), talons))
    root = Bone('body', (0, 19, 0), (0, 0, 0), body, [head, wing_bone(1), wing_bone(-1), tail])
    return Model('companion', [relative(root)], density=D)


# ---------------------------------------------------------------- clips

def owl_clips():
    def flap(length, lo, hi, down=0.4, lean=0.0, bob=0.4):
        mid, amp = (lo + hi) / 2, (hi - lo) / 2
        return clip(length, {
            'wing_l': {'rotation': curve(lambda t: [0, 0, -(mid + amp * beat(t / length, down))], length, 12)},
            'wing_r': {'rotation': curve(lambda t: [0, 0, mid + amp * beat(t / length, down)], length, 12)},
            'body': {'rotation': [lean, 0, 0], 'position': curve(lambda t: [0, bob * beat(t / length + 0.25, down), 0], length, 12)},
            'tail': {'rotation': curve(lambda t: [-5 * beat(t / length + 0.1, down), 0, 0], length, 12)},
        })
    sleep = clip(3.0, {
        'wing_l': {'rotation': [0, 0, -1]}, 'wing_r': {'rotation': [0, 0, 1]},
        'lids': {'position': [0, 0, -0.16]},
        'head': {'rotation': [12, 0, 6]},
        'body': {'position': curve(lambda t: [0, 0.12 * math.sin(2 * math.pi * t / 3.0), 0], 3.0, 8)},
    }, blend=0.5)
    return {
        'idle': flap(0.8, 8, 58, bob=0.45),
        'fly': flap(0.5, 15, 95, lean=14, bob=0.35),
        'sprint': flap(0.34, 10, 100, lean=24, bob=0.3),
        'sleep': sleep,
        'happy': flap(0.28, 20, 110, down=0.45, lean=-8, bob=0.7),
    }


def cub_clips():
    def gait(length, swing, gallop, bob, nod, lean=0.0):
        def leg(phase, amp):
            return {'rotation': curve(lambda t: [amp * math.sin(2 * math.pi * (t / length + phase)), 0, 0], length, 12)}
        if gallop:   # the front legs together, the back legs together
            legs = {'leg_fl': leg(0, swing), 'leg_fr': leg(0.08, swing), 'leg_bl': leg(0.5, swing), 'leg_br': leg(0.58, swing)}
        else:        # a walk: opposite corners together
            legs = {'leg_fl': leg(0, swing), 'leg_br': leg(0, swing), 'leg_fr': leg(0.5, swing), 'leg_bl': leg(0.5, swing)}
        legs['body'] = {'position': curve(lambda t: [0, -bob * abs(math.sin(2 * math.pi * t / length)), 0], length, 12),
                        'rotation': curve(lambda t: [lean + (4 * math.sin(2 * math.pi * t / length) if gallop else 0), 0,
                                                     0 if gallop else 2.5 * math.sin(2 * math.pi * t / length)], length, 12)}
        legs['head'] = {'rotation': curve(lambda t: [nod * math.sin(4 * math.pi * t / length), 0, 0], length, 12)}
        legs['tail'] = {'rotation': curve(lambda t: [0, 18 * math.sin(2 * math.pi * t / length), 0], length, 12)}
        return clip(length, legs)
    idle = clip(4.0, {
        'body': {'position': curve(lambda t: [0, 0.15 * math.sin(2 * math.pi * t / 2.0), 0], 4.0, 16)},
        'head': {'rotation': {'0': key([0, 0, 0]), '1.2': key([4, 0, 10]), '1.8': key([4, 0, 10]), '2.6': key([0, 0, 0]), '4': key([0, 0, 0])}},
        'tail': {'rotation': curve(lambda t: [0, 10 * math.sin(2 * math.pi * t / 1.3), 0], 4.0, 16)},
        'lids': {'position': {'0': key([0, 0, 0]), '3.0': key([0, 0, 0]), '3.04': key([0, 0, -0.16]), '3.18': key([0, 0, -0.16]), '3.22': key([0, 0, 0]), '4': key([0, 0, 0])}},
    })
    fall = clip(0.25, {
        'leg_fl': {'rotation': [-35, 0, 0]}, 'leg_fr': {'rotation': [-35, 0, 0]},
        'leg_bl': {'rotation': [35, 0, 0]}, 'leg_br': {'rotation': [35, 0, 0]}, 'head': {'rotation': [-10, 0, 0]},
    }, loop='hold_on_last_frame', blend=0.06)
    sleep = clip(3.2, {
        'body': {'position': curve(lambda t: [0, 2.9 + 0.1 * math.sin(2 * math.pi * t / 3.2), 0], 3.2, 8)},
        'leg_fl': {'rotation': [-82, 0, 0]}, 'leg_fr': {'rotation': [-82, 0, 0]},
        'leg_bl': {'rotation': [82, 0, 0]}, 'leg_br': {'rotation': [82, 0, 0]},
        'head': {'rotation': [16, 0, 14], 'position': [0, 0.8, 0]},
        'lids': {'position': [0, 0, -0.16]},
        'tail': {'rotation': [0, 25, 0]},
    }, blend=0.6)
    happy = clip(0.5, {
        'head': {'rotation': curve(lambda t: [-8, 0, 16 * math.sin(2 * math.pi * t / 0.5)], 0.5, 8)},
        'tail': {'rotation': curve(lambda t: [0, 35 * math.sin(4 * math.pi * t / 0.5), 0], 0.5, 8)},
        'leg_fl': {'rotation': curve(lambda t: [-20 + 15 * math.sin(2 * math.pi * t / 0.5), 0, 0], 0.5, 8)},
        'leg_fr': {'rotation': curve(lambda t: [-20 - 15 * math.sin(2 * math.pi * t / 0.5), 0, 0], 0.5, 8)},
    }, blend=0.1)
    return {
        'idle': idle,
        'walk': gait(0.62, 30, False, 0.3, 3),
        'sprint': gait(0.4, 42, True, 0.6, 5, lean=4),
        'fall': fall,
        'sleep': sleep,
        'happy': happy,
    }


# ---------------------------------------------------------------- effects: hearts, Zs, a poof, a sparkle (16 x 16 each)

def fx_strip():
    S = 16
    img = np.zeros((S, S * 4, 4), np.float32)
    y, x = np.mgrid[0:S, 0:S] + 0.5
    u, v = (x - 8) / 6.5, (8.5 - y) / 6.5
    heart = (u * u + v * v - 1) ** 3 - u * u * v ** 3 <= 0
    img[:, 0:S][heart] = [1.0, 0.45, 0.62, 1]
    img[:, 0:S][heart & (np.hypot(x - 5.5, y - 5.5) < 1.6)] = [1, 0.85, 0.9, 1]
    z = np.zeros((S, S), bool)
    z[3:5, 3:13] = True
    z[11:13, 3:13] = True
    for i in range(8):
        z[4 + i:6 + i, 11 - i:13 - i] = True
    img[:, S:2 * S][z] = [0.85, 0.93, 1.0, 1]
    cloud = np.zeros((S, S), np.float32)
    for cx, cy, r in ((6, 9, 4), (10, 8, 4), (8, 6, 4), (8, 10, 3.5)):
        cloud = np.maximum(cloud, np.clip(1 - np.hypot(x - cx, y - cy) / r, 0, 1))
    img[:, 2 * S:3 * S] = np.dstack([np.full((S, S), 0.95), np.full((S, S), 0.97), np.ones((S, S)), np.clip(cloud * 2.2, 0, 1)])
    sp = np.clip(1 - (np.abs(x - 8) * np.abs(y - 8)) ** 0.5 / 1.6, 0, 1) * np.clip(1 - np.hypot(x - 8, y - 8) / 7.5, 0, 1)
    img[:, 3 * S:4 * S] = np.dstack([np.ones((S, S)), np.full((S, S), 0.97), np.full((S, S), 0.85), np.clip(sp * 2, 0, 1)])
    return img


def snow_tile():
    """A 16 x 16 snow block top: the ground companions walk on in the wardrobe's preview."""
    rng = np.random.default_rng(4)
    img = np.ones((16, 16, 4), np.float32)
    img[..., :3] = rgb('#ecf2fa') * (0.94 + 0.06 * rng.random((16, 16)))[..., None]
    img[0, :, :3] *= 0.93
    img[:, 0, :3] *= 0.93
    img[15, :, :3] *= 0.9
    img[:, 15, :3] *= 0.9
    for _ in range(6):
        x, y = rng.integers(1, 15, 2)
        img[y, x, :3] = rgb('#d6e0ee')
    return img


# ---------------------------------------------------------------- items

def build(out, item):
    model = item['model']().build(out, item['id'])
    model['animations'] = item['clips']()
    model['physics'] = item.get('physics', [])
    model['companion'] = item['companion']
    with open(os.path.join(out, 'models', f"{item['id']}.json"), 'w') as fh:
        json.dump(model, fh, separators=(',', ':'))
    os.makedirs(os.path.join(out, 'companions'), exist_ok=True)
    Image.fromarray(to_u8(fx_strip()), 'RGBA').save(os.path.join(out, 'companions', 'fx.png'))
    Image.fromarray(to_u8(snow_tile()), 'RGBA').save(os.path.join(out, 'companions', 'snowtile.png'))
    return {'model': f"models/{item['id']}.json", 'fx': 'companions/fx.png'}


ITEMS = [
    dict(id='companion_snow_owl', name='Snow Owl', collection='polar', rarity='epic', model=snow_owl, clips=owl_clips,
         companion={'kind': 'fly', 'scale': 1.25, 'speed': 5.2, 'height': 1.2, 'bob': 0.1, 'side': 1.3, 'back': 0.55, 'head': 'head'},
         description='A snowy owl that flies beside you, turns its head to watch you and perches to nap.'),
    dict(id='companion_polar_cub', name='Polar Cub', collection='polar', rarity='epic', model=polar_cub, clips=cub_clips,
         companion={'kind': 'walk', 'scale': 1.35, 'speed': 4.4, 'side': 0.95, 'back': 0.75, 'head': 'head'},
         description='A fluffy polar bear cub that waddles after you, hops when you jump and curls up to sleep.'),
]

# the other eight launch companions
from companions_more import ITEMS as _MORE  # noqa: E402
ITEMS = ITEMS + _MORE
