import { renderNav } from '../components/nav.js';
import { workshopApi } from '../lib/api.js';
import { validateWorkshop } from '../lib/validation.js';

interface Workshop {
  id: string;
  name: string;
  address: string;
  phone: string;
}

function errMsg(e: unknown): string {
  return (e as Error)?.message ?? String(e);
}

document.addEventListener('DOMContentLoaded', () => {
  const nav = document.getElementById('nav-placeholder');
  if (nav) nav.innerHTML = renderNav();

  const listStatus = document.getElementById('list-status');
  const listBody = document.getElementById('list-body');
  const listEmpty = document.getElementById('list-empty');
  const apiBanner = document.getElementById('api-banner');
  const apiBannerText = document.getElementById('api-banner-text');
  const form = document.getElementById('workshop-form') as HTMLFormElement | null;
  const formError = document.getElementById('form-error');
  const formHeading = document.getElementById('form-heading');
  const submitBtn = document.getElementById('submit-btn');
  const cancelBtn = document.getElementById('cancel-btn');
  const formCard = document.getElementById('workshop-form')?.closest('.portal-card');
  const idInput = document.createElement('input');
  idInput.type = 'hidden';
  idInput.name = 'id';
  if (form) form.insertBefore(idInput, form.firstChild);

  let editingId: string | null = null;
  let workshops: Workshop[] = [];

  function showApiError(message: string) {
    if (apiBanner && apiBannerText) {
      apiBannerText.textContent = message;
      apiBanner.style.display = 'block';
    }
    if (listStatus) listStatus.textContent = message;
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

  function render() {
    clearFieldErrors(form);
    if (listBody) listBody.innerHTML = '';
    if (listEmpty) listEmpty.style.display = 'none';
    if (listStatus) listStatus.textContent = `${workshops.length} workshop${workshops.length !== 1 ? 's' : ''}`;

    workshops.forEach((w) => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td><strong>${escapeHtml(w.name)}</strong></td>
        <td style="color: var(--color-muted); font-size: 0.9rem;">${escapeHtml(w.address)}</td>
        <td style="color: var(--color-muted); font-size: 0.9rem;">${escapeHtml(w.phone)}</td>
        <td style="white-space: nowrap;">
          <button type="button" class="btn btn-ghost" style="font-size: 0.8rem;" data-edit="${w.id}">Edit</button>
          <button type="button" class="btn btn-ghost" style="font-size: 0.8rem; color: var(--color-error);" data-delete="${w.id}">Delete</button>
        </td>
      `;
      if (listBody) listBody.appendChild(tr);
    });
    if (workshops.length === 0 && listEmpty) listEmpty.style.display = 'block';

    if (listBody) {
      listBody.querySelectorAll('button[data-edit]').forEach((btn) => {
        btn.addEventListener('click', () => openForm(btn.dataset.edit ?? null));
      });
      listBody.querySelectorAll('button[data-delete]').forEach((btn) => {
        btn.addEventListener('click', async () => {
          if (!confirm('Delete this workshop?')) return;
          try {
            await workshopApi.remove(btn.dataset.delete ?? '');
            await load();
          } catch (err) {
            showApiError(errMsg(err));
          }
        });
      });
    }
  }

  async function load() {
    try {
      workshops = await workshopApi.list();
      render();
    } catch (err) {
      showApiError(errMsg(err));
      if (listBody) listBody.innerHTML = '';
      if (listEmpty) listEmpty.style.display = 'block';
      if (listStatus) listStatus.textContent = 'Error loading workshops.';
    }
  }

  function openForm(id: string | null) {
    clearFieldErrors(form);
    editingId = id;
    if (formHeading) formHeading.textContent = id ? 'Edit workshop' : 'Add workshop';
    if (submitBtn) submitBtn.textContent = id ? 'Save changes' : 'Save workshop';
    if (cancelBtn) cancelBtn.style.display = id ? 'inline-block' : 'none';
    if (form) { form.reset(); idInput.value = id ?? ''; }
    if (formCard) formCard.style.display = 'block';
    const nameInput = document.getElementById('name') as HTMLInputElement | null;
    if (nameInput) nameInput.focus();

    if (!id) return;
    const w = workshops.find((x) => x.id === id);
    if (!w) return;
    (document.getElementById('name') as HTMLInputElement).value = w.name;
    (document.getElementById('address') as HTMLInputElement).value = w.address;
    (document.getElementById('phone') as HTMLInputElement).value = w.phone;
  }

  if (form) {
    form.addEventListener('submit', async (ev) => {
      ev.preventDefault();
      clearFieldErrors(form);
      const fd = new FormData(form);
      const payload = {
        name: fd.get('name') as string,
        address: fd.get('address') as string,
        phone: fd.get('phone') as string,
      };
      const errors = validateWorkshop(payload);
      if (Object.keys(errors).length) { setFieldErrors(errors, form); return; }

      if (submitBtn) { submitBtn.disabled = true; submitBtn.textContent = 'Saving…'; }

      try {
        if (editingId) await workshopApi.update(editingId, payload);
        else await workshopApi.create(payload);
        form.reset();
        editingId = null;
        if (formCard) formCard.style.display = 'none';
        if (submitBtn) { submitBtn.disabled = false; submitBtn.textContent = 'Save workshop'; }
        await load();
      } catch (err) {
        if (submitBtn) { submitBtn.disabled = false; submitBtn.textContent = editingId ? 'Save changes' : 'Save workshop'; }
        formError!.textContent = errMsg(err);
        formError!.style.display = 'block';
      }
    });
  }

  if (cancelBtn) {
    cancelBtn.addEventListener('click', () => {
      form?.reset();
      editingId = null;
      clearFieldErrors(form);
      if (formCard) formCard.style.display = 'none';
    });
  }

  load();
});

function escapeHtml(s: string) {
  return String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c] || c));
}
