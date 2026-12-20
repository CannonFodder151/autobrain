#!/usr/bin/env node
const crypto = require('crypto');
const fs = require('fs');
const https = require('https');

const API = (process.env.PAPERCLIP_API_URL || '').replace(/\/api\/?$/, '');
const TOKEN = process.env.PAPERCLIP_API_KEY;
const COMPANY = process.env.PAPERCLIP_COMPANY_ID;
const postDiscord = process.argv.includes('--post-discord');
const issueUrlArg = process.argv.indexOf('--issue-url');
const issueUrl = issueUrlArg > -1 ? process.argv[issueUrlArg + 1] : null;

function dbClient() { const { Client } = require('/app/node_modules/.pnpm/pg@8.18.0/node_modules/pg'); return new Client({ connectionString: process.env.DATABASE_URL }); }
function daysSince(iso) { return Math.floor((Date.now() - new Date(iso).getTime()) / 86400000); }

async function api(path) {
  const res = await fetch(`${API}/api${path}`, { headers: { Authorization: `Bearer ${TOKEN}` }, signal: AbortSignal.timeout(120000) });
  if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
  return res.json();
}

async function secretHealth() {
  const db = dbClient();
  await db.connect();
  try {
    const secrets = (await db.query(
      `select s.id, s.key, s.status, s.created_at, s.last_rotated_at,
        (select max(created_at) from company_secret_versions v where v.secret_id = s.id) as latest_version_at,
        (select count(*)::int from company_secret_bindings b where b.secret_id = s.id) as binding_count
       from company_secrets s where s.company_id = $1 and s.status <> 'deleted'`, [COMPANY])).rows;
    const bindings = (await db.query(
      `select b.target_type, count(*)::int as n,
        count(*) filter (where s.id is null or s.status <> 'active')::int as unhealthy
       from company_secret_bindings b left join company_secrets s on s.id = b.secret_id
       where b.company_id = $1 group by b.target_type`, [COMPANY])).rows;
    const active = secrets.filter((s) => s.status === 'active');
    const rotation = active.map((s) => ({ key: s.key, age: daysSince(s.last_rotated_at || s.latest_version_at || s.created_at) }));
    return {
      total: secrets.length,
      active: active.length,
      inactive: secrets.length - active.length,
      bindingsTotal: bindings.reduce((a, r) => a + r.n, 0),
      bindingsByTarget: Object.fromEntries(bindings.map((r) => [r.target_type, r.n])),
      unhealthyBindings: bindings.reduce((a, r) => a + r.unhealthy, 0),
      unboundSecrets: active.filter((s) => s.binding_count === 0).map((s) => s.key),
      overdue: rotation.filter((r) => r.age > 90).sort((a, b) => b.age - a.age),
      approaching: rotation.filter((r) => r.age >= 60 && r.age <= 90).sort((a, b) => b.age - a.age),
    };
  } finally { await db.end(); }
}

const fmtUsd = (cents) => `$${(Number(cents || 0) / 100).toFixed(2)}`;

async function getWebhook() {
  const db = dbClient();
  await db.connect();
  try {
    const r = await db.query(
      `select cv.material from company_secret_versions cv join company_secrets cs on cs.id = cv.secret_id
       where cs.company_id = $1 and cs.key = 'discord_updates_reporter_webhook' order by cv.version desc limit 1`, [COMPANY]);
    if (!r.rows.length) throw new Error('Discord webhook secret not found');
    const m = r.rows[0].material;
    const key = Buffer.from(fs.readFileSync('/paperclip/instances/default/secrets/master.key', 'utf8').trim(), 'base64');
    const d = crypto.createDecipheriv('aes-256-gcm', key, Buffer.from(m.iv, 'base64'));
    d.setAuthTag(Buffer.from(m.tag, 'base64'));
    return Buffer.concat([d.update(Buffer.from(m.ciphertext, 'base64')), d.final()]).toString('utf8');
  } finally { await db.end(); }
}

