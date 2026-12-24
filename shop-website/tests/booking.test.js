import assert from 'node:assert/strict';
import test from 'node:test';
import { bookingRequestMessage, customerAppointmentMessage, isoDateLocal } from '../src/lib/booking.js';

test('bookingRequestMessage includes service, date and time', () => {
  const msg = bookingRequestMessage({ service: 'Logbook service', date: '2026-12-24', time: '09:00' });
  assert.match(msg, /Logbook service/);
  assert.match(msg, /2026-12-24/);
  assert.match(msg, /09:00/);
});

test('customerAppointmentMessage includes vehicle, service, date/time and notes', () => {
  const msg = customerAppointmentMessage({ vehicle: '2022 Hilux', service: 'Brake check', date: '2026-12-24', time: '10:30', notes: 'Squeak' });
  for (const value of ['2022 Hilux', 'Brake check', '2026-12-24 10:30', 'Squeak']) {
    assert.ok(msg.includes(value), `missing ${value}`);
  }
});

test('isoDateLocal returns local calendar date as YYYY-MM-DD', () => {
  const fixed = new Date(2026, 11, 20, 23, 30);
  assert.equal(isoDateLocal(fixed), '2026-12-20');
});
