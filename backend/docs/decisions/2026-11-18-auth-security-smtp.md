# Auth Security Audit + Production SMTP — Implementation Plan

Branch: `dev-auth-backend` · Deployment target: Render · Ponytail mode: **full**
Date: 2026-11-18 · Status: **Approved, pending execution**

> [!NOTE]
> This plan is archived in [`backend/docs/decisions/2026-11-18-auth-security-smtp.md`](file:///Users/chus/WinShare/Prueba/backend/docs/decisions/2026-11-18-auth-security-smtp.md) for future reference.

## Goal

Audit the authentication system for security breaches, fix them with the smallest diffs that work, and wire up SMTP (Gmail) so the existing password-reset flow actually sends emails in production.

---

## Decisions Resolved

| Question | Decision |
|----------|----------|
| Any unauthenticated clients? | **No** — no known client calls API endpoints without logging in first |
| Customer-facing reservation endpoints | **Public** — customer creates reservations authenticated by phone number only. Email-authenticated users get more access (details TBD in a future iteration) |
| User self-registration (`POST /api/users`) | **Protected** — behind `login_required` (admin creates users) |
| SMTP provider | **Gmail** — dedicated Gmail account with App Password |

---

## Security Audit Findings

### 🔴 CRITICAL

| # | File | Issue |
|---|------|-------|
| **C1** | [\_\_init\_\_.py](file:///Users/chus/WinShare/Prueba/backend/__init__.py#L29) | **Hardcoded fallback `SECRET_KEY`** — `"dev-secret-key-change-in-prod"`. If `SECRET_KEY` env var is unset in Render, every token (session cookies, Bearer tokens, password-reset tokens) is signed with a known string. Any attacker can forge sessions and reset any user's password. |
| **C2** | [routes.py (users)](file:///Users/chus/WinShare/Prueba/backend/users/routes.py#L42) | **Reset token leaked in API response** — `forgot_password()` returns `token=res.get("token")` in the JSON body. The token that grants password-reset access is sent back to whoever called the endpoint, defeating the entire email-verification flow. An attacker with just an email address gets the token without access to the mailbox. |
| **C3** | All route files (0/9 use `login_required`) | **No route protection at all** — `login_required` is defined but never applied. Every API endpoint (CRUD users, restaurants, tables, orders, billing, payments, menu, customers, reservations) is fully public. Anyone can read, create, update, or delete any data without authentication. |

### 🟡 HIGH

| # | File | Issue |
|---|------|-------|
| **H1** | [service.py (users)](file:///Users/chus/WinShare/Prueba/backend/users/service.py#L40-L46) | **Legacy password-less login** — Users with `password_hash = NULL` can log in with *any* password (or none), and that password becomes their new hash. This backdoor was likely for migration but stays open forever. |
| **H2** | [\_\_init\_\_.py](file:///Users/chus/WinShare/Prueba/backend/__init__.py#L29) | **No session cookie hardening** — Flask defaults: `SESSION_COOKIE_HTTPONLY=True` ✓, but `SESSION_COOKIE_SECURE=False` (cookies sent over HTTP), `SESSION_COOKIE_SAMESITE=None` (CSRF-vulnerable). In production behind HTTPS these must be set. |
| **H3** | No password policy anywhere | **No minimum password length/complexity** — `text_field(data, "password", ..., 128)` only checks max length. A single-character password is accepted. |

### 🟢 ACCEPTABLE / ALREADY OK

- Token salts are distinct (`"access-token"` vs `"password-reset"`) ✓
- Password hashing uses `werkzeug.security` (pbkdf2 by default) ✓
- Email enumeration is mitigated (same response whether email exists or not) ✓
- `smtplib` with STARTTLS ✓ — stdlib, no extra dependency
- `.env` is in `.gitignore` ✓

---

## Proposed Changes

> [!IMPORTANT]
> Every fix below is the **minimum diff** that closes the hole. No new dependencies, no new files, no abstractions.

---

### 1. `backend/__init__.py` — SECRET_KEY crash-if-missing + session hardening (C1, H2)

#### [MODIFY] \_\_init\_\_.py

```diff
 def create_app(overrides=None):
     overrides = overrides or {}
     app = Flask(__name__, static_folder=os.path.join(ROOT, "static"), static_url_path="/static")
     app.config["SQLALCHEMY_DATABASE_URI"] = normalize_url(overrides["DATABASE_URL"]) if overrides.get("DATABASE_URL") else database_url(ROOT)
     app.config["SQLALCHEMY_ENGINE_OPTIONS"] = {"pool_pre_ping": True}
-    # ponytail: native cookie sessions via SECRET_KEY (no extra session stores needed)
-    app.config["SECRET_KEY"] = overrides.get("SECRET_KEY", os.environ.get("SECRET_KEY", "dev-secret-key-change-in-prod"))
+    # ponytail: SECRET_KEY required in prod, random fallback only for local dev
+    secret = overrides.get("SECRET_KEY") or os.environ.get("SECRET_KEY")
+    if not secret:
+        if os.environ.get("RENDER"):
+            raise RuntimeError("SECRET_KEY env var is required in production")
+        secret = "dev-secret-key-NOT-FOR-PRODUCTION"
+    app.config["SECRET_KEY"] = secret
+
+    # ponytail: harden session cookies for prod (HTTPS on Render)
+    app.config["SESSION_COOKIE_SECURE"] = bool(os.environ.get("RENDER"))
+    app.config["SESSION_COOKIE_HTTPONLY"] = True
+    app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
```

**Why**: Render sets the `RENDER` env var automatically on all services. If `SECRET_KEY` is unset there, the app crashes at boot instead of running with a known key. Local dev keeps working with a fixed dev key. Session cookies get `Secure` (HTTPS-only) + `SameSite=Lax` (basic CSRF protection) in production.

---

### 2. `backend/users/routes.py` — Stop leaking reset token (C2)

#### [MODIFY] routes.py

```diff
 @bp.post("/api/auth/forgot-password")
 def forgot_password():
     data = body()
     email = text_field(data, "email", "El correo electrónico", 120)
-    res = service.request_password_reset(email, request.host_url)
-    return jsonify(ok=True, message="Si el correo está registrado, recibirás un enlace.", token=res.get("token"))
+    service.request_password_reset(email, request.host_url)
+    # ponytail: never return the token — it goes via email only
+    return jsonify(ok=True, message="Si el correo está registrado, recibirás un enlace.")
```

**Why**: The token's whole purpose is proving the user owns the email. Returning it in the HTTP response makes the email step pointless.

---

### 3. Route protection — Apply `login_required` (C3)

#### Protection Map

```mermaid
flowchart LR
    subgraph PUBLIC["🟢 PUBLIC — no auth required"]
        A1["POST /api/auth/login"]
        A2["POST /api/auth/logout"]
        A3["POST /api/auth/forgot-password"]
        A4["POST /api/auth/reset-password"]
        A5["GET /api/auth/me"]
        A6["GET /health"]
        A7["Pages: / /restaurante/ /cliente/"]
    end

    subgraph PHONE["📱 CUSTOMER APP — public / phone-identified"]
        B1["GET /api/restaurants, GET /api/restaurants/&lt;id&gt;"]
        B2["GET /api/restaurants/&lt;id&gt;/menu"]
        B3["GET /api/restaurants/&lt;id&gt;/tables (availability)"]
        B4["POST /api/customers, GET /api/customers/&lt;id&gt;"]
        B5["GET /api/customers/by-phone/&lt;phone&gt;"]
        B6["GET /api/customers/by-phone/&lt;phone&gt;/reservations"]
        B7["GET /api/customers/&lt;id&gt;/reservations"]
        B8["POST /api/reservations, GET/PATCH/DELETE /api/reservations/&lt;id&gt;"]
    end

    subgraph PROTECTED["🔒 PROTECTED — login_required"]
        C1["GET/POST /api/users, GET/PATCH/DELETE /api/users/&lt;id&gt;"]
        C2["GET/POST /api/users/&lt;id&gt;/restaurants"]
        C3["POST /api/restaurants/&lt;id&gt;/tables, GET/PATCH/DELETE /api/tables/&lt;id&gt;"]
        C4["POST /api/restaurants/&lt;id&gt;/menu, GET/PATCH/DELETE /api/menu/&lt;id&gt;"]
        C5["All /api/orders and /api/tables/&lt;id&gt;/orders endpoints"]
        C6["All /api/billing and /api/bills endpoints"]
        C7["All /api/payments and /api/payment-methods endpoints"]
        C8["GET /api/customers (full list)"]
        C9["GET /api/restaurants/&lt;id&gt;/reservations (restaurant overview)"]
    end
```

#### Per-file changes:

**`users/routes.py`** — add `from ..core.auth import login_required`, apply `@login_required` to: `list_users`, `create_user`, `get_user`, `update_user`, `delete_user`

**`restaurants/routes.py`** — apply `@login_required` to `list_user_restaurants`, `create_restaurant`. Leave `list_restaurants`, `get_restaurant` public for the customer app.

**`tables/routes.py`** — apply `@login_required` to `create_table`, `get_table`, `update_table`, `delete_table`. Leave `list_tables` public (used by customer app to check table availability).

**`menu/routes.py`** — apply `@login_required` to `create_item`, `get_item`, `update_item`, `delete_item`. Leave `list_menu` public for customer browsing.

**`orders/routes.py`** — apply `@login_required` to all endpoints (staff only).

**`billing/routes.py`** — apply `@login_required` to all endpoints (staff only).

**`payments/routes.py`** — apply `@login_required` to all endpoints (staff only).

**`customers/routes.py`** — apply `@login_required` to `list_customers` (staff list). Leave `create_customer`, `get_customer`, `get_customer_by_phone` public for customer app phone-based identification.

**`reservations/routes.py`** — apply `@login_required` to `list_restaurant_reservations` (staff restaurant overview). Leave customer-facing reservation creation, view, update, delete, and list public.

> [!NOTE]
> `@login_required` goes **below** `@bp.route(...)` so Flask registers the route, then the decorator wraps the actual function. This is standard Flask decorator order.

---

### 4. `backend/users/service.py` — Close the password-less backdoor (H1)

#### [MODIFY] service.py

```diff
 def authenticate_user(username, password):
     """Valida usuario y contraseña."""
     user = User.query.filter_by(username=username).first()
     if not user:
         raise ApiError("Usuario o contraseña incorrectos.", 401)
-    if user.password_hash:
-        if not password or not check_password_hash(user.password_hash, password):
-            raise ApiError("Usuario o contraseña incorrectos.", 401)
-    elif password:
-        # ponytail: asigna contraseña en el primer inicio para usuarios antiguos sin hash
-        user.password_hash = generate_password_hash(password)
-        db.session.commit()
+    if not user.password_hash:
+        # ponytail: users without a password must reset via email, not login with any string
+        raise ApiError("Cuenta sin contraseña. Usa 'Olvidé mi contraseña' para activarla.", 401)
+    if not password or not check_password_hash(user.password_hash, password):
+        raise ApiError("Usuario o contraseña incorrectos.", 401)
     return user
```

**Why**: The old code let anyone "claim" a password-less account by logging in with any string. Now those users must go through the email-verified password-reset flow to set a password.

---

### 5. Minimum password length (H3)

#### [MODIFY] service.py — in `create_user`, `update_user`, and `reset_password_with_token`

Add a one-line helper at the top of `service.py`:

```python
MIN_PASSWORD_LENGTH = 8  # ponytail: minimum viable password policy
```

Then validate before hashing in the three places passwords are set:

```python
if password and len(password) < MIN_PASSWORD_LENGTH:
    raise ApiError(f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres.")
```

Insert this check in:
- `create_user()` — after `password = text_field(...)`, before `generate_password_hash()`
- `update_user()` — inside the `if "password" in data:` block, before hashing
- `reset_password_with_token()` — before `generate_password_hash(new_password)`

---

### 6. SMTP configuration for production — Gmail (Render)

#### No code changes needed.

[email.py](file:///Users/chus/WinShare/Prueba/backend/core/email.py) already reads all SMTP settings from environment variables. The only task is setting the env vars in Render's dashboard.

#### Render Environment Variables (Gmail)

| Variable | Value |
|----------|-------|
| `SMTP_HOST` | `smtp.gmail.com` |
| `SMTP_PORT` | `587` |
| `SMTP_USER` | `youraddress@gmail.com` |
| `SMTP_PASS` | 16-char App Password (**Render Secret**) |
| `SMTP_FROM` | `youraddress@gmail.com` |
| `SECRET_KEY` | Random string ≥32 chars (**Render Secret**) |

#### Gmail App Password setup steps

1. Create/use a Gmail account for the app
2. Enable 2-Step Verification: Google Account → Security → 2-Step Verification
3. Generate App Password: Google Account → Security → App passwords → name it "Mi Restaurante" → copy the 16-char code
4. Set `SMTP_PASS` in Render's Environment tab as a **Secret** with that 16-char code
5. Set `SMTP_USER` and `SMTP_FROM` to the Gmail address

> [!TIP]
> Gmail free tier supports ~500 emails/day — more than enough for a restaurant password-reset flow.

---

## Future Considerations (not in this iteration)

> [!NOTE]
> Per user decision: email-authenticated customers will get "more access" in a future iteration (e.g., reservation history, profile management). The current phone-based public access is the MVP.

---

## Verification Plan

### Automated Tests

```bash
# After changes — verify the app boots and routes respond correctly
cd /Users/chus/WinShare/Prueba
python -c "from backend import create_app; app = create_app({'SECRET_KEY': 'test', 'AUTO_MIGRATE': False}); print('App created OK')"

# Test that SECRET_KEY is enforced in Render-like env
RENDER=1 python -c "
import os; os.environ['RENDER']='1'
try:
    from backend import create_app
    create_app({'AUTO_MIGRATE': False})
    print('FAIL: should have raised')
except RuntimeError as e:
    print(f'OK: {e}')
"

# Test password minimum length
python -c "
from backend import create_app
app = create_app({'SECRET_KEY': 'test', 'AUTO_MIGRATE': False})
with app.test_client() as c:
    r = c.post('/api/auth/reset-password', json={'token': 'fake', 'password': 'short'})
    print(r.json)
"

# Test that protected routes return 401 without auth
python -c "
from backend import create_app
app = create_app({'SECRET_KEY': 'test', 'AUTO_MIGRATE': False})
with app.test_client() as c:
    for path in ['/api/users', '/api/restaurants']:
        r = c.get(path)
        assert r.status_code == 401, f'{path} returned {r.status_code}, expected 401'
        print(f'{path} -> 401 ✓')
"

# Test that customer-facing routes remain public (no 401)
python -c "
from backend import create_app
app = create_app({'SECRET_KEY': 'test', 'AUTO_MIGRATE': False})
with app.test_client() as c:
    r = c.post('/api/reservations', json={})
    assert r.status_code != 401, 'POST /api/reservations should be public'
    print('POST /api/reservations -> public ✓ (may 400 on bad data, but not 401)')
"
```

### Manual Verification

1. Start the app locally, attempt to access `/api/users` without logging in → expect `401`
2. Log in via `/api/auth/login` → access `/api/users` → expect `200`
3. Call `/api/auth/forgot-password` → verify the response JSON does **not** contain a `token` field
4. Check console output for the email (SMTP not configured locally → prints to stdout)
5. Attempt login with a password-less user → expect the "Cuenta sin contraseña" error
6. Attempt to create a user with a 3-char password → expect the min-length error
7. `POST /api/reservations` without auth → expect `201` or `400` (never `401`)

---

## Summary of Changes

| Priority | Fix | Files Modified | Lines Changed (est.) |
|----------|-----|---------------|---------------------|
| 🔴 C1 | SECRET_KEY crash-if-missing | `backend/__init__.py` | ~6 |
| 🔴 C2 | Stop leaking reset token | `backend/users/routes.py` | ~3 |
| 🔴 C3 | Add `login_required` to data routes | 8 route files | ~2 lines each = ~16 |
| 🟡 H1 | Close password-less backdoor | `backend/users/service.py` | ~5 |
| 🟡 H2 | Session cookie hardening | `backend/__init__.py` | (included in C1) |
| 🟡 H3 | Min password length | `backend/users/service.py` | ~6 |
| ⚙️ SMTP | Set Render env vars (Gmail) | No code changes | 0 |

**Total: ~36 lines changed, 0 new files, 0 new dependencies.**
