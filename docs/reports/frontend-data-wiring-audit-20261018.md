# Frontend data wiring audit — 2026-10-18

## Result

Partially connected. All five existing source families reach the real product Evidence endpoint,
and the real personal agenda, goal brief, company catalog, State context and saved-attention Ask
return data. The current React components consume the captured native payloads successfully.

The redesigned preview remains a synthetic application entry. The real preview serves an older
frontend and frozen Python runtime. A source-cache invalidation omission remains in current code,
real coverage is sparse, current source intake/assessment maintenance is inactive, and several
implemented feature paths have no records in this Alpen dataset. A connected endpoint does not
establish complete, current company understanding.

This audit changes only documentation and diagnostic artifacts. No application, serving process,
configuration, schema, migration, budget or company record was changed.

## What was actually checked

- Traced production entry → React hooks/selectors → native client → browser session/API routing →
  product projections → Evidence/Objects/State/Goals and their maintenance producers.
- Inspected the separate synthetic entry and fetch/event interception; production fixture mode
  requires `import.meta.env.DEV` and an explicit `?fixture` query.
- Queried the active Alpen database using `default_transaction_read_only=on`, then authenticated
  against the existing5176 host without retaining credentials/cookies/CSRF in artifacts.
- Executed25 initial HTTP requests: sessions, events, two20-goal catalog pages, personal Home,
  company coverage/context, waiting/scenarios/delegations, three assessed-goal briefs/outcomes,
  five source-family samples, empty search and exact serving assets. All returned200/201.
- Resolved all41 unique source references in personal Home and the three public Focus responses.
  Every reference returned200 with nonempty content. Separately matched body hashes and original
  locators against database records for one sample from each of the five source families.
- Real browser: fresh protected session → Simanta Home → insurance Goal → cited original meeting
  passage → Home. Current production client/selectors consumed the captured native data; current
  production React statically rendered Home and all three assessed Goal briefs.
- Executed18 scoped native checks for saved read authorization/revoke/restore, personal projection,
  paging/context, invalidation, execution coverage, operation policy and Ask read modes. Exit0;
  no failures/skips. No paid provider was used.
- Reproduced source invalidation with the current hook callback and a real TanStack QueryClient.
  Profiled the exact selected-context operation on the same database/principal/owner scope in
  current and frozen code, with a15-second diagnostic limit and model execution prohibited.

Evidence: `artifacts/frontend-data-wiring-audit-20261018-01/`. These are bounded source/read proofs,
not a test of every Evidence record, external provider freshness, all writes or semantic quality.

## Source families

| Source | Stored Evidence | Actual authorized readback | Freshness limit (source dates in UTC) |
| --- | ---: | --- | --- |
| Slack | 17,454 | Same stored content/hash and locator | Latest source date September18 |
| Notion | 2,035 | Same stored content/hash and locator | Latest source date September18 |
| Jira | 2,855 | Same stored content/hash and locator | Latest source date September18 |
| Fireflies | 3,753 | Same stored content/hash and locator; browser also opened a cited meeting passage | Latest source date September18 |
| Web, two source instances | 254 | Same stored content/hash and locator for one web sample | Latest source dates September20 |
| Total | 26,351 | Five family samples plus all41 displayed source references | Imported snapshot; no freshness claim beyond those dates |

Backend source adapters and canonical import paths exist under `connectors/`,
`app/company_sources.py`, `source_trial.py` and `source_trial_jira.py`. The real database also has
1,341 document revisions. This is one semantic company store with authorized Evidence reads;
individual external applications are not queried directly by the frontend.

## Findings and smallest remedies

### F1 — The visual overhaul and real data are serving different releases — high

Requirement: the interface being reviewed must exercise the intended real backend and data.

`web/src/preview/main.tsx:15` replaces `window.fetch` with the fictional adapter and installs a
synthetic EventSource. Its port5187 build cannot reach Alpen by design. At audit time neither5187
nor isolated5188 had a listening process; previously loaded browser tabs still existed. Real5176
was listening and served `index-5ha4Ib43.js` / `index-BB9nMT_O.css`, which differ from the latest
production assets. The Python host is the preserved repair `runtime-v2`;235 compared Python files
match current files and23 differ, including product reads, saved replies, admission and State reads.

Consequence: a successful interaction in the new visual preview does not qualify the real product;
recent fixes and visual changes are not all present on the connected Alpen page.

Smallest remedy: prepare one matched current frontend/backend release with a recorded source and
asset manifest; qualify it against the existing read-only data, then publish that exact closure.
Keep the deliberate synthetic entry as a clearly separate testing tool. Do not activate workers or
reuse spending allowances as part of a release update.

Proof: `inventory.json`, exact asset hashes, `http-summary.json`, `render-native.json` and real browser
DOM receipts. No release was published during this audit.

### F2 — Real expanded context still uses a slow implementation already replaced in code — high

Requirement: expanding saved company context must complete without leaving a founder waiting.

