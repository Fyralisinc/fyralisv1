# Fyralis web

The production product shell lives here. It renders server-owned product projections and keeps only
ephemeral interaction state in the browser.

Goal/view location and goal searches/filters are encoded in the URL, so reload and browser history
retain the investigation. Draft edits and just-completed action receipts are local interaction
state. Goal follow-up and recommendation edits survive navigation within the authenticated app
session and the same saved assessment/recommendation basis; reload or sign-out clears them.
Canonical decisions and recommendation acceptance remain server-owned. A draft is never sent
by the frontend. Personal priority order requires saved backend understanding; an incomplete
personal view exposes recorded requests, pins and available company assessments without inventing
personal relevance.

Goal focus reads only the saved brief (`context=brief`). Broad object-State history is not fetched
as a goal's progress. Company updates are grouped by goal with bounded display and direct goal
navigation. An existing company catalog remains visible while a replacement snapshot loads;
cancelled page reads stop publishing. Denied reads hide the cached catalog. A goal opened directly
remains reachable during initial pagination through an explicitly labelled last-opened link.
Record administration remains under accurately named Route records and Authority records.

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

## Populated founder UX preview

```bash
npm run preview:ux
```

Open `http://127.0.0.1:5187/`. This separate build mounts the actual product App and API client
against fictional Rook data: nine goals, four personal interventions, two decisions, team-owned
work, recommendations, updates, source passages, and completed/stale/unassessed examples.
It does not use the old `?fixture` shortcut, which skips personal Home. Alpen on5176 is independent.

The amber banner labels all content synthetic. Audit controls introduce failed reads, incomplete
coverage, a decision version conflict, slow reads, or later evidence resolving Acme. Restore reads
and use the product's Try again to test recovery. Decisions, pins, read markers and recommendation
adoption persist only until page reload. Reset entire demo restores the initial scenario. Any
nonempty fictional text can sign into this demo after sign-out; do not enter a real credential.
Ask returns authored, cited examples and explains when no authored answer exists. Copy never sends.
Assessment refresh and unsupported routes refuse; no request falls through to a backend or model.

Run `npm run check:preview:ux` for native-client scenario checks. Restart the command after editing
preview sources; this local server does not watch files. The ordinary production bundle has no
synthetic entry or network interception. This preview demonstrates interactions, not inference,
real-company completeness, execution, durable persistence or production authorization.


Detail readers hide cached data after a failed read and provide explicit recovery; company browsing
keeps its labelled previous snapshot during ordinary refresh failures and hides denied reads.
Pin acknowledgement appears beside its control and preserves other company attention. Versioned
decision conflicts offer a refresh/new-choice path; existing decision basis sources open through
the same authorized source drawer. These UI contracts do not generate company understanding or
execute the downstream work.
