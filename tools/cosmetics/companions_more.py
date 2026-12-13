"""The other eight launch companions, in the same detailed block style as the Snow Owl and Polar Cub (companions.py).

Walkers: Mini Penguin, Arctic Fox, Little Snowman (hops), Mini Yeti.
Flyers: Baby Ender Dragon, UFO, Frost Wisp, Robo Drone.
Absolute entity pixels: y down, feet on y = 24, the face at -z, +x the pet's left.
"""
import math

import numpy as np

from lib import Bone, Model
from keyframes import clip, curve, key, beat
from companions import (D, C, lit, lit_all, mirrored, mirror_x, on, palette, put, fill, relative, shaded, sine, solid, spin)

SNOW_WHITE = palette('#ffffff', '#f6f8fb', '#eaeff5', '#d9e0ea', '#c3ccd9', '#3a3f4a', '#2c313b')


def blink(bone='lids', at=3.0, length=4.0, z=-0.16):
    return {bone: {'position': {'0': key([0, 0, 0]), f'{at}': key([0, 0, 0]), f'{at + 0.04}': key([0, 0, z]),
                                f'{at + 0.18}': key([0, 0, z]), f'{at + 0.22}': key([0, 0, 0]), f'{length}': key([0, 0, 0])}}}


def card(draw):
    """A painter for thin cards (eyelids): draw(img) paints the whole face."""
    def paint(face, w, h, f):
        img = np.ones((h, w, 4), np.float32)
        draw(img)
        return img
    return paint


def merge(*dicts):
    out = {}
    for d in dicts:
        for bone, ch in d.items():
            out.setdefault(bone, {}).update(ch)
    return out


def small_eye(img, x0, y0, iris='#2a1d17', pupil='#120c0a'):
    """A 2 x 3 eye with a catch-light, mirrored to both sides."""
    for (x, y, c) in ((x0, y0, iris), (x0 + 1, y0, '#ffffff'), (x0, y0 + 1, pupil), (x0 + 1, y0 + 1, iris),
                      (x0, y0 + 2, pupil), (x0 + 1, y0 + 2, pupil)):
        mirrored(img, x, y, c)


# ---------------------------------------------------------------- Mini Penguin (walker)

PEN_BLACK = palette('#454b58', '#363b46', '#2b2f38', '#21242b', '#181a1f', '#545b6a', '#5e6575')
PEN_WHITE = palette('#ffffff', '#f8f9fb', '#eef0f4', '#e1e4ea', '#cfd3db', '#b5bac4', '#a3a9b4')
ORANGE = ('#ffb04a', '#f28a1e', '#c96a10')


def mini_penguin():
    black = shaded(PEN_BLACK, 31)
    white = shaded(PEN_WHITE, 32)

    def head_front(img):
        # gentoo-style: white patches around the eyes, rosy cheeks
        for x in range(1, 5):
            for y in range(3, 7):
                mirrored(img, x, y, '#f3f4f7')
        small_eye(img, 2, 4)
        mirrored(img, 1, 7, '#e58fa0')

    def head_top(img):
        h, w = img.shape[:2]
        for x in range(2, w - 2):
            put(img, x, h - 3, '#eef0f4')          # the white band over the head
            put(img, x, h - 2, '#f6f7f9')

    def flipper(img):
        h, w = img.shape[:2]
        fill(img, 0, h - 2, w, h, '#e9ebf0')

    def closed(img):
        fill(img, 0, 0, img.shape[1], img.shape[0], '#f3f4f7')
        fill(img, 0, 1, img.shape[1], 2, '#2b2f38')

    head = Bone('head', (0, 15, -0.5), (0, 0, 0), [
        C((-2.75, 10, -2.5), (5.5, 5, 5), on(black, front=head_front, top=head_top)),
        C((-2.25, 9.5, -2), (4.5, 0.5, 4), black),                                # rounded crown
        C((-0.75, 12.75, -3.5), (1.5, 0.75, 1), solid(*ORANGE)),                  # beak
    ], [Bone('lids', (0, 0, 0), (0, 0, 0), [
        C((-2.25, 12, -2.4), (1.5, 1.5, 0), card(closed)),
        C((0.75, 12, -2.4), (1.5, 1.5, 0), card(closed)),
    ])])
    body = [
        C((-3, 15, -2.5), (6, 8, 5), black),
        C((-2.5, 15.5, -3), (5, 7.5, 0.5), white),                                # belly
        C((-2.5, 14.75, -2), (5, 0.25, 4), black),
        C((-1, 22, 2.5), (2, 0.75, 1.25), black),                                 # tail
    ]
    wings = []
    for side in (1, -1):
        x = 3 if side > 0 else -3.75
        wings.append(Bone('wing_l' if side > 0 else 'wing_r', (3 * side, 15.5, -0.5), (0, 0, 0),
                          [C((x, 15.5, -1.5), (0.75, 5, 2.25), on(black, left=flipper, right=flipper))]))
    feet = []
    for side in (1, -1):
        x = 0.25 if side > 0 else -2.25
        feet.append(Bone('foot_l' if side > 0 else 'foot_r', (1.25 * side, 23, -0.5), (0, 0, 0),
                         [C((x, 23, -2.75), (2, 1, 2.75), solid(*ORANGE))]))
    root = Bone('body', (0, 19, 0), (0, 0, 0), body, [head] + wings + feet)
    return Model('companion', [relative(root)], density=D)


def penguin_clips():
    flippers_out = {'wing_l': {'rotation': [0, 0, -22]}, 'wing_r': {'rotation': [0, 0, 22]}}
    idle = clip(4.0, merge({
        'body': {'rotation': sine(4.0, 3, axis=2), 'position': sine(2.0, 0.12, axis=1)},
        'wing_l': {'rotation': sine(1.0, 6, axis=2, offset=-6)}, 'wing_r': {'rotation': sine(1.0, 6, axis=2, offset=6)},
        'head': {'rotation': {'0': key([0, 0, 0]), '1.4': key([0, 0, -12]), '2.2': key([0, 0, -12]), '2.8': key([0, 0, 0]), '4': key([0, 0, 0])}},
    }, blink()))
    walk = clip(0.5, merge({
        'body': {'rotation': sine(0.5, 11, axis=2), 'position': curve(lambda t: [0, -0.4 * abs(math.sin(2 * math.pi * t / 0.5)), 0], 0.5)},
        'foot_l': {'rotation': sine(0.5, 28, axis=0)}, 'foot_r': {'rotation': sine(0.5, 28, axis=0, phase=0.5)},
        'wing_l': {'rotation': sine(0.25, 8, axis=2, offset=-22)}, 'wing_r': {'rotation': sine(0.25, 8, axis=2, offset=22)},
    }))
    slide = clip(0.6, {   # belly slide when it has to catch up
        'body': {'rotation': [80, 0, 0], 'position': sine(0.3, 0.15, axis=1, offset=2.6)},
        'wing_l': {'rotation': [25, 0, -12]}, 'wing_r': {'rotation': [25, 0, 12]},
        'foot_l': {'rotation': [60, 0, 0]}, 'foot_r': {'rotation': [60, 0, 0]},
        'head': {'rotation': [-60, 0, 0]},
    }, blend=0.15)
    fall = clip(0.3, {'wing_l': {'rotation': [0, 0, -75]}, 'wing_r': {'rotation': [0, 0, 75]}}, loop='hold_on_last_frame', blend=0.08)
    sleep = clip(3.0, {
        'head': {'rotation': [22, 0, 6]}, 'lids': {'position': [0, 0, -0.16]},
        'body': {'position': sine(3.0, 0.1, axis=1, offset=0.4)},
        'wing_l': {'rotation': [0, 0, 2]}, 'wing_r': {'rotation': [0, 0, -2]},
    }, blend=0.5)
    happy = clip(0.36, {
        'wing_l': {'rotation': sine(0.18, 35, axis=2, offset=-45)}, 'wing_r': {'rotation': sine(0.18, 35, axis=2, offset=45)},
        'body': {'position': curve(lambda t: [0, -1.2 * abs(math.sin(2 * math.pi * t / 0.36)), 0], 0.36)},
        'head': {'rotation': [-10, 0, 0]},
    }, blend=0.1)
    return {'idle': idle, 'walk': walk, 'sprint': slide, 'fall': fall, 'sleep': sleep, 'happy': happy}


# ---------------------------------------------------------------- Arctic Fox (walker)

FOX = palette('#ffffff', '#f4f6f9', '#e7ebf1', '#d6dce5', '#c1c9d4', '#9aa4b2', '#8792a2')


