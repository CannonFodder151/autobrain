# AutoBrain Shop Website (`autobrain-shop-website`)

Marketing site, customer portal (appointment booking), and workshop dashboard for the AutoBrain Shop. Built as a static site and deployed to **Azure Static Web Apps (SWA)**.

> **Demo status:** booking forms simulate submission locally. Dashboard and portal records are sample data until the shop booking API (`/api/v1/bookings`) is connected.

## Structure

```
shop-website/
├── public/                          # Static assets copied verbatim to dist
│   ├── favicon.svg
│   └── staticwebapp.config.json     # Azure SWA routing + security headers
├── src/                             # Vite build root
│   ├── index.html                   # Marketing homepage
│   ├── customer/index.html          # Customer portal (booking + service history)
│   ├── workshop/index.html          # Workshop dashboard (staff only)
│   ├── workshops/index.html         # Workshop management (create/edit/delete) - staff
│   ├── appointments/index.html      # Appointment scheduling (linked to workshop + customer)
│   ├── operations/index.html        # Inventory (stock adjust) + customer management - staff
│   ├── lib/api.js                   # Shared fetch client + resource endpoints
│   ├── lib/validation.js            # Shared form validators
│   ├── components/nav.js            # Shared nav component
│   ├── main.ts                      # Marketing homepage entry
│   ├── customer/main.ts             # Portal entry
│   ├── workshop/main.ts             # Dashboard entry
│   ├── workshops/main.ts            # Workshop mgmt entry
│   ├── appointments/main.ts         # Appointment scheduling entry
│   ├── operations/main.ts           # Inventory + customer mgmt entry
│   └── styles/main.css              # Shared styles
├── vite.config.ts                   # Multi-page entry config (marketing / customer / workshop)
├── tsconfig.json
├── package.json
└── (repo root) .github/workflows/azure-swa-deploy.yml
```

## Pages

| Page | Path | Access | Purpose |
|------|------|--------|---------|
| Homepage | `/` | Public | Hero, services grid, inline booking demo |
| Customer Portal | `/customer/` | `authenticated` | Sign-in gate, book appointment, service history, my vehicles |
| Workshop Dashboard | `/workshop/` | `workshop` | Overview KPIs, appointments, work orders, customers |
| Workshop Management | `/workshops/` | `workshop` | Create/edit/delete workshops |
| Appointments | `/appointments/` | `authenticated` | Appointment booking form + list, linked to workshop + customer |
| Inventory & Customers | `/operations/` | `workshop` | Inventory list + stock adjust; customer create/edit |

## Access control (Azure SWA)

Authentication uses Azure Static Web Apps' built-in Microsoft Entra ID (AAD) provider. `public/staticwebapp.config.json` protects:

- `/customer/*` — any `authenticated` user.
- `/workshop/*` — users with the custom `workshop` role only.
- `/workshops/*` and `/operations/*` — users with the custom `workshop` role only.
- `/appointments/*` — any `authenticated` user.

### API wiring
- `src/lib/api.js` calls `/api/v1/workshops`, `/api/v1/appointments`, `/api/v1/inventory`, `/api/v1/customers`.
- `src/lib/validation.js` validates all forms (required/min-length/email/phone/positive-number) and renders inline field errors; API errors surface in a banner/form error.
- If the backend is not reachable, pages show an error banner rather than pretending success.

Before deploying, configure the SWA resource:

1. Enable the **Microsoft Entra ID** identity provider in SWA (Authentication → Identity providers). Without it `/.auth/login/aad` fails.
2. Define a **`workshop`** app role in the Entra app registration and assign shop staff to it, or invite staff in SWA with the `workshop` role so `/workshop/*` is reachable. Unauthenticated requests redirect to `/.auth/login/aad`.

## Local Development

```bash
cd shop-website
npm install       # or npm ci
npm run dev       # http://localhost:3000
npm run build     # output -> dist/
npm run preview   # serve production build locally
```

Local dev does not enforce SWA auth routes; test access control on a staging SWA deployment.

## Deployment

Push to `main` → GitHub Actions (`.github/workflows/azure-swa-deploy.yml`) builds `dist/` and uploads it to Azure Static Web Apps via `Azure/static-web-apps-deploy@v1`.

Required secret: `AZURE_STATIC_WEB_APPS_API_TOKEN` (Azure SWA deployment token) configured in the repo settings.

Routing: all unknown paths fall back to `/index.html` (SPA-friendly); `/styles/*`, `/assets/*`, `/favicon.svg` are served directly.

## Notes

- Booking forms previously simulated submission (alert dialog). Workshop, appointment, inventory and customer pages now submit to the shop backend API (`/api/v1/*`) when available, with inline validation and error states.
- Pages are plain HTML/CSS/TS compiled by Vite for multi-page output.
- Security headers (CSP, X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy) are applied via `public/staticwebapp.config.json`.
- Tests run with `npm test` (node:test); lint with `npm run lint`; build with `npm run build`.
