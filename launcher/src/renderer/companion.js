// Companions: a small pet that follows its owner, looks at them and reacts to what they do. The same rules as the mod
// (mod/common/.../cosmetics/Companion.java), so the wardrobe shows what players see in game. Works in the launcher
// (window.PolarCompanion) and in Node (the tests).
//
// World space is Minecraft's: blocks, y up; a yaw of 0 faces +z and the facing direction is (-sin yaw, 0, cos yaw).
// The model's "companion" settings (all optional):
//   kind    "walk" (stays on the ground, steps and hops up blocks) or "fly" (hovers, lands to sleep)
//   speed   walking speed in blocks a second (it goes up to twice that to catch up)
//   height  for flyers: how high above the owner's feet it hovers
//   bob     for flyers: how far it bobs up and down
//   side, back  where it likes to be: blocks to the owner's right and behind them
//   head    the bone that turns to look at the owner
//   hop     true: it moves in little hops instead of walking (a snowman)
(function (root) {
  'use strict';
  const DEG = 180 / Math.PI;
  const STEP = 1 / 60;
  const clamp = (v, lo, hi) => (v < lo ? lo : v > hi ? hi : v);
  const wrap = (a) => { a %= 360; return a > 180 ? a - 360 : a < -180 ? a + 360 : a; };
  const ease = (dt, tau) => 1 - Math.exp(-dt / tau);

  /** The settings of a model's "companion" block, with defaults. */
  function settings(c) {
    c = c || {};
    const fly = c.kind === 'fly';
    return {
      fly, hop: Boolean(c.hop), speed: c.speed > 0 ? c.speed : fly ? 5 : 4.3, height: c.height != null ? c.height : fly ? 1.5 : 0,
      bob: c.bob != null ? c.bob : fly ? 0.08 : 0, side: c.side != null ? c.side : 0.95, back: c.back != null ? c.back : 0.75,
      head: c.head || 'head', leash: c.leash > 0 ? c.leash : 12,
    };
  }

  /** A new companion next to its owner. */
  function create(cfg, owner) {
    const a = anchor(cfg, owner, 0);
    return {
      x: a[0], y: cfg.fly ? a[1] : owner.y, z: a[2], vx: 0, vy: 0, vz: 0, yaw: owner.yaw || 0, onGround: true,
      headYaw: 0, headPitch: 0, following: false, still: 0, sleep: 0, happy: 0, spin: 0, lastSneak: false, lastSneakAt: -10,
      ownerGround: true, ownerX: owner.x, ownerZ: owner.z, ownerSpeed: 0, stuck: 0, lastDist: 0, time: 0, poof: -10, hopAt: -10,
    };
  }

  /** Where it likes to be: beside and a little behind the owner (and up in the air for flyers). */
  function anchor(cfg, o, time) {
    const yr = (o.yaw || 0) / DEG;
    const fx = -Math.sin(yr), fz = Math.cos(yr); // facing
    const rx = -Math.cos(yr), rz = -Math.sin(yr); // the owner's right
    const bob = cfg.bob * Math.sin(time * 2.1);
    return [o.x + rx * cfg.side - fx * cfg.back, o.y + cfg.height + bob, o.z + rz * cfg.side - fz * cfg.back];
  }

  /** The top of the ground under (x, z), looking down from y; world.solid(bx, by, bz) says if a block is solid. */
  function groundAt(world, x, y, z) {
    const bx = Math.floor(x), bz = Math.floor(z), top = Math.floor(y + 0.5);
    for (let by = top; by >= top - 4; by--) if (world.solid(bx, by, bz)) return by + 1;
    return y - 4;
  }

  const yawOf = (dx, dz) => Math.atan2(-dx, dz) * DEG;

  /**
   * Advances the companion by dt seconds. owner: { x, y, z, yaw, onGround, sneaking, eye } (eye: eye height, 1.62).
   * world: { solid(bx, by, bz) }. Returns the companion (also changed in place).
   */
  function step(c, cfg, owner, dt, world) {
    for (let left = Math.min(dt, 0.25); left > 1e-6; left -= STEP) tick(c, cfg, owner, Math.min(STEP, left), world);
    return c;
  }

  function tick(c, cfg, o, dt, world) {
    c.time += dt;
    const t = c.time;
    // how the owner moves: standing still a while puts it to sleep, crouching twice quickly makes it happy
    const ov = Math.hypot(o.x - c.ownerX, o.z - c.ownerZ) / dt;
    c.ownerSpeed += (ov - c.ownerSpeed) * ease(dt, 0.15);
    c.ownerX = o.x;
    c.ownerZ = o.z;
    const jumped = c.ownerGround && o.onGround === false;
    c.ownerGround = o.onGround !== false;
    c.still = c.ownerSpeed > 0.2 || !c.ownerGround ? 0 : c.still + dt;
    if (o.sneaking && !c.lastSneak) {
      if (t - c.lastSneakAt < 0.7) { c.happy = 1.6; c.spin = 0; c.lastSneakAt = -10; } else c.lastSneakAt = t;
    }
    c.lastSneak = Boolean(o.sneaking);
    if (c.happy > 0) { c.happy = Math.max(0, c.happy - dt); c.spin = Math.min(1, c.spin + dt / 0.9); }

    const a = anchor(cfg, o, t);
    let dx = a[0] - c.x, dz = a[2] - c.z;
    let dist = Math.hypot(dx, dz);
    // too far (a teleport, a respawn) or stuck: a poof, and it's back beside you
    if (Math.hypot(dist, a[1] - c.y) > cfg.leash || c.stuck > 1.6) {
      c.x = a[0]; c.z = a[2]; c.y = cfg.fly ? a[1] : groundAt(world, a[0], o.y + 1, a[2]);
      c.vx = c.vz = c.vy = 0; c.stuck = 0; c.poof = t; c.following = false;
      dx = dz = dist = 0;
    }
    const sleepy = c.still > 8 && dist < 2.5 && c.happy <= 0;
    c.sleep = sleepy ? Math.min(1, c.sleep + dt / 0.8) : Math.max(0, c.sleep - dt / 0.3);

    // follow: start when it's fallen behind, stop once it's close (so it doesn't jitter at your feet)
    if (!c.following && dist > 1.1) c.following = true;
    if (c.following && dist < 0.3) c.following = false;
    const top = cfg.speed * (dist > 4 ? 2 : 1.25);
    const want = c.following ? clamp((dist - 0.2) * 4, 0, top) : 0;
    const tvx = dist > 1e-4 ? dx / dist * want : 0, tvz = dist > 1e-4 ? dz / dist * want : 0;
    const k = ease(dt, cfg.fly ? 0.32 : 0.2);
    c.vx += (tvx - c.vx) * k;
    c.vz += (tvz - c.vz) * k;
    const hopping = cfg.hop && !cfg.fly;
    if (!hopping || !c.onGround || want < 0.2) { c.x += c.vx * dt; c.z += c.vz * dt; }

    if (cfg.fly) {
      // hover at its height (and rise over blocks in the way); land beside you to sleep
      const floor = groundAt(world, c.x, Math.max(c.y, o.y) + 1, c.z);
      let ty = c.sleep > 0.5 ? floor : Math.max(a[1], floor + 0.4);
      if (world.solid(Math.floor(c.x), Math.floor(c.y + 0.3), Math.floor(c.z))) ty = Math.max(ty, Math.floor(c.y + 0.3) + 1.4);
      const vy = (ty - c.y) * (c.sleep > 0.5 ? 3 : 4);
      c.vy += (vy - c.vy) * ease(dt, 0.12);
      c.y += c.vy * dt;
      c.onGround = c.sleep > 0.5 && c.y - floor < 0.05;
    } else {
      // stand on the ground: fall, land, step and hop up blocks
      c.vy -= 30 * dt;
      c.y += c.vy * dt;
      const g = groundAt(world, c.x, c.y + 0.6, c.z);
      if (c.y <= g) {
        const landed = !c.onGround;
        c.y = g; c.vy = 0; c.onGround = true;
        if (landed) c.hopAt = -10;
      } else if (c.y > g + 0.05) c.onGround = false;
      if (c.onGround) {
        const sp = Math.hypot(c.vx, c.vz);
        const ax = sp > 0.3 ? c.x + c.vx / sp * 0.5 : c.x, az = sp > 0.3 ? c.z + c.vz / sp * 0.5 : c.z;
        const by = Math.floor(c.y + 0.1);
        const blocked = sp > 0.3 && world.solid(Math.floor(ax), by, Math.floor(az));
        const high = blocked && world.solid(Math.floor(ax), by + 1, Math.floor(az));
        if (blocked) c.vy = high ? 9.4 : 7.6;                       // up a block, or try a big hop over a wall
        else if (jumped && dist < 4) c.vy = 6.2;                     // you jumped: it hops too
        else if (c.happy > 1.5) c.vy = 5.5;                          // a happy hop
        else if (hopping && want > 0.2) c.vy = 5.8;                  // a snowman hops along
        if (c.vy > 0) { c.onGround = false; c.hopAt = t; }
      }
    }
    // stuck: it wants to go but gets no closer
    c.stuck = c.following && dist > 1.5 && dist >= c.lastDist - 0.4 * dt ? c.stuck + dt : 0;
    c.lastDist = dist;

    // turn: face where it's going, or you when it stops
    const sp = Math.hypot(c.vx, c.vz);
    const ty = sp > 0.35 ? yawOf(c.vx, c.vz) : yawOf(o.x - c.x, o.z - c.z);
    if (c.sleep < 0.5) c.yaw = wrap(c.yaw + wrap(ty - c.yaw) * ease(dt, sp > 0.35 ? 0.12 : 0.35));
    // and look at you: head towards your eyes, as far as a neck goes
    const ex = o.x - c.x, ez = o.z - c.z, ey = o.y + (o.eye || 1.62) - (c.y + (cfg.fly ? 0.45 : 0.55));
    const hy = c.sleep > 0.2 ? 0 : clamp(wrap(yawOf(ex, ez) - c.yaw), -70, 70);
    const hp = c.sleep > 0.2 ? 0 : clamp(-Math.atan2(ey, Math.hypot(ex, ez)) * DEG, -40, 35);
    c.headYaw += (hy - c.headYaw) * ease(dt, 0.18);
    c.headPitch += (hp - c.headPitch) * ease(dt, 0.18);
  }

  /** The flags the animation clips are picked by (keyframes.js): walk, sprint, fly, fall, sleep, happy, idle. */
  function pose(c, cfg) {
    const sp = Math.hypot(c.vx, c.vz);
    const moving = clamp(sp / cfg.speed, 0, 1.2);
    return {
      moving, sprinting: sp > cfg.speed * 1.3, onGround: cfg.fly ? true : c.onGround, flying: cfg.fly && sp > 0.5,
      sleeping: c.sleep > 0.5, happy: c.happy > 0, bodyYaw: c.yaw,
    };
  }

  /** The extra turn of the whole body: a happy spin. */
  function spinAngle(c) {
    if (c.happy <= 0 && c.spin >= 1) return 0;
    const s = c.spin, e = s < 0.5 ? 2 * s * s : 1 - Math.pow(-2 * s + 2, 2) / 2;
    return c.happy > 0 ? e * 360 : 0;
  }

  const api = { settings, create, step, pose, anchor, groundAt, spinAngle };
  if (typeof module === 'object' && module.exports) module.exports = api;
  else root.PolarCompanion = api;
})(typeof window !== 'undefined' ? window : globalThis);
