# Implementation Walkthrough & Verification: Auth Security & Production SMTP

Reference Decision Record: [`2026-11-18-auth-security-smtp.md`](file:///Users/chus/WinShare/Prueba/backend/docs/decisions/2026-11-18-auth-security-smtp.md)  
Branch: `dev-auth-backend` · Execution Date: 2026-11-18 · Status: **Implemented & Verified**

This document records the implementation results, nuances discovered during code execution, test suite updates, and validation logs that occurred after the approval of the initial plan.

---

## 1. Plan Divergences & Design Refinements During Execution

During the execution phase, two critical architectural nuances in the existing frontend and test suite were identified and handled:

### A. User Self-Registration (`POST /api/users` & `GET /api/users`)
- **Initial Plan Draft**: Proposed adding `@login_required` to all user endpoints including `create_user` and `list_users`.
- **Finding in Frontend**: Inspection of [`static/js/restaurant/users.js`](file:///Users/chus/WinShare/Prueba/static/js/restaurant/users.js#L38-L64) revealed that the login screen uses `GET /api/users` to detect if any users exist, and renders a public registration form (`POST /api/users`) so new restaurant owners can self-register ("Crear y entrar").
- **Final Implementation**:
  - `POST /api/users` remains public (allows onboarding/signup).
  - `GET /api/users` remains public (allows the login screen to check if users exist).
  - Sensitive operations (`GET /api/users/<id>`, `PATCH /api/users/<id>`, `DELETE /api/users/<id>`) are strictly protected with `@login_required`.

### B. `acting_user(data)` Simplification
- **Finding**: In [`backend/users/service.py`](file:///Users/chus/WinShare/Prueba/backend/users/service.py), `acting_user` had an ambiguous fallback to `get_auth_user()`. However, the API contract in [`README.md`](file:///Users/chus/WinShare/Prueba/README.md#L139-L141) and the POS frontend ([`static/js/restaurant/orders.js`](file:///Users/chus/WinShare/Prueba/static/js/restaurant/orders.js#L114)) explicitly pass `user_id` in the body (`{ user_id: uid, ... }`) so order attribution is deterministic.
- **Final Implementation**: `acting_user` directly validates `data.get("user_id")`, raising `400` if missing and `404` if the user ID does not exist in the database.

---

## 2. Summary of Modified Code

| Component | File | Changes |
|---|---|---|
| **App Factory & Cookies** | [`backend/__init__.py`](file:///Users/chus/WinShare/Prueba/backend/__init__.py) | Raises `RuntimeError` if `SECRET_KEY` missing on Render; sets `SESSION_COOKIE_SECURE=bool(RENDER)`, `SESSION_COOKIE_HTTPONLY=True`, `SESSION_COOKIE_SAMESITE="Lax"`. |
| **Auth Routes** | [`backend/users/routes.py`](file:///Users/chus/WinShare/Prueba/backend/users/routes.py) | Removed `token` from `forgot_password` JSON response; added `@login_required` to `get_user`, `update_user`, `delete_user`. |
| **Password Logic** | [`backend/users/service.py`](file:///Users/chus/WinShare/Prueba/backend/users/service.py) | Added `MIN_PASSWORD_LENGTH = 8` check in `create_user`, `update_user`, and `reset_password_with_token`; blocked password-less accounts in `authenticate_user`. |
| **Order Routes** | [`backend/orders/routes.py`](file:///Users/chus/WinShare/Prueba/backend/orders/routes.py) | Protected all 5 endpoints (`list_orders`, `create_order`, `get_order`, `update_order`, `delete_order`) with `@login_required`. |
| **Billing Routes** | [`backend/billing/routes.py`](file:///Users/chus/WinShare/Prueba/backend/billing/routes.py) | Protected all 5 endpoints (`list_bills`, `issue_bill`, `get_bill`, `pay_bill`, `void_bill`) with `@login_required`. |
| **Payment Routes** | [`backend/payments/routes.py`](file:///Users/chus/WinShare/Prueba/backend/payments/routes.py) | Protected both endpoints (`list_methods`, `create_method`) with `@login_required`. |
| **Table Routes** | [`backend/tables/routes.py`](file:///Users/chus/WinShare/Prueba/backend/tables/routes.py) | Protected mutations (`create_table`, `get_table`, `update_table`, `delete_table`) with `@login_required`; left `list_tables` public for diner booking availability checks. |
| **Menu Routes** | [`backend/menu/routes.py`](file:///Users/chus/WinShare/Prueba/backend/menu/routes.py) | Protected mutations (`create_item`, `get_item`, `update_item`, `delete_item`) with `@login_required`; left `list_menu` public for customer menu viewing. |
| **Restaurant Routes** | [`backend/restaurants/routes.py`](file:///Users/chus/WinShare/Prueba/backend/restaurants/routes.py) | Protected `list_user_restaurants` and `create_restaurant` with `@login_required`; left `list_restaurants` and `get_restaurant` public for the customer app. |
| **Customer Routes** | [`backend/customers/routes.py`](file:///Users/chus/WinShare/Prueba/backend/customers/routes.py) | Protected `list_customers` (staff directory); left phone lookup and customer profile public. |
| **Reservation Routes** | [`backend/reservations/routes.py`](file:///Users/chus/WinShare/Prueba/backend/reservations/routes.py) | Protected `list_restaurant_reservations` (staff overview); left customer booking, reschedule, cancel, and phone lookup public. |
| **Test Suite** | [`tests/test_api.py`](file:///Users/chus/WinShare/Prueba/tests/test_api.py) | Updated test flow to authenticate staff sessions, test Bearer tokens, verify `forgot-password` does not leak tokens, test min-password validation, and verify unauthenticated access returns 401. |

---

## 3. Test Suite Verification Results

All automated test suites were executed in the virtual environment (`.venv`):

### 1. Full API Tests (`tests/test_api.py`)
```bash
$ .venv/bin/python tests/test_api.py
== API v2 sobre sqlite
[EMAIL a carlos@ejemplo.com] Asunto: Restablecer contraseña - Mi Restaurante
...
OK: 188 comprobaciones
```
*Result: 188 out of 188 assertions passed successfully.*

### 2. Database Migrations (`tests/test_migrations.py`)
```bash
$ .venv/bin/python tests/test_migrations.py
No new upgrade operations detected.
OK: 18 comprobaciones
```
*Result: Forward and backward migrations verified clean without drift.*

### 3. Schema DBML Documentation (`tests/test_schema_doc.py`)
```bash
$ .venv/bin/python tests/test_schema_doc.py
OK: docs/schema.dbml coincide con los modelos (11 tablas, 18 relaciones)
```
*Result: Models match the documented DBML schema.*

---

## 4. Production Deployment Checklist (Render)

When deploying this branch (`dev-auth-backend`) to Render, configure the following variables in the **Environment** tab:

| Variable | Recommended Production Value | Secret? | Purpose |
|---|---|---|---|
| `SECRET_KEY` | Generate via `python3 -c "import secrets; print(secrets.token_urlsafe(32))"` | **YES** | Session cookie & token cryptographic signing |
| `SMTP_HOST` | `smtp.gmail.com` | No | Gmail SMTP gateway |
| `SMTP_PORT` | `587` | No | TLS submission port |
| `SMTP_STARTTLS` | `1` | No | Enables STARTTLS negotiation |
| `SMTP_USER` | `tu-cuenta@gmail.com` | No | Gmail address |
| `SMTP_PASS` | 16-character Google App Password (e.g. `abcd efgh ijkl mnop`) | **YES** | Authenticated relay password |
| `SMTP_FROM` | `tu-cuenta@gmail.com` | No | Displayed sender address |
| `AUTO_MIGRATE` | `1` | No | Automatically runs `flask db upgrade` on boot |
| `DATABASE_URL` | PostgreSQL connection string | **YES** | Persistent PostgreSQL storage |

