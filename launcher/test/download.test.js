'use strict';
// Downloads against a real local server: slow connections, stalls, resuming, and the launcher installer.
// (The update failed for players whose internet couldn't fetch the ~170 MB installer within 2 minutes.)
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const os = require('node:os');
const path = require('node:path');
const http = require('node:http');
const crypto = require('node:crypto');
const { download } = require('../src/core/http');
const updater = require('../src/core/updater');

const FILE = crypto.randomBytes(200 * 1024);
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** Starts a server whose handler(req, res, n) gets the request number; resolves to { url, requests, close }. */
async function serve(handler) {
  const requests = [];
  const sockets = new Set();
  const server = http.createServer((req, res) => {
    requests.push({ range: req.headers.range || null });
    handler(req, res, requests.length);
  });
  server.on('connection', (s) => {
    sockets.add(s);
    s.on('close', () => sockets.delete(s));
  });
  await new Promise((r) => server.listen(0, '127.0.0.1', r));
  return {
    url: `http://127.0.0.1:${server.address().port}/Polar.Client.Setup.9.9.9.exe`,
    requests,
    close: () => {
      for (const s of sockets) s.destroy();
      return new Promise((r) => server.close(r));
    },
  };
}

/** Sends `buf` in small pieces, `gap` ms apart. Stops early (and hangs) after `stopAfter` bytes, if given. */
async function trickle(res, buf, { gap = 20, piece = 8192, stopAfter = Infinity } = {}) {
  for (let i = 0; i < buf.length; i += piece) {
    if (i >= stopAfter) return; // leave the connection open with nothing coming: a stall
    if (res.destroyed) return;
    res.write(buf.subarray(i, i + piece));
    await sleep(gap);
  }
  res.end();
}

/** Answers a "Range: bytes=N-" request with 206 and the rest of the file. */
function sendRange(req, res, buf, opts) {
  const m = /^bytes=(\d+)-$/.exec(req.headers.range || '');
  const start = m ? Number(m[1]) : 0;
  if (m) {
    res.writeHead(206, { 'Content-Length': buf.length - start, 'Content-Range': `bytes ${start}-${buf.length - 1}/${buf.length}` });
  } else {
    res.writeHead(200, { 'Content-Length': buf.length });
  }
  return trickle(res, buf.subarray(start), opts);
}

const tmpDir = () => fs.mkdtempSync(path.join(os.tmpdir(), 'polar-dl-'));
const leftovers = (dir) => fs.readdirSync(dir).filter((f) => f.endsWith('.part'));

