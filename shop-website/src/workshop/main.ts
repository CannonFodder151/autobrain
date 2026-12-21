import { renderNav } from '../components/nav.js';

document.addEventListener('DOMContentLoaded', () => {
  const nav = document.getElementById('nav-placeholder');
  if (nav) nav.innerHTML = renderNav();

  const links = document.querySelectorAll<HTMLAnchorElement>('.app-nav a');
  links.forEach((a) => {
    a.addEventListener('click', () => {
      links.forEach((l) => l.classList.remove('active'));
      a.classList.add('active');
    });
  });
});