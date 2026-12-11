# SAP B1 expansion consolidation — 10 December 2026

The owner requested merging `feat/sap-b1-resource-expansion` into
`codex/fyralisv1-consolidated`, preserving existing functionality and running the
relevant checks. The clean target at `6bc41f7aaa8ce6d2bd538bca38353952426de4d4`
fast-forwarded to `8eb814d96a26bbdc7f286c934a2308d0d330f868` without conflicts.
There were no independent target commits or dirty changes to reconcile.

## Preservation review

The incoming revision was reviewed against the actual target before integration.
The review covered SAP acquisition/configuration, transport and child-query permits,
raw decoding/replay, canonical adaptation, resource/generation authority, grounding,
coverage, cutover/rollback, gateway registration and helper packaging. The
[implementation matrix](sap-b1-resource-expansion-20261210.md) identifies the retained
implementation and executed original proof for each requested family and field.

| Existing guarantee | Retained implementation and check |
| --- | --- |
| Historical database/DI V1/V2 formats | Original alternate config, V1/V2 extraction codecs, V2 schema manifest and DI Python readers are byte-identical to the target baseline; V2 still admits only its four original resources. Historical supervisor/factory and native pipeline regressions are selected. |
| Service Layer session and paging controls | Original TLS, cookie scope, login/read/logout, same-root continuations, ordering and byte/page bounds remain; existing transport/normalization tests and new composite-key/attachment tests are selected. |
| One canonical ingestion and custody owner | Existing reserved-read, capture/cursor, replay, canonical, grounding and authorized-read owners remain. All-family native tests include correction, replay without refetch, tenant/issuance/pause controls and supported cutover/rollback. |
| Current-source and maintained-State authority | Historical migrations and current-head predicates are untouched. Existing State refresh, recovery, joint identity/State and CEO channel consumers are selected. |
| Independent regression witnesses | No existing test or runtime file was deleted. Only one pre-existing test file changed: its 19 existing test functions remain; 18 bodies are AST-identical and the helper packaging inventory assertion is extended for new source files. The preservation manifest is unchanged; no witness fingerprints were refreshed. |
| Native helper bounds | V1/V2 defaults and entry modes remain; expanded budgets apply only to explicit V3. C# helper sources are identical to the accepted incoming implementation and its retained compiled V2/V3 proof. |

No migration, dependency change, source activation, grants, writeback, model call,
human-paused run, current company database or production service is introduced or
altered by this merge. Historical formats and evidence remain supported. Nothing
is retired, silently replaced or left behind as a temporary compatibility writer.

## Corrections found by merged-checkout checks

Checking all 30 changed runtime modules found four mypy errors omitted by the earlier
subset checks: dynamic key-tuple narrowing and the two concrete return types from the
shared authenticated-read helper. Explicit `typing.cast` calls now express types
already established by exact native-key validation and closed decoder callbacks.
AST comparison after erasing these identity calls confirms the three runtime function
bodies retain the incoming expressions. No validation, I/O, authority, budget,
failure or cleanup behavior changed. The formatter also found two incoming layout
issues in partner admission and the new page-bound test; both are corrected.

These corrections are isolated on `fix/sap-b1-consolidation-checks-20261210` for the
final fast-forward into the requested target. No prior commit is rewritten.

## Consolidation checks

`make consolidation-check` passes: active paths and original named implementation,
test-body and fixture witnesses remain present. `make test-consolidation-behaviors`
passes all 253 cases in 1,044.32 seconds. These include the existing native staging,
acquisition, routing, reference, authority, recovery and witness-mutation controls.

## SAP checks

The actual candidate checkout and matching Python 3.12 environment are used, with
candidate source/plugin paths and a private, Unix-socket-only PostgreSQL 17 test
cluster. Per-test databases are independently created/migrated and removed by their
OID/client-checked fixture owner. There are no missing-PostgreSQL skips.

| Check | Result |
| --- | --- |
| Native expanded/historical ingestion, gateway, cutover, grounding and linked attachments | 56 passed |
| Post-correction Service Layer, resource keys, attachments and partner admission | 133 passed |
| Expanded/historical component, supervised database, metadata, fault/recovery, replay and configured runtime | 609 passed |
| Existing State refresh, coverage authorization, joint identity/State and CEO channel consumers | 19 passed |

Exact selections and compact JUnit totals are retained in
[the check inventory](sap-b1-expansion-merge-20261210/checks.json) and
[the SAP totals](sap-b1-expansion-merge-20261210/sap-check-totals.json). All four
executed SAP test selections completed with zero failures/errors/skips. Their case
counts overlap and are not added into a distinct-behavior total.
The first State-consumer collection attempt lacked optional `boto3` in one test
environment and did not execute tests. Its corrected run uses the existing Python
3.12 ingestion environment, which already has the declared optional dependencies;
no dependency or lockfile change was required.

## Static and installed-package checks

Ruff lint and formatting pass for all 47 incoming Python files. Mypy passes for all
30 changed runtime modules, using an isolated cache. A fresh root wheel builds;
all 1,018 core Python/JSON files match the corrected candidate byte-for-byte. The
extracted package admits 136 native profile combinations and all 597 imported
runtime modules originate outside the checkout, without optional vendor imports.

The previous pinned-SDK compiled helper results are retained against unchanged C#
helper/manifests and explicit DI implementation. They are prior proof, not a new
compiled-helper run during consolidation. Live SAP, actual SQL Server/HANA, Windows
SDK/company, production, capacity and held CI/performance qualification remain
unexecuted. No broader performance or production claim follows from these checks.

## Lifecycle and Git closeout

The private test cluster catalog was checked after all consumers exited: only
`postgres`, `template0` and `template1` remain, with no other client backends.
The exact owned PostgreSQL 17 server was smart-stopped; its pre-existing initialized
system-only files are retained under the repository's no-cluster-file-deletion
rule. No company or test database remains. Twelve generated preservation fixtures
were moved out of the checkout and retained as local proof. Disposable wheel,
installed-source and mypy-cache outputs are removed after compact receipts.
[Cleanup receipt](sap-b1-expansion-merge-20261210/cleanup.json).

The final checked corrections and this record are committed on the short-lived fix
branch and fast-forwarded into `codex/fyralisv1-consolidated`; the commit containing
this report is the corrective revision. The source feature branch remains intact.
No history rewrite, push or PR is performed. No owner action is required.

`docs/learnings/journey.md` records the completed integration and
`docs/learnings/learnings.md` records the static-check coverage lesson. No new
architectural decision or agreed deferral occurred, so `decisions.md` and `todo.md`
need no further edits beyond their incoming implementation records. The existing
live/engine/SDK/production qualification limits remain explicit.
