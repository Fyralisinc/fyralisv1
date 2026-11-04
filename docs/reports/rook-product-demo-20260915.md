# Rook company workspace — 2026-09-15

The user rejected the small recorded-answer tour as the main demo. The replacement is a local company workspace backed by the completed Rook database, on `codex/rook-guided-demo`, based on local main `5d47259c`.

## Delivered

Company overview, project/system and people directories, per-object State questions, source citations, grounded connections, revision history, date-selected snapshots, source library, current learned findings, open inquiries and explicitly submitted live questions. The previous Harbor recorded tour remains secondary and labeled end-of-period. All displayed understanding comes from persisted records; no authored conclusions substitute for missing State.

Latest public projection: 51 entities, 27 people including customers, 106 State entries, 235 accessible sources and five synthesized findings. The fixture describes 25 employees; the people count must not be described as employee headcount. Three restricted source records are omitted.

## Verification

- 14 local tests passed: actual database projections, five historical dates, supporting-source availability, revision reconstruction, restricted-data refusal, route restrictions and question deduplication.
- JavaScript syntax and HTTP routes pass. Latest and July 15 snapshots and Anchor's 13-version history were fetched through the running server.
- One fresh question submitted through the live HTTP endpoint completed in 27.05 seconds: why Anchor restart acceptance alone did not authorize Juniper enablement. The answer correctly distinguished recovery, replay manifest/hot-key disclosure, rollback and scope, identifying Noah, Tomas, Grace and Morgan with three source citations. Reviewed against the returned source text.
- One model call: 52,263 input tokens, zero cached input, 1,008 output tokens (including 770 reasoning tokens). Zero repairs and zero follow-up Search calls. This qualifies the live answer endpoint, not Search-dependent discovery.
- All 83 tables of the protected original database remain fingerprint-identical to the prior QA receipt.

Evidence: `artifacts/rook-product-demo-20260915/`, including HTTP verification, tests, snapshots, history, live request/result and original database fingerprint. Prior UI archived as `previous-guided-demo.tar.gz`.

## Boundaries

The dataset is synthetic. This is local software, not a hosted deployment. Browser interactions and visual layout have not been browser-tested in this turn; preview opened for user inspection. Dates use recorded-at knowledge cutoffs and actual State versions. Navigation uses current identity labels; historical identity and inquiry lifecycle reconstruction are not claimed. Inquiries appear only in the latest view and may be stale. Live questions always query latest company memory, explicitly labeled. Existing QA omissions and stale State remain visible; this presentation does not repair semantic coverage.

## Lifecycle

Added read-only Company projection and integration tests; replaced the answer-carousel primary UI with company navigation. Modified the existing demo server and README; retained recorded tour and existing question service. Removed the old primary layout/styles from active use, preserving their archive and receipts. No core runtime, prompt, schema, migration, configuration selector or dependency changed. Company browsing is read-only; live QA writes journals only on the dedicated session clone. No second ingestion or Learning architecture, compatibility flag or fake correction controller introduced.

Updated journey and decisions for the product direction. No new TODO was needed: no additional subsystem was agreed for deferral. Existing learnings edits are preserved; no new reusable core-engineering lesson requires another entry.
