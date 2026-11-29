'use strict';
// Checks that the mods the launcher installs agree with each other, the way Fabric Loader does at start:
// a mod's "depends" must be met by the version present, and nothing may match another mod's "breaks".
// Modrinth's newest builds don't always agree (Sodium 0.9.3 breaks every Iris up to 1.12.0, while the newest Iris
// for 26.3 is 1.11.7), and Fabric then refuses to start the game at all.
const fsp = require('node:fs/promises');
const zlib = require('node:zlib');
const { listEntries } = require('./unzip');

/** fabric.mod.json of a jar: { id, version, depends, breaks, provides }, or null if it isn't a Fabric mod. */
async function readModInfo(file) {
  try {
    const buf = await fsp.readFile(file);
    const e = listEntries(buf).find((x) => x.name === 'fabric.mod.json');
    if (!e) return null;
    const start = e.localOffset + 30 + buf.readUInt16LE(e.localOffset + 26) + buf.readUInt16LE(e.localOffset + 28);
    const data = buf.subarray(start, start + e.compressedSize);
    const text = (e.method === 8 ? zlib.inflateRawSync(data) : data).toString('utf8');
    // some mods put raw line breaks inside strings; JSON.parse would reject those
    const json = JSON.parse(text.replace(/[\r\n\t]+/g, ' '));
    if (!json || typeof json.id !== 'string') return null;
    return {
      id: json.id,
      version: String(json.version || '0'),
      depends: json.depends || {},
      breaks: json.breaks || {},
      provides: Array.isArray(json.provides) ? json.provides : [],
    };
  } catch {
    return null;
  }
}

// ---------------------------------------------------------------- version predicates (Fabric's flavour of semver)

function parse(v) {
  const s = String(v).trim().replace(/\+.*$/, ''); // build metadata never counts
  const dash = s.indexOf('-');
  const core = dash >= 0 ? s.slice(0, dash) : s;
  const pre = dash >= 0 ? s.slice(dash + 1) : null;
  const parts = core.split('.');
  if (!parts.every((p) => /^\d+$/.test(p) || /^[xX*]$/.test(p))) return null;
  return { nums: parts.map((p) => (/^\d+$/.test(p) ? Number(p) : null)), pre };
}

function comparePre(a, b) {
  if (a === b) return 0;
  if (a === null) return 1; // a release is newer than its pre-releases
  if (b === null) return -1;
  const as = a.split('.'), bs = b.split('.');
  for (let i = 0; i < Math.max(as.length, bs.length); i++) {
    if (as[i] === undefined) return -1;
    if (bs[i] === undefined) return 1;
    const an = /^\d+$/.test(as[i]), bn = /^\d+$/.test(bs[i]);
    if (an && bn) { const d = Number(as[i]) - Number(bs[i]); if (d) return Math.sign(d); }
    else if (an !== bn) return an ? -1 : 1;
    else if (as[i] !== bs[i]) return as[i] < bs[i] ? -1 : 1;
  }
  return 0;
}

/** -1, 0 or 1; null when either isn't a version Fabric would compare. */
function compare(a, b) {
  const pa = parse(a), pb = parse(b);
  if (!pa || !pb) return null;
  for (let i = 0; i < Math.max(pa.nums.length, pb.nums.length); i++) {
    const x = pa.nums[i] ?? 0, y = pb.nums[i] ?? 0;
    if (x !== y) return x < y ? -1 : 1;
  }
  return comparePre(pa.pre, pb.pre);
}

function matchTerm(term, version) {
  term = term.trim();
  if (!term || term === '*') return true;
  const m = /^(>=|<=|>|<|=|~|\^)?\s*(.+)$/.exec(term);
  const op = m[1] || '', target = m[2];
  const t = parse(target), v = parse(version);
  if (!t || !v) return String(version).replace(/\+.*$/, '') === target.replace(/\+.*$/, '');
  const wild = t.nums.indexOf(null);
  if (wild >= 0 && (op === '' || op === '=')) {
    // 0.9.x: every number before the x must match
    for (let i = 0; i < wild; i++) if ((v.nums[i] ?? 0) !== t.nums[i]) return false;
    return true;
  }
  const base = t.nums.map((n) => n ?? 0).join('.') + (t.pre ? `-${t.pre}` : '');
  const c = compare(version, base);
  if (c === null) return false;
  switch (op) {
    case '>=': return c >= 0;
    case '<=': return c <= 0;
    case '>': return c > 0;
    case '<': return c < 0;
    case '~': { // same major.minor
      if (c < 0) return false;
      return (v.nums[0] ?? 0) === (t.nums[0] ?? 0) && (t.nums.length < 2 || (v.nums[1] ?? 0) === (t.nums[1] ?? 0));
    }
    case '^': return c >= 0 && (v.nums[0] ?? 0) === (t.nums[0] ?? 0);
    default: return c === 0;
  }
}

/** True if `version` is in the range: a string (space-separated terms, all must hold) or a list (any may hold). */
function matches(range, version) {
  if (Array.isArray(range)) return range.length === 0 || range.some((r) => matches(r, version));
  if (range == null) return true;
  return String(range).split(/\s+/).filter(Boolean).every((term) => matchTerm(term, version));
}

/**
 * Disagreements between mods: [{ from, to, kind: 'breaks' | 'depends', range }]. `from` is the mod whose
 * fabric.mod.json says it; `to` is the mod it's about. Mods that aren't present are never a problem here
 * (Fabric reports missing ones itself, and Minecraft, Java and the loader aren't jars in the folder).
 */
function conflicts(infos) {
  const byId = new Map();
  for (const info of infos) {
    byId.set(info.id, info);
    for (const p of info.provides) if (!byId.has(p)) byId.set(p, info);
  }
  const out = [];
  for (const a of infos) {
    for (const [id, range] of Object.entries(a.breaks)) {
      const b = byId.get(id);
      if (b && b !== a && matches(range, b.version)) out.push({ from: a, to: b, kind: 'breaks', range });
    }
    for (const [id, range] of Object.entries(a.depends)) {
      const b = byId.get(id);
      if (b && b !== a && !matches(range, b.version)) out.push({ from: a, to: b, kind: 'depends', range });
    }
  }
  return out;
}

module.exports = { readModInfo, matches, compare, conflicts };
