import { renderNav } from '../components/nav.js';
import { inventoryApi, customerApi } from '../lib/api.js';
import { validateInventoryItem, validateCustomer } from '../lib/validation.js';

interface InventoryItem {
  id: string;
  name: string;
  stock: number;
  price: number;
}

interface Customer {
  id: string;
  name: string;
  email: string;
  phone: string;
}

function errMsg(e: unknown): string {
  return (e as Error)?.message ?? String(e);
}

document.addEventListener('DOMContentLoaded', () => {
  const nav = document.getElementById('nav-placeholder');
  if (nav) nav.innerHTML = renderNav();

  const apiBanner = document.getElementById('api-banner');
  const apiBannerText = document.getElementById('api-banner-text');
  function showBanner(msg: string) {
    if (apiBanner && apiBannerText) { apiBannerText.textContent = msg; apiBanner.style.display = 'block'; }
  }

  // ---------- Inventory ----------
  const invBody = document.getElementById('inv-body');
  const invEmpty = document.getElementById('inv-empty');
  const invStatus = document.getElementById('inv-list-status');
  const invError = document.getElementById('inv-error');
  const invName = document.getElementById('inv-name') as HTMLInputElement | null;
  const invStock = document.getElementById('inv-stock') as HTMLInputElement | null;
  const invPrice = document.getElementById('inv-price') as HTMLInputElement | null;
  const invAdd = document.getElementById('inv-add') as HTMLButtonElement | null;
  let inventory: InventoryItem[] = [];

  function renderInventory() {
    if (invBody) invBody.innerHTML = '';
    if (invEmpty) invEmpty.style.display = 'none';
    if (invStatus) invStatus.textContent = `${inventory.length} item${inventory.length !== 1 ? 's' : ''}`;
    inventory.forEach((it) => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td><strong>${escapeHtml(it.name)}</strong></td>
        <td>${it.stock}</td>
        <td>$${Number(it.price).toFixed(2)}</td>
        <td style="white-space: nowrap;">
          <button type="button" class="btn btn-ghost" style="font-size: 0.8rem;" data-adj="${it.id}" data-delta="1">+1</button>
          <button type="button" class="btn btn-ghost" style="font-size: 0.8rem;" data-adj="${it.id}" data-delta="-1">-1</button>
        </td>
      `;
      if (invBody) invBody.appendChild(tr);
    });
    if (inventory.length === 0 && invEmpty) invEmpty.style.display = 'block';
    if (invBody) {
      invBody.querySelectorAll('button[data-adj]').forEach((btn) => {
        btn.addEventListener('click', async () => {
          const id = btn.dataset.adj ?? '';
          const delta = Number(btn.dataset.delta);
          try {
            const updated = await inventoryApi.adjustStock(id, delta);
            if (updated) {
              const i = inventory.findIndex((x) => x.id === id);
              if (i >= 0) inventory[i] = { ...inventory[i], stock: Number(updated.stock ?? inventory[i].stock) };
            } else {
              const i = inventory.findIndex((x) => x.id === id);
              if (i >= 0) inventory[i].stock = Math.max(0, inventory[i].stock + delta);
            }
            renderInventory();
          } catch (err) {
            if (invError) { invError.textContent = errMsg(err); invError.style.display = 'block'; }
          }
        });
      });
    }
  }

  async function loadInventory() {
    try {
      inventory = await inventoryApi.list();
      renderInventory();
    } catch (err) {
      showBanner(errMsg(err));
      if (invStatus) invStatus.textContent = 'Error loading inventory.';
      if (invEmpty) invEmpty.style.display = 'block';
    }
  }

  if (invAdd) {
    invAdd.addEventListener('click', async () => {
      if (invError) invError.style.display = 'none';
      const payload = {
        name: invName?.value ?? '',
        stock: invStock?.value ?? '',
        price: invPrice?.value ?? '',
      };
      const errors = validateInventoryItem(payload);
      if (Object.keys(errors).length) {
        if (invError) { invError.textContent = Object.values(errors).join(' '); invError.style.display = 'block'; }
        return;
      }
      try {
        const created = await inventoryApi.create(payload);
        inventory.push(created ?? { id: `local-${Date.now()}`, name: payload.name, stock: Number(payload.stock), price: Number(payload.price) });
        if (invName) invName.value = '';
        if (invStock) invStock.value = '';
        if (invPrice) invPrice.value = '';
        renderInventory();
      } catch (err) {
        if (invError) { invError.textContent = errMsg(err); invError.style.display = 'block'; }
      }
    });
  }

  // ---------- Customers ----------
  const custBody = document.getElementById('cust-body');
  const custEmpty = document.getElementById('cust-empty');
  const custStatus = document.getElementById('cust-list-status');
  const custError = document.getElementById('cust-error');
  const custForm = document.getElementById('customer-form') as HTMLFormElement | null;
  const custName = document.getElementById('cust-name') as HTMLInputElement | null;
  const custEmail = document.getElementById('cust-email') as HTMLInputElement | null;
  const custPhone = document.getElementById('cust-phone') as HTMLInputElement | null;
  const custNameErr = document.getElementById('cust-name-err');
  const custEmailErr = document.getElementById('cust-email-err');
  const custPhoneErr = document.getElementById('cust-phone-err');
  let customers: Customer[] = [];

  function showFieldErr(el: HTMLElement | null, msg: string | null) {
    if (!el) return;
    if (msg) { el.textContent = msg; el.style.display = 'block'; }
    else { el.textContent = ''; el.style.display = 'none'; }
  }

  function renderCustomers() {
    if (custBody) custBody.innerHTML = '';
    if (custEmpty) custEmpty.style.display = 'none';
    if (custStatus) custStatus.textContent = `${customers.length} customer${customers.length !== 1 ? 's' : ''}`;
    customers.forEach((c) => {
      const tr = document.createElement('tr');
      tr.innerHTML = `
        <td><strong>${escapeHtml(c.name)}</strong></td>
        <td style="color: var(--color-muted); font-size: 0.9rem;">${escapeHtml(c.email)}</td>
        <td style="color: var(--color-muted); font-size: 0.9rem;">${escapeHtml(c.phone)}</td>
        <td style="white-space: nowrap;">
          <button type="button" class="btn btn-ghost" style="font-size: 0.8rem;" data-edit="${c.id}">Edit</button>
        </td>
      `;
      if (custBody) custBody.appendChild(tr);
    });
    if (customers.length === 0 && custEmpty) custEmpty.style.display = 'block';
  }

  async function loadCustomers() {
    try {
      customers = await customerApi.list();
      renderCustomers();
    } catch (err) {
      showBanner(errMsg(err));
      if (custStatus) custStatus.textContent = 'Error loading customers.';
      if (custEmpty) custEmpty.style.display = 'block';
    }
  }

  if (custForm) {
    custForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      if (custError) custError.style.display = 'none';
      const payload = {
        name: custName?.value ?? '',
        email: custEmail?.value ?? '',
        phone: custPhone?.value ?? '',
      };
      const errors = validateCustomer(payload);
      showFieldErr(custNameErr, errors.name ?? null);
      showFieldErr(custEmailErr, errors.email ?? null);
      showFieldErr(custPhoneErr, errors.phone ?? null);
      if (Object.keys(errors).length) return;

      const submitEl = document.getElementById('cust-add') as HTMLButtonElement | null;
      if (submitEl) { submitEl.disabled = true; submitEl.textContent = 'Saving…'; }
      try {
        const created = await customerApi.create(payload);
        if (created) customers.push(created);
        else customers.push({ id: `local-${Date.now()}`, ...payload });
        renderCustomers();
        custForm.reset();
        if (submitEl) { submitEl.disabled = false; submitEl.textContent = 'Add customer'; }
      } catch (err) {
        if (submitEl) { submitEl.disabled = false; submitEl.textContent = 'Add customer'; }
        if (custError) { custError.textContent = errMsg(err); custError.style.display = 'block'; }
      }
    });
  }

  loadInventory();
  loadCustomers();
});

function escapeHtml(s: string) {
  return String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c] || c));
}
