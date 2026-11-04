# Frontend live-model qualification

Date: 2026-09-18
Branch: `codex/frontend-full-ux`
Core candidate: `2981f83d`
Model: `gpt-5.6-sol`, medium reasoning

## Verdict

The bounded live qualification passed after repairing one frontend transport defect found by the
first real browser submission. The final path exercised synthetic source normalization, automatic
identity discovery, live semantic assimilation, Object-local State, inferred Goal admission,
PostgreSQL persistence, Retrieval/Search, cited answer release, the cookie/CSRF browser host, Vite's
proxy, React interaction and visible grounded output. This is the first receipt for that complete
local source-to-frontend live-model slice on this branch.

The result is semantically strong for the frozen one-source case. The model created only Rook
Systems and Project Atlas, attached the Goal to the organization, grounded it in the project and
source, and preserved four independent facts:

1. September 30 is the declared company launch target.
2. Sales has a separate, unrenegotiated September 30 customer promise.
3. Engineering forecasts October 15 because checkpoint fencing failed; the repeat drill is October
   2 and has no passing result yet.
4. Legal approval is complete but does not waive rollback readiness; neither launch nor an exception
   is approved.

The source-phase question deliberately withheld the original Evidence from initial context. The
model requested Search, recovered the source, cited it, answered correctly and replayed without a
new call. An injected crash after the committed semantic result recovered with zero extra model
calls. The frontend question independently requested Search and rendered a correct four-segment
answer. Every factual segment cited the source, and manual comparison found no unsupported material
claim or collapsed distinction.

## Defect found and repaired

The first browser Ask returned `403 csrf_required` before model execution. The shared request helper
constructed Accept and CSRF headers and then spread `RequestInit` afterward. Any JSON mutation's
`Content-Type` header therefore replaced the entire merged header set. This affected Ask, Decision
commit, Scenario transition and Delegation transition requests through the real browser host.

The request helper now builds a `Headers` object from caller headers, adds Accept and the session
CSRF value, and then passes that merged object after spreading other request options. A regression
proves a logged-in JSON Ask preserves `Content-Type`, includes `X-Fyralis-CSRF`, and retains
same-origin credentials. The repaired browser request returned HTTP 200 and consumed the first
frontend model tokens; the failed request consumed zero.

## Usage and timing

| Phase | Calls | Input | Cached input | Output | Reasoning output | Model time |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Source → identity → State/Goal → forced-Search answer | 3 | 92,217 | 43,136 | 3,572 | 1,995 | 81.03 s |
| React Ask → forced Search → released answer | 2 | 26,558 | 0 | 1,194 | 595 | 31.18 s |
| **Total** | **5** | **118,775** | **43,136** | **4,766** | **2,590** | **112.21 s** |

The source campaign allowance was 8 calls / 320,000 reported input tokens. The frontend allowance
was 3 calls / 160,000 reported input tokens. Neither threshold was approached.

## Verification

- source mechanical gate: passed; 2 Objects, 4 State versions, 1 Goal version;
- source and frontend questions: each used one real Search round and one answer round;
- Evidence citation and selected-Goal association: passed;
- crash recovery and exact replay: passed;
- real browser rendering and sign-out: passed with zero console warnings or errors;
- frontend suite: 24 passed; strict TypeScript, formatting and production build passed;
- product backend suite: 10 passed.

The preserved database is `fyralis_goal_source_1d9c134fd0a1`. Its custom-format dump SHA-256 is
`961841e0237bf50bca954106750f52e9d5ff9ef5d715cb8970913a7270b82e86`. Exact prompts,
schemas, responses, event telemetry, HTTP request/response, usage reports, runtime source and proof
manifest are under `artifacts/frontend-live-model-20260918-01/` and
`artifacts/frontend-live-model-browser-20260918-01/`.

## Lifecycle and boundary

Added: two immutable live receipt bundles, a database dump, this report and a focused client
regression. Modified: the frontend request helper. Superseded: header merge order that discarded
CSRF on JSON requests. Retired or deleted: none. Preserved: the database, failures, historical
receipts, migrations, core authority and unrelated working-tree artifacts. No compatibility path,
feature flag, schema, worker or new product/core abstraction was introduced.

This establishes one representative live-model source-to-frontend flow, current Retrieval/Search
dependence, semantic quality for the frozen Atlas facts and browser delivery. It does not establish
repeatability across a broad or sealed corpus, live third-party connector freshness, multi-user
production load, external TLS/deployment, or continuous operation.
