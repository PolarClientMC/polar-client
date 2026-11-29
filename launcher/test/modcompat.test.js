'use strict';
// The mods the launcher installs must agree with each other the way Fabric Loader checks them, or the game won't
// start (Sodium 0.9.3 breaks Iris up to 1.12.0, and the newest Iris for 26.3 was 1.11.7).
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const zlib = require('node:zlib');
const { matches, compare, conflicts } = require('../src/core/modcompat');
const { syncMods } = require('../src/core/mods');

/** A tiny jar (zip) holding only fabric.mod.json, deflated like real jars. */
function jar(modJson) {
  const name = Buffer.from('fabric.mod.json');
  const raw = Buffer.from(JSON.stringify(modJson));
  const data = zlib.deflateRawSync(raw);
  const crc = zlib.crc32 ? zlib.crc32(raw) : 0;
  const local = Buffer.alloc(30);
  local.writeUInt32LE(0x04034b50, 0); local.writeUInt16LE(20, 4); local.writeUInt16LE(8, 8);
  local.writeUInt32LE(crc >>> 0, 14); local.writeUInt32LE(data.length, 18); local.writeUInt32LE(raw.length, 22); local.writeUInt16LE(name.length, 26);
  const central = Buffer.alloc(46);
  central.writeUInt32LE(0x02014b50, 0); central.writeUInt16LE(20, 4); central.writeUInt16LE(20, 6); central.writeUInt16LE(8, 10);
  central.writeUInt32LE(crc >>> 0, 16); central.writeUInt32LE(data.length, 20); central.writeUInt32LE(raw.length, 24); central.writeUInt16LE(name.length, 28);
  central.writeUInt32LE(0, 42);
  const cdOffset = 30 + name.length + data.length;
  const end = Buffer.alloc(22);
  end.writeUInt32LE(0x06054b50, 0); end.writeUInt16LE(1, 8); end.writeUInt16LE(1, 10);
  end.writeUInt32LE(46 + name.length, 12); end.writeUInt32LE(cdOffset, 16);
  return Buffer.concat([local, name, data, central, name, end]);
}

test('version ranges read like Fabric reads them', () => {
  assert.equal(matches('<=1.12.0', '1.11.7+mc26.3'), true);
  assert.equal(matches('<=1.12.0', '1.12.1+mc26.3'), false);
  assert.equal(matches('0.9.x', '0.9.2+mc26.3'), true);
  assert.equal(matches('0.9.x', '0.10.0'), false);
  assert.equal(matches('>=0.8 <0.10', '0.9.3'), true);
  assert.equal(matches(['<0.5', '>=0.9'], '0.9.0'), true);
  assert.equal(matches('*', 'anything'), true);
  assert.equal(matches('~1.21.10', '1.21.11'), true);
  assert.equal(matches('~1.21.10', '1.22.0'), false);
  assert.equal(matches('^3.0.0', '3.4.1'), true);
  assert.equal(compare('1.0.0-beta.2', '1.0.0'), -1);
});

test('finds a break and an unmet depends', () => {
  const sodium = { id: 'sodium', version: '0.9.3+mc26.3', depends: {}, breaks: { iris: '<=1.12.0' }, provides: [] };
  const iris = { id: 'iris', version: '1.11.7+mc26.3', depends: { sodium: '0.9.x' }, breaks: {}, provides: [] };
  assert.deepEqual(conflicts([sodium, iris]).map((c) => `${c.from.id} ${c.kind} ${c.to.id}`), ['sodium breaks iris']);
  const newSodium = { ...sodium, version: '0.10.0', breaks: {} };
  assert.deepEqual(conflicts([newSodium, iris]).map((c) => `${c.from.id} ${c.kind} ${c.to.id}`), ['iris depends sodium']);
});

