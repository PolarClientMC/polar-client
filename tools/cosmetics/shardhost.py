"""Shard Hosting's set (partner, code only), in the ice blues of Shard's crystal logo (assets/shard_logo.png).

    Shard Cape    their crystal glowing over cracked dark glass (HD)          capes.ITEMS   (shardcape.py)
    Shard Wings   blades of Shard's crystal (HazeSMP's bird wing, new art)    wings.ITEMS   (shardwings.py)
    Shard Crown   a ring of their crystals floating above the head            heads.ITEMS   (shardcrown.py)
    Shard Trail   crystal points at every step, shards, sparkles              auras.ITEMS   (shardfx.py)
    Shard Orbit   their crystals circling you, a ring of points underfoot     auras.ITEMS   (shardfx.py)

Plus the SHARD name tag (tags.py). All mythic and special (given out with codes, not bought).
"""

COLLECTION = {'id': 'shard', 'name': 'Shard Hosting'}


def register():
    import auras
    import capes
    import heads
    import wings
    import shardcape
    import shardcrown
    import shardfx
    import shardwings
    for kind, item in ((capes, shardcape.CAPE), (wings, shardwings.WINGS), (heads, shardcrown.CROWN), (auras, shardfx.TRAIL), (auras, shardfx.AURA)):
        if all(i['id'] != item['id'] for i in kind.ITEMS):
            kind.ITEMS.append(item)
    wings.PARTICLES[shardwings.WINGS['id']] = shardwings.PARTICLES
