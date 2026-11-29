// Crash logs from Polar PE, players reported in game, and "typing": the Hub's side and what Polar Bot posts.
import test from 'node:test';
import assert from 'node:assert/strict';
import { makeCtx } from './shim.js';
import { Hub, useCatalog } from '../src/hub.js';
import { crashPost, reportPost } from '../src/discord/game.js';

useCatalog({ version: 1, items: [] });

/** A stand-in for Polar Bot's Durable Object: remembers what the Hub sent. */
function fakeBot(status = 200) {
  const got = [];
  const stub = {
    fetch: async (req) => {
      got.push({ path: new URL(req.url).pathname, body: JSON.parse(await req.text()) });
      return new Response(JSON.stringify(status === 200 ? { ok: true } : { error: 'No channel' }), { status });
    },
  };
  return { got, binding: { idFromName: () => 'id', get: () => stub } };
}

function setup(env = {}) {
  const hub = new Hub(makeCtx(), { TOKEN_SECRET: 'test-secret-0123456789', ADMIN_TOKEN: 'admin-pass-123456', ...env });
  const call = async (method, path, { body, token, ip = '1.2.3.4' } = {}) => {
    const h = { 'CF-Connecting-IP': ip };
    if (token) h.Authorization = `Bearer ${token}`;
    const res = await hub.fetch(new Request(`https://polar.test${path}`, { method, headers: h, body: body === undefined ? undefined : JSON.stringify(body) }));
    const text = await res.text();
    return { status: res.status, data: text ? JSON.parse(text) : null };
  };
  return { hub, call };
}

async function offline(call, name) {
  const r = await call('POST', '/v1/auth/offline', { body: { name } });
  assert.equal(r.status, 200, JSON.stringify(r.data));
  return r.data;
}

test('crash logs go to Polar Bot, with or without sign-in; empty or spammed ones are refused', async () => {
  const bot = fakeBot();
  const { call } = setup({ BOT: bot.binding });
  const log = 'line\n'.repeat(10) + 'java.lang.IllegalStateException: boom\n';
  const r = await call('POST', '/v1/crash', { body: { log, device: 'vivo I2404', android: '16', app: 'Polar PE', appVersion: '1.0', name: 'AdminCanyon' } });
  assert.equal(r.status, 200, JSON.stringify(r.data));
  assert.equal(bot.got.length, 1);
  assert.equal(bot.got[0].path, '/internal/crash');
  assert.equal(bot.got[0].body.device, 'vivo I2404');
  assert.equal(bot.got[0].body.player.name, 'AdminCanyon');
  assert.ok(bot.got[0].body.log.endsWith('boom\n'));
  // signed in: the player comes from the token, not the body
  const me = await offline(call, 'Frosty');
  await call('POST', '/v1/crash', { body: { log, name: 'Someone' }, token: me.token });
  assert.equal(bot.got[1].body.player.name, 'Frosty');
  assert.equal((await call('POST', '/v1/crash', { body: { log: '  ' } })).status, 400);
  let last;
  for (let i = 0; i < 6; i++) last = await call('POST', '/v1/crash', { body: { log }, ip: '9.9.9.9' });
  assert.equal(last.status, 200);
  assert.equal((await call('POST', '/v1/crash', { body: { log }, ip: '9.9.9.9' })).status, 429);
  // no Discord connected
  const bare = setup();
  assert.equal((await bare.call('POST', '/v1/crash', { body: { log } })).status, 503);
  // no channel for it: the bot's answer is passed on
  const nochan = setup({ BOT: fakeBot(409).binding });
  const n = await nochan.call('POST', '/v1/crash', { body: { log } });
  assert.equal(n.status, 409);
});

test('reports are kept and posted; typing only reaches friends', async () => {
  const bot = fakeBot();
  const { hub, call } = setup({ BOT: bot.binding });
  const a = await offline(call, 'Frosty');
  const b = await offline(call, 'Glacier');
  assert.equal((await call('POST', '/v1/report', { body: { uuid: b.uuid, reason: 'nope' }, token: a.token })).status, 400);
  assert.equal((await call('POST', '/v1/report', { body: { uuid: a.uuid, reason: 'spam' }, token: a.token })).status, 400);
  const r = await call('POST', '/v1/report', { body: { uuid: b.uuid, reason: 'cheating', details: 'kill aura', server: 'play.example.net' }, token: a.token });
  assert.equal(r.status, 200, JSON.stringify(r.data));
  assert.match(r.data.message, /Glacier/);
  const rows = hub.sql.exec('SELECT reporter, target, target_name, reason, details, server FROM player_reports').toArray();
  assert.equal(rows.length, 1);
  assert.equal(rows[0].target_name, 'Glacier');
  assert.equal(rows[0].reason, 'cheating');
  assert.equal(bot.got[0].path, '/internal/report');
  assert.equal(bot.got[0].body.target.name, 'Glacier');
  // the bot being down doesn't lose the report
  const down = setup({ BOT: fakeBot(500).binding });
  const c = await offline(down.call, 'Frosty');
  const d = await offline(down.call, 'Glacier');
  assert.equal((await down.call('POST', '/v1/report', { body: { uuid: d.uuid, reason: 'spam' }, token: c.token })).status, 200);
  // typing: not friends, nothing sent
  const t = await call('POST', '/v1/social/typing', { body: { uuid: b.uuid }, token: a.token });
  assert.equal(t.status, 200);
  assert.equal(t.data.sent, false);
  await call('POST', '/v1/friends/add', { body: { name: 'Glacier' }, token: a.token });
  await call('POST', '/v1/friends/accept', { body: { uuid: a.uuid }, token: b.token });
  assert.equal((await call('POST', '/v1/social/typing', { body: { uuid: b.uuid }, token: a.token })).data.sent, true);
});

/** A stand-in for Polar Bot: its settings and what it posts. */
function postingBot(cfg) {
  const posts = [];
  return {
    posts,
    config: () => cfg,
    rest: {
      req: async (method, path, opts) => posts.push({ path, ...opts }),
      post: async (path, body) => posts.push({ path, body }),
    },
  };
}

test('Polar Bot posts crash logs with the log as a file, and reports with a staff ping', async () => {
  const bot = postingBot({ crashes: '111', reports: '222', staff: ['333'] });
  await crashPost(bot, { log: 'a\nat x\njava.lang.NullPointerException: nope\nmore', device: 'Pixel 8', android: '15', player: { name: 'Frosty' } });
  assert.equal(bot.posts[0].path, '/channels/111/messages');
  assert.equal(bot.posts[0].files[0].name, 'latestlog.txt');
  const fields = bot.posts[0].body.embeds[0].fields;
  assert.ok(fields.some((f) => f.name === 'Last error' && f.value.includes('NullPointerException')));
  await reportPost(bot, { by: { name: 'Frosty', uuid: 'a' }, target: { name: 'Glacier', uuid: 'b' }, reason: 'cheating' });
  assert.equal(bot.posts[1].path, '/channels/222/messages');
  assert.equal(bot.posts[1].body.content, '<@&333>');
  assert.deepEqual(bot.posts[1].body.allowed_mentions.roles, ['333']);
  // no crash channel: reports channel; none at all: refused
  const b2 = postingBot({ reports: '222' });
  await crashPost(b2, { log: 'x' });
  assert.equal(b2.posts[0].path, '/channels/222/messages');
  await assert.rejects(crashPost(postingBot({}), { log: 'x' }));
});