An actual `/goals/{insurance}/context?limit=2` request to5176 timed out at45 seconds. Context requests
in `web/src/api/client.ts:297` have no deadline/AbortSignal, and `useStateContext` does not pass query
cancellation to that client call. There is also no request-level application deadline around the
multi-query State/history operation; a30-second SQL statement limit does not bound its total time.

Matched read-only profiles localized the release mismatch:

| Closure | Same two-object context operation | SQL calls | Dominant behavior |
| --- | --- | ---: | --- |
| Frozen serving code | Stopped at15.08s diagnostic budget, incomplete | 756 before interruption | Repeatedly authorizes overlapping historical entry sets |
| Current checkout | Completed6.32s, zero model calls | 105 total | Authorizes the union of shared historical entries once per native read |

The batching repair already exists in `semantic_loop/object_states.py:1983`. It is absent from the
frozen host. No new optimization was implemented here. Current6.32s remains a single substantial
read sample, not a latency target or measured percentile.

Smallest remedy: publish the existing corrected implementation in the matched release, prove the
actual endpoint completes with the same result/access boundaries, and propagate cancellation plus
an explicit bounded retry/error state for context reads. Then optimize only the remaining measured
cost if needed. Preserve authorization on every native read.

Proof: failed `selected-probes.log`; `context-profile-*` and `context-frozen-profile-*`. SIGALRM
interrupting the frozen read caused connection rollback warnings; the read-only process exited and
no profile connection remained. These are diagnostic interruption receipts, not a write failure.

### F3 — Source reads are omitted from product change invalidation — medium

Requirement: an open source drawer must reconcile relevant publication/access changes.

`useEvidence` caches under `["evidence", id]`. `productReadKeys` in
`web/src/app/useProductData.ts:73` omits `evidence`; `useProductEvents` invalidates only that list.
The real QueryClient reproduction emits an invalidate event: Focus becomes invalidated, Evidence
remains valid and its previous content remains cached. Logout correctly clears Evidence.
Native document-entitlement changes do feed the change token through `goal_gap_changes` triggers;
the missing consumer is the client cache invalidation, not the Evidence authorization reader.

Consequence: a continuously open source can retain previously authorized content until another fetch
occurs, including after access changes. Backend reauthorization tests pass when a new read occurs;
they do not close this cache gap. This audit did not revoke a real company's access.

Smallest remedy: include source reads in the existing invalidation path and prove an active source
read goes from allowed → denied/hidden → restored through a controlled native entitlement change.
Keep logout clearing and failed-read suppression.

Proof: `client-audit.json`, current hook code, native revoke/restore checks and existing document
change triggers. The hook reproduction uses actual QueryClient state, not a mounted browser test.

### F4 — The personal agenda lacks company-wide assessment coverage — high value gap

Requirement: Simanta sees the goals needing him, with supported reasons and useful actions.

The raw database has1,505 active Goal heads; the actual authorized coverage endpoint exposes1,492
readable active Goals. Only3 have saved assessments matching their current Goal versions. There
are5 historical assessment records across those3 Goals. Home and saved-attention Ask agree on one
Simanta intervention, insurance. The current source still depends on canonical involvement and
released shared assessments; it does not infer CEO responsibility in the browser.

Consequence: successful wiring exposes only the understanding actually saved. It cannot establish
that no other company work needs Simanta. Existing source/assessment quality omissions remain; this
audit performed no new model assessment and no historical relationship patch.

Smallest remedy: qualify the existing shared assessment and core identity/Goal lifecycle on the
intended company Goal set, then run the existing maintenance flow within separately authorized
operational/spending limits. Use Learning's existing consolidation capability where qualification
requires it. Do not treat all1,505 raw active records as validated executive priorities.

Proof: authorized `coverage.json`, `personal.json`, `saved-attention-ask.json`, source references and
current selector/static-rendering proof. The endpoint explicitly says freshness was not certified
by its count. Zero current refreshes are pending; three older raw pending rows do not establish an
active current maintenance campaign.

### F5 — Several implemented surfaces have no real Alpen records or active operation — high value gap

Requirement: blockers, decisions, dependencies, execution and outcomes have populated native meaning.

The existing dataset has zero Goal connections/relations/routes, typed Decisions/authority bindings,
expectations/outcome assessments, child origins, scenarios and delegations. Those APIs and frontend
consumers exist, but empty200 responses prove empty reads rather than functioning company journeys.
Simanta's need is a shared assessment intervention, not an issued authorized Decision request.
The selected insurance/mainnet Goals have no current Next; the audit Goal has an existing completed
Next record. No new recommendation was generated.

The preview session also intentionally permits only Ask; assessment refresh, next resolution/adoption,
Goal creation/revision, clarification, outcome reporting/evaluation and decision/route/delegation
writes are all unavailable under its read-only host policy. Current UI gating reflects that policy.
The maintenance services exist; no maintenance worker was active for this preview at observation.

Smallest remedy: qualify one real native path per capability through its existing producer, saved
record and frontend consumer, then explicitly configure the intended operating policy. Populate
records through supported core processing/authorized commands. Do not hand-author company decisions,
invent evidence or turn on every operation just to fill the screens.

### F6 — Imported sources are not an ongoing source connection — high value gap

Requirement: the founder knows how current the company's understanding is.

