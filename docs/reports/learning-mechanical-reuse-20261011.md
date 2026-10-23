# Learning: preserve evidence and remove repeated mechanical work

Current runtime is **v46/prompt58**, with132 migrations through forward087. Keep the continuous
conversation, existing Search breadth/depth, full records, publication policy and shared budgets.
Implement the authorized paging and coverage fixes. Profiling identifies and removes a third
mechanical expense: broad company retrieval used only to obtain Goal authorization cutoffs.
No new model call, original company migration or paused Alpen continuation occurs.

## Requirements and implementation

History paging must return the same authorized records, order, page-size behavior and cursors.
It now stops visibility evaluation after six visible records plus one continuation record.
Invisible records do not consume the page or establish completion. Snapshot/principal checks,
support-closure authorization, complete statements and size-based page reduction remain.
The SQL still fetches remaining candidate rows; this change bounds repeated visibility evaluation,
not every database scan or every authorization operation.

Complete evidence already delivered by Search must count toward coverage. The host uses the
existing authoritative `read_source_page` producer, then records a page only if every complete
evidence object equals material already delivered in this question under the same snapshot.
It advances through matched pages and stops at the first missing/changed page. Existing
`source_read_pages`, durable journals, progress rendering and replay checks carry the receipt;
no new schema field or model completeness claim is introduced. Source-only material still
does not grant observed-State support or owner authority.

Goal checks must validate current versions, access and feedback dependencies. Previously
`GoalLearningReader._snapshot` called broad Answer bootstrap and discarded everything except
its snapshot. It now calls a concrete `PostgresRetrieval.freeze_snapshot` API using the same
freezer, clock, tenant/principal digest, backend pinning and retrieval-version validation.
No company records are acquired or issued by this API. Every existing Goal/access/dependency
check still runs; no authorization cache or skipped check is introduced.

## What the measurements establish

The [old/new read-only Alpen comparison](artifacts/learning-mechanical-reuse-20261011/alpen-history-proof.json)
reconstructs59 Strata records over10 pages from the actual failed evaluation database. All full
record bodies, ordering, page boundaries and cursors match byte-for-byte after canonical JSON
serialization. Their shared hash is
`6c6935f9100eac82460d87c48f6f361ba958b430513774f5c3feaa20ce63988e`.
All database sessions enforce read-only operation; provider access is forbidden.

| Measure on those ten pages | Original | Paging fix only | Paging plus snapshot-only Goal capture |
| --- | ---: | ---: | ---: |
| Records / pages |59 /10 |59 /10 |59 /10 |
| Visibility evaluations, including anchors and hydration |391 |139 |139 |
| Measured seconds |117.93 |119.21 |77.65 |

Paging alone reduces repeated work but does not demonstrate a speed gain. The
[two-page profile](artifacts/learning-mechanical-reuse-20261011/alpen-history-profile.json)
attributes approximately99% of the sample's time to seed/Goal validation. Removing its discarded
bootstrap produces the [final measured slice](artifacts/learning-mechanical-reuse-20261011/alpen-history-final.json),
about34% faster than the recorded original, with the same full-page hash. These are sequential
measurements under changing cache/load conditions, not a repeated latency experiment or a
whole Learning-pass speed claim. Most remaining time is still in Goal validation.

The [coverage receipt replay](artifacts/learning-mechanical-reuse-20261011/source-coverage-proof.json)
uses the original three-record Bridge E2E source and saved third-question context. Its observed
pending read changes1→0 while State/Search material and the explanation marker remain unchanged.
It performs no database or model access. This is a fixed-receipt proof; it does not resume or
complete the failed live investigation.

## Successful boundaries, rather than rejection alone

The final [68-case gate](artifacts/learning-mechanical-reuse-20261011/final-02.xml), with
[log](artifacts/learning-mechanical-reuse-20261011/final-02.log), passes:

- Real PostgreSQL history reconstruction, bounded visibility evaluations, interleaved invisible
  records, frozen membership/cutoffs, exact cursor rules, complete large source records and
  revocation controls.
