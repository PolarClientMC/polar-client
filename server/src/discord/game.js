// Posts from Polar itself, not from Discord: crash logs sent from Polar PE (and the launcher) and players reported in
// game. The Hub forwards them here (/internal/..., which the Worker never routes from outside).
import { COLOR, clip } from './util.js';

const REASONS = { cheating: 'Cheating', harassment: 'Harassment or hate', spam: 'Spam or ads', 'name-or-skin': 'Bad name or skin', other: 'Something else' };

class Unavailable extends Error {}

/** A crash log: a short summary and the log as a file. Goes to the crash logs channel (or reports, or the mod log). */
export async function crashPost(bot, d) {
  const cfg = bot.config();
  const to = cfg.crashes || cfg.reports || cfg.modlog;
  if (!to) throw new Unavailable("Polar's Discord has no crash logs channel yet.");
  const log = String(d.log || '');
  // the most telling line: the last exception or "Caused by"
  const lines = log.split('\n');
  let cause = '';
  for (let i = lines.length - 1; i >= 0 && !cause; i--) {
    if (/(Exception|Error)(:|$)|Caused by:|FATAL|Crash/i.test(lines[i])) cause = lines[i].trim();
  }
  const fields = [];
  if (d.player) fields.push({ name: 'Player', value: clip(d.player.name || '?', 40) + (d.player.uuid ? `\n\`${d.player.uuid}\`` : ''), inline: true });
  if (d.device) fields.push({ name: 'Phone', value: clip(d.device, 100), inline: true });
  const sys = [d.android ? `Android ${d.android}` : '', d.ram ? `${d.ram} RAM` : ''].filter(Boolean).join(', ');
  if (sys) fields.push({ name: 'System', value: clip(sys, 100), inline: true });
  if (d.app || d.appVersion) fields.push({ name: 'App', value: clip(`${d.app || 'Polar'} ${d.appVersion || ''}`.trim(), 100), inline: true });
  if (d.game) fields.push({ name: 'Game', value: clip(d.game, 100), inline: true });
  if (d.note) fields.push({ name: 'What they were doing', value: clip(d.note, 1000) });
  if (cause) fields.push({ name: 'Last error', value: '```\n' + clip(cause, 900) + '\n```' });
  const body = { embeds: [{ title: '💥 Crash log', color: COLOR.orange, fields, timestamp: new Date().toISOString() }], allowed_mentions: { parse: [] } };
  await bot.rest.req('POST', `/channels/${to}/messages`, { body, files: [{ name: 'latestlog.txt', data: new TextEncoder().encode(log), type: 'text/plain' }] });
  return { ok: true };
}

/** A player reported in game: to the reports channel, pinging staff there like Discord reports do. */
export async function reportPost(bot, d) {
  const cfg = bot.config();
  const to = cfg.reports || cfg.modlog;
  if (!to) throw new Unavailable("Polar's Discord has no reports channel yet.");
  const fields = [
    { name: 'Reported', value: `${clip(d.target && d.target.name || '?', 40)}\n\`${d.target && d.target.uuid || '?'}\``, inline: true },
    { name: 'By', value: `${clip(d.by && d.by.name || '?', 40)}\n\`${d.by && d.by.uuid || '?'}\``, inline: true },
    { name: 'Reason', value: REASONS[d.reason] || 'Something else', inline: true },
  ];
  if (d.server) fields.push({ name: 'Server', value: clip(d.server, 100), inline: true });
  if (d.details) fields.push({ name: 'Details', value: clip(d.details, 1000) });
  fields.push({ name: 'What you can do', value: 'Look them up in the admin page (Players), where you can block them from Polar.' });
  const staff = (cfg.staff || []).slice(0, 3);
  await bot.rest.post(`/channels/${to}/messages`, {
    content: cfg.reports && staff.length ? staff.map((r) => `<@&${r}>`).join(' ') : '',
    allowed_mentions: { roles: cfg.reports ? staff : [] },
    embeds: [{ title: '🚩 Player reported in game', color: COLOR.red, fields, timestamp: new Date().toISOString() }],
  });
  return { ok: true };
}

/** /internal/crash and /internal/report, from the Hub. */
export async function internal(bot, kind, request) {
  try {
    const d = await request.json();
    if (kind === 'crash') return Response.json(await crashPost(bot, d));
    if (kind === 'report') return Response.json(await reportPost(bot, d));
    return Response.json({ error: 'Not found' }, { status: 404 });
  } catch (e) {
    if (e instanceof Unavailable) return Response.json({ error: e.message }, { status: 409 });
    console.error('internal', kind, e && e.stack ? e.stack : e);
    return Response.json({ error: "Polar's Discord couldn't take it right now." }, { status: 502 });
  }
}
