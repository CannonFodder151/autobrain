import assert from 'node:assert/strict';
import test from 'node:test';
import {
  apiFetch,
  workshopApi,
  appointmentApi,
  inventoryApi,
  customerApi,
} from '../src/lib/api.js';

function installFetch(responder) {
  const orig = globalThis.fetch;
  globalThis.fetch = async (input, init) => responder(String(input), init);
  return () => { globalThis.fetch = orig; };
}

test('apiFetch POSTs JSON and returns parsed body', async () => {
  const restore = installFetch(async (url, init) => {
    assert.equal(url, '/api/v1/workshops');
    assert.equal(init.method, 'POST');
    assert.equal(init.headers['Content-Type'], 'application/json');
    assert.equal(init.body, JSON.stringify({ name: 'W' }));
    return new Response(JSON.stringify({ id: 'w1', name: 'W' }), { status: 200, headers: { 'content-type': 'application/json' } });
  });
  try {
    const out = await apiFetch('/workshops', { method: 'POST', body: JSON.stringify({ name: 'W' }) });
    assert.deepEqual(out, { id: 'w1', name: 'W' });
  } finally { restore(); }
});

test('apiFetch throws with status and body on non-ok', async () => {
  const restore = installFetch(async () => new Response(JSON.stringify({ message: 'boom' }), { status: 400, headers: { 'content-type': 'application/json' } }));
  try {
    await assert.rejects(apiFetch('/workshops'), (err) => {
      assert.equal(err.status, 400);
      assert.deepEqual(err.body, { message: 'boom' });
      return true;
    });
  } finally { restore(); }
});

test('workshopApi list/create/update/remove hit correct paths', async () => {
  const calls = [];
  const restore = installFetch(async (url, init) => {
    calls.push({ url, method: init.method, body: init.body });
    return new Response('null', { status: 200, headers: { 'content-type': 'application/json' } });
  });
  try {
    await workshopApi.list();
    await workshopApi.get('w1');
    await workshopApi.create({ name: 'W' });
    await workshopApi.update('w1', { name: 'W2' });
    await workshopApi.remove('w1');
    assert.equal(calls[0].url, '/api/v1/workshops');
    assert.equal(calls[1].url, '/api/v1/workshops/w1');
    assert.equal(calls[2].method, 'POST');
    assert.equal(calls[3].method, 'PUT');
    assert.equal(calls[4].method, 'DELETE');
  } finally { restore(); }
});

test('appointmentApi create posts payload', async () => {
  const restore = installFetch(async (url, init) => {
    assert.equal(init.method, 'POST');
    return new Response(JSON.stringify({ id: 'a1' }), { status: 201, headers: { 'content-type': 'application/json' } });
  });
  try {
    const out = await appointmentApi.create({ service: 'Brake Service', workshopId: 'w1', customerId: 'c1', date: '2026-12-24', time: '09:00', notes: '' });
    assert.equal(out.id, 'a1');
  } finally { restore(); }
});

test('inventoryApi adjustStock patches with delta', async () => {
  const restore = installFetch(async (url, init) => {
    assert.equal(url, '/api/v1/inventory/i1/stock');
    assert.equal(init.method, 'PATCH');
    assert.equal(init.body, JSON.stringify({ delta: 1 }));
    return new Response(JSON.stringify({ id: 'i1', stock: 11 }), { status: 200, headers: { 'content-type': 'application/json' } });
  });
  try {
    const out = await inventoryApi.adjustStock('i1', 1);
    assert.equal(out.stock, 11);
  } finally { restore(); }
});

test('customerApi create/update hit correct paths', async () => {
  const calls = [];
  const restore = installFetch(async (url, init) => {
    calls.push({ url, method: init.method });
    return new Response('null', { status: 200, headers: { 'content-type': 'application/json' } });
  });
  try {
    await customerApi.create({ name: 'C' });
    await customerApi.update('c1', { name: 'C2' });
    assert.equal(calls[0].url, '/api/v1/customers');
    assert.equal(calls[0].method, 'POST');
    assert.equal(calls[1].url, '/api/v1/customers/c1');
    assert.equal(calls[1].method, 'PUT');
  } finally { restore(); }
});
