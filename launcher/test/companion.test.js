// The companion rules (src/renderer/companion.js; the mod's Companion.java does the same).
const test = require('node:test');
const assert = require('node:assert/strict');
const C = require('../src/renderer/companion.js');

const FLAT = { solid: (x, y) => y < 0 };
const owner = (o = {}) => ({ x: 0, y: 0, z: 0, yaw: 0, onGround: true, sneaking: false, eye: 1.62, ...o });
function run(c, cfg, o, seconds, world = FLAT) {
  for (let t = 0; t < seconds; t += 1 / 30) C.step(c, cfg, typeof o === 'function' ? o(t) : o, 1 / 30, world);
}

test('a walker follows its owner and settles beside them, looking at them', () => {
  const cfg = C.settings({ kind: 'walk' });
  const c = C.create(cfg, owner());
  run(c, cfg, (t) => owner({ z: t * 4.3 }), 5);
  const o = owner({ z: 5 * 4.3 });
  assert.ok(Math.hypot(c.x - o.x, c.z - o.z) < 3, 'keeps up while walking');
  run(c, cfg, o, 3);
  const a = C.anchor(cfg, o, c.time);
  assert.ok(Math.hypot(c.x - a[0], c.z - a[2]) < 1.2, 'settles near its spot');
  assert.equal(c.y, 0, 'on the ground');
  assert.ok(Math.abs(c.headYaw) > 1 || Math.abs(c.headPitch) > 1, 'turns its head to its owner');
});

test('it naps after its owner stands still a while, and wakes when they move', () => {
  const cfg = C.settings({ kind: 'walk' });
  const c = C.create(cfg, owner());
  run(c, cfg, owner(), 10);
  assert.ok(C.pose(c, cfg).sleeping);
  run(c, cfg, (t) => owner({ z: t * 4 }), 1);
  assert.ok(!C.pose(c, cfg).sleeping);
});

test('crouching twice quickly makes it happy', () => {
  const cfg = C.settings({ kind: 'fly' });
  const c = C.create(cfg, owner());
  run(c, cfg, (t) => owner({ sneaking: (t > 0.2 && t < 0.35) || (t > 0.5 && t < 0.65) }), 0.8);
  assert.ok(C.pose(c, cfg).happy);
  assert.ok(C.spinAngle(c) > 0);
});

test('a walker hops up a step, and pops back to its owner when it gets left far behind', () => {
  const cfg = C.settings({ kind: 'walk' });
  const step = { solid: (x, y, z) => y < 0 || (y === 0 && z >= 3) };
  const c = C.create(cfg, owner());
  run(c, cfg, (t) => owner({ y: t * 4 > 3 ? 1 : 0, z: t * 4 }), 4, step);
  assert.equal(c.y, 1, 'up on the step');
  run(c, cfg, owner({ x: 40, y: 1, z: 40 }), 0.2, step);
  assert.ok(Math.hypot(c.x - 40, c.z - 40) < 3, 'poofed back beside its owner');
});

test('a flyer hovers at its height', () => {
  const cfg = C.settings({ kind: 'fly', height: 1.3 });
  const c = C.create(cfg, owner());
  run(c, cfg, (t) => owner({ z: t * 4 }), 3);
  assert.ok(Math.abs(c.y - 1.3) < 0.4);
});
