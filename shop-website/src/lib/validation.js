/// Form validation helpers for shop pages. Each validator returns an object
/// mapping field name -> error message (empty object when valid).
export function required(value, field) {
  const v = value == null ? '' : String(value).trim();
  if (v === '') return `${field} is required.`;
  return null;
}

export function minLength(value, field, n) {
  const v = value == null ? '' : String(value).trim();
  if (v.length < n) return `${field} must be at least ${n} characters.`;
  return null;
}

export function email(value, field) {
  const v = value == null ? '' : String(value).trim();
  if (v === '') return `${field} is required.`;
  if (!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(v)) return `Enter a valid ${field}.`;
  return null;
}

export function phone(value, field) {
  const v = value == null ? '' : String(value).trim();
  if (v === '') return `${field} is required.`;
  if (!/^\+?[\d\s\-()]{7,}$/.test(v)) return `Enter a valid ${field}.`;
  return null;
}

export function positiveNumber(value, field) {
  const n = Number(value);
  if (!Number.isFinite(n) || n <= 0) return `${field} must be greater than zero.`;
  return null;
}

export function integer(value, field) {
  const n = Number(value);
  if (!Number.isInteger(n)) return `${field} must be a whole number.`;
  return null;
}

export function validateWorkshop(payload) {
  const errors = {};
  const e = required(payload.name, 'Workshop name'); if (e) errors.name = e;
  else { const l = minLength(payload.name, 'Workshop name', 2); if (l) errors.name = l; }
  const a = required(payload.address, 'Address'); if (a) errors.address = a;
  const p = phone(payload.phone, 'Phone'); if (p) errors.phone = p;
  return errors;
}

export function validateAppointment(payload, { workshops, customers } = {}) {
  const errors = {};
  const s = required(payload.service, 'Service'); if (s) errors.service = s;
  const w = required(payload.workshopId, 'Workshop'); if (w) errors.workshopId = w;
  const c = required(payload.customerId, 'Customer'); if (c) errors.customerId = c;
  const d = required(payload.date, 'Date'); if (d) errors.date = d;
  const t = required(payload.time, 'Time'); if (t) errors.time = t;
  if (workshops && payload.workshopId && !workshops.find((x) => String(x.id) === String(payload.workshopId))) {
    errors.workshopId = 'Selected workshop does not exist.';
  }
  if (customers && payload.customerId && !customers.find((x) => String(x.id) === String(payload.customerId))) {
    errors.customerId = 'Selected customer does not exist.';
  }
  return errors;
}

export function validateInventoryItem(payload) {
  const errors = {};
  const n = required(payload.name, 'Item name'); if (n) errors.name = n;
  const s = positiveNumber(payload.stock, 'Stock'); if (s) errors.stock = s;
  const pr = positiveNumber(payload.price, 'Price'); if (pr) errors.price = pr;
  return errors;
}

export function validateCustomer(payload) {
  const errors = {};
  const e = required(payload.name, 'Customer name'); if (e) errors.name = e;
  const em = email(payload.email, 'Email'); if (em) errors.email = em;
  const p = phone(payload.phone, 'Phone'); if (p) errors.phone = p;
  return errors;
}