- Actual native provider callbacks, MCP SDK schemas and HTTP delivery: a mistaken unavailable
  exact source receives actionable feedback, corrected Search succeeds, and a supported learned
  belief publishes. Complete three-record delivery needs no duplicate source tool call. Partial
  25-record delivery returns pending cursors, completes explicit continuation and publishes after
  refreshed explanation. A changed body under the same handle cannot receive coverage credit.
- Search-derived receipts survive durable budget pause and fresh-process resumption. Existing
  history/source pause, explanation freshness, acknowledged publication recovery and zero-model
  completed replay remain successful. Unknown transport interruptions retain their no-restart rule.
- Snapshot capture matches bootstrap cutoffs under a fixed clock without candidate acquisition;
  tenant mismatch is refused, newer captures advance membership, principal scope changes alter
  its digest, and optional-backend omission remains identical.
- Composed Goal/Learning publication and historical replay preserve authority. Revised/revoked
  Goals, inaccessible feedback dependencies and changed Goal context still prevent unauthorized
  publication or budget resumption.
- Clean/replay migration gate includes132 migrations. Seven selectors retain historicalv45
  while admitting currentv46. No original Alpen/evaluation database receives forward087.

Owned Ruff, typing on the three changed runtime modules with `--follow-imports=silent`, and
public contracts pass. The public snapshot's shape is unchanged. No whole-repository typing,
test-suite, deployed worker or production success is claimed.

Preserve first-attempt logs. Core01's two failures compare an entire native saved conversation
with the older standalone batch transport; that transport does not carry native explanation
bookkeeping. The corrected gate asserts the source/coverage/Search fields it actually carries
and separately proves native persistence/resumption. Snapshot01's two failures compare different
transaction timestamps; use a fixed clock for exact snapshot parity. The first read-only benchmark
opened a transaction while checking `SHOW`, preventing retrieval's isolation setup; rollback that
probe before returning the still-read-only connection. None required a weaker runtime check.

## Requirement, paths, proof and remaining gaps

| Requirement | Producers/consumers inspected | Executed proof / remaining boundary |
| --- | --- | --- |
| Same history with less repeat work | `_read_history_page`, support visibility, trajectory hydration, native callback/MCP, continuation receipts | Real59-record exact before/after hash;391→139 checks; hidden-record and native continuation gates. Remaining SQL candidates are still fetched. |
| Coverage follows complete actual delivery | Native `search_question`, authoritative retrieval pages, existing context/batch fields, material progress, provider/host preflight, explanation journal, source authorization | Actual complete/partial/fault/correction/publication/pause/replay tests; original three-record receipt replay. Auto-verification adds backend page probes when a packet remains partial. |
| Goal validation avoids discarded retrieval | Goal reader load/authorize/completed paths, Retrieval freezer, backend/version pinning, app composition | Exact fixed-clock snapshot parity and composed Goal authority/replay gates; measured same-page slice117.9→77.7s. Broader workload latency and independent live-model cost remain unproved. |
| Preserve history, budgets and human pauses | Forward087, manifest, seven version selectors, delivery/recovery/worker contracts |132 migrations; native depth/budget/recovery gate; closed four-call ledger remains unchanged. No source/canonical worker or model allowance is resumed. |

Added: one snapshot-only read API, focused tests and proof artifacts, forward087 allowlist.
Modified: history paging, Search receipt reuse, Goal snapshot acquisition, seven historical
selectors, migration manifest/count, current/journey, material decision/lesson and runbook.
Removed: repeated tail visibility evaluation, duplicate-delivery requirement for verified matching
pages, and discarded company acquisition in Goal snapshot capture.
Preserved: full history/source APIs, exact records, scopes, Goal/dependency checks, model prompts,
Search widening/depth, budgets, historical receipts/migrations and failed-run bundles.
No new table, persistent field, configuration, background work, flag or dual runtime is introduced.

This is provider-free mechanics and one actual-data read-only measurement. It does not establish
lower whole-pass tokens, better model synthesis, full335-batch Learning operation or production
readiness. More precise retrieval remains a separate unimplemented experiment. Future live
qualification needs a new explicit bounded allowance; the original ledger stays closed. TODO
receives no status change because no cleanup or completion deferral is agreed. All original
company/source data and human pauses remain preserved.
