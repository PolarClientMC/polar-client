"""Shard Hosting's headgear: the Shard Crown, a ring of floating crystal shards (Shard's crystal, from their logo)
circling above the head, tall and short in turn, each a double point that bobs on its own while the ring turns.
It floats outside the head and its hat layer (ring radius 5.6). Part of Shard's set (shardhost.py).
"""
import numpy as np

from lib import Model, Bone, Cube, rgb, rgba, gradient, bevel
from paint import coords

N_SHARDS = 8
R = 5.6


def crystal(face, w, h, f):
    """Shard's crystal: pale ice at the lit top through sky blue to deep blue, a lit facet down one side."""
    x, y = coords(w, h)
    col = gradient(np.clip(y * 0.75 + x * 0.25, 0, 1), [(0, '#d6f3ff'), (0.35, '#8ad4ff'), (0.7, '#3fa9ff'), (1, '#1f6fe0')])
    if face in ('right', 'back', 'bottom'):
        col = col * 0.62 + rgb('#0b2f6b') * 0.38          # the shadowed side, like the logo's dark edge
    facet = (np.abs(x - 0.3) < 0.12)
    col[facet] = col[facet] * 0.6 + rgb('#ffffff') * 0.4
    return bevel(rgba(col, 0.94), 0.3, 0.3, max(1, min(w, h) // 6))


def crystal_glow(face, w, h, f):
    x, y = coords(w, h)
    return rgba(np.broadcast_to(rgb('#5fe1ff'), (h, w, 3)).copy(), np.clip(0.6 - np.abs(x - 0.5), 0, 1) * 0.7)


def _shard(tall):
    """One double-pointed shard, centred on (0, 0, 0): a long point up, a short one down."""
    up = [(1.2, 1.1, 1.2), (0.85, 1.2 if tall else 0.9, 0.85), (0.5, 1.1 if tall else 0.8, 0.5), (0.25, 0.7 if tall else 0.5, 0.25)]
    cubes, yy = [], 0.0
    for w, h, d in up:
        cubes.append(Cube((-w / 2, yy - h, -d / 2), (w, h, d), crystal, glow=crystal_glow))
        yy -= h
    for w, h, d in [(0.8, 0.6, 0.8), (0.4, 0.5, 0.4)]:   # the short point underneath
        cubes.append(Cube((-w / 2, 0.0 + (0.6 if w < 0.8 else 0.0), -d / 2), (w, h, d), crystal, glow=crystal_glow))
    return cubes


def shard_crown():
    shards = []
    for i in range(N_SHARDS):
        tall = i % 2 == 0
        cubes = [Cube((c.frm[0], c.frm[1] - 9.4, c.frm[2] - R), c.size, c.paint, glow=c.glow) for c in _shard(tall)]
        bob = Bone(f'bob_{i}', pivot=(0, 0, 0), cubes=cubes)
        shards.append(Bone(f'slot_{i}', pivot=(0, 0, 0), rot=(0, 360 * i / N_SHARDS, 0), children=[bob]))
    ring = Bone('ring', pivot=(0, 0, 0), children=shards)
    anims = [{'bone': 'ring', 'type': 'spin', 'rot': [0, 28, 0]},
             {'bone': 'ring', 'type': 'wave', 'pos': [0, 0.3, 0], 'speed': 0.45, 'speedMove': 0.45}]
    for i in range(N_SHARDS):   # each shard bobs a little on its own, out of step with its neighbours
        anims.append({'bone': f'bob_{i}', 'type': 'wave', 'pos': [0, 0.35, 0], 'speed': 0.6 + 0.05 * (i % 3), 'phase': round(6.2832 * i / N_SHARDS, 3)})
    return Model('head', [ring], density=8, anims=anims, translucent=True)


CROWN = dict(id='head_shard_crown', name='Shard Crown', collection='shard', rarity='mythic', model=shard_crown, special=True,
             description="Shard Hosting's partner crown: a ring of Shard's crystals floating above your head, slowly "
                         'turning, each one bobbing on its own.')
