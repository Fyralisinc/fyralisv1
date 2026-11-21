# Fast saved reads — 2026-11-04

Requirement: an overloaded founder can start working promptly in Home, Goals, expanded Goal and saved
Ask without losing exact requests, private writing, evidence or current access checks. Implementation
and the connected saved-data journey are verified in the current local preview at5192.

## Result

Fresh client query caches, existing Alpen database, ordinary warm database/OS caches. These are local
observations, not statistical latency guarantees or production qualification.

| Surface | Fresh view LCP | Read detail |
|---|---:|---|
| Home |1.268s|Personal read1.090s; prior observed view14.220s|
| Company goals |0.396s|Authorized index0.220s; complete saved-card hydration2.550s|
| Direct expanded Goal |0.960s|Own brief read0.783s; no full catalog fetch|
| Explicit saved Ask link |0.648s|Completed receipt0.460s; no Home read or extra reveal action|

Matched native card profiling:6.383s →3.020s, with exactly1,898 SQL calls in both runs. Eight saved
assessment reads now overlap with at most four workers. Database work and authority checks were not
removed. Native personal read6.738s →1.080s by serving the already-implemented candidate filter.
Native selected Goal0.704s and saved Ask0.428s were already fast; the old8.348s saved-Ask document LCP
was the detour through Home, not slow synthesis.

## Requirement → affected paths → fixes

- **L1, current Home wiring:** the previous preview used an older frozen service, so the canonical
  personal candidate filter was not running.5192 now reads personal/cards/Ask through a versioned,
  schema-matched read service on5193. Current source has the personal fix already; no second semantic
  implementation was added. Original5176 remains untouched for original sources, metadata and writes.
- **L2, saved-card read dependency:** `ProductGoalService.company_projection` now overlaps independent
  `_gaps.get` reads with a four-worker executor, retaining one page snapshot, native per-item fresh
  authorization, original ordering and fail-closed admission. Active Goals only; same review, graph,
  decision, source, state and cursor composition afterward. No authorization/prose cache or SQL skip.
- **L3, direct Goal dependency:** `App.tsx` no longer mounts a full company catalog read merely because
  a Goal is open. Its own authorized Focus supplies the Goal and related Goals. Previously admitted
  cache remains a version-checked loading fallback. Catalog, explicit company-context and Updates
  consumers retain their existing reads.
- **L4, explicit saved-answer entry:** an ordinary saved Ask URL opens its completed answer directly
  and suppresses the unrelated Home read. New private writing, explicit navigation and operational
  Work receipt recovery retain their place and deliberate reveal path. Sources, original question,
  issued scope, draft keys and native recovery ID stay unchanged. Errors can return to Home.

Product rules: `rule/smallest-intervention`, `rule/preserve-mental-model`,
`rule/preserve-user-input`, `rule/keyboard-complete-flow`. Impeccable’s stable state/reading guidance
and interaction-first UX Audit checks guided the rendered verification; this is not an exhaustive
UX Audit certification.

Skill-required fresh pruning: drafted4, kept4, generic0, duplicate0. Reviewer correctly distinguished
saved-Ask navigation from inference latency, card hydration from catalog LCP, and local release from
production. Its then-pending direct native consumer check subsequently passed.

## Affected wiring and preservation

Current native consumers of company projection: product cards/home/full projection HTTP reads,
company-wide saved change presentation and the demo Goal reader. All are read boundaries; none is an
ambient publication/write transaction. Each worker uses the existing native connection/authorization
path. No schemas, migrations, provider settings, budgets, canonical publication or worker paths changed.

The saved database does not match the full current checkout’s migration closure. Its guard rejected
that startup; no migration was applied. The preserved matching runtime passes the guard. The owned
read release applies exactly the canonical personal/card read methods to that matching runtime in
its own process. Delivered method ASTs match current source; the manifest binds their hashes and
records the formatting-only source difference. Five actual saved payloads match after excluding only
new retrieval snapshot issuance scope/time, including inside decoded cursors; every cutoff, filter,
continuation position, source, status, request and content is retained. Session actor, operation and
owner-option metadata match the original service, excluding the secret CSRF value.

