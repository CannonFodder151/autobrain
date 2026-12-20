export function renderNav() {
  queueMicrotask(() => {
    const toggle = document.querySelector('.mobile-menu-toggle');
    const links = document.getElementById('nav-links');
    if (!toggle || !links) return;
    toggle.addEventListener('click', () => {
      const open = links.classList.toggle('open');
      toggle.setAttribute('aria-expanded', String(open));
    });
  });
  return `
    <header class="site-header">
      <nav class="nav-bar container">
        <a href="/" class="brand">
          <div class="brand-mark">AB</div>
          AutoBrain Shop
        </a>
        <ul class="nav-links" id="nav-links">
          <li><a href="/">Home</a></li>
          <li><a href="/#services">Services</a></li>
          <li><a href="/#booking">Book Appointment</a></li>
          <li><a href="/customer/">Customer Portal</a></li>
          <li><a href="/workshop/">Workshop Dashboard</a></li>
        </ul>
        <div class="nav-actions">
          <a href="/customer/" class="btn btn-primary">Sign In</a>
        </div>
        <button class="mobile-menu-toggle" type="button" aria-label="Toggle menu" aria-expanded="false" aria-controls="nav-links">
          <span></span><span></span><span></span>
        </button>
      </nav>
    </header>
  `;
}
