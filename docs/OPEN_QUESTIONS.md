# Open Questions & Reversible Assumptions

Items below represent genuine product or domain ambiguities from the 2026-12-11 alignment. Items resolved during the security hardening and `P1` backend implementation (`0003_security_and_p1_mvp`) are marked as resolved; the remaining open questions require product/legal confirmation before `P2` or production deployment.

---

## 1. Customer Authentication & `DELETE /api/customers/{id}` Scoping *(Resolved in `0003`)*
- **Resolution:** Closed anonymous enumeration and IDOR holes on `/api/customers` and `/api/reservations/*`.
  - Guest diners receive a signed capability token (`manage_token`, passed via `X-Manage-Token` or `?manage_token=`) on `POST /api/customers` and `POST /api/reservations`.
  - Logged-in diners can use `GET/POST /api/customers/me`.
  - `GET/DELETE /api/customers/{id}` and `GET/PATCH/POST cancel /api/reservations/{id}` require a matching `manage_token`, the owning `user_id`, or (for reservations) restaurant staff with `reservations.manage` (`401`/`403` otherwise).

## 2. Cook Role Visibility on Order Endpoints *(Resolved in `0003`)*
- **Resolution:** Kept `orders.view` on table order endpoints while implementing the dedicated `P1.4` KDS endpoint `GET /api/restaurants/{id}/kitchen/items?station=cocina|barra|todos`, which filters active prep items by `items.necesita_cocina`.

## 3. Archived Menu Listing (`?archived=1`) Access Control *(Reversible Assumption)*
- **Ambiguity:** `GET /api/restaurants/{id}/menu` is public for diners viewing the active menu, but also accepts `?archived=1` for staff to restore retired dishes.
- **Reversible Assumption:** Active menu (`archived=false`) remains public; requesting `?archived=1` / `?archived=true` requires an authenticated staff user with `menu.manage` privilege on that restaurant (`401` if unauthenticated, `403` if unauthorized).
- **When to Revisit:** If retired items are moved to a separate staff-only endpoint (e.g. `GET /api/restaurants/{id}/menu/archived`).

## 4. Tax Model (IVA vs. Canary Islands IGIC) *(Resolved in `0003`)* & VeriFactu Certificate Custody *(Open for `P2`)*
- **Tax Model Resolution (`P1.3`):** Added `tax_rate` `Numeric(5, 2, asdecimal=True)` (default `10.00`, validated `0.00`–`100.00`) on `items`, `orders_item`, and `bill_items`, plus exact `Decimal` `tax_breakdown` on bills. This supports both peninsular IVA (`4%`, `10%`, `21%`) and Canary Islands IGIC (`0%`, `3%`, `7%`, etc.) without hardcoded rates.
- **Open Legal Question (`P2` / `ADR-006`):** Legal validation is still needed for VeriFactu certificate custody (*colaborador social* / *apoderamiento* vs. per-tenant `.p12` certificates) before implementing `P2.7`.

## 5. Production URL Topology, APK Paths & Final Repository Name *(Open for Deployment)*
- **Ambiguity:** Moving to a decoupled React + `shadcn/ui` frontend changes how `/restaurante/` and `/cliente/` are hosted (single reverse-proxied domain vs. separate Render Static Site + API service). `.github/workflows/build-apk.yml` currently targets `BASE_URL` + `/restaurante/` and `/cliente/`. Also, `docs/MEETING-2026-12-11-DECISIONS.md` lists `unavidamejor` as tentative repository name.
- **Reversible Assumption:** Backend serves JSON API + `/health` + `/ready` (with `/docs` & `/openapi.json` disabled in production) and configurable `CORS_ORIGINS` (`http://localhost:5173`, `http://localhost:3000` by default). `build-apk.yml` (hardened to require `https://` `BASE_URL`) and `frontend/legacy/` remain intact until React hosting topology is finalized.
- **When to Revisit:** When deploying the new React frontend to Render.

## 6. Global `GET /api/users` Directory Exposure *(Resolved in `0003`)*
- **Resolution:** Scoped `GET /api/users` and `GET /api/users/{id}` strictly to `current_user` and co-workers sharing an active membership (`ended_at IS NULL`) in an active restaurant (`403` otherwise), and added `GET /api/restaurants/{id}/members` for team management (`P1.7`).
