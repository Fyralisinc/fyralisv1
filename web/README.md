# Fyralis web

The production product shell lives here. It renders server-owned product projections and keeps only
ephemeral interaction state in the browser.

Goal/view location and goal searches/filters are encoded in the URL, so reload and browser history
retain the investigation. Draft edits and just-completed action receipts are local interaction
state. Goal follow-up and recommendation edits survive navigation within the authenticated app
session and the same saved assessment/recommendation basis; reload or sign-out clears them.
Global Ask grows from a compact bottom dock; the answer's follow-up stays at that same workspace
edge. Navigation remains stable and private writing keeps its subject. Closed controls are inert;
Escape restores the opener, while explicit navigation keeps its focus. Pointer motion is short;
keyboard/Cmd-K and reduced motion are immediate. The shared visual composition and self-hosted
font are documented in [DESIGN.md](DESIGN.md). Ask leads with the latest reply and a compact follow-up; earlier turns stay under one disclosure.
Back preserves the conversation and return control; explicit Dismiss clears it. Cmd+K continues the actual visible answer. Source handoffs keep the recent dialogue plus visible removable
quotation; Company updates starts a company question without inheriting the prior dialogue. Existing
private attachments remain visible. Full local history stays readable, while model context retains
the existing latest-two-turn, 2,200-character excerpt contract. Summary and full-answer evidence are
collected together; identical prose never removes independent citations.
A returned conversation retains its submitted goal/work/company scope and unsent writing across
Home, catalog and Goal detours. Independent questions begin a new bounded follow-up thread; older
messages remain readable. Known selected scope follows the native conversation identity during
in-lifetime recovery, never the answer's inferred output goal. Same-Goal decision acknowledgements
avoid repeating the full receipt while retaining copy/consequence and failed-read recovery.
Initial saved-answer reads establish neutral company scope unless selected Work is server-issued;
known in-lifetime scope remains attached to the native conversation identity. Missing personal Goal
connections are explicit. A user can draft a private follow-up from a selected open verification
check without receiving an assignment; the message opens directly and source context stays below.
Drafting/copying does not send, save a company update or adopt a Goal.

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
Home includes All needs and Decisions filters; `?home=decisions` opens the latter directly and
preserves it through Goal return and history. Decisions retains requests without available Goal
context. The old `?fixture` record shortcut also uses this Home; its catalog remains under Company
goals. Alpen on5176 is independent.

Company goals is a directory: search, All/Pinned and optional filters; each row opens the Goal, while
More for this goal keeps independent requests, sources and relationships reachable. Custom card
sizing is retired; native browser zoom remains available. Goal detail leads with exact personal
requests and the saved position. Completion checks stay closed until requested; Review blocker or
earlier checks opens the relevant evidence and restores keyboard focus. Search preserves current
matching rows while pending; failed/denied reads withdraw them and expose explicit retry. Expanded
row context survives pending searches and a Goal round trip.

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

## Browser-faithful local verification

Tests model native closed `<details>` visibility; open the summary before acting on a hidden control.
Session storage is cleared between tests, while same-test remount/recovery checks retain it. The
standalone preview check supplies and restores browser window/history/storage for the real client.
See the [2026-11-02 qualification](../docs/reports/premium-founder-ui-verification-20261102.md) for
preserved dependency residency repairs, browser evidence and the limits of synthetic UI proof.

## Product purpose and navigation

Home is the founder's starting point: Goals needing attention, with Decisions as a filter. If the
actor has no available personal-priority projection, it offers the company Goal list without
inventing priorities. Company Goals preserves search/filter/return context. Expanded Goals keep
saved situation, completion checks, original sources and one contextual sticky Ask entry together.

Native bounded Ask history and per-answer authorization are retained inside that single dock.
Unsent contextual Ask and follow-up writing survives in-app navigation; this does not promise
browser-reload persistence. Exact long messages remain available under Your message. Copy never
sends a message. The verified team release permits saved reads and keeps fresh generation disabled;
live Ask still requires separately authorized native host configuration and qualification.

Founder Work consolidation is explicitly deferred. Baseline Work components/runtime remain,
while newer Work-request/private-writing repairs and their incoming tests remain preserved in
the original working checkout. Do not infer those newer behaviors are qualified in this candidate.
Private saved-company Goal prototypes/additions likewise remain local and unpromoted.

See the [current consolidation report](../docs/reports/pilot-understand-ask-consolidation-20261109.md)
for the behavior mappings, executed native/browser checks, source setup boundary and remaining
actual-company, model-enabled team Ask and deployment gates.