async function post(title, description, color) {
  const url = new URL(await getWebhook());
  const body = JSON.stringify({ embeds: [{ title, description, color, timestamp: new Date().toISOString(), footer: { text: issueUrl ? `AUT-1149 | ${issueUrl}` : 'AutoBrain Paperclip' } }] });
  await new Promise((resolve, reject) => {
    const req = https.request({ hostname: url.hostname, path: url.pathname + url.search, method: 'POST', headers: { 'Content-Type': 'application/json' } }, (res) => {
      res.resume();
      res.on('end', () => res.statusCode === 200 || res.statusCode === 204 ? resolve() : reject(new Error(`Discord HTTP ${res.statusCode}`)));
    });
    req.on('error', reject);
    req.end(body);
  });
}

async function main() {
  const now = new Date();
  const from = new Date(now.getTime() - 30 * 86400000).toISOString().slice(0, 10);
  const to = now.toISOString().slice(0, 10);
  const q = `?from=${from}&to=${to}`;
  const [secrets, summary, byAgent, byProvider] = await Promise.all([
    secretHealth(),
    api(`/companies/${COMPANY}/costs/summary${q}`),
    api(`/companies/${COMPANY}/costs/by-agent${q}`),
    api(`/companies/${COMPANY}/costs/by-provider${q}`),
  ]);
  const tokens = byProvider.reduce((a, p) => ({ input: a.input + (p.inputTokens || 0), cached: a.cached + (p.cachedInputTokens || 0), output: a.output + (p.outputTokens || 0) }), { input: 0, cached: 0, output: 0 });
  const alerts = [];
  if (secrets.overdue.length) alerts.push(`${secrets.overdue.length} secret(s) past 90d rotation`);
  if (secrets.inactive) alerts.push(`${secrets.inactive} inactive secret(s)`);
  if (secrets.unhealthyBindings) alerts.push(`${secrets.unhealthyBindings} binding(s) to missing/inactive secrets`);
  if (secrets.unboundSecrets.length) alerts.push(`${secrets.unboundSecrets.length} active secret(s) unbound`);
  if (summary.unpricedEventCount) alerts.push(`${summary.unpricedEventCount} unpriced cost event(s)`);
  if (summary.unknownBillingEventCount) alerts.push(`${summary.unknownBillingEventCount} event(s) with unknown billing type`);
  const util = Number(summary.utilizationPercent || 0);
  if (util >= 80) alerts.push(`budget utilization ${util}%`);
  const md = [
    '**Secret / credential health**',
    `- Secrets: ${secrets.active} active / ${secrets.inactive} inactive (total ${secrets.total})`,
    `- Bindings: ${secrets.bindingsTotal} (${Object.entries(secrets.bindingsByTarget).map(([k, v]) => `${k}=${v}`).join(', ') || 'none'})`,
    `- Unhealthy bindings: ${secrets.unhealthyBindings}; unbound active secrets: ${secrets.unboundSecrets.length}`,
    `- Rotation >90d: ${secrets.overdue.length}${secrets.overdue.length ? ': ' + secrets.overdue.map((r) => `${r.key} (${r.age}d)`).join(', ') : ''}`,
    `- Rotation 60-90d: ${secrets.approaching.length}${secrets.approaching.length ? ': ' + secrets.approaching.map((r) => `${r.key} (${r.age}d)`).join(', ') : ''}`,
    '',
    `**30-day cost / budget (${from} to ${to})**`,
    `- Events: ${summary.eventCount} (${byAgent.filter((a) => a.eventCount > 0).length} agents, ${byProvider.length} providers)`,
    `- Tokens: input ${tokens.input}, cached ${tokens.cached}, output ${tokens.output}`,
    `- Spend: ${fmtUsd(summary.spendCentsExact || summary.spendCents)} vs budget ${fmtUsd(summary.budgetCents)} (${util}% utilized)`,
    `- Pricing complete: ${summary.pricingComplete ? 'yes' : 'no'}; unpriced events: ${summary.unpricedEventCount || 0}`,
    '',
    `**Alerts (${alerts.length})**: ${alerts.length ? alerts.join('; ') : 'none'}`,
  ].join('\n');
  console.log(md);
  if (postDiscord) {
    await post('Monthly Secret Health + Cost Report', md, alerts.length ? 0xF39C12 : 0x2ECC71);
    console.log('Discord post success');
  }
}

main().catch((e) => { console.error('FATAL', e.message); process.exit(1); });
