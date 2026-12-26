import assert from 'node:assert/strict';
import test from 'node:test';
import {
  required, minLength, email, phone, positiveNumber,
  validateWorkshop, validateAppointment, validateInventoryItem, validateCustomer,
} from '../src/lib/validation.js';

test('validation: required catches empty/whitespace', () => {
  assert.equal(required('', 'Name'), 'Name is required.');
  assert.equal(required('   ', 'Name'), 'Name is required.');
  assert.equal(required(null, 'Name'), 'Name is required.');
  assert.equal(required('Alice', 'Name'), null);
});

test('validation: minLength', () => {
  assert.equal(minLength('Ab', 'Name', 3), 'Name must be at least 3 characters.');
  assert.equal(minLength('Abc', 'Name', 3), null);
});

test('validation: email', () => {
  assert.equal(email('x@y.com', 'Email'), null);
  assert.equal(email('not-an-email', 'Email'), 'Enter a valid Email.');
  assert.equal(email('', 'Email'), 'Email is required.');
});

test('validation: phone', () => {
  assert.equal(phone('+61 400 000 000', 'Phone'), null);
  assert.equal(phone('1234567', 'Phone'), null);
  assert.equal(phone('abc', 'Phone'), 'Enter a valid Phone.');
});

test('validation: positiveNumber', () => {
  assert.equal(positiveNumber('5', 'Stock'), null);
  assert.equal(positiveNumber('0', 'Stock'), 'Stock must be greater than zero.');
  assert.equal(positiveNumber('-1', 'Stock'), 'Stock must be greater than zero.');
  assert.equal(positiveNumber('abc', 'Stock'), 'Stock must be greater than zero.');
});

test('validation: validateWorkshop', () => {
  const ok = validateWorkshop({ name: 'Bob\'s Auto', address: '1 Main St', phone: '+61 400 000 000' });
  assert.deepEqual(ok, {});
  const bad = validateWorkshop({ name: '', address: '1 Main St', phone: 'bad' });
  assert.ok(bad.name);
  assert.ok(bad.phone);
  assert.equal(Object.keys(bad).length, 2);
});

test('validation: validateAppointment links selectors', () => {
  const ok = validateAppointment(
    { service: 'Brake Service', workshopId: 'w1', customerId: 'c1', date: '2026-12-24', time: '09:00' },
    { workshops: [{ id: 'w1', name: 'W' }], customers: [{ id: 'c1', name: 'C' }] },
  );
  assert.deepEqual(ok, {});
  const bad = validateAppointment(
    { service: '', workshopId: 'nope', customerId: 'nope', date: '', time: '' },
    { workshops: [{ id: 'w1', name: 'W' }], customers: [{ id: 'c1', name: 'C' }] },
  );
  assert.ok(bad.service && bad.workshopId && bad.customerId && bad.date && bad.time);
  assert.equal(Object.keys(bad).length, 5);
});

test('validation: validateInventoryItem', () => {
  const ok = validateInventoryItem({ name: 'Oil Filter', stock: '10', price: '12.50' });
  assert.deepEqual(ok, {});
  const bad = validateInventoryItem({ name: '', stock: '0', price: '-1' });
  assert.ok(bad.name && bad.stock && bad.price);
});

test('validation: validateCustomer', () => {
  const ok = validateCustomer({ name: 'Jane Doe', email: 'jane@example.com', phone: '+61 400 000 000' });
  assert.deepEqual(ok, {});
  const bad = validateCustomer({ name: '', email: 'nope', phone: 'bad' });
  assert.ok(bad.name && bad.email && bad.phone);
});
