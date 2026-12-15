# Open Questions & Reversible Assumptions

Items below represent genuine product or domain ambiguities not settled by the 2026-12-11 meeting decisions. Each entry records the reversible assumption implemented in the base repository.

---

## 1. Customer Authentication & `DELETE /api/customers/{id}` Scoping
- **Ambiguity:** `docs/STATE.md` notes that `/api/customers/*` and `/api/reservations/*` remain public for the diner app (`/cliente/`) until `customers.user_id` is linked to customer accounts, while `DELETE /api/customers/{id}` requires `@login_required` without specifying which restaurant owns a global customer profile.
- **Reversible Assumption:** Preserved V3 behavior: `/api/customers` (`GET`, `POST`, `GET /{id}`) and `/api/reservations` (`POST`, `GET /{id}`, `PATCH /{id}`, `POST /{id}/cancel`, `GET /api/customers/{id}/reservations`) remain public, and `DELETE /api/customers/{id}` requires an authenticated staff user.
- **When to Revisit:** When customer login (`customers.user_id`) is implemented and diner routes become self-authenticated.

## 2. Cook Role Visibility on Order Endpoints
- **Ambiguity:** `docs/schema.dbml` notes that cooks (`orders.view`) should only see dishes with `items.necesita_cocina = True`, whereas the V3 table order endpoints (`GET /api/tables/{id}/orders`, `GET /api/orders/{id}`) return all lines of the order.
- **Reversible Assumption:** `orders.view` grants read access to table orders as in V3; filtering by `items.necesita_cocina = True` is deferred to the dedicated `P1.4` kitchen/bar endpoint.
- **When to Revisit:** During `P1.4` (dedicated kitchen/bar screen).

## 3. Archived Menu Listing (`?archived=1`) Access Control
- **Ambiguity:** `GET /api/restaurants/{id}/menu` is public for diners viewing the active menu, but also accepts `?archived=1` for staff to restore retired dishes.
- **Reversible Assumption:** Active menu (`archived=false`) remains public; requesting `?archived=1` / `?archived=true` requires an authenticated staff user with `menu.manage` privilege on that restaurant (`401` if unauthenticated, `403` if unauthorized).
- **When to Revisit:** If retired items are moved to a separate staff-only endpoint (e.g. `GET /api/restaurants/{id}/menu/archived`).

## 4. Tax Model (IVA vs. Canary Islands IGIC) & VeriFactu Certificate Custody
- **Ambiguity:** `restaurants.timezone` explicitly supports `Atlantic/Canary`, where IGIC applies instead of peninsular IVA. Additionally, `docs/DECISIONS.md` ADR-006 leaves the legal model for VeriFactu certificate custody (*colaborador social* vs. per-tenant `.p12`) pending legal validation.
- **Reversible Assumption:** No tax-rate columns or fiscal tables are added yet; all prices remain tax-inclusive unit prices in `Decimal(10, 2)` until `P1.3` and `P2`.
- **When to Revisit:** Before implementing `P1.3` (tax rates/breakdown) and `P2` (VeriFactu).

## 5. Production URL Topology, APK Paths & Final Repository Name
- **Ambiguity:** Moving from Flask-served `static/` to a decoupled React + `shadcn/ui` frontend changes how `/restaurante/` and `/cliente/` are hosted (single reverse-proxied domain vs. separate Render Static Site + API service). The `.github/workflows/build-apk.yml` Capacitor workflow currently points to `BASE_URL` + `/restaurante/` and `/cliente/`. Also, `docs/MEETING-2026-12-11-DECISIONS.md` lists `unavidamejor` as tentative repository name.
- **Reversible Assumption:** Backend serves JSON API + `/health` + `/ready` + `/docs` with configurable `CORS_ORIGINS` (`http://localhost:5173`, `http://localhost:3000` by default). `build-apk.yml` and `frontend/legacy/` are kept intact until the React hosting topology is finalized.
- **When to Revisit:** When deploying the new React frontend to Render.

## 6. Global `GET /api/users` Directory Exposure
- **Ambiguity:** V3 exposes `GET /api/users` (returning `{id, username}`) to any authenticated staff user across all tenants.
- **Reversible Assumption:** Preserved `GET /api/users` and `GET /api/users/{id}` behind `login_required` (without exposing `email` or `hashed_password`) for V3 compatibility, while locking `PATCH`/`DELETE /api/users/{id}` and `GET/POST /api/users/{id}/restaurants` to `user_id == current_user.id`.
- **When to Revisit:** In `P1.7` (team management & invitations), consider scoping user lookup to restaurant members (`GET /api/restaurants/{id}/members`) and removing global user listing.
