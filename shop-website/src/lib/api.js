/// AutoBrain Shop API client. All endpoints are same-origin so the site works
/// behind Azure Static Web Apps without CORS configuration.
export const API_BASE = '/api/v1';

async function parseJson(res) {
  const text = await res.text();
  if (!text) return null;
  try { return JSON.parse(text); } catch { return text; }
}

export async function apiFetch(path, options = {}) {
  const url = path.startsWith('http') ? path : `${API_BASE}${path}`;
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(options.headers || {}) },
    ...options,
  });
  const body = await parseJson(res);
  if (!res.ok) {
    const err = new Error((body && body.message) || `HTTP ${res.status}`);
    err.status = res.status;
    err.body = body;
    throw err;
  }
  return body;
}

export const workshopApi = {
  list: () => apiFetch('/workshops'),
  get: (id) => apiFetch(`/workshops/${encodeURIComponent(id)}`),
  create: (payload) => apiFetch('/workshops', { method: 'POST', body: JSON.stringify(payload) }),
  update: (id, payload) => apiFetch(`/workshops/${encodeURIComponent(id)}`, { method: 'PUT', body: JSON.stringify(payload) }),
  remove: (id) => apiFetch(`/workshops/${encodeURIComponent(id)}`, { method: 'DELETE' }),
};

export const appointmentApi = {
  list: () => apiFetch('/appointments'),
  create: (payload) => apiFetch('/appointments', { method: 'POST', body: JSON.stringify(payload) }),
};

export const inventoryApi = {
  list: () => apiFetch('/inventory'),
  create: (payload) => apiFetch('/inventory', { method: 'POST', body: JSON.stringify(payload) }),
  adjustStock: (id, delta) => apiFetch(`/inventory/${encodeURIComponent(id)}/stock`, {
    method: 'PATCH', body: JSON.stringify({ delta }),
  }),
};

export const customerApi = {
  list: () => apiFetch('/customers'),
  create: (payload) => apiFetch('/customers', { method: 'POST', body: JSON.stringify(payload) }),
  update: (id, payload) => apiFetch(`/customers/${encodeURIComponent(id)}`, { method: 'PUT', body: JSON.stringify(payload) }),
};