test('a slow download keeps going as long as data arrives (no limit on the whole file)', async () => {
  // ~0.5 s in total with a 150 ms "no data" limit: the old whole-file limit would have cut this off
  const srv = await serve((req, res) => sendRange(req, res, FILE, { gap: 20 }));
  const dir = tmpDir();
  const dest = path.join(dir, 'setup.exe');
  const seen = [];
  const started = Date.now();
  try {
    await download(srv.url, dest, { size: FILE.length, idleTimeout: 150, onProgress: (got, total) => seen.push([got, total]) });
    assert.ok(Date.now() - started > 300, 'it really was slower than the limit');
    assert.ok(fs.readFileSync(dest).equals(FILE));
    assert.equal(srv.requests.length, 1, 'no retries needed');
    assert.deepEqual(seen.at(-1), [FILE.length, FILE.length]);
    assert.ok(seen.every(([got], i) => i === 0 || got >= seen[i - 1][0]), 'progress only goes up');
    assert.deepEqual(leftovers(dir), []);
  } finally {
    await srv.close();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('a download that stalls is retried and carries on from where it stopped', async () => {
  const half = 96 * 1024;
  const srv = await serve((req, res, n) => {
    if (n === 1) {
      res.writeHead(200, { 'Content-Length': FILE.length });
      trickle(res, FILE, { gap: 5, stopAfter: half });
    } else {
      sendRange(req, res, FILE, { gap: 5 });
    }
  });
  const dir = tmpDir();
  const dest = path.join(dir, 'setup.exe');
  try {
    await download(srv.url, dest, { size: FILE.length, idleTimeout: 200 });
    assert.ok(fs.readFileSync(dest).equals(FILE), 'the joined file is byte-for-byte right');
    assert.equal(srv.requests.length, 2);
    assert.equal(srv.requests[0].range, null);
    assert.equal(srv.requests[1].range, `bytes=${half}-`, 'only the missing part was asked for');
    assert.deepEqual(leftovers(dir), []);
  } finally {
    await srv.close();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('a server that ignores the resume request just sends the whole file again', async () => {
  const srv = await serve((req, res, n) => {
    res.writeHead(200, { 'Content-Length': FILE.length });
    if (n === 1) {
      res.write(FILE.subarray(0, 50 * 1024));
      setTimeout(() => res.destroy(), 30); // the connection drops
    } else {
      trickle(res, FILE, { gap: 2 });
    }
  });
  const dir = tmpDir();
  const dest = path.join(dir, 'setup.exe');
  try {
    await download(srv.url, dest, { size: FILE.length, idleTimeout: 500 });
    assert.ok(fs.readFileSync(dest).equals(FILE));
    assert.equal(srv.requests.length, 2);
    assert.match(srv.requests[1].range || '', /^bytes=\d+-$/, 'it asked to resume');
  } finally {
    await srv.close();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('when nothing arrives at all, it gives up with a clear reason and leaves no part file', async () => {
  const srv = await serve(() => {}); // accepts, never answers
  const dir = tmpDir();
  try {
    await assert.rejects(
      download(srv.url, path.join(dir, 'setup.exe'), { size: 10, idleTimeout: 120, tries: 2 }),
      /nothing came from 127\.0\.0\.1:\d+ for 0s|nothing came from 127\.0\.0\.1:\d+/,
    );
    assert.equal(srv.requests.length, 2);
    assert.deepEqual(leftovers(dir), []);
  } finally {
    await srv.close();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('a file that arrives short is not installed', async () => {
  const short = FILE.subarray(0, 1000);
  const srv = await serve((req, res) => {
    res.writeHead(200, { 'Content-Length': short.length });
    res.end(short);
  });
  const dir = tmpDir();
  const dest = path.join(dir, 'setup.exe');
  try {
    await assert.rejects(download(srv.url, dest, { size: FILE.length, idleTimeout: 500, tries: 2 }), /incomplete \(1000 of 204800 bytes\)/);
    assert.equal(fs.existsSync(dest), false);
    assert.deepEqual(leftovers(dir), []);
  } finally {
    await srv.close();
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('a host that can\'t be reached says which one and why', async () => {
  const srv = await serve(() => {});
  const url = srv.url;
  await srv.close(); // nothing listens on that port any more
  const dir = tmpDir();
  try {
    await assert.rejects(download(url, path.join(dir, 'x.exe'), { tries: 1 }), /Couldn't reach 127\.0\.0\.1:\d+ \(ECONNREFUSED\)/);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test('updater: the installer download reports progress up to the full size', async () => {
  const srv = await serve((req, res) => sendRange(req, res, FILE, { gap: 1 }));
  const seen = [];
  let file;
  try {
    file = await updater.fetchInstaller(
      { url: srv.url, name: 'Polar.Client.Setup.9.9.9-test.exe', size: FILE.length },
      { onProgress: (got, total) => seen.push([got, total]) },
    );
    assert.ok(fs.readFileSync(file).equals(FILE));
    assert.equal(path.basename(file), 'Polar.Client.Setup.9.9.9-test.exe');
    assert.deepEqual(seen.at(-1), [FILE.length, FILE.length]);
  } finally {
    await srv.close();
    if (file) fs.rmSync(file, { force: true });
  }
});
