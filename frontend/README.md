# Frontend (`unavidamejor`)

Base Staff Console built with **React 19 + TypeScript + Vite + Tailwind CSS v4 + `shadcn/ui`**, managed with **`pnpm`** (pinned to Node `22.24.0` via `devEngines.runtime` and `.node-version`).

## Local Setup & Commands

```bash
pnpm --dir frontend install          # Installs packages and downloads managed Node 22.24.0
pnpm --dir frontend run generate:types  # Regenerates src/api/schema.d.ts from contracts/openapi.json
pnpm --dir frontend run dev          # Starts Vite dev server at http://localhost:5173
pnpm --dir frontend run typecheck    # Runs tsc --noEmit
pnpm --dir frontend run build        # Builds production bundle into frontend/dist/
```

Or from the repository root: `make setup`, `make dev-sqlite`, or `make db-up && make dev-all`.

### Render Static Site Deploy
- **Root Directory:** `frontend`
- **Build Command:** `pnpm install --frozen-lockfile && pnpm build`
- **Publish Directory:** `dist`
- **Environment Variable:** `VITE_API_BASE_URL=https://<your-backend>.onrender.com`
- **Rewrite Rule:** `/*` → `/index.html`

## API Contract Handoff

The backend exports its OpenAPI 3.1 schema (**53 endpoints**) to `frontend/contracts/openapi.json`.
Regenerate the contract and TypeScript definitions from the repository root with:

```bash
make openapi && make fe-types
```

## Integration Notes

- **Authentication & Sessions:**
  - `POST /api/auth/login` sets an `HttpOnly` `session_token` cookie and returns `{ user, token }` for `Authorization: Bearer <token>`.
  - Prefer `Authorization: Bearer <token>` for SPA/mobile requests. If relying on the `session_token` cookie without Bearer auth, mutating requests (`POST`, `PATCH`, `DELETE`) must come from an allowed `Origin` / `Sec-Fetch-Site: same-origin` (CSRF protection).
  - `POST /api/auth/logout-all` revokes all active Bearer/cookie sessions across devices.
  - `PATCH /api/users/{id}` requires `current_password` whenever changing `email` or `password`.
- **Acting User (`P0.2`) & Permission-Driven UI (`P1.7`):**
  - Do not send `user_id` in order or billing payloads; the backend derives the acting staff user from the auth token/session.
  - Call `GET /api/restaurants/{id}/my-access` to receive `{ role_code, role_name, privileges }` and gate UI screens/actions cleanly.
  - Manage staff via `/api/restaurants/{id}/members` and `/api/restaurants/{id}/invitations` (`POST /api/invitations/accept` for the invited user).
- **Diner Profiles & Reservations (`X-Manage-Token` vs `/api/customers/me`):**
  - Guest diners (`POST /api/customers` and `POST /api/reservations`) receive a signed `manage_token` in the JSON response. Persist it in `localStorage` and pass it via `X-Manage-Token` (or `?manage_token=`) when reading, editing, or cancelling guest profiles/reservations.
  - Logged-in diners can use `GET/POST /api/customers/me` directly with their Bearer token/session.
  - `POST /api/reservations` supports `guests` (validated against table capacity) and `duration_minutes` (default `90`, rejects overlapping slots with HTTP `409`).
- **P1 Operational Endpoints Ready to Wire:**
  - **Categories & Facilities:** `/api/restaurants/{id}/categories` (`/api/categories/{id}`) and `/api/restaurants/{id}/facilities` (`/api/facilities/{id}`), with `facility_id` on tables and `category_ids` on menu items.
  - **Bar Orders & Bar Billing (`P1.1`):** `GET/POST /api/restaurants/{id}/bar/orders` and `POST /api/restaurants/{id}/bar/bills` (`table_id = null`).
  - **IVA / IGIC Tax Breakdown (`P1.3`):** Menu items accept `tax_rate` (default `"10.00"`); bills include exact `Decimal` `tax_breakdown` grouped by rate.
  - **Kitchen / Bar Queue (`P1.4`):** `GET /api/restaurants/{id}/kitchen/items?station=cocina|barra|todos`, paired with `PATCH /api/order-items/{id}`.
  - **Printable Receipt (`P1.5`):** `GET /api/bills/{id}/receipt` returns structured receipt data ready for `window.print()` / `@media print`.
- **Money Format (`P0.4`):** Monetary values (`price`, `unit_price`, `subtotal`, `total`, `tax_rate`, `tax_breakdown.*`) are serialized as canonical 2-decimal strings (e.g. `"12.50"`).
- **Errors:** All API errors return `{"error": "<message>"}` with HTTP `400`, `401`, `403`, `404`, `409`, `413`, `429` (with `Retry-After`), or `503`.

## Legacy Reference

`frontend/legacy/` contains the original Vanilla JS prototype (`restaurante.html`, `cliente.html`, `js/`, `css/`) preserved as a behavioral reference while building the React + `shadcn/ui` application from scratch.