def arctic_fox():
    coat = shaded(FOX, 41)
    light = shaded(palette('#ffffff', '#fbfcfd', '#f3f5f8', '#e9ecf1', '#d9dee6', '#9aa4b2', '#8792a2'), 42)

    def head_front(img):
        small_eye(img, 1, 3, iris='#6b4a1f', pupil='#1a120a')
        mirrored(img, 0, 2, '#d6dce5')

    def ear_front(img):
        h, w = img.shape[:2]
        fill(img, 1, 1, w - 1, h, '#e8c6c6')

    def snout_front(img):
        w = img.shape[1]
        put(img, w // 2 - 1, 3, '#7c8492')
        put(img, w // 2, 3, '#7c8492')

    def paw_bottom(img):
        fill(img, 1, 1, img.shape[1] - 1, img.shape[0] - 1, '#4a4f58')

    def closed(img):
        fill(img, 0, 0, img.shape[1], img.shape[0], '#f4f6f9')
        fill(img, 0, 1, img.shape[1], 2, '#6d7584')

    head = Bone('head', (0, 16.5, -4.5), (0, 0, 0), [
        C((-2.5, 12.5, -8.5), (5, 4.5, 4.5), on(coat, front=head_front)),
        C((-3, 14.5, -8), (6, 2, 3), light),                                      # cheek ruff
        C((-1.25, 14.75, -11), (2.5, 1.75, 2.5), on(light, front=snout_front)),   # snout
        C((-0.5, 14.75, -11.25), (1, 0.75, 0.5), solid('#4d4747', '#221e1e', '#141111')),
        C((-2.5, 10.5, -7), (1.75, 2, 1), on(coat, front=ear_front)),
        C(*mirror_x((-2.5, 10.5, -7), (1.75, 2, 1)), on(coat, front=ear_front)),
        C((-2.25, 9.75, -7), (1, 0.75, 1), coat),
        C(*mirror_x((-2.25, 9.75, -7), (1, 0.75, 1)), coat),
    ], [Bone('lids', (0, 0, 0), (0, 0, 0), [
        C((-2, 14, -8.4), (1, 1.5, 0), card(closed)), C((1, 14, -8.4), (1, 1.5, 0), card(closed))])])
    body = [
        C((-2.25, 16, -4), (4.5, 4.5, 8.5), coat),
        C((-2, 15.5, -3.5), (4, 0.5, 7.5), coat),
        C((-2, 16.5, -5), (4, 4, 1), light),                                      # chest fluff
        C((-1.75, 20.5, -3), (3.5, 0.5, 6), light),
    ]
    legs = []
    for name, x, z in (('leg_fl', 0.5, -2.5), ('leg_fr', -2, -2.5), ('leg_bl', 0.5, 2.75), ('leg_br', -2, 2.75)):
        legs.append(Bone(name, (x + 0.75, 20, z), (0, 0, 0), [
            C((x, 20, z - 0.75), (1.5, 3.25, 1.5), coat),
            C((x - 0.125, 23.25, z - 1), (1.75, 0.75, 1.75), on(light, bottom=paw_bottom))]))
    tail = Bone('tail', (0, 16.5, 4.5), (-22, 0, 0), [
        C((-1.25, 15.75, 4.5), (2.5, 2.5, 3), coat),
        C((-1.5, 15.5, 7.25), (3, 3, 3), coat),
        C((-1.25, 15.75, 10), (2.5, 2.5, 1.5), light),
    ])
    root = Bone('body', (0, 18.5, 0), (0, 0, 0), body, [head, tail] + legs)
    return Model('companion', [relative(root)], density=D)


def fox_clips():
    def gait(length, swing, gallop, bob, lean=0.0):
        def leg(phase):
            return {'rotation': sine(length, swing, phase=phase)}
        if gallop:
            legs = {'leg_fl': leg(0), 'leg_fr': leg(0.08), 'leg_bl': leg(0.5), 'leg_br': leg(0.58)}
        else:
            legs = {'leg_fl': leg(0), 'leg_br': leg(0), 'leg_fr': leg(0.5), 'leg_bl': leg(0.5)}
        legs['body'] = {'position': curve(lambda t: [0, -bob * abs(math.sin(2 * math.pi * t / length)), 0], length),
                        'rotation': [lean, 0, 0]}
        legs['tail'] = {'rotation': sine(length, 14, axis=1)}
        legs['head'] = {'rotation': sine(length / 2, 3)}
        return clip(length, legs)
    idle = clip(4.0, merge({
        'body': {'position': sine(2.0, 0.12, axis=1)},
        'tail': {'rotation': sine(1.6, 12, axis=1)},
        'head': {'rotation': {'0': key([0, 0, 0]), '1.0': key([0, 25, 0]), '1.8': key([0, 25, 0]), '2.4': key([-6, 0, 12]), '3.2': key([0, 0, 0]), '4': key([0, 0, 0])}},
    }, blink(at=3.4)))
    fall = clip(0.25, {'leg_fl': {'rotation': [-40, 0, 0]}, 'leg_fr': {'rotation': [-40, 0, 0]},
                       'leg_bl': {'rotation': [40, 0, 0]}, 'leg_br': {'rotation': [40, 0, 0]}, 'tail': {'rotation': [20, 0, 0]}},
                loop='hold_on_last_frame', blend=0.06)
    sleep = clip(3.2, {   # curled up in its tail
        'body': {'position': sine(3.2, 0.08, axis=1, offset=2.4), 'rotation': [0, 0, 0]},
        'leg_fl': {'rotation': [-85, 0, 0]}, 'leg_fr': {'rotation': [-85, 0, 0]},
        'leg_bl': {'rotation': [85, 0, 0]}, 'leg_br': {'rotation': [85, 0, 0]},
        'head': {'rotation': [20, 40, 10], 'position': [0, 1.0, 0]},
        'tail': {'rotation': [10, 75, 0]},
        'lids': {'position': [0, 0, -0.16]},
    }, blend=0.6)
    happy = clip(0.5, {   # play bow and a wagging tail
        'body': {'rotation': [8, 0, 0], 'position': curve(lambda t: [0, -1.0 * abs(math.sin(2 * math.pi * t / 0.5)), 0], 0.5)},
        'leg_fl': {'rotation': [-50, 0, 0]}, 'leg_fr': {'rotation': [-50, 0, 0]},
        'tail': {'rotation': sine(0.25, 35, axis=1)},
        'head': {'rotation': sine(0.5, 12, axis=2)},
    }, blend=0.1)
    return {'idle': idle, 'walk': gait(0.46, 32, False, 0.3), 'sprint': gait(0.32, 45, True, 0.7, lean=3),
            'fall': fall, 'sleep': sleep, 'happy': happy}


# ---------------------------------------------------------------- Little Snowman (walker that hops)

def little_snowman():
    snow = shaded(SNOW_WHITE, 51)
    red = palette('#f2595c', '#e23c44', '#c92a36', '#ad1f2c', '#8e1724', '#ffffff', '#f3f3f3')
    knit = shaded(red, 52, strands=False)
    stripes = shaded(red, 53, strands=False, marks=lambda face, w, h, rng: np.tile((np.arange(w) % 4 < 1)[None, :], (h, 1)))
    coal = '#1d1d22'

    def head_front(img):
        for (x, y, c) in ((2, 2, coal), (3, 2, '#ffffff'), (2, 3, coal), (3, 3, coal)):
            mirrored(img, x, y, c)
        for x, y in ((2, 6), (3, 7), (4, 7), (5, 7)):
            put(img, x, y, coal)
        for x, y in ((8, 6), (7, 7), (6, 7)):
            put(img, x, y, coal)

    def ball_front(img):
        w = img.shape[1]
        for y in (3, 6, 9):
            put(img, w // 2, y, coal)
            put(img, w // 2 - 1, y, coal)

    def closed(img):
        fill(img, 0, 0, img.shape[1], img.shape[0], '#f6f8fb')
        fill(img, 0, 1, img.shape[1], 2, coal)

    head = Bone('head', (0, 17, 0), (0, 0, 0), [
        C((-2.25, 11.75, -2.25), (4.5, 5.5, 4.5), snow),
        C((-2.75, 12.25, -2.75), (5.5, 4.5, 5.5), on(snow, front=head_front)),
        C((-0.5, 14.25, -4.25), (1, 1, 1.5), solid('#ffa64d', '#f2811c', '#c7650f')),   # carrot nose
        C((-0.25, 14.5, -4.75), (0.5, 0.5, 0.5), solid('#ffa64d', '#f2811c', '#c7650f')),
        C((-2.75, 11.25, -2.75), (5.5, 1.25, 5.5), knit),                                 # beanie
        C((-3, 12.25, -3), (6, 0.75, 6), stripes),
        C((-0.75, 10.25, -0.75), (1.5, 1, 1.5), shaded(SNOW_WHITE, 54)),                  # pompom
    ], [Bone('lids', (0, 0, 0), (0, 0, 0), [
        C((-1.75, 13.25, -2.65), (1, 1, 0), card(closed)), C((0.75, 13.25, -2.65), (1, 1, 0), card(closed))])])
    scarf = Bone('scarf', (1.75, 17.75, -3.25), (0, 0, 0), [C((1.25, 17.75, -3.5), (1.25, 3.5, 0.5), stripes)])
    arms = []
    stick = solid('#7a5634', '#5e4027', '#43301d')
    for side in (1, -1):
        def X(x0, w):
            return x0 if side > 0 else -x0 - w
        arms.append(Bone('arm_l' if side > 0 else 'arm_r', (3.25 * side, 18.75, 0), (0, 0, 0), [
            C((X(3.25, 3.5), 18.5, -0.25), (3.5, 0.5, 0.5), stick),
            C((X(5.75, 0.5), 17.75, -0.25), (0.5, 0.75, 0.5), stick),          # a twig finger
            C((X(6.5, 0.75), 18.25, -0.25), (0.75, 0.5, 0.5), stick),
        ]))
    body = [
        C((-3, 17, -3), (6, 7, 6), snow),
        C((-3.5, 17.5, -3.5), (7, 6, 7), on(snow, front=ball_front)),
        C((-3, 16.75, -3), (6, 1.25, 6), stripes),                                         # scarf
    ]
    root = Bone('body', (0, 20, 0), (0, 0, 0), body, [head, scarf] + arms)
    return Model('companion', [relative(root)], density=D)


def snowman_clips():
    idle = clip(4.0, merge({
        'arm_l': {'rotation': sine(2.0, 6, axis=2, offset=-18)}, 'arm_r': {'rotation': sine(2.0, 6, axis=2, offset=18, phase=0.5)},
        'scarf': {'rotation': sine(1.4, 8, axis=0)},
        'head': {'rotation': {'0': key([0, 0, 0]), '1.2': key([0, 0, 10]), '2.0': key([0, 0, 10]), '2.6': key([0, -15, 0]), '3.4': key([0, 0, 0]), '4': key([0, 0, 0])}},
    }, blink(at=3.6)))
    walk = clip(0.5, {   # between hops: arms out, scarf flying
        'arm_l': {'rotation': sine(0.5, 12, axis=2, offset=-28)}, 'arm_r': {'rotation': sine(0.5, 12, axis=2, offset=28)},
        'scarf': {'rotation': sine(0.25, 12, axis=0, offset=-30)},
        'head': {'rotation': sine(0.5, 5, axis=2)},
    })
    fall = clip(0.3, {'arm_l': {'rotation': [0, 0, -60]}, 'arm_r': {'rotation': [0, 0, 60]},
                      'scarf': {'rotation': [-55, 0, 0]}}, loop='hold_on_last_frame', blend=0.06)
    sleep = clip(3.0, {'head': {'rotation': [12, 0, 14]}, 'lids': {'position': [0, 0, -0.16]},
                       'arm_l': {'rotation': [0, 0, 20]}, 'arm_r': {'rotation': [0, 0, -20]},
                       'body': {'scale': curve(lambda t: [1, 1 + 0.02 * math.sin(2 * math.pi * t / 3), 1], 3.0)}}, blend=0.5)
    happy = clip(0.4, {
        'arm_l': {'rotation': sine(0.2, 30, axis=2, offset=-60)}, 'arm_r': {'rotation': sine(0.2, 30, axis=2, offset=60, phase=0.5)},
        'head': {'rotation': sine(0.4, 14, axis=2)},
        'body': {'position': curve(lambda t: [0, -1.0 * abs(math.sin(2 * math.pi * t / 0.4)), 0], 0.4)},
    }, blend=0.1)
    return {'idle': idle, 'walk': walk, 'sprint': walk, 'fall': fall, 'sleep': sleep, 'happy': happy}


# ---------------------------------------------------------------- Mini Yeti (walker)

YETI_FUR = palette('#ffffff', '#f4f6f8', '#e7ebef', '#d5dbe2', '#bfc7d1', '#9aa4b2', '#8792a2')
YETI_SKIN = palette('#b8d0e6', '#a3c1de', '#90b2d4', '#7ea2c7', '#6b90b8', '#4d6f96', '#3f5f84')


def mini_yeti():
    fur = shaded(YETI_FUR, 61)
    shag = shaded(YETI_FUR, 62, top=0)
    skin = shaded(YETI_SKIN, 63, strands=False)
    horn = solid('#f3ead6', '#ddd0b4', '#b9aa8b')

    def face_front(img):
        small_eye(img, 1, 1, iris='#1c2a3d', pupil='#0b1220')
        w = img.shape[1]
        for x in range(2, w - 2):
            put(img, x, 6, '#2b3f5c')                 # mouth
        put(img, 3, 7, '#ffffff')                     # two little fangs
        put(img, w - 4, 7, '#ffffff')
        mirrored(img, 0, 4, '#c4dbf0')

    def closed(img):
        fill(img, 0, 0, img.shape[1], img.shape[0], '#a3c1de')
        fill(img, 0, 1, img.shape[1], 2, '#2b3f5c')

    head = Bone('head', (0, 12.5, -0.5), (0, 0, 0), [
        C((-3, 7.5, -3), (6, 5.5, 5.5), fur),
        C((-2.5, 7, -2.5), (5, 0.5, 4.5), fur),
        C((-2.25, 8.5, -3.25), (4.5, 4, 0.5), on(skin, front=face_front)),
        C((-2.5, 8, -3.5), (5, 1, 0.5), shag),                                    # brow fringe
        C((-3.5, 6.5, -1), (1, 1.5, 1), horn), C(*mirror_x((-3.5, 6.5, -1), (1, 1.5, 1)), horn),
        C((-4, 5.75, -1), (0.75, 1, 1), horn), C(*mirror_x((-4, 5.75, -1), (0.75, 1, 1)), horn),
    ], [Bone('lids', (0, 0, 0), (0, 0, 0), [
        C((-1.75, 9, -3.3), (1, 1.5, 0), card(closed)), C((0.75, 9, -3.3), (1, 1.5, 0), card(closed))])])
    arms = []
    for side in (1, -1):
        def X(x0, w):
            return x0 if side > 0 else -x0 - w
        arms.append(Bone('arm_l' if side > 0 else 'arm_r', (3.5 * side, 13.5, 0), (0, 0, 0), [
            C((X(3.5, 2.25), 13, -1.25), (2.25, 6, 2.5), fur),
            C((X(3.25, 2.75), 17.5, -1.5), (2.75, 1.5, 3), shag),             # shaggy cuff
            C((X(3.5, 2.25), 19, -1.25), (2.25, 1.5, 2.5), skin),
        ]))
    legs = []
    for side in (1, -1):
        def X(x0, w):
            return x0 if side > 0 else -x0 - w
        legs.append(Bone('leg_l' if side > 0 else 'leg_r', (1.5 * side, 19.5, 0), (0, 0, 0), [
            C((X(0.25, 2.75), 19.5, -1.5), (2.75, 3.5, 3), fur),
            C((X(0, 3.25), 23, -2.25), (3.25, 1, 3.75), skin),
        ]))
    body = [
        C((-3.5, 12.5, -2.5), (7, 7.5, 5), fur),
        C((-2.5, 14, -2.75), (5, 4.5, 0.25), shaded(palette('#ffffff', '#fafbfc', '#f1f3f6', '#e5e9ee', '#d3d9e0', '#9aa4b2', '#8792a2'), 64)),
        C((-3.75, 18.5, -2.75), (7.5, 1.5, 5.5), shag),                          # shaggy fringe
        C((-4, 12.5, -2), (8, 1.5, 4), shag),                                    # shoulders
    ]
    root = Bone('body', (0, 19, 0), (0, 0, 0), body, [head] + arms + legs)
    return Model('companion', [relative(root)], density=D)


def yeti_clips():
    def stomp(length, swing, bob, lean=0.0):
        return clip(length, {
            'leg_l': {'rotation': sine(length, swing)}, 'leg_r': {'rotation': sine(length, swing, phase=0.5)},
            'arm_l': {'rotation': sine(length, swing * 0.8, phase=0.5)}, 'arm_r': {'rotation': sine(length, swing * 0.8)},
            'body': {'position': curve(lambda t: [0, -bob * abs(math.sin(2 * math.pi * t / length)), 0], length),
                     'rotation': curve(lambda t: [lean, 0, 4 * math.sin(2 * math.pi * t / length)], length)},
            'head': {'rotation': sine(length / 2, 3)},
        })
    idle = clip(4.0, merge({
        'body': {'position': sine(2.0, 0.15, axis=1)},
        'arm_l': {'rotation': sine(2.0, 4, axis=2, offset=-4)}, 'arm_r': {'rotation': sine(2.0, 4, axis=2, offset=4)},
        'head': {'rotation': {'0': key([0, 0, 0]), '1.2': key([0, 20, 0]), '2.0': key([0, 20, 0]), '2.6': key([0, -10, 6]), '3.4': key([0, 0, 0]), '4': key([0, 0, 0])}},
    }, blink(at=3.6)))
    fall = clip(0.3, {'arm_l': {'rotation': [-150, 0, 0]}, 'arm_r': {'rotation': [-150, 0, 0]},
                      'leg_l': {'rotation': [-20, 0, 0]}, 'leg_r': {'rotation': [20, 0, 0]}}, loop='hold_on_last_frame', blend=0.06)
    sleep = clip(3.2, {   # sits down for a nap
        'body': {'position': sine(3.2, 0.1, axis=1, offset=2.8)},
        'leg_l': {'rotation': [-85, -10, 0]}, 'leg_r': {'rotation': [-85, 10, 0]},
        'arm_l': {'rotation': [-35, 0, -8]}, 'arm_r': {'rotation': [-35, 0, 8]},
        'head': {'rotation': [20, 0, 8]}, 'lids': {'position': [0, 0, -0.16]},
    }, blend=0.6)
    happy = clip(0.5, {   # beats its chest
        'arm_l': {'rotation': curve(lambda t: [-70 - 20 * math.sin(4 * math.pi * t / 0.5), -30, 0], 0.5)},
        'arm_r': {'rotation': curve(lambda t: [-70 + 20 * math.sin(4 * math.pi * t / 0.5), 30, 0], 0.5)},
        'body': {'position': curve(lambda t: [0, -0.8 * abs(math.sin(2 * math.pi * t / 0.5)), 0], 0.5)},
        'head': {'rotation': [-14, 0, 0]},
    }, blend=0.1)
    return {'idle': idle, 'walk': stomp(0.7, 26, 0.5), 'sprint': stomp(0.46, 38, 0.8, lean=6),
            'fall': fall, 'sleep': sleep, 'happy': happy}


# ---------------------------------------------------------------- Baby Ender Dragon (flyer)

DRAKE = palette('#43365a', '#372b4b', '#2c223d', '#221a30', '#191324', '#5c4a78', '#6a5788')
MEMBRANE = palette('#6d4f93', '#5f4384', '#523873', '#452e62', '#392552', '#2a1d3a', '#241830')


def baby_ender_dragon():
    scales = shaded(DRAKE, 71, strands=False)
    belly = shaded(palette('#6a5a80', '#5d4e72', '#504364', '#443856', '#382e48', '#5c4a78', '#6a5788'), 72, strands=False)
    horn = solid('#c9c3d4', '#a59eb3', '#7f7890')
    eye_glow = '#e57bff'

    def head_front(img):
        for (x, y) in ((0, 1), (1, 1), (0, 2)):
            mirrored(img, x, y, '#d15cf5')
        mirrored(img, 1, 2, '#f6c9ff')

    def head_glow(img):
        for (x, y) in ((0, 1), (1, 1), (0, 2), (1, 2)):
            mirrored(img, x, y, eye_glow)
            img[y, x, 3] = 1
            img[y, img.shape[1] - 1 - x, 3] = 1

    def snout_front(img):
        mirrored(img, 1, 1, '#120d18')

    def membrane(img):
        h, w = img.shape[:2]
        for x in range(3, w, 4):          # the wing's finger bones
            for y in range(h):
                put(img, x, y, '#2a1d3a')

    def closed(img):
        fill(img, 0, 0, img.shape[1], img.shape[0], '#372b4b')

    head = Bone('head', (0, 16, -3.5), (0, 0, 0), [
        C((-1.25, 14, -5.75), (2.5, 2.75, 2.5), scales),                           # neck
        C((-2, 11.5, -9), (4, 3.5, 4), on(scales, front=head_front), glow=lit(front=head_glow)),
        C((-1.5, 12.75, -11.5), (3, 2, 2.5), on(scales, front=snout_front)),
        C((-1.75, 10.25, -6.5), (0.75, 1.5, 1), horn), C(*mirror_x((-1.75, 10.25, -6.5), (0.75, 1.5, 1)), horn),
        C((-1.75, 9.5, -6), (0.75, 0.75, 0.75), horn), C(*mirror_x((-1.75, 9.5, -6), (0.75, 0.75, 0.75)), horn),
    ], [Bone('lids', (0, 0, 0), (0, 0, 0), [
        C((-2, 12, -8.9), (1, 1, 0), card(closed)), C((1, 12, -8.9), (1, 1, 0), card(closed))])])
    wings = []
    for side in (1, -1):
        def X(x0, w):
            return x0 if side > 0 else -x0 - w
        wings.append(Bone('wing_l' if side > 0 else 'wing_r', (2.5 * side, 15.25, -1.5), (0, 0, 0), [
            C((X(2.5, 5.5), 15, -2), (5.5, 0.5, 0.75), scales),                         # arm
            C((X(7.5, 0.75), 14.75, -2.25), (0.75, 0.75, 0.75), horn),                  # claw
            C((X(2.5, 5.5), 15.25, -1.25), (5.5, 0, 4.5), on(shaded(MEMBRANE, 73, strands=False), top=membrane, bottom=membrane)),
        ]))
    tail2 = Bone('tail2', (0, 16.75, 6.5), (0, 0, 0), [
        C((-0.75, 16, 6.5), (1.5, 1.5, 3), scales),
        C((-0.5, 16.25, 9.5), (1, 1, 1.5), horn),
    ])
    tail = Bone('tail', (0, 16.5, 3.5), (0, 0, 0), [C((-1, 15.75, 3.5), (2, 2, 3), scales)], [tail2])
    body = [
        C((-2.5, 15, -3.5), (5, 4.5, 7), scales),
        C((-2, 19, -3), (4, 0.5, 6), belly),
        C((-0.5, 14.25, -2.5), (1, 0.75, 1), horn), C((-0.5, 14.25, 0), (1, 0.75, 1), horn), C((-0.5, 14.25, 2.5), (1, 0.75, 1), horn),
    ]
    for x, z in ((1, -2.5), (-2.25, -2.5), (1, 1.5), (-2.25, 1.5)):
        body.append(C((x, 19.5, z), (1.25, 1.75, 1.25), scales))
    root = Bone('body', (0, 17, 0), (0, 0, 0), body, [head, tail] + wings)
    return Model('companion', [relative(root)], density=D)


def dragon_clips():
    def flap(length, amp, lean=0.0, bob=0.4):
        return clip(length, {
            'wing_l': {'rotation': curve(lambda t: [0, 0, -amp * math.sin(2 * math.pi * t / length) - 5], length)},
            'wing_r': {'rotation': curve(lambda t: [0, 0, amp * math.sin(2 * math.pi * t / length) + 5], length)},
            'body': {'rotation': [lean, 0, 0], 'position': sine(length, bob, axis=1, phase=0.25)},
            'tail': {'rotation': sine(length * 2, 14, axis=1)}, 'tail2': {'rotation': sine(length * 2, 18, axis=1, phase=0.15)},
            'head': {'rotation': sine(length, 4, phase=0.4)},
        })
    sleep = clip(3.0, {
        'wing_l': {'rotation': [0, 55, -25]}, 'wing_r': {'rotation': [0, -55, 25]},
        'head': {'rotation': [26, 20, 0]}, 'lids': {'position': [0, 0, -0.16]},
        'tail': {'rotation': [0, 40, 0]}, 'tail2': {'rotation': [0, 50, 0]},
        'body': {'position': sine(3.0, 0.1, axis=1, offset=2.0)},
    }, blend=0.5)
    happy = clip(0.3, {
        'wing_l': {'rotation': sine(0.15, 45, axis=2, offset=-10)}, 'wing_r': {'rotation': sine(0.15, 45, axis=2, offset=10)},
        'head': {'rotation': sine(0.3, 18, axis=1)}, 'body': {'rotation': sine(0.3, 8, axis=2), 'position': sine(0.3, 0.6, axis=1)},
        'tail': {'rotation': sine(0.15, 25, axis=1)},
    }, blend=0.1)
    return {'idle': flap(0.75, 32, bob=0.5), 'fly': flap(0.5, 40, lean=10), 'sprint': flap(0.34, 48, lean=20, bob=0.3),
            'sleep': sleep, 'happy': happy}


# ---------------------------------------------------------------- UFO (flyer)

METAL = palette('#eef2f6', '#d9e0e7', '#c3ccd6', '#aab5c1', '#919dab', '#6c7886', '#5b6674')


def ufo():
    metal = shaded(METAL, 81, strands=False, rim=True)
    dark = shaded(palette('#8b97a6', '#79869a', '#69768a', '#5a6679', '#4b5668', '#3b4454', '#323a48'), 82, strands=False)
    alien = shaded(palette('#a6f07a', '#8fe063', '#79cc50', '#66b542', '#539c35', '#3c7d27', '#2f6a1f'), 83, strands=False)
    lights = ('#ffe45c', '#62e6ff', '#ff7ad9')

    def rim_side(img):
        h, w = img.shape[:2]
        for i, x in enumerate(range(1, w, 3)):
            put(img, x, h // 2, lights[i % 3])
            put(img, x, h // 2 - 1, lights[i % 3])

    def rim_glow(img):
        h, w = img.shape[:2]
        for i, x in enumerate(range(1, w, 3)):
            for y in (h // 2 - 1, h // 2):
                put(img, x, y, lights[i % 3])

    def alien_front(img):
        for (x, y) in ((0, 1), (1, 1), (0, 2), (1, 2)):
            mirrored(img, x, y, '#0d0d12')
        mirrored(img, 1, 1, '#ffffff')
        w = img.shape[1]
        put(img, w // 2 - 1, 4, '#2f6a1f')
        put(img, w // 2, 4, '#2f6a1f')

    def beam(img):
        img[..., :3] = np.array([0.55, 0.95, 1.0])
        img[..., 3] = 1

    def closed(img):
        fill(img, 0, 0, img.shape[1], img.shape[0], '#8fe063')
        fill(img, 0, 1, img.shape[1], 2, '#0d0d12')

    alien_bone = Bone('alien', (0, 19.5, 0), (0, 0, 0), [
        C((-1.5, 16.75, -1.5), (3, 2.75, 3), on(alien, front=alien_front)),
        C((-0.25, 15.75, -0.25), (0.5, 1, 0.5), alien),                       # antenna
        C((-0.5, 15, -0.5), (1, 0.75, 1), solid('#ffd6f5', '#ff7ad9', '#d94db5'), glow=lit_all('#ff7ad9')),
    ], [Bone('lids', (0, 0, 0), (0, 0, 0), [
        C((-1.5, 17.25, -1.4), (1, 1, 0), card(closed)), C((0.5, 17.25, -1.4), (1, 1, 0), card(closed))])])
    rim = Bone('rim', (0, 21.5, 0), (0, 0, 0), [
        C((-5, 21, -5), (10, 1.5, 10), on(metal, front=rim_side, back=rim_side, left=rim_side, right=rim_side),
          glow=lit(front=rim_glow, back=rim_glow, left=rim_glow, right=rim_glow)),
    ])
    body = [
        C((-3, 22.5, -3), (6, 1, 6), dark),
        C((-1.5, 23.5, -1.5), (3, 0.5, 3), solid('#bff6ff', '#8eeaff', '#5fd4f0'), glow=lit(bottom=beam)),
        C((-3.75, 20, -3.75), (7.5, 1, 7.5), metal),
        C((-2.5, 19.5, -2.5), (5, 0.5, 5), dark),                                 # cockpit floor
        C((-2.5, 18.5, -2.5), (5, 1, 0.5), metal), C((-2.5, 18.5, 2), (5, 1, 0.5), metal),   # cockpit collar
        C((-2.5, 18.5, -2), (0.5, 1, 4), metal), C((2, 18.5, -2), (0.5, 1, 4), metal),
    ]
    root = Bone('body', (0, 21, 0), (0, 0, 0), body, [rim, alien_bone])
    return Model('companion', [relative(root)], density=D)


def ufo_clips():
    idle = clip(3.2, merge({
        'rim': {'rotation': spin(1.6)},
        'body': {'rotation': curve(lambda t: [4 * math.sin(2 * math.pi * t / 3.2), 0, 4 * math.cos(2 * math.pi * t / 3.2)], 3.2, 16),
                 'position': sine(1.6, 0.3, axis=1)},
        'alien': {'rotation': {'0': key([0, 0, 0]), '0.8': key([0, 30, 0]), '1.6': key([0, -30, 0]), '2.4': key([0, 0, 0]), '3.2': key([0, 0, 0])}},
    }, blink(at=2.8, length=3.2)))
    fly = clip(0.8, {'rim': {'rotation': spin(0.8)}, 'body': {'rotation': [12, 0, 0], 'position': sine(0.8, 0.2, axis=1)}})
    sprint = clip(0.5, {'rim': {'rotation': spin(0.5)}, 'body': {'rotation': [20, 0, 0]}})
    happy = clip(0.6, {'body': {'rotation': spin(0.6), 'position': sine(0.3, 0.5, axis=1)}, 'rim': {'rotation': spin(0.3)},
                       'alien': {'rotation': sine(0.3, 15, axis=2)}}, blend=0.1)
    sleep = clip(3.0, {'lids': {'position': [0, 0, -0.16]}, 'alien': {'rotation': [15, 0, 10], 'position': [0, 0.5, 0]},
                       'body': {'position': sine(3.0, 0.05, axis=1)}}, blend=0.5)
    return {'idle': idle, 'fly': fly, 'sprint': sprint, 'sleep': sleep, 'happy': happy}


# ---------------------------------------------------------------- Frost Wisp (flyer)

ICE = palette('#f2fdff', '#d9f6ff', '#bdeeff', '#9fe2fb', '#82d3f2', '#2c5f8a', '#24507a')


def frost_wisp():
    ice = shaded(ICE, 91, strands=False)
    crystal = shaded(palette('#ffffff', '#e8fbff', '#cdf3ff', '#b0e8fc', '#93daf5', '#2c5f8a', '#24507a'), 92, strands=False)

    def face_front(img):
        for (x, y, c) in ((1, 2, '#1d4f7d'), (1, 3, '#163e63'), (2, 3, '#163e63'), (2, 2, '#ffffff'), (1, 4, '#163e63'), (2, 4, '#1d4f7d')):
            mirrored(img, x, y, c)
        w = img.shape[1]
        put(img, w // 2 - 1, 6, '#2c5f8a')
        put(img, w // 2, 6, '#2c5f8a')
        mirrored(img, 0, 5, '#ffd6ec')

    def closed(img):
        fill(img, 0, 0, img.shape[1], img.shape[0], '#d9f6ff')
        fill(img, 0, 2, img.shape[1], 3, '#163e63')

    glow = lit_all('#7fe3ff')
    flake = Bone('flake', (0, 18, 0.5), (0, 0, 0), [
        C((-0.5, 12.5, 0.25), (1, 3.5, 0.5), crystal, glow=glow),                  # up
        C((-0.5, 20, 0.25), (1, 3, 0.5), crystal, glow=glow),                      # down
        C((-5.5, 17.5, 0.25), (3.5, 1, 0.5), crystal, glow=glow),                  # left
        C((2, 17.5, 0.25), (3.5, 1, 0.5), crystal, glow=glow),                     # right
        C((-1.5, 13, 0.25), (3, 0.5, 0.5), crystal, glow=glow),                    # branches
        C((-1.5, 21.5, 0.25), (3, 0.5, 0.5), crystal, glow=glow),
        C((-4.5, 16.5, 0.25), (0.5, 3, 0.5), crystal, glow=glow),
        C((4, 16.5, 0.25), (0.5, 3, 0.5), crystal, glow=glow),
    ])
    orbit = Bone('orbit', (0, 18, 0), (0, 0, 0), [
        C((4.25, 17.25, -0.25), (0.5, 1.5, 0.5), crystal, glow=glow),
        C((-2.5, 18, 3.75), (0.5, 1, 0.5), crystal, glow=glow),
        C((-2.5, 16.75, -4.25), (0.5, 1, 0.5), crystal, glow=glow),
    ])
    core = Bone('core', (0, 18, 0), (0, 0, 0), [
        C((-2, 16, -2), (4, 4, 4), on(ice, front=face_front)),
        C((-1.5, 15.5, -1.5), (3, 0.5, 3), crystal),
        C((-1.5, 20, -1.5), (3, 0.5, 3), crystal),
    ], [Bone('lids', (0, 0, 0), (0, 0, 0), [
        C((-1.5, 17, -1.9), (1, 1.5, 0), card(closed)), C((0.5, 17, -1.9), (1, 1.5, 0), card(closed))])])
    root = Bone('body', (0, 18, 0), (0, 0, 0), [], [core, flake, orbit])
    return Model('companion', [relative(root)], density=D)


def wisp_clips():
    idle = clip(4.0, merge({
        'flake': {'rotation': spin(4.0, axis=2)}, 'orbit': {'rotation': spin(2.0)},
        'body': {'position': sine(2.0, 0.4, axis=1)}, 'core': {'rotation': sine(4.0, 8, axis=2)},
    }, blink(at=3.2)))
    fly = clip(2.0, {'flake': {'rotation': spin(2.0, axis=2)}, 'orbit': {'rotation': spin(1.0)}, 'body': {'rotation': [12, 0, 0]}})
    sprint = clip(1.0, {'flake': {'rotation': spin(1.0, axis=2)}, 'orbit': {'rotation': spin(0.5)}, 'body': {'rotation': [20, 0, 0]}})
    happy = clip(0.6, {'flake': {'rotation': spin(0.6, axis=2)}, 'orbit': {'rotation': spin(0.3)},
                       'core': {'scale': curve(lambda t: [1 + 0.12 * abs(math.sin(2 * math.pi * t / 0.6))] * 3, 0.6)},
                       'body': {'position': sine(0.3, 0.6, axis=1)}}, blend=0.1)
    sleep = clip(3.0, {'flake': {'rotation': spin(12.0, axis=2)}, 'orbit': {'rotation': spin(9.0)},
                       'lids': {'position': [0, 0, -0.16]}, 'core': {'rotation': [10, 0, 10]}}, blend=0.5)
    return {'idle': idle, 'fly': fly, 'sprint': sprint, 'sleep': sleep, 'happy': happy}


# ---------------------------------------------------------------- Robo Drone (flyer)

def robo_drone():
    metal = shaded(METAL, 101, strands=False)
    dark = shaded(palette('#5d6675', '#4c5463', '#3e4553', '#323844', '#272c36', '#62e6ff', '#3fc6e6'), 102, strands=False)
    blade = solid('#c6ced8', '#a7b1be', '#86909d')

    def hull_side(img):
        h, w = img.shape[:2]
        for x in range(1, w - 1):
            put(img, x, h - 2, '#62e6ff' if x % 3 else '#3e4553')
        put(img, 1, 1, '#7b8696')
        put(img, w - 2, 1, '#7b8696')

    def hull_glow(img):
        h, w = img.shape[:2]
        for x in range(1, w - 1):
            if x % 3:
                put(img, x, h - 2, '#62e6ff')

    def lens(img):
        h, w = img.shape[:2]
        for y in range(h):
            for x in range(w):
                d = math.hypot(x + 0.5 - w / 2, y + 0.5 - h / 2)
                if d < 1.6:
                    put(img, x, y, '#a8f4ff' if d < 0.8 else '#2fd0f5')

    def closed(img):
        fill(img, 0, 0, img.shape[1], img.shape[0], '#323844')

    hull_paint = on(metal, front=hull_side, back=hull_side, left=hull_side, right=hull_side)
    hull_light = lit(front=hull_glow, back=hull_glow, left=hull_glow, right=hull_glow)
    rotors = []
    for i, (x, z) in enumerate(((5.25, 0), (-5.25, 0), (0, 5.25), (0, -5.25))):
        rotors.append(Bone(f'rotor{i}', (x, 20, z), (0, 0, 0), [
            C((x - 0.5, 20, z - 0.5), (1, 0.75, 1), dark),
            C((x - 2, 19.75, z - 0.25), (4, 0.25, 0.5), blade),
            C((x - 0.25, 19.75, z - 2), (0.5, 0.25, 4), blade),
        ]))
    frame = Bone('frame', (0, 20.75, 0), (0, 45, 0), [
        C((2, 20.5, -0.375), (3, 0.5, 0.75), dark), C((-5, 20.5, -0.375), (3, 0.5, 0.75), dark),
        C((-0.375, 20.5, 2), (0.75, 0.5, 3), dark), C((-0.375, 20.5, -5), (0.75, 0.5, 3), dark),
    ], rotors)
    head = Bone('head', (0, 21, -2.5), (0, 0, 0), [
        C((-1.25, 20.25, -3.25), (2.5, 1.5, 1), on(dark, front=lens), glow=lit(front=lens)),
    ], [Bone('lids', (0, 0, 0), (0, 0, 0), [C((-1, 20.5, -3.15), (2, 1, 0), card(closed))])])
    body = [
        C((-2.5, 20, -2.5), (5, 2, 5), hull_paint, glow=hull_light),
        C((-1.75, 19.5, -1.75), (3.5, 0.5, 3.5), metal),
        C((-2, 22, -2), (4, 0.5, 4), dark),
        C((-0.125, 18.25, 1), (0.25, 1.25, 0.25), dark),                          # antenna
        C((-0.25, 18, 0.875), (0.5, 0.5, 0.5), solid('#ffb3b3', '#ff4d4d', '#c22d2d'), glow=lit_all('#ff4d4d')),
    ]
    for x in (1.5, -2):
        body.append(C((x, 22.5, -1.75), (0.5, 1, 0.5), dark))
        body.append(C((x, 22.5, 1.25), (0.5, 1, 0.5), dark))
        body.append(C((x, 23.5, -2.5), (0.5, 0.5, 5), dark))                      # skids
    root = Bone('body', (0, 21, 0), (0, 0, 0), body, [frame, head])
    return Model('companion', [relative(root)], density=D)


def drone_clips():
    rot = {f'rotor{i}': {'rotation': spin(0.16, turns=1 if i % 2 else -1)} for i in range(4)}
    idle = clip(3.2, merge(rot, {
        'body': {'position': sine(1.6, 0.3, axis=1), 'rotation': curve(lambda t: [3 * math.sin(2 * math.pi * t / 3.2), 0, 3 * math.cos(2 * math.pi * t / 3.2)], 3.2, 16)},
        'head': {'rotation': {'0': key([0, 0, 0]), '0.8': key([10, 35, 0]), '1.6': key([10, -35, 0]), '2.4': key([0, 0, 0]), '3.2': key([0, 0, 0])}},
    }))
    fly = clip(0.64, merge(rot, {'body': {'rotation': [12, 0, 0]}}))
    sprint = clip(0.64, merge(rot, {'body': {'rotation': [22, 0, 0]}}))
    happy = clip(0.64, merge(rot, {'body': {'rotation': spin(0.64, axis=2), 'position': sine(0.32, 0.5, axis=1)}}), blend=0.1)
    sleep = clip(3.0, {'head': {'rotation': [25, 0, 0]}, 'lids': {'position': [0, 0, -0.16]},
                       'body': {'position': sine(3.0, 0.04, axis=1)}}, blend=0.5)
    return {'idle': idle, 'fly': fly, 'sprint': sprint, 'sleep': sleep, 'happy': happy}


# ---------------------------------------------------------------- Frost Raptor (walker)

RAPTOR = palette('#d3effa', '#b9e3f5', '#9fd4ee', '#86c3e3', '#6cafd5', '#2f6f8f', '#285f7c')
RAPTOR_BELLY = palette('#ffffff', '#f6fbfd', '#eaf4f9', '#dbeaf2', '#c6dbe7', '#2f6f8f', '#285f7c')
FEATHER = palette('#7fe6ee', '#4fd1de', '#33b7c9', '#2398ad', '#1a7a90', '#ffffff', '#e9fbfd')


def frost_raptor():
    skin = shaded(RAPTOR, 111, strands=False, marks=lambda face, w, h, rng: (rng.random((h, w)) < 0.06) if face in ('top', 'left', 'right') else None)
    belly = shaded(RAPTOR_BELLY, 112, strands=False)
    feathers = shaded(FEATHER, 113, marks=lambda face, w, h, rng: np.tile((np.arange(h) % 3 == 2)[:, None], (1, w)) & (rng.random((h, w)) < 0.7))
    crest = shaded(RAPTOR_BELLY, 114, marks=lambda face, w, h, rng: np.tile((np.arange(w) % 3 == 0)[None, :], (h, 1)))
    claw = solid('#5a6270', '#2a2f38', '#181b21')

    def head_side(img):
        h, w = img.shape[:2]
        x0 = w // 2 - 1
        for (x, y, c) in ((x0, 1, '#2a2f38'), (x0 + 1, 1, '#2a2f38'), (x0 - 1, 2, '#2a2f38'), (x0, 2, '#ffc83d'), (x0 + 1, 2, '#111111'),
                          (x0 + 2, 2, '#2a2f38'), (x0, 3, '#e8a51f'), (x0 + 1, 3, '#111111'), (x0 + 1, 2, '#111111')):
            put(img, x, y, c)
        put(img, x0, 2, '#ffffff')

    def jaw_side(img):
        h, w = img.shape[:2]
        for x in range(0, w, 2):
            put(img, x, 0, '#ffffff')                      # little teeth

    def snout_front(img):
        mirrored(img, 1, 1, '#2f6f8f')                    # nostrils

    def leg_foot(img):
        h, w = img.shape[:2]
        for x in range(0, w, 2):
            put(img, x, h - 1, '#2a2f38')

    def closed(img):
        fill(img, 0, 0, img.shape[1], img.shape[0], '#9fd4ee')
        fill(img, 0, img.shape[0] // 2, img.shape[1], img.shape[0] // 2 + 1, '#2f6f8f')

    head = Bone('head', (0, 15, -3), (0, 0, 0), [
        C((-1.25, 11.5, -5.75), (2.5, 4.5, 2.5), skin),                                   # neck
        C((-2, 9.5, -9), (4, 3, 4.5), on(skin, left=head_side, right=head_side)),
        C((-1.5, 10.5, -12), (3, 2, 3), on(skin, front=snout_front)),                     # snout
        C((-1.25, 12.5, -11.5), (2.5, 0.75, 2.5), on(belly, left=jaw_side, right=jaw_side)),
        C((-0.5, 8, -8.5), (1, 1.5, 4), crest),                                           # crest
        C((-1.5, 8.75, -5), (3, 2.5, 1), crest),                                          # feather ruff behind the head
        C((-1.75, 11, -6), (3.5, 3, 0.75), feathers),
    ], [Bone('lids', (0, 10.5, -7.25), (0, 0, 0), [
        C((-1.9, 10, -7.75), (0, 1.5, 1.5), card(closed)), C((1.9, 10, -7.75), (0, 1.5, 1.5), card(closed))])])
    arms = []
    for side in (1, -1):
        def X(x0, w):
            return x0 if side > 0 else -x0 - w
        arms.append(Bone('arm_l' if side > 0 else 'arm_r', (2.5 * side, 15.5, -2.5), (20, 0, 0), [
            C((X(2.25, 1), 15.5, -3), (1, 3, 1.25), skin),
            C((X(2.75, 0.5), 15.5, -2.75), (0.5, 3, 2.25), feathers),                     # feathered arm
            C((X(2.25, 1), 18.5, -3.25), (1, 0.75, 0.5), claw),
        ]))
    legs = []
    for side in (1, -1):
        def X(x0, w):
            return x0 if side > 0 else -x0 - w
        legs.append(Bone('leg_l' if side > 0 else 'leg_r', (1.75 * side, 17.5, 0.5), (0, 0, 0), [
            C((X(0.75, 2), 16.5, -0.75), (2, 3.5, 2.5), feathers),                        # feathered thigh
            C((X(1, 1.5), 20, 0.25), (1.5, 2.75, 1.25), skin),
            C((X(0.75, 2), 22.75, -1.5), (2, 1.25, 2.5), on(skin, front=leg_foot)),
            C((X(1.5, 0.5), 22.25, -1.9), (0.5, 0.75, 0.5), claw),                        # sickle claw
        ]))
    tail2 = Bone('tail2', (0, 15.5, 7), (0, 0, 0), [
        C((-1, 15, 7), (2, 1.75, 3.5), skin),
        C((-1.75, 15.25, 10.5), (3.5, 0.5, 3), feathers),                                 # tail fan
        C((-1.25, 14.75, 9.5), (2.5, 0.5, 2.5), crest),
    ])
    tail = Bone('tail', (0, 15.5, 3.5), (0, 0, 0), [C((-1.5, 14.5, 3.5), (3, 2.5, 3.5), skin),
                                                    C((-0.75, 14, 4), (1.5, 0.5, 3), feathers)], [tail2])
    body = [
        C((-2.5, 14, -3), (5, 4.5, 6.5), skin),
        C((-2, 15, -4), (4, 4, 1), belly),                                                # chest
        C((-2, 18.5, -2.5), (4, 0.5, 5), belly),
        C((-1, 13.5, -2.5), (2, 0.5, 5), feathers),                                       # feather ridge
    ]
    root = Bone('body', (0, 16.5, 0), (0, 0, 0), body, [head, tail] + arms + legs)
    return Model('companion', [relative(root)], density=D)


def raptor_clips():
    def run(length, swing, bob, lean):
        return clip(length, {
            'leg_l': {'rotation': sine(length, swing)}, 'leg_r': {'rotation': sine(length, swing, phase=0.5)},
            'body': {'rotation': curve(lambda t: [lean, 0, 3 * math.sin(2 * math.pi * t / length)], length),
                     'position': curve(lambda t: [0, -bob * abs(math.sin(2 * math.pi * t / length)), 0], length)},
            'head': {'rotation': sine(length / 2, 5, phase=0.2, offset=-lean)},
            'tail': {'rotation': curve(lambda t: [-lean * 0.6, 10 * math.sin(2 * math.pi * t / length), 0], length)},
            'tail2': {'rotation': sine(length, 12, axis=1, phase=0.15)},
            'arm_l': {'rotation': [40, 0, 0]}, 'arm_r': {'rotation': [40, 0, 0]},
        })
    idle = clip(4.0, {
        'body': {'position': sine(2.0, 0.12, axis=1)},
        'tail': {'rotation': sine(2.0, 8, axis=1)}, 'tail2': {'rotation': sine(2.0, 12, axis=1, phase=0.2)},
        'head': {'rotation': {'0': key([0, 0, 0]), '0.8': key([-8, 30, 0]), '1.6': key([-8, 30, 0]), '2.2': key([4, -25, 8]),
                              '3.0': key([4, -25, 8]), '3.6': key([0, 0, 0]), '4': key([0, 0, 0])}},
        'lids': {'scale': {'0': key([1, 1, 1]), '3.3': key([1, 1, 1]), '3.34': key([1.1, 1, 1]), '3.48': key([1.1, 1, 1]), '3.52': key([1, 1, 1]), '4': key([1, 1, 1])}},
    })
    fall = clip(0.3, {'leg_l': {'rotation': [-45, 0, 0]}, 'leg_r': {'rotation': [-30, 0, 0]},
                      'arm_l': {'rotation': [10, 0, -60]}, 'arm_r': {'rotation': [10, 0, 60]}}, loop='hold_on_last_frame', blend=0.06)
    sleep = clip(3.2, {   # crouches down, head tucked round, tail curled
        'body': {'position': sine(3.2, 0.1, axis=1, offset=3.0)},
        'leg_l': {'rotation': [-75, 0, 0]}, 'leg_r': {'rotation': [-75, 0, 0]},
        'head': {'rotation': [25, 50, 0], 'position': [0, 1.2, 0]},
        'tail': {'rotation': [0, 35, 0]}, 'tail2': {'rotation': [0, 45, 0]},
        'lids': {'scale': [1.1, 1, 1]},
    }, blend=0.6)
    happy = clip(0.44, {
        'body': {'position': curve(lambda t: [0, -1.3 * abs(math.sin(2 * math.pi * t / 0.44)), 0], 0.44)},
        'arm_l': {'rotation': sine(0.22, 30, axis=2, offset=-40)}, 'arm_r': {'rotation': sine(0.22, 30, axis=2, offset=40)},
        'head': {'rotation': sine(0.44, 14, axis=1, offset=0)},
        'tail': {'rotation': sine(0.22, 20, axis=1)},
    }, blend=0.1)
    return {'idle': idle, 'walk': run(0.5, 32, 0.4, 4), 'sprint': run(0.34, 45, 0.6, 12), 'fall': fall, 'sleep': sleep, 'happy': happy}



# ---------------------------------------------------------------- Polar Mech (walker): a little polar bear piloting a mech

ARMOR = palette('#ffffff', '#f5f8fb', '#ebf0f5', '#dfe6ee', '#cfd8e3', '#25324a', '#1d2840')
TRIM = palette('#44587a', '#3d4f70', '#364766', '#30405c', '#2a3852', '#5fe3ff', '#3fc6e6')
CYAN = '#5fe3ff'


def polar_mech():
    armor = shaded(ARMOR, 121, strands=False, cell=6)
    trim = shaded(TRIM, 122, strands=False, cell=6)
    bear = shaded(palette('#ffffff', '#f9f7f1', '#f0ece2', '#e3ddd0', '#cfc7b6', '#a39377', '#8d7e66'), 123)
    suit = shaded(palette('#5a86c9', '#4a74b5', '#3d64a0', '#30548a', '#254473', '#ffffff', '#e8eef7'), 124, strands=False)
    claw = solid('#8b97a6', '#5d6675', '#3e4553')

    def panel(img):
        h, w = img.shape[:2]
        for x in range(w):
            put(img, x, h - 1, '#b0bfcf')
        put(img, 1, 1, '#9aa9bb')
        put(img, w - 2, 1, '#9aa9bb')

    def light_strip(img):
        h, w = img.shape[:2]
        for x in range(1, w - 1):
            put(img, x, h // 2, CYAN)

    def light_dot(img):
        h, w = img.shape[:2]
        fill(img, w // 2 - 1, h // 2 - 1, w // 2 + 1, h // 2 + 1, CYAN)

    def toes(img):
        h, w = img.shape[:2]
        for x in range(0, w, 2):
            put(img, x, h - 1, '#25324a')
            put(img, x, h - 2, '#3a4b6b')

    def vents(img):
        h, w = img.shape[:2]
        for y in range(1, h - 1, 2):
            for x in range(1, w - 1):
                put(img, x, y, '#2e3d59')

    def bear_face(img):
        w = img.shape[1]                     # 8 x 6
        mirrored(img, 2, 2, '#1b1311')
        mirrored(img, 2, 3, '#1b1311')
        put(img, 2, 2, '#ffffff')
        put(img, w - 3, 2, '#5a4038')
        put(img, w // 2 - 1, 4, '#231e1e')
        put(img, w // 2, 4, '#231e1e')
        mirrored(img, 1, 4, '#f2c9cf')        # rosy cheeks

    def closed(img):
        fill(img, 0, 0, img.shape[1], img.shape[0], '#f9f7f1')
        fill(img, 0, img.shape[0] - 1, img.shape[1], img.shape[0], '#3a2a22')

    pilot = Bone('head', (0, 13.5, -1), (0, 0, 0), [
        C((-2, 10.75, -2.75), (4, 3, 3), on(bear, front=bear_face)),
        C((-2, 10.25, -1.75), (1, 0.75, 0.75), bear), C((1, 10.25, -1.75), (1, 0.75, 0.75), bear),   # ears
    ], [Bone('lids', (0, 0, 0), (0, 0, 0), [
        C((-1.5, 11.75, -2.65), (1, 1, 0), card(closed)), C((0.5, 11.75, -2.65), (1, 1, 0), card(closed))])])
    cockpit = [
        C((-3.5, 10, 1), (7, 8, 1.5), on(trim, back=panel)),                         # back plate
        C((-4, 10.5, -3), (1, 7, 4), on(armor, left=panel, right=panel)),            # sides
        C((3, 10.5, -3), (1, 7, 4), on(armor, left=panel, right=panel)),
        C((-3.5, 9.5, -3), (7, 1, 4.5), armor),                                       # roof
        C((-3.5, 17, -3), (7, 1.5, 5.5), trim),                                       # hips
        C((-3.5, 10, -3.5), (7, 0.75, 0.5), trim),                                    # cockpit frame
        C((-3.5, 16.25, -3.5), (7, 0.75, 0.5), on(trim, front=light_strip), glow=lit(front=light_strip)),
        C((-3.5, 10, -3.5), (0.75, 7, 0.5), trim), C((2.75, 10, -3.5), (0.75, 7, 0.5), trim),
        C((-1.5, 13.75, -2), (3, 2.5, 2.5), suit),                                    # the pilot's body
        C((-2.5, 14.25, -2.75), (5, 0.5, 1), trim),                                   # control bar
        C((-5, 10.5, -2), (1.5, 2, 3.5), on(armor, top=light_dot), glow=lit(top=light_dot)),    # shoulder pads
        C((3.5, 10.5, -2), (1.5, 2, 3.5), on(armor, top=light_dot), glow=lit(top=light_dot)),
        C((-2.5, 10.5, 2.5), (5, 5, 1.5), on(trim, back=vents)),                      # reactor pack
        C((1.25, 8, 2.75), (0.5, 2.5, 0.5), trim),                                    # antenna
        C((1.125, 7.5, 2.625), (0.75, 0.75, 0.75), solid('#bff6ff', CYAN, '#3fc6e6'), glow=lit_all(CYAN)),
    ]
    arms = []
    for side in (1, -1):
        def X(x0, w):
            return x0 if side > 0 else -x0 - w
        arms.append(Bone('arm_l' if side > 0 else 'arm_r', (4.75 * side, 12, -0.25), (0, 0, 0), [
            C((X(4, 2), 11.75, -1.25), (2, 4, 2), trim),                              # upper arm
            C((X(3.875, 2.25), 15.5, -2.5), (2.25, 2.25, 4.5), on(armor, left=panel, right=panel)),   # forearm
            C((X(4.25, 0.5), 15.75, -4), (0.5, 1.5, 1.5), claw),                      # claw fingers
            C((X(5.25, 0.5), 15.75, -4), (0.5, 1.5, 1.5), claw),
            C((X(4.75, 0.5), 17, -4), (0.5, 1, 1.5), claw),
        ]))
    legs = []
    for side in (1, -1):
        def X(x0, w):
            return x0 if side > 0 else -x0 - w
        legs.append(Bone('leg_l' if side > 0 else 'leg_r', (2.25 * side, 18, 0), (0, 0, 0), [
            C((X(1, 2.5), 17.75, -1.25), (2.5, 3, 2.5), on(armor, front=panel)),      # thigh
            C((X(1.25, 2), 20.75, -1), (2, 2, 2), trim),                              # shin
            C((X(1.5, 1.5), 20.25, -1.25), (1.5, 0.75, 0.25), on(trim, front=light_dot), glow=lit(front=light_dot)),   # knee light
            C((X(0.75, 3), 22.75, -2.5), (3, 1.25, 4), on(armor, front=toes)),        # foot
            C((X(1.5, 1.5), 23.25, 1.5), (1.5, 0.75, 1), claw),                       # heel
        ]))
    root = Bone('body', (0, 15, 0), (0, 0, 0), cockpit, [pilot] + arms + legs)
    return Model('companion', [relative(root)], density=D)


def mech_clips():
    def stomp(length, swing, bob, lean=0.0):
        return clip(length, {
            'leg_l': {'rotation': sine(length, swing)}, 'leg_r': {'rotation': sine(length, swing, phase=0.5)},
            'arm_l': {'rotation': sine(length, swing * 0.6, phase=0.5, offset=-10)}, 'arm_r': {'rotation': sine(length, swing * 0.6, offset=-10)},
            'body': {'position': curve(lambda t: [0, -bob * abs(math.sin(2 * math.pi * t / length)), 0], length),
                     'rotation': curve(lambda t: [lean, 0, 3 * math.sin(2 * math.pi * t / length)], length)},
            'head': {'rotation': sine(length / 2, 3)},
        })
    idle = clip(4.0, merge({
        'body': {'position': sine(2.0, 0.12, axis=1)},
        'arm_l': {'rotation': sine(2.0, 4, offset=-10)}, 'arm_r': {'rotation': sine(2.0, 4, offset=-10, phase=0.5)},
        'head': {'rotation': {'0': key([0, 0, 0]), '1.0': key([0, 30, 0]), '1.8': key([0, 30, 0]), '2.4': key([-8, -20, 6]), '3.2': key([0, 0, 0]), '4': key([0, 0, 0])}},
    }, blink(at=3.5)))
    fall = clip(0.3, {'arm_l': {'rotation': [-120, 0, 0]}, 'arm_r': {'rotation': [-120, 0, 0]},
                      'leg_l': {'rotation': [-20, 0, 0]}, 'leg_r': {'rotation': [15, 0, 0]}}, loop='hold_on_last_frame', blend=0.06)
    sleep = clip(3.2, {   # powers down: crouches, arms hang, the pilot dozes
        'body': {'position': sine(3.2, 0.05, axis=1, offset=2.2), 'rotation': [6, 0, 0]},
        'leg_l': {'rotation': [-40, 0, 0]}, 'leg_r': {'rotation': [-40, 0, 0]},
        'arm_l': {'rotation': [10, 0, 6]}, 'arm_r': {'rotation': [10, 0, -6]},
        'head': {'rotation': [25, 0, 12]}, 'lids': {'position': [0, 0, -0.16]},
    }, blend=0.6)
    happy = clip(0.5, {   # fist pumps
        'arm_l': {'rotation': curve(lambda t: [-110 - 30 * math.sin(4 * math.pi * t / 0.5), 0, 0], 0.5)},
        'arm_r': {'rotation': curve(lambda t: [-110 + 30 * math.sin(4 * math.pi * t / 0.5), 0, 0], 0.5)},
        'body': {'position': curve(lambda t: [0, -1.0 * abs(math.sin(2 * math.pi * t / 0.5)), 0], 0.5)},
        'head': {'rotation': sine(0.5, 12, axis=2)},
    }, blend=0.1)
    return {'idle': idle, 'walk': stomp(0.7, 24, 0.5), 'sprint': stomp(0.46, 34, 0.8, lean=6),
            'fall': fall, 'sleep': sleep, 'happy': happy}



# ---------------------------------------------------------------- Polar Tiger (walker): Polar blue with navy stripes

TIGER = palette('#6cb2f4', '#559fe8', '#4390df', '#3580d3', '#2a72c9', '#0f1f3d', '#172b52')
TIGER_WHITE = palette('#ffffff', '#f5f8fc', '#e9eff7', '#dbe4f0', '#c9d5e6', '#0f1f3d', '#172b52')


def tiger_stripes(every=4, reach=(0.45, 0.9)):
    """Tiger stripes: on the sides they hang down from the back, on top they run across the spine."""
    def marks(face, w, h, rng):
        m = np.zeros((h, w), bool)
        if face in ('left', 'right', 'front', 'back'):
            for c in range(int(rng.integers(0, every)), w, every):
                n = int(h * rng.uniform(*reach))
                x = c
                for y in range(n):
                    if 0 <= x < w:
                        m[y, x] = True
                        if y < n * 0.5 and x + 1 < w:
                            m[y, x + 1] = True             # thicker near the back, tapering down
                    if rng.random() < 0.3:
                        x += int(rng.choice([-1, 1]))
        elif face == 'top':
            for r in range(int(rng.integers(0, every)), h, every):
                span = int(w * rng.uniform(0.6, 1.0))
                x0 = (w - span) // 2
                m[r, x0:x0 + span] = True
        return m
    return marks


def polar_tiger():
    fur = shaded(TIGER, 131, marks=tiger_stripes())
    plain = shaded(TIGER, 132)
    white = shaded(TIGER_WHITE, 133)
    white_striped = shaded(TIGER_WHITE, 134, marks=tiger_stripes(every=3, reach=(0.3, 0.6)))
    tail_fur = shaded(TIGER, 135, marks=lambda face, w, h, rng: np.tile((np.arange(h) % 3 == 0)[:, None], (1, w)) if face in ('left', 'right', 'top', 'bottom') else None)
    eye = '#9ff0ff'

    def skull_front(img):
        h, w = img.shape[:2]          # 12 x 10
        for (x, y, c) in ((2, 3, eye), (3, 3, '#e8fdff'), (2, 4, '#3fc6e6'), (3, 4, '#0b1730')):
            mirrored(img, x, y, c)
        for x in range(4, w - 4):     # the forehead's stripes
            if x % 2 == 0:
                put(img, x, 0, '#0f1f3d')
                put(img, x, 1, '#0f1f3d')
        mirrored(img, 1, 2, '#ffffff')   # white brows
        mirrored(img, 2, 2, '#ffffff')

    def skull_glow(img):
        for (x, y) in ((2, 3), (3, 3), (2, 4)):
            mirrored(img, x, y, eye)

    def muzzle_front(img):
        w = img.shape[1]
        put(img, w // 2 - 1, 2, '#3a4a66')
        put(img, w // 2, 2, '#3a4a66')
        for x, y in ((w // 2 - 2, 3), (w // 2 + 1, 3)):
            put(img, x, y, '#3a4a66')

    def ear_front(img):
        fill(img, 1, 1, img.shape[1] - 1, img.shape[0], '#f5f8fc')

    def ear_back(img):
        fill(img, 1, 1, img.shape[1] - 1, img.shape[0] - 1, '#ffffff')   # the white ear spots tigers have

    def paw_front(img):
        h, w = img.shape[:2]
        for x in range(1, w - 1, 2):
            put(img, x, h - 1, '#ffffff')

    def paw_bottom(img):
        fill(img, 1, 1, img.shape[1] - 1, img.shape[0] - 1, '#24324d')

    def closed(img):
        fill(img, 0, 0, img.shape[1], img.shape[0], '#4390df')
        fill(img, 0, img.shape[0] - 1, img.shape[1], img.shape[0], '#0f1f3d')

    whisker = solid('#ffffff', '#f2f6fb', '#dfe7f2')
    head = Bone('head', (0, 16.5, -5), (0, 0, 0), [
        C((-3, 11.5, -10), (6, 5, 5), on(fur, front=skull_front), glow=lit(front=skull_glow)),
        C((-3.75, 14, -9.25), (7.5, 2.5, 3), white_striped),                       # cheek ruff
        C((-1.75, 14.25, -11.5), (3.5, 2.25, 1.75), on(white, front=muzzle_front)),
        C((-0.75, 14.25, -11.75), (1.5, 0.75, 0.5), solid('#6f7fa0', '#3a4a66', '#24324d')),   # nose
        C((-1.5, 16.5, -11), (3, 0.5, 1.5), white),                                 # chin
        C((-3, 10.5, -8), (1.75, 1.5, 1), on(plain, front=ear_front, back=ear_back)),
        C(*mirror_x((-3, 10.5, -8), (1.75, 1.5, 1)), on(plain, front=ear_front, back=ear_back)),
        C((-4.5, 14.75, -10.75), (2.75, 0.25, 0.25), whisker), C(*mirror_x((-4.5, 14.75, -10.75), (2.75, 0.25, 0.25)), whisker),
        C((-4.25, 15.25, -10.5), (2.5, 0.25, 0.25), whisker), C(*mirror_x((-4.25, 15.25, -10.5), (2.5, 0.25, 0.25)), whisker),
    ], [Bone('lids', (0, 0, 0), (0, 0, 0), [
        C((-2, 13, -9.9), (1, 1, 0), card(closed)), C((1, 13, -9.9), (1, 1, 0), card(closed))])])
    body = [
        C((-3, 15, -5), (6, 5.5, 10.5), fur),
        C((-3.25, 14.5, -4.5), (6.5, 1, 4), fur),                                   # shoulders
        C((-2.75, 14.75, 1.5), (5.5, 0.75, 3.5), fur),                              # hips
        C((-2.5, 20.25, -4), (5, 0.5, 8.5), white),                                 # belly
        C((-2.5, 15.5, -5.75), (5, 4.5, 0.75), white),                              # chest
    ]
    legs = []
    for name, x, z, back in (('leg_fl', 0.75, -3, False), ('leg_fr', -2.75, -3, False), ('leg_bl', 0.75, 3, True), ('leg_br', -2.75, 3, True)):
        cubes = [C((x, 20, z - 1), (2, 3, 2), fur),
                 C((x - 0.25, 23, z - 1.5), (2.5, 1, 2.75), on(white, front=paw_front, bottom=paw_bottom))]
        if back:
            cubes.append(C((x - 0.25, 18.5, z - 1.25), (2.5, 2.5, 2.75), fur))
        legs.append(Bone(name, (x + 1, 20, z), (0, 0, 0), cubes))
    tail2 = Bone('tail2', (0, 15.75, 9.5), (0, 0, 0), [
        C((-0.625, 15.125, 9.5), (1.25, 1.25, 3), tail_fur),
        C((-0.625, 15.125, 12.5), (1.25, 1.25, 0.75), solid('#24324d', '#0f1f3d', '#0a1530')),
    ])
    tail = Bone('tail', (0, 15.5, 5.5), (-25, 0, 0), [C((-0.75, 15, 5.5), (1.5, 1.5, 4), tail_fur)], [tail2])
    root = Bone('body', (0, 18, 0), (0, 0, 0), body, [head, tail] + legs)
    return Model('companion', [relative(root)], density=D)


def tiger_clips():
    def gait(length, swing, gallop, bob, lean=0.0):
        def leg(phase):
            return {'rotation': sine(length, swing, phase=phase)}
        if gallop:
            legs = {'leg_fl': leg(0), 'leg_fr': leg(0.1), 'leg_bl': leg(0.5), 'leg_br': leg(0.6)}
        else:
            legs = {'leg_fl': leg(0), 'leg_br': leg(0.05), 'leg_fr': leg(0.5), 'leg_bl': leg(0.55)}
        legs['body'] = {'position': curve(lambda t: [0, -bob * abs(math.sin(2 * math.pi * t / length)), 0], length),
                        'rotation': curve(lambda t: [lean + (5 * math.sin(2 * math.pi * t / length) if gallop else 0), 0,
                                                     0 if gallop else 2 * math.sin(2 * math.pi * t / length)], length)}
        legs['head'] = {'rotation': sine(length / 2, 2.5)}
        legs['tail'] = {'rotation': curve(lambda t: [-25 + (15 if gallop else 0), 12 * math.sin(2 * math.pi * t / length), 0], length)}
        legs['tail2'] = {'rotation': sine(length, 16, axis=1, phase=0.15)}
        return clip(length, legs)
    idle = clip(5.0, merge({
        'body': {'position': sine(2.5, 0.12, axis=1)},
        'tail': {'rotation': curve(lambda t: [-25, 8 * math.sin(2 * math.pi * t / 2.5), 0], 5.0, 16)},
        'tail2': {'rotation': curve(lambda t: [0, 25 * math.sin(2 * math.pi * t / 2.5 - 0.8), 0], 5.0, 16)},
        'head': {'rotation': {'0': key([0, 0, 0]), '1.2': key([0, 30, 0]), '2.0': key([0, 30, 0]), '2.6': key([-6, -15, 0]), '3.6': key([-6, -15, 0]), '4.2': key([0, 0, 0]), '5': key([0, 0, 0])}},
    }, blink(at=4.4, length=5.0)))
    fall = clip(0.25, {'leg_fl': {'rotation': [-45, 0, 0]}, 'leg_fr': {'rotation': [-45, 0, 0]},
                       'leg_bl': {'rotation': [45, 0, 0]}, 'leg_br': {'rotation': [45, 0, 0]}, 'tail': {'rotation': [10, 0, 0]}},
                loop='hold_on_last_frame', blend=0.06)
    sleep = clip(3.4, {   # lies down, chin on its paws, tail curled round
        'body': {'position': sine(3.4, 0.1, axis=1, offset=2.9)},
        'leg_fl': {'rotation': [-85, 0, 0]}, 'leg_fr': {'rotation': [-85, 0, 0]},
        'leg_bl': {'rotation': [85, 0, 0]}, 'leg_br': {'rotation': [85, 0, 0]},
        'head': {'rotation': [14, 0, 0], 'position': [0, 1.4, 0]}, 'lids': {'position': [0, 0, -0.16]},
        'tail': {'rotation': [5, 60, 0]}, 'tail2': {'rotation': [0, 50, 0]},
    }, blend=0.6)
    happy = clip(0.5, {   # a playful pounce on the spot
        'body': {'rotation': curve(lambda t: [8 * math.sin(2 * math.pi * t / 0.5), 0, 0], 0.5),
                 'position': curve(lambda t: [0, -1.1 * abs(math.sin(2 * math.pi * t / 0.5)), 0], 0.5)},
        'leg_fl': {'rotation': [-45, 0, 0]}, 'leg_fr': {'rotation': [-45, 0, 0]},
        'tail': {'rotation': curve(lambda t: [-10, 30 * math.sin(4 * math.pi * t / 0.5), 0], 0.5)},
        'head': {'rotation': sine(0.5, 10, axis=2)},
    }, blend=0.1)
    return {'idle': idle, 'walk': gait(0.6, 26, False, 0.3), 'sprint': gait(0.38, 42, True, 0.7, lean=3),
            'fall': fall, 'sleep': sleep, 'happy': happy}



ITEMS = [
    dict(id='companion_mini_penguin', name='Mini Penguin', collection='polar', rarity='epic', model=mini_penguin, clips=penguin_clips,
         companion={'kind': 'walk', 'scale': 1.25, 'speed': 4.2, 'side': 0.95, 'back': 0.7, 'head': 'head'},
         description='A little penguin that waddles after you, flaps its flippers and belly-slides to keep up.'),
    dict(id='companion_arctic_fox', name='Arctic Fox', collection='polar', rarity='epic', model=arctic_fox, clips=fox_clips,
         companion={'kind': 'walk', 'scale': 1.3, 'speed': 4.6, 'side': 0.95, 'back': 0.75, 'head': 'head'},
         description='A snow-white fox that trots beside you, wags its bushy tail and curls up in it to sleep.'),
    dict(id='companion_little_snowman', name='Little Snowman', collection='polar', rarity='epic', model=little_snowman, clips=snowman_clips,
         companion={'kind': 'walk', 'hop': True, 'scale': 1.2, 'speed': 4.3, 'side': 0.95, 'back': 0.7, 'head': 'head'},
         description='A cheerful little snowman in a knitted beanie that hops along after you.'),
    dict(id='companion_mini_yeti', name='Mini Yeti', collection='polar', rarity='epic', model=mini_yeti, clips=yeti_clips,
         companion={'kind': 'walk', 'scale': 1.15, 'speed': 4.4, 'side': 1.0, 'back': 0.75, 'head': 'head'},
         description='A shaggy little yeti that stomps along beside you and beats its chest when you say hi.'),
    dict(id='companion_baby_ender_dragon', name='Baby Ender Dragon', collection='polar', rarity='legendary', model=baby_ender_dragon, clips=dragon_clips,
         companion={'kind': 'fly', 'scale': 1.2, 'speed': 5.4, 'height': 1.25, 'bob': 0.12, 'side': 1.35, 'back': 0.6, 'head': 'head'},
         description='A baby dragon with glowing eyes that flaps along at your shoulder.'),
    dict(id='companion_ufo', name='UFO', collection='polar', rarity='legendary', model=ufo, clips=ufo_clips,
         companion={'kind': 'fly', 'scale': 1.1, 'speed': 5.4, 'height': 1.3, 'bob': 0.1, 'side': 1.35, 'back': 0.55, 'head': 'alien'},
         description='A tiny flying saucer with a curious alien pilot and a ring of spinning lights.'),
    dict(id='companion_frost_wisp', name='Frost Wisp', collection='polar', rarity='legendary', model=frost_wisp, clips=wisp_clips,
         companion={'kind': 'fly', 'scale': 1.1, 'speed': 5.4, 'height': 1.3, 'bob': 0.14, 'side': 1.25, 'back': 0.5, 'head': 'core'},
         description='A little ice spirit inside a glowing snowflake, with shards that circle around it.'),
    dict(id='companion_robo_drone', name='Robo Drone', collection='polar', rarity='epic', model=robo_drone, clips=drone_clips,
         companion={'kind': 'fly', 'scale': 1.1, 'speed': 5.6, 'height': 1.35, 'bob': 0.08, 'side': 1.35, 'back': 0.55, 'head': 'head'},
         description='A four-rotor drone that hovers beside you and scans the world with its glowing lens.'),
    dict(id='companion_frost_raptor', name='Frost Raptor', collection='polar', rarity='legendary', model=frost_raptor, clips=raptor_clips,
         companion={'kind': 'walk', 'scale': 1.2, 'speed': 4.7, 'side': 1.0, 'back': 0.8, 'head': 'head'},
         description='A feathered little raptor in ice blue and teal that sprints after you and chirps for attention.'),
    dict(id='companion_polar_mech', name='Polar Mech', collection='polar', rarity='legendary', model=polar_mech, clips=mech_clips,
         companion={'kind': 'walk', 'scale': 1.1, 'speed': 4.5, 'side': 1.05, 'back': 0.8, 'head': 'head'},
         description='A little polar bear piloting a walking mech with glowing lights and claw hands.'),
    dict(id='companion_polar_tiger', name='Polar Tiger', collection='polar', rarity='legendary', model=polar_tiger, clips=tiger_clips,
         companion={'kind': 'walk', 'scale': 1.15, 'speed': 4.6, 'side': 1.05, 'back': 0.85, 'head': 'head'},
         description='A tiger in Polar blue with navy stripes and glowing ice-blue eyes that prowls along beside you.'),
]
