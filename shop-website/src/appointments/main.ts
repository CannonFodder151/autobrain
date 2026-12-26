import { renderNav } from '../components/nav.js';
import { appointmentApi, workshopApi, customerApi } from '../lib/api.js';
import { validateAppointment } from '../lib/validation.js';

interface Lookup {
  id: string;
  name: string;
}

interface Appointment {
  id?: string;
  date?: string;
  time?: string;
  service?: string;
  workshopId?: string;
  customerId?: string;
  status?: string;
  customerName?: string;
  workshopName?: string;
  notes?: string;
}

function errMsg(e: unknown): string {
  return (e as Error)?.message ?? String(e);
}

document.addEventListener('DOMContentLoaded', () => {
  const nav = document.getElementById('nav-placeholder');
  if (nav) nav.innerHTML = renderNav();

  const form = document.getElementById('appointment-form') as HTMLFormElement | null;
  const formError = document.getElementById('form-error');
  const apiBanner = document.getElementById('api-banner');
  const apiBannerText = document.getElementById('api-banner-text');
  const listBody = document.getElementById('list-body');
  const listEmpty = document.getElementById('list-empty');
  const listStatus = document.getElementById('list-status');

  let workshops: Lookup[] = [];
  let customers: Lookup[] = [];
  let appointments: Appointment[] = [];

  function showBanner(msg: string) {
    if (apiBanner && apiBannerText) {
      apiBannerText.textContent = msg;
      apiBanner.style.display = 'block';
    }
  }

  function clearFieldErrors(formEl: HTMLFormElement | null) {
    if (!formEl) return;
    formEl.querySelectorAll<HTMLElement>('.field-error').forEach((el) => { el.style.display = 'none'; });
    formEl.querySelectorAll('input,select,textarea').forEach((el) => el.classList.remove('input-error'));
    if (formError) formError.style.display = 'none';
  }

  function setFieldErrors(errors: Record<string, string>, formEl: HTMLFormElement | null) {
    clearFieldErrors(formEl);
    if (!formEl) return;
    for (const [field, msg] of Object.entries(errors)) {
      const el = formEl.elements.namedItem(field) as HTMLInputElement | null;
      if (el) el.classList.add('input-error');
      const errEl = formEl.querySelector<HTMLElement>(`.field-error[data-for="${CSS.escape(field)}"]`);
      if (errEl) { errEl.textContent = msg; errEl.style.display = 'block'; }
    }
  }

  function fillSelect(select: HTMLSelectElement | null, id: string, items: Lookup[], placeholder: string) {
    if (!select) return;
    select.innerHTML = '';
    const opt = document.createElement('option');
    opt.value = '';
    opt.textContent = placeholder;
    select.appendChild(opt);
    items.forEach((it) => {
      const o = document.createElement('option');
      o.value = it.id;
      o.textContent = it.name;
      select.appendChild(o);
    });
  }

  async function loadLookups() {
    const wsSel = document.getElementById('workshopId') as HTMLSelectElement | null;
    const cSel = document.getElementById('customerId') as HTMLSelectElement | null;
    try {
      workshops = await workshopApi.list();
      fillSelect(wsSel, 'workshopId', workshops, 'Select workshop');
    } catch {
      showBanner('Workshops are unavailable from the backend. Booking may still be validated locally.');
      if (wsSel) wsSel.innerHTML = '<option value="">Unavailable</option>';
    }
    try {
      customers = await customerApi.list();
      fillSelect(cSel, 'customerId', customers, 'Select customer');
    } catch {
      showBanner('Customers are unavailable from the backend. Booking may still be validated locally.');
      if (cSel) cSel.innerHTML = '<option value="">Unavailable</option>';
    }
  }

  async function loadAppointments() {
    try {
      appointments = await appointmentApi.list();
      renderAppointments();
    } catch (err) {
      showBanner(errMsg(err));
      if (listBody) listBody.innerHTML = '';
      if (listEmpty) listEmpty.style.display = 'block';
      if (listStatus) listStatus.textContent = 'Error loading appointments.';
    }
  }

  function renderAppointments() {
    if (listBody) listBody.innerHTML = '';
    if (listEmpty) listEmpty.style.display = 'none';
    if (listStatus) listStatus.textContent = `${appointments.length} appointment${appointments.length !== 1 ? 's' : ''}`;

    const wsMap = new Map(workshops.map((w) => [String(w.id), w.name]));
    const custMap = new Map(customers.map((c) => [String(c.id), c.name]));
    appointments.forEach((a) => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td>${escapeHtml(String(a.date ?? ''))}</td>
        <td>${escapeHtml(String(a.time ?? ''))}</td>
        <td>${escapeHtml(String(a.customerName ?? custMap.get(String(a.customerId)) ?? a.customerId ?? ''))}</td>
        <td>${escapeHtml(String(a.workshopName ?? wsMap.get(String(a.workshopId)) ?? a.workshopId ?? ''))}</td>
        <td>${escapeHtml(String(a.service ?? ''))}</td>
        <td><span class="badge badge-ok">${escapeHtml(String(a.status ?? 'Booked'))}</span></td>
      `;
      if (listBody) listBody.appendChild(tr);
    });
    if (appointments.length === 0 && listEmpty) listEmpty.style.display = 'block';
  }

  if (form) {
    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      clearFieldErrors(form);
      const fd = new FormData(form);
      const payload = {
        service: fd.get('service') as string,
        workshopId: fd.get('workshopId') as string,
        customerId: fd.get('customerId') as string,
        date: fd.get('date') as string,
        time: fd.get('time') as string,
        notes: fd.get('notes') as string,
      };
      const errors = validateAppointment(payload, { workshops, customers });
      if (Object.keys(errors).length) { setFieldErrors(errors, form); return; }

      const submitEl = document.getElementById('submit-btn') as HTMLButtonElement | null;
      if (submitEl) { submitEl.disabled = true; submitEl.textContent = 'Booking…'; }

      try {
        await appointmentApi.create(payload);
        form.reset();
        if (submitEl) { submitEl.disabled = false; submitEl.textContent = 'Request appointment'; }
        await loadAppointments();
      } catch (err) {
        if (submitEl) { submitEl.disabled = false; submitEl.textContent = 'Request appointment'; }
        formError!.textContent = errMsg(err);
        formError!.style.display = 'block';
      }
    });
  }

  loadLookups();
  loadAppointments();
});

function escapeHtml(s: string) {
  return String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c] || c));
}
