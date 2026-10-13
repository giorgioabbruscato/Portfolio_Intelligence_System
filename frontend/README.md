# PIS frontend (Vite + React + TypeScript)

React SPA for the Portfolio Intelligence System. Display-only numbers from Analytics API; HITL advise/confirm/reject — **no trade/order execution UI**. Design tokens follow root [`DESIGN.md`](../DESIGN.md).

## Scripts

| Script | Purpose |
|--------|---------|
| `npm run dev` | Vite dev server |
| `npm run build` | Typecheck + production build |
| `npm run preview` | Preview production build |
| `npm test` | Vitest (unit + no-trade regression) |
| `npm run lint` | ESLint |

## Quick start

Run the FastAPI backend separately (from repo root):

```bash
uvicorn pis.api.main:app --reload --host 0.0.0.0 --port 8000
```

Then:

```bash
cd frontend
cp .env.example .env   # optional
npm install
npm run dev            # http://127.0.0.1:5173
npm test               # must stay green
npm run build          # production bundle → dist/ (served at /app when SERVE_FRONTEND=true)
```

Root [`README.md`](../README.md) Quick start §5 covers the same flow. `GET /dashboard` redirects to `/app/` (Jinja MVP removed).

## Env (no secrets in repo)

| Variable | Purpose |
|----------|---------|
| `VITE_API_BASE_URL` | API base URL for Vite-dev (`http://127.0.0.1:8000`). Empty = same-origin (Docker / prod SPA at `/app`). |
| `VITE_PIS_API_KEY` | Optional; when API `PIS_API_KEY` is set, SPA sends it as `X-API-Key`. Alternatively save a key in the SPA local settings (browser `localStorage` only). Never hardcode or commit real keys. |

See root [`README.md`](../README.md) Quick start §5 and [`frontend/.env.example`](.env.example). Keep real keys only in local `.env` (gitignored).

Production builds use `base: '/app/'` so the API can serve `dist` at `/app` without colliding with JSON routes such as `/assets`.
