import assert from 'node:assert/strict';
import test from 'node:test';
import { renderNav } from '../src/components/nav.js';

test('renderNav includes all shop destinations and accessible toggle', async () => {
  const previous = globalThis.document;
  globalThis.document = { querySelector: () => null, getElementById: () => null };
  const html = renderNav();
  await new Promise((resolve) => queueMicrotask(resolve));
  globalThis.document = previous;
  for (const href of ['/', '/#services', '/#booking', '/customer/', '/workshop/']) {
    assert.ok(html.includes(`href="${href}"`), `missing link ${href}`);
  }
  assert.match(html, /mobile-menu-toggle[^>]*aria-expanded="false"[^>]*aria-controls="nav-links"/);
});

test('mobile menu toggle updates open state and aria-expanded', async () => {
  const classes = new Set();
  const attrs = new Map();
  const toggle = {
    addEventListener: (event, fn) => { toggle.click = fn; },
    setAttribute: (name, value) => attrs.set(name, value),
  };
  const links = { classList: { toggle: (name) => (classes.has(name) ? (classes.delete(name), false) : (classes.add(name), true)) } };
  const previous = globalThis.document;
  globalThis.document = {
    querySelector: (selector) => (selector === '.mobile-menu-toggle' ? toggle : null),
    getElementById: (id) => (id === 'nav-links' ? links : null),
  };
  try {
    renderNav();
    await new Promise((resolve) => queueMicrotask(resolve));
    toggle.click();
    assert.equal(classes.has('open'), true);
    assert.equal(attrs.get('aria-expanded'), 'true');
    toggle.click();
    assert.equal(classes.has('open'), false);
    assert.equal(attrs.get('aria-expanded'), 'false');
  } finally {
    globalThis.document = previous;
  }
});
