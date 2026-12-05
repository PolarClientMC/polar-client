'use strict';
// Small fetch/download helpers: retries, timeouts, SHA-1 verification and parallel downloads.
const fs = require('node:fs');
const fsp = require('node:fs/promises');
const path = require('node:path');
const crypto = require('node:crypto');
const { Readable } = require('node:stream');
const { pipeline } = require('node:stream/promises');

// names the launcher and where it lives, as Modrinth and other APIs ask; both come from package.json
const PKG = require('../../package.json');
const HOME = PKG.polar && PKG.polar.updateRepo ? ` (+https://github.com/${PKG.polar.updateRepo})` : '';
const USER_AGENT = `polar-client-launcher/${PKG.version}${HOME}`;

function sleep(ms) {
  return new Promise((r) => setTimeout(r, ms));
}

async function withRetries(fn, tries = 3) {
  let lastError;
  for (let i = 0; i < tries; i++) {
    try {
      return await fn();
    } catch (e) {
      lastError = e;
      if (e && e.noRetry) break;
      await sleep(400 * (i + 1) ** 2);
    }
  }
  throw lastError;
}

async function request(url, options = {}) {
  const res = await fetch(url, {
    ...options,
    headers: { 'User-Agent': USER_AGENT, ...(options.headers || {}) },
    // a caller's own signal (downloads) replaces the whole-request time limit
    signal: options.signal || AbortSignal.timeout(options.timeout || 30000),
  });
  if (!res.ok) {
    const body = await res.text().catch(() => '');
    const err = new Error(`${options.method || 'GET'} ${url} failed: HTTP ${res.status} ${body.slice(0, 200)}`);
    err.status = res.status;
    err.body = body;
    if (res.status >= 400 && res.status < 500 && res.status !== 429) err.noRetry = true;
    throw err;
  }
  return res;
}

async function getJson(url, options = {}) {
  return withRetries(async () => (await request(url, options)).json());
}

async function postJson(url, body, headers = {}) {
  const res = await request(url, {
    method: 'POST',
    body: JSON.stringify(body),
    headers: { 'Content-Type': 'application/json', Accept: 'application/json', ...headers },
  });
  return res.json();
}

async function postForm(url, form) {
  const res = await request(url, {
    method: 'POST',
    body: new URLSearchParams(form).toString(),
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
  });
  return res.json();
}

/** Fetches JSON and keeps a copy on disk; falls back to the copy when offline. */
async function getJsonCached(url, cacheFile, options = {}) {
  try {
    const data = await getJson(url, options);
    await fsp.mkdir(path.dirname(cacheFile), { recursive: true });
    await fsp.writeFile(cacheFile, JSON.stringify(data));
    return data;
  } catch (e) {
    try {
      return JSON.parse(await fsp.readFile(cacheFile, 'utf8'));
    } catch {
      throw e;
    }
  }
}

async function sha1File(file) {
  const hash = crypto.createHash('sha1');
  await pipeline(fs.createReadStream(file), hash);
  return hash.digest('hex');
}

/** True if the file exists and (when a hash is given) matches it. */
async function isValid(file, sha1, size) {
  try {
    const st = await fsp.stat(file);
    if (!st.isFile()) return false;
    if (size != null && st.size !== size) return false;
    if (sha1) return (await sha1File(file)) === sha1.toLowerCase();
    return true;
  } catch {
    return false;
  }
}

/**
 * How long a download may go without receiving anything before it is retried.
 * There is deliberately no limit on the whole download: the launcher installer is ~170 MB, and a 2-minute
 * limit on the whole file made every update fail on connections slower than ~11 Mbit/s.
 */
const IDLE_TIMEOUT = 60000;

const hostOf = (url) => {
  try {
    return new URL(url).host;
  } catch {
    return 'the server';
  }
};

/**
 * One attempt at fetching `url` into `tmp`. If `tmp` already holds part of the file (an earlier attempt
 * stopped), it asks for the rest only; a server that doesn't do ranges just sends the whole file again.
 */
