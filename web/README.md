# Fyralis web

The production product shell lives here. It renders server-owned product projections and keeps only
ephemeral interaction state in the browser.

```bash
npm install
npm run dev
```

Vite proxies `/api` to `http://127.0.0.1:8765` by default. Set `FYRALIS_API_ORIGIN` when the local
product host uses another origin. The development-only `?fixture` query parameter loads the explicit
Rook fixture without contacting an API; production builds never enable fixture mode.

Mount `ProductGoalBrowserHttpApp` for browser deployments. `POST /session` exchanges the operator
bearer once for an HttpOnly, SameSite session. Writes then require the returned CSRF token and the
configured exact Origin. Use secure cookies outside loopback development.

Run `npm run typecheck`, `npm test`, and `npm run build` before changing the product boundary.