5192 remains the current review URL. Its owned proxy was replaced without reloading open user pages;
sessions were warmed before accepting requests, and the actor/draft provider keys did not change.
Directory/Focus/source/metadata reads retain original5176; personal/cards/saved Ask use5193. All
commands still return405 before dispatch. The new service independently uses read-only PostgreSQL
connections and a forbidden model. Its authenticated native Ask boundary cannot resume pending work.
An actual unfinished receipt’s status and update timestamp remained unchanged after the rejected read.
The ordinary completed receipt/source success path was exercised separately.

Owner of the versioned release: local saved-data preview. Retire it when this preview is retired or
replaced by a schema-matched full current runtime passing these read/access gates. There is no
automatic fallback to an older authorization path and no production migration authorization here.
The current source retains one catalog read implementation; the frozen service stays only for its
existing consumers and authority. Original tabs63/67/71/74/79/105/106/110 were not reloaded or closed.
No branch merge/publication was performed. This checkout has no consolidation-check target; the
selected method/consumer/assertion inventory, native gates and actual payload comparison provide
bounded equivalent preservation evidence, not a general consolidation claim.

## Executed proof

Artifacts: [first-read-latency-20261103](artifacts/first-read-latency-20261103/).

- Failing bounded-read regression before implementation; final regression proves maximum4 overlap,
  exact order, closed-Goal exclusion, fresh restored reads and denied-read rejection. Native gate run
  passes14 checks including Goal/index/pagination/source withdrawal/restoration, personal inputs,
  delegation/counterpart and the component regression. Direct demo Goal consumer passes separately.
- Frontend scope:27 distinct targeted checks across FirstRead, AnswerContinuity, AskWorkRecovery,
  AskConversationContext, GoalLoadingTitle and FounderFindings. The initial two title-source failures
  retain every matched/mismatched title and writing assertion: they now explicitly seed the admitted
  cache. A separate uncached gate proves the removed dependency. Direct saved entry, new private
  thought protection, deliberate navigation, Home return and no new Ask POST are asserted.
- `build-verified.log`: TypeScript/Vite build; existing bundle-size advisory remains. New backend test
  formats/lints clean; scoped comparison adds0 diagnostics to the preexisting10 in the dirty product
  module. No broad cleanup of independent work was performed.
- Actual current5192 Home → catalog → funding Goal → native check → original source search → Ask
  draft → source/query return. Saved answer → follow-up draft → Home → answer return preserves the
  exact writing and company scope; its citation opens the original through the preserved source path.
  Phone catalog search → Goal → Ask draft → filtered catalog → same Goal preserves writing and focus.
- Four independent fresh-document measurements above; five selected axe scans have0 violations and
  recorded consoles have0 errors/warnings. Phone has no horizontal overflow; footer ends at844px in
  the390×844 viewport. Sampled interaction48ms; adapter cumulative CLS≤0.050 in selected journeys.
  CLS session-window/field metrics were not measured. Normal viewport restored.
- `http-summary.json` separates ordinary successful reads from deliberate405 command and422 pending
  receipt probes. No unexpected authenticated4xx or5xx; no forwarded command. Read-only source DB,
  no company copies or inference. Synthetic test databases were retired by exact OID/client/absence
  checks; final catalog contains0 such databases.

`source-before.json`, `tracked-before.patch`, `before/`, the implementation-only diff and preservation
summary retain the dirty-checkout boundary. Failed setup/correction notes and failing logs remain;
no earlier assertion or implementation was silently restored away.

## Limits and records

This fixes the served saved-read journey. New question generation was neither invoked nor benchmarked;
provider response time, high-concurrency throughput, every Goal/data shape, physical soft keyboards
and production operation remain separate qualifications. No company/model command, pause resumption,
allowance increase or schema change occurred. The original frozen host still has its older reads for
clients addressing it directly; use the current5192 entry for the verified fast preview.

Current/journey, decisions and learnings are updated meaningfully. No new TODO postponement agreement.
Owned diagnostic tabs and the test-only bytecode cache are retired (the cache was moved recoverably to Trash); compact proof, the schema-bound
cache needed by the active read service, and the current review host remain. Audit instrumentation is
removed from the retained review bundle. No separate navigation/control surface was added.