This snapshot's latest source dates are September18–20. Document sync checkpoints/attempts are both
zero, and no source intake or assessment worker was active for this database. Export/import adapters
exist, including Fireflies acquisition and offline Slack/Notion/Jira/web paths; this audit did not
contact external providers. The product client/session has no source-connection or per-provider
freshness/coverage endpoint, and the current UI cannot show a consolidated source health view.

Smallest remedy: connect the intended source acquisition/sync path to existing ingestion and shared
maintenance, expose its existing observed freshness/coverage in a small honest product projection,
and qualify one new-source-update → changed saved understanding → frontend invalidation journey.
Source intake/sync activation remains outside this read-only audit.

### F7 — Smaller projection inconsistencies remain — medium/low

- The source response in `product/goals.py:517` exposes kind, body, locator and dates, but no source
  family/title/author fields. The UI labels a Fireflies meeting as “Document”; its recorded body
  contains meeting attribution, but the main source header loses that provenance. Project existing
  source metadata when available rather than asking the frontend to guess it.
- `GoalBrief`'s “Latest related update” consumes `company.state_changes`. Normal company cards use
  `include_state=False`, so this compact branch receives no real State changes. Detailed State is
  separately and correctly wired through `GoalContext` → `useStateContext(goalId, open)` under
  “Sources, history and more detail”; global updates also use the context endpoint. Either reuse
  that authorized context for the compact branch or remove the unused promise. State is reachable.
- Blocked/verification/assessment filters and their counts operate on loaded catalog pages. The UI
  labels that limitation; the native client only sends server search and pin filters. This remains
  a bounded discovery limitation for a large catalog, not a missing entire catalog or false
  company-wide count. No broad filter implementation was added.

## Producer → frontend coverage matrix

| Source/domain | Native producer/read | Client/UI | Current proof and boundary |
| --- | --- | --- | --- |
| External source captures | Connector adapters → canonical Evidence/document import | Unified evidence drawer | Five family samples exact; snapshot only |
| Person/Object identity | Canonical Objects and source bindings | Session actor, personal projection, context labels | Correct existing Simanta actor; broad identity quality untested |
| Original evidence | Authorized Evidence ledger/get | `api.evidence` → `useEvidence` → source drawer | All41 displayed references resolve; invalidation gap F3 |
| Goal catalog | Goal versions → bounded index/cards | `api.company` → `useCompany` → GoalHome | Two20-record pages and empty search; filters partly page-local |
| Goal progress/brief | Shared Gap saved assessment read | `api.focus` → `useFocus` → GoalBrief | Three saved Goal responses render; F4 coverage |
| Personal priority/action | Canonical involvement, shared interventions, optional rank | `personalGoals` → Home selectors/cards | Home/Ask one matching Simanta need; broad relevance incomplete |
| State/context/history/capability | Object-local State/history → bounded context | `api.context` → GoalContext/GoalUpdates | Company context returns8 developments for2 targets; selected serving read F2 |
| Connections/dependencies | Goal graph and connection records | Focus/catalog → GoalConnections | Wired code and native controlled checks; real records absent |
| Next recommendation | Next service/maintenance → saved run | Focus → GoalBrief/adoption | One saved audit Next; no new inference |
| Ongoing execution | Accepted child origin/current State | Focus workstreams/coverage | Native changed-recommendation check passes; no real origins |
| Decision/authority | Authorized requests/bindings and Decision service | Waiting/detail/confirmation | Empty real reads, inspected full API path; real writes intentionally unavailable |
| Human facts/Goal edits | Declaration/revision/clarification Evidence | Native client and existing forms | Inspected wiring; host denies these operations; no real submissions |
| Outcomes | Expectations/observations/outcome worker | Paginated outcome/report UI | Empty real reads; no fresh outcome inference |
| Scenarios/delegations | Governed native services | Comparison/record utilities | Empty real reads; no new transitions |
| Ask | Released Question answers or deterministic saved readers | `api.ask` → result/citations/Goal links | Saved attention200, same Goal, zero model calls; open-ended answer not invoked |
| Changes/freshness | Durable domain token + source/State triggers | EventSource → query invalidation | Actual event read200 and native token tests; source cache omitted |
| Operation policy/session | Fixed actor, browser cookie/CSRF and host policy | `useSession` / capability-gated controls | Actual protected read session and read-only metadata; no multi-user deployment claim |

## Preservation and records

Same serving PID, database OID, stored domain counts, static-file hashes and complete Ask ledger
hashes at closeout. Ask remains3 physical calls spent, with zero added by this audit. No remaining
UUID-named database from the scoped native tests; the unrelated named context test database was
preserved. Both profiling processes exited and no other database connection remained in the final
inventory. No provider/worker run, company write, runtime republish or human-pause change occurred.

Added the audit plan/report, compact HTTP/native/client/rendering/profile/preservation receipts;
updated current context/current journey and appended a dated journey entry. One reusable lesson
records source-cache authority dependencies. No new runtime decision, explicit deferral or completed
operating gap was established, so decisions/TODO are unchanged. Historical failures are preserved.
