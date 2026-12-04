# ship-frontend

The Hexagonship web UI: the list of Available Ships, creating a ship with its Catain, loading and
unloading Cargo (and showing the Cargo a Home Harbor refused aboard the ship), Releasing a ship, the Shipping Summary, and the harbor management page with the Stock, the
Savings, the Market and the Incoming Ships, which it unloads or refuses, the Crew screen, where the User Hires Recruits from the Harbor's Recruit Pool onto a ship at its Home Harbor, and the Imprisoned Ships page, where the User pays the Fine that frees an Imprisoned Ship (also from its fleet card). It holds the UI state in NgRx stores and
gets all its data from ship-backend over REST. It has no domain rules of its own: the backend
decides whether a load or a Release is allowed. The harbor terminal is not part of it.

- **Bounded context(s):** Fleet, CargoLoading, Shipping
- **Building block:** ship-frontend ([05-building-blocks.md](../../arc42/05-building-blocks.md), Level 1)
- **Code lives in:** `ship-frontend/`
- **Tech:** Angular 20 (standalone components), NgRx store + effects, TypeScript 5.9, served by nginx
- **Build & test:** `cd ship-frontend && npm test -- --watch=false --browsers=ChromeHeadless`; production bundle guard: `cd ship-frontend && npm run build:check`
- **Talks to:** ship-backend (REST `/web`, including the Catain Images; the fleet-events stream `/web/fleet-events` over Server-Sent Events)

## Routing

The frontend is a single-page application (SPA) served by nginx. The `/web` endpoint proxies to
the backend via an nginx `location /web` block, whose upstream is set by the `BACKEND_URL`
environment variable:

- **In Kubernetes:** the Ingress routes `/web` directly to the backend Service, so the proxy is
  not used.
- **In Compose:** the frontend container's `BACKEND_URL` env var specifies the backend's network
  address (`http://hexagonship-backend:8080` for the default setup, `http://${HARBOR_SLUG}-backend:8080`
  per Harbor). The nginx proxy forwards `/web/...` requests to the backend unchanged, along with
  forwarded headers (`Host`, `X-Forwarded-For`, `X-Forwarded-Proto`).
- **The fleet-events stream** (`/web/fleet-events`) has its own unbuffered `location` in nginx, and its
  own Ingress on k8s (see `guidelines/architecture.md`).

## How to run

From `ship-frontend/` (Node and npm; `npm ci` once). These are the commands the delivery agents run.

| Task | Command |
|---|---|
| Build | `npm run build` (`npm run build:check` also fails if the development backend URL `localhost:8080` is still in the bundle) |
| All tests | `npm test -- --watch=false --browsers=ChromeHeadless` (plain `npm test` watches forever) |
| One spec file | `npm test -- --watch=false --browsers=ChromeHeadless --include <path/to/file.spec.ts>` |
| Lint | none configured |
| Start the dev server | `npm start` (needs a running ship-backend) |

## Documents in this folder

Read this index first and then open **only** the documents your task needs.

| Document | What it contains | Read it when |
| --- | --- | --- |
| `guidelines/` | Architecture (layout, routing, components), state and data (NgRx), testing. `guidelines/README.md` indexes them. | Writing or reviewing production or test code in this component |
| [`design-guidelines.md`](design-guidelines.md) | The pirate theme: colour tokens and their Angular Material mapping, fonts, component shapes, UI wording, screen patterns, accessibility, and the design system that mirrors them | Building or restyling any screen, or prototyping one for a story |
| `decisions/` | Component-scoped mini-ADRs — decisions binding only this component. `decisions/README.md` indexes them all. | Planning or reviewing a change: scan the index, open the entries that bear on it, and check the change does not contradict one. |