async function fetchInto(url, tmp, { size, onProgress, idleTimeout }) {
  let have = 0;
  try {
    have = (await fsp.stat(tmp)).size;
  } catch {
    // nothing downloaded yet
  }
  if (size != null && have > size) {
    await fsp.rm(tmp, { force: true });
    have = 0;
  }
  if (size != null && have === size && have > 0) return; // the last attempt got it all; it's checked next

  const controller = new AbortController();
  let timer;
  let stalled = false;
  const arm = () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      stalled = true;
      controller.abort();
    }, idleTimeout);
  };
  arm();
  try {
    const res = await request(url, { signal: controller.signal, headers: have > 0 ? { Range: `bytes=${have}-` } : {} });
    const resumed = have > 0 && res.status === 206;
    if (resumed) {
      const m = /^bytes (\d+)-/.exec(res.headers.get('content-range') || '');
      if (!m || Number(m[1]) !== have) {
        // it sent a different part than we asked for: start over on the next try
        controller.abort();
        await fsp.rm(tmp, { force: true });
        throw new Error(`${hostOf(url)} sent the wrong part of the file`);
      }
    } else {
      have = 0; // the whole file is coming again
    }
    const length = Number(res.headers.get('content-length')) || 0;
    const total = size != null ? size : length ? have + length : 0;
    let received = have;
    if (onProgress) onProgress(received, total);
    await pipeline(
      Readable.fromWeb(res.body),
      async function* countBytes(source) {
        for await (const chunk of source) {
          arm();
          received += chunk.length;
          if (onProgress) onProgress(received, total);
          yield chunk;
        }
      },
      fs.createWriteStream(tmp, { flags: resumed ? 'a' : 'w' }),
    );
  } catch (e) {
    if (stalled) throw new Error(`Download stopped: nothing came from ${hostOf(url)} for ${Math.round(idleTimeout / 1000)}s`);
    if (e && e.status === 416) {
      // the partial file no longer fits what the server has: drop it and try again from the start
      await fsp.rm(tmp, { force: true });
      e.noRetry = false;
    }
    if (e && e.message === 'fetch failed' && e.cause) {
      // Node hides the reason; "ENOTFOUND" or "connect timeout" tells a blocked host from a slow one
      throw new Error(`Couldn't reach ${hostOf(url)} (${e.cause.code || e.cause.message})`, { cause: e });
    }
    throw e;
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Downloads to a temp file, verifies, then moves into place. Skips files that are already valid.
 * A download only gives up when nothing arrives for `idleTimeout` ms (not after a fixed time), and each retry
 * carries on from where the last one stopped. onProgress(received, total) reports bytes (total 0 = unknown).
 */
async function download(url, dest, { sha1, size, onProgress, idleTimeout = IDLE_TIMEOUT, tries = 3 } = {}) {
  if (await isValid(dest, sha1, size)) return false;
  await fsp.mkdir(path.dirname(dest), { recursive: true });
  const tmp = `${dest}.${process.pid}.part`;
  try {
    await withRetries(async () => {
      await fetchInto(url, tmp, { size, onProgress, idleTimeout });
      if (sha1) {
        const got = await sha1File(tmp);
        if (got !== sha1.toLowerCase()) {
          await fsp.rm(tmp, { force: true });
          throw new Error(`Checksum mismatch for ${path.basename(dest)} (expected ${sha1}, got ${got})`);
        }
      } else if (size != null) {
        // no checksum (the launcher installer): at least make sure the whole file arrived
        const got = (await fsp.stat(tmp)).size;
        if (got !== size) {
          throw new Error(`${path.basename(dest)} is incomplete (${got} of ${size} bytes)`);
        }
      }
    }, tries);
    await fsp.rename(tmp, dest);
  } catch (e) {
    await fsp.rm(tmp, { force: true }).catch(() => {});
    throw e;
  }
  return true;
}

/**
 * Runs download tasks with limited parallelism.
 * tasks: [{ url, dest, sha1?, size? }]. onProgress(done, total, task).
 */
async function downloadAll(tasks, { concurrency = 12, onProgress } = {}) {
  let next = 0;
  let done = 0;
  const failures = [];
  async function worker() {
    while (next < tasks.length) {
      const task = tasks[next++];
      try {
        await download(task.url, task.dest, task);
      } catch (e) {
        failures.push({ task, error: e });
      }
      done++;
      if (onProgress) onProgress(done, tasks.length, task);
    }
  }
  await Promise.all(Array.from({ length: Math.min(concurrency, tasks.length) }, worker));
  if (failures.length) {
    const first = failures[0];
    const err = new Error(`${failures.length} download(s) failed. First: ${path.basename(first.task.dest)} — ${first.error.message}`);
    err.failures = failures;
    throw err;
  }
}

module.exports = { USER_AGENT, request, getJson, getJsonCached, postJson, postForm, download, downloadAll, isValid, sha1File };
