import { renderNav } from './components/nav.js';
import { bookingRequestMessage, isoDateLocal } from './lib/booking.js';

document.addEventListener('DOMContentLoaded', () => {
  const nav = document.getElementById('nav-placeholder');
  if (nav) nav.innerHTML = renderNav();

  const form = document.getElementById('booking-form') as HTMLFormElement | null;
  if (form) {
    form.addEventListener('submit', (e) => {
      e.preventDefault();
      const fd = new FormData(form);
      const service = fd.get('service') as string;
      const date = fd.get('date') as string;
      const time = fd.get('time') as string;
      alert(bookingRequestMessage({ service, date, time }));
      form.reset();
    });
  }

  const dateInput = document.querySelector('input[type="date"]') as HTMLInputElement | null;
  if (dateInput) {
    dateInput.min = isoDateLocal();
  }
});