function fakeModrinth(catalog) {
  // catalog: slug -> [{ v, json }] newest first
  const ids = { 'fabric-api': 'P7dR8mSH', sodium: 'AANobbMI', iris: 'YL57xq9U' };
  global.fetch = async (url) => {
    const u = String(url);
    if (u.startsWith('https://api.modrinth.com/v2/project/')) {
      const key = decodeURIComponent(u.split('/project/')[1].split('/')[0]);
      const slug = Object.keys(ids).find((k) => k === key || ids[k] === key);
      const list = (catalog[slug] || []).map((x) => {
        const fileUrl = `https://cdn.test/${slug}/${encodeURIComponent(x.v)}.jar`;
        return { project_id: ids[slug], version_number: x.v, version_type: 'release',
          dependencies: slug === 'iris' ? [{ project_id: 'AANobbMI', dependency_type: 'required' }] : [],
          files: [{ primary: true, url: fileUrl, filename: `${slug}-${x.v}.jar`, size: jar(x.json).length, hashes: {} }] };
      });
      return new Response(JSON.stringify(list), { status: 200 });
    }
    if (u.startsWith('https://cdn.test/')) {
      const [, slug, enc] = /cdn\.test\/([^/]+)\/(.+)\.jar$/.exec(u);
      const v = decodeURIComponent(enc);
      const x = catalog[slug].find((y) => y.v === v);
      return new Response(jar(x.json), { status: 200 });
    }
    return new Response('nope', { status: 404 });
  };
}

const api = { v: '0.166.2', json: { id: 'fabric-api', version: '0.166.2+26.3' } };
const sodium093 = { v: 'mc26.3-0.9.3-fabric', json: { id: 'sodium', version: '0.9.3+mc26.3', breaks: { iris: '<=1.12.0' } } };
const sodium092 = { v: 'mc26.3-0.9.2-fabric', json: { id: 'sodium', version: '0.9.2+mc26.3' } };
const iris = { v: '1.11.7+26.3-fabric', json: { id: 'iris', version: '1.11.7+mc26.3', depends: { sodium: '0.9.x' } } };

test('the newest Sodium refusing Iris: an older Sodium is used instead', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'polar-compat-'));
  fakeModrinth({ 'fabric-api': [api], sodium: [sodium093, sodium092], iris: [iris] });
  const lines = [];
  const res = await syncMods({ gameDir: dir, gameVersion: '26.3', enabledOptional: ['sodium', 'iris'], bundledJar: null, polar: false, log: (m) => lines.push(m) });
  const files = fs.readdirSync(path.join(dir, 'mods')).filter((f) => f.endsWith('.jar')).sort();
  assert.deepEqual(files, ['fabric-api-0.166.2.jar', 'iris-1.11.7+26.3-fabric.jar', 'sodium-mc26.3-0.9.2-fabric.jar']);
  assert.ok(res.installed.includes('Sodium mc26.3-0.9.2-fabric'));
  assert.ok(lines.some((l) => /using Sodium mc26\.3-0\.9\.2-fabric instead/.test(l)), lines.join('\n'));
  fs.rmSync(dir, { recursive: true, force: true });
});

test('no Sodium works with this Iris: Iris is left out, the game still starts', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'polar-compat-'));
  fakeModrinth({ 'fabric-api': [api], sodium: [sodium093], iris: [iris] });
  const lines = [];
  const res = await syncMods({ gameDir: dir, gameVersion: '26.3', enabledOptional: ['sodium', 'iris'], bundledJar: null, polar: false, log: (m) => lines.push(m) });
  const files = fs.readdirSync(path.join(dir, 'mods')).filter((f) => f.endsWith('.jar')).sort();
  assert.deepEqual(files, ['fabric-api-0.166.2.jar', 'sodium-mc26.3-0.9.3-fabric.jar']);
  assert.ok(res.skipped.includes('Iris Shaders'));
  assert.ok(lines.some((l) => /left out this time/.test(l)), lines.join('\n'));
  fs.rmSync(dir, { recursive: true, force: true });
});

test('mods that agree are left as they are', async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'polar-compat-'));
  fakeModrinth({ 'fabric-api': [api], sodium: [sodium092], iris: [iris] });
  const res = await syncMods({ gameDir: dir, gameVersion: '26.3', enabledOptional: ['sodium', 'iris'], bundledJar: null, polar: false });
  assert.deepEqual(res.skipped, []);
  assert.equal(res.installed.length, 3);
  fs.rmSync(dir, { recursive: true, force: true });
});
