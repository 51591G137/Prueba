# Frontend (`unavidamejor`)

Target stack: **React + `shadcn/ui` + CSS**.

## API Contract Handoff

The backend exports its OpenAPI 3.1 schema to `frontend/contracts/openapi.json`.
Regenerate it from the repository root with:

```bash
make openapi
```

Use `openapi.json` to generate typed TypeScript clients/types (for example with `openapi-typescript`).

## Integration Notes

- **Authentication:** `POST /api/auth/login` sets an `HttpOnly` `session_token` cookie and returns `{ user, token }` for `Authorization: Bearer <token>`.
- **Acting User (`P0.2`):** Do not send `user_id` in order or billing payloads; the backend derives the acting staff user from the auth token/session.
- **Money Format (`P0.4`):** Monetary values (`price`, `unit_price`, `subtotal`, `total`) are serialized as canonical 2-decimal strings (e.g. `"12.50"`).
- **Errors:** All API errors return `{"error": "<message>"}` with HTTP `400`, `401`, `403`, `404`, `409`, or `503`.

## Legacy Reference

`frontend/legacy/` contains the original Vanilla JS prototype (`restaurante.html`, `cliente.html`, `js/`, `css/`) preserved as a behavioral reference while building the React + `shadcn/ui` application.
