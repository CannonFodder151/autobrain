import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const read = (p) => readFileSync(new URL(p, import.meta.url), 'utf8');

test('all pages include nav placeholder and page module script', () => {
  const pages = [
    ['../src/index.html', '/main.ts'],
    ['../src/customer/index.html', '/customer/main.ts'],
    ['../src/workshop/index.html', '/workshop/main.ts'],
  ];
  for (const [file, script] of pages) {
    const html = read(file);
    assert.ok(html.includes('id="nav-placeholder"'), `${file} missing nav placeholder`);
    assert.ok(html.includes(`src="${script}"`), `${file} missing script ${script}`);
  }
});

test('booking forms expose the fields handled by page scripts', () => {
  const home = read('../src/index.html');
  for (const name of ['service', 'date', 'time']) assert.ok(home.includes(`name="${name}"`), `home missing ${name}`);
  const customer = read('../src/customer/index.html');
  for (const name of ['vehicle', 'service', 'date', 'time', 'notes']) assert.ok(customer.includes(`name="${name}"`), `customer missing ${name}`);
});

test('SWA config enforces auth roles and security headers', () => {
  const cfg = JSON.parse(read('../public/staticwebapp.config.json'));
  assert.deepEqual(cfg.routes.find((r) => r.route === '/customer/*')?.allowedRoles, ['authenticated']);
  assert.deepEqual(cfg.routes.find((r) => r.route === '/workshop/*')?.allowedRoles, ['workshop']);
  assert.ok(cfg.globalHeaders['Content-Security-Policy'].includes("frame-ancestors 'none'"));
  assert.equal(cfg.globalHeaders['X-Frame-Options'], 'DENY');
});
