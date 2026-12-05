# ERP ingestion core implementation tracker

Date: 2026-11-25. Scope: provider-free implementation of both authoritative architecture
documents. Models, real providers, production deployment and paused work remain outside scope.

## Frozen inputs and coordination

- Branch: `feat/erp-ingestion-core`; clean starting revision:
  `0966cd799ae01b23d0125987ad1ae9dc6ea9993c` (architecture-only commit).
- Runtime implementation base: `e668d7cd5e4fd67dd7f3f260e3f0be0e2af0fe31`.
- Executed Python runtime: CPython 3.12.13 (`uv run python --version`).
- `uv.lock` SHA-256: `a09319669cb5ec7331a35ca940149072129dfabfd106ca887d5585f8da163ba4`.
- `pyproject.toml` SHA-256:
  `18792588e62bf9c59732d1dd00d1dbc59b4f1291b40a13d58274de1c331ba301`.
- Read completely before delegation: `erp-ingestion-core-implementation-plan.md` and
  `erp-ingestion-core-system-architecture.md`; local `AGENTS.md` and Git workflow.
- Repository records read by current position and affected native-ingestion sections, including
  the restoration plan. Their unrelated historical model/product entries were not reread wholesale.

Actual runtime selection is evidenced by the local rollout `session_meta` and `turn_context`,
not inferred from requested spawn arguments:

| Agent | Session ID | Verified model | Verified effort |
|---|---|---|---|
| Orchestrator master | `01a211a0-37c9-7f71-9244-3e60e0cc5866` | `gpt-6.1-sol` | `high` |
| Acquisition/core specialist | `01a211a1-24eb-7f31-a8a4-dba2897024d6` | `gpt-6.1-sol` | `medium` |
| Canonical/proof specialist | `01a211a1-5281-7321-a922-4b3b42fe7d89` | `gpt-6.1-sol` | `medium` |

All three records are under `~/.codex/sessions/2026/11/25/`; their source agent paths match
`/root/orchestrator_master` and its named children. No model substitution occurred.

## One progress tracker

| Phase | Owner | Dependency | Current state |
|---|---|---|---|
| 0: exact inventory, contracts and proof map | master + both specialists | frozen inputs | passed: inventory/map/profile/corpus frozen; no schema/service added |
| 1: smallest cloud core | acquisition specialist | Phase 0 exit gate | passed: bounded HTTP page, native guard/custody/CAS |
| 1: native infrastructure proof | master + acquisition specialist | cloud core | passed: seven actual encrypted PostgreSQL/S3/Kafka cases |
| 2: normalization/canonical completion | canonical specialist | real Phase 1 exit gate | passed on final candidate-v6: current authority, durable budget, SQL058, native normalization/canonical and exact semantic gates |
| 3: outbound edge + encrypted spool | acquisition specialist | real Phase 1 exit gate | passed on actual image158a3e26…df824e/Python3.11.16: credential-inclusive admission, private topology, restart and matching ACK recovery |
| 4: mixed workload/recovery/capacity | master + specialists | Phases 2–3 | passed final qualification-v6: both64-page/512-record profiles, exact28 comparison, all20 mandatory criteria;211 cases, zero failures/errors/skips |
| 5: lifecycle search and handoff | master | all mandatory criteria | proof map, source verification and owned-resource retirement completed; provider-specific handoff remains a separately approved future plan; branch commit reported in final delivery |

**Current result: provider-free ERP core qualified on final candidate-v6.** The final named
`make qualify-erp-core` command exited0;8of8 serial stages and all20 mandatory criteria passed.
Deployment, live-provider, production, sustained reliability and whole-operation optimization
qualification are not claimed. Historical open/failing entries below retain their original scope.

## Agreed capacity profile: erp-core-capacity-v1

The human explicitly selected “Use this profile” on 2026-11-25. Approved provider-free bounds:

| Dimension | Bound |
|---|---|
| Companies | 2 fabricated isolated companies |
| Resources | parties, products, invoices, inventory movements |
| Lanes | separate live and bounded backfill resources/cursors |
| Retained records | 32 per company/resource/lane; 512 total |
| Pages | 8 records/page; 64 pages total; at most 64 KiB/page |
| Concurrency | at most 2 per installation; 4 global |
| Central outage | 30 seconds |
| Edge spool | at most 1 MiB and 16 items; full stops new reads |
| Recovery | drain within 60 seconds after connectivity restoration |
| Mixed scheduling | live delay at most 2 seconds while backfill progresses |

Engineering selections, distinct from the human's numeric agreement: one page per assignment,
60-second assignment expiry, at most three retry attempts with bounded 1/2/4-second delays.
This profile establishes a bounded local proof workload, not a production SLO.

## Baseline and infrastructure receipts

Scoped baseline command: `PYTHONPATH=src:. uv run pytest -q
tests/connectors/test_resource_raw_custody.py tests/connectors/test_timestamped_raw_custody.py
tests/connectors/test_raw_custody.py`.

Initial invocation: 15 passed, one optional infrastructure skip, two setup errors because the
default local PostgreSQL socket role did not exist. This was infrastructure configuration failure,
not a passing PostgreSQL proof. The same scoped rerun with the existing synthetic container's admin
connection passed 17 checks, with one optional real S3/Kafka check skipped. Credentials remained
only in process environment and are never included here. Owned empty test databases were retired
by the existing OID/client-checked fixture; no full source database copy was made.

Existing local ingestion PostgreSQL, Kafka and RustFS containers are healthy at loopback ports
54329, 9092 and 9000. Existing fixtures create independent empty synthetic databases and retire them
with OID/client checks; the default WhatsApp database is not an ERP fixture. No historical volume,
topic, database or run receipt is reset or deleted for this work.

The honest `erp_synthetic` source was added to the existing closed Kafka catalog and local topic
manifest, bringing the exact manifest to 75 topics. Scoped catalog, provisioner and local-manifest
checks passed (three named checks). Unknown sources and inactive stages remain rejected.

The existing local HTTP/plaintext topology cannot establish encrypted transport. An isolated native
TLS/mTLS topology is being attempted without changing existing containers or release policy.
Configuration follows the native [Kafka TLS documentation](https://kafka.apache.org/31/security/encryption-and-authentication-using-ssl/)
and [RustFS TLS documentation](https://docs.rustfs.com/en/integration/tls-configured).
RustFS [SSE-S3](https://docs.rustfs.com/en/security-compliance/encryption/sse-s) requires a working
[KMS backend](https://docs.rustfs.com/en/security-compliance/encryption/kms); configured flags alone
will not count as encrypted-object proof. Actual encrypted PUT/HEAD/GET and client rejection remain
required. The cached image's actual capabilities take precedence over newer documentation.

Native encrypted infrastructure feasibility passed: Kafka TLS 1.3 with required client certificate,
RustFS native verified HTTPS and an actual SSE-KMS PUT/HEAD/GET recovering the exact 44-byte probe.
The compact [feasibility receipt](artifacts/erp-ingestion-core-20261125/native-tls-feasibility.json)
records pinned images, digest and retirement of owned resources. The initial KMS HTTP 400 was a
missing body-hash header in the signed test request; corrected signing passed without a server or
policy change. This probe used the SDK directly and does not itself qualify the application's
`S3RawObjectStore`/`KafkaConfirmedPublisher` custody path; that native Phase 1 proof is still pending.

The subsequent [native application page](artifacts/erp-ingestion-core-20261125/phase1-native-application.json)
passed through `S3RawObjectStore` with verified HTTPS/SSE-KMS and `KafkaConfirmedPublisher` with
mutual TLS: exact 445 bytes, SHA-256
`85aa4de5949b367d11b4b59c0fbe040084cea23e60b7a799cddd50201cfd4c20`, one provider read,
one acquisition receipt and cursor version 1 after confirmed publication. The associated
[infrastructure receipt](artifacts/erp-ingestion-core-20261125/phase1-native-infrastructure.json)
records child exit 0 and owned-resource retirement. The first application attempt failed because
the fresh test broker had no provisioned application topics with auto-create disabled; the existing
topic provisioner was added before rerun. Idempotence coordinator warnings were observed but are not
claimed as an established root cause. The compact failure receipt is preserved. No timeout, budget
or policy changed. Phase 1 remains open until native crash/recovery cases and the final fresh-expiry
witness execute; one successful page is insufficient.

Phase 1 exit subsequently passed. The actual native encrypted matrix ran seven serial cases in
43.45 seconds: happy path, lease-before-I/O, response-before-preparation, prepared-before-object,
object-before-publication, publication-before-receipt and receipt-before-CAS. Every case uses a
different installation identity, preventing an old object from masking fresh custody. Each recovered
the exact 445-byte page, one capture receipt and cursor version 1; matching completed duplicates
returned the original receipt. Provider reads were respectively 1, 1, 2, 2, 1, 1 and 1. The
[native matrix application receipt](artifacts/erp-ingestion-core-20261125/phase1-native-crash-application-v2.json)
and [infrastructure receipt](artifacts/erp-ingestion-core-20261125/phase1-native-crash-infrastructure-v2.json)
preserve identities/digests and owned-resource cleanup. Scoped PostgreSQL checks additionally prove
generation replacement/lease takeover exclusion under real locks, direct untrusted-completion
validation and corrected fault completion. Fresh-time checks passed before custody, between object
and publication, and after credential resolution before provider read. The HTTP component suite
passed eight cases, including traceback redaction. Owned-code Ruff, formatting and strict mypy pass.

This passes the smallest cloud prerequisite only. Complete corpus/canonical, edge, scheduling,
finite retry/action-required, provider-transport, capacity and final security/operability criteria
remain open. It does not qualify C01–20 as a whole.

Phase 2 progress: focused normalizer/adapter/owned-PostgreSQL authority checks passed; the full
28-page cloud corpus also passed through actual encrypted native adapters and existing canonical
owners. Native consumer restart after normalized publication and after canonical commit recovered
without extra semantic records, and retained-coordinate replay matched complete output bytes.
[Final native receipts](artifacts/erp-ingestion-core-20261125/phase2-native-final-proof.json) record
the expected outcomes and final raw/normalized/control committed positions at their high-watermarks.
Fresh release checks exercise actual `AuthorizationCoordinator.evaluate` and route rechecks after
an explicit completed-primary fixture; they do not claim a synthetic grounding runtime or Think.

C09 wiring review found that the new capability initially used one fixture connection for both
Evidence and authority ownership. It now requires separate canonical and authority connections,
matching the existing production composition. The first broad role test encountered an inherited
release-admission failure: migration 056's `connector_runtime.whatsapp_gateway_repair_requests` is
absent from the existing release inventory. No ERP schema/policy change caused it. That original
control is preserved; a focused test applies the unchanged declared grants for only the three
affected principals on an owned empty migrated database. Full release admission and target
deployment remain unverified; no unrelated policy repair is included.

The focused role test next exposed the actual missing `ingestion_resources` read privilege. The
reviewed one-grant amendment now passes the exact policy contract and an actual three-principal
operation: source-runtime acquires/custodies/advances, evidence-coordinator appends Evidence, and
identity-repair-redrive observes authority. Acquisition cannot read/write canonical Evidence or
authority heads; canonical cannot mutate authority; the authority principal cannot append Evidence.
The owned TLS topology and role/database cleanup passed. This does not override the preserved
unrelated full release-admission failure. The focused fixture now also grants schema usage only
where that principal's unchanged table/function policy requires it; final candidate checks will
include this narrower fixture.

Private-network proof required internal native endpoints, so the test runner now owns a separate
empty TLS PostgreSQL cluster and a gateway network rather than changing the existing local
container's loopback binding. Kafka has distinct external/internal TLS listeners; PostgreSQL/S3
have verified internal aliases. The [native topology probe](artifacts/erp-ingestion-core-20261125/native-internal-topology-v1.json)
passed TLS PostgreSQL (`pg_stat_ssl=true`), mTLS Kafka and HTTPS/SSE-KMS S3 with owned-resource cleanup.
This is isolated test infrastructure, not a new application service/schema, data copy, production
policy or deployment. Private-provider denial and actual edge execution still require their own
native process/network proof.

## Exact current path inventory and lifecycle

The violated/missing requirement is one bounded, generation-authorized provider-free operation
through raw custody and existing canonical completion in both execution profiles. No current ERP
runtime implements it. This is additive implementation, with one evidenced shared fencing gap:
`capture_raw_page_v3` alone cannot serialize generation replacement between preparation and put.

| Boundary | Existing owner and active consumers | Planned treatment |
|---|---|---|
| Installation and resource authority | `connectors/runtime/acquisition.py`: `AcquisitionInstallationV1`, `AcquisitionResourceV1`, `PostgresAcquisitionState`; existing onboarding/activation writers | preserve owners and all existing source behavior |
| Acquisition | same module: lease, `prepare_capture`, `capture_attempt`, `capture_command`, `record_custody`, `advance_cursor`, `capture_and_advance_raw_page_v3` | add native `guard_leased_io`; ERP composes existing native operations; shared combined helper and callers unchanged |
| Persistence | `migrations/connector_runtime/002_ingestion_acquisition.sql`; Notion-only staging migration 037 | preserve; no new schema/migration; no generic reuse of Notion staging |
| Raw contracts/custody | `connectors/runtime/{types,custody,s3}.py`: `RawCaptureCommandV3`, `RawCustodyReceiptV3`, `capture_raw_page_v3`, `S3RawObjectStore` | preserve exact identity/bytes/receipt owners |
| Raw broker/offsets | `connectors/runtime/kafka.py`: `KafkaConfirmedPublisher`, `KafkaManualConsumer`, `_SOURCES`, `_SOURCE_STAGES` | add exactly one synthetic source to closed catalog; preserve current topic policy |
| Normalization | `connectors/runtime/normalization.py`: `deliver_raw_message_v1`, `redrive_raw_message_v1`; `app/raw_normalizer.py`: `StaticRawNormalizerRegistry`, worker | one deterministic synthetic normalizer; same integrity/publication/offset path |
| Normalized contracts | `ingestion/{types,wire}.py`: existing envelope variants and canonical serialization | narrow synthetic trusted authority; preserve all envelope/custody contracts |
| Canonical Evidence | `ingestion/coordinator.py`: `_coordinate_v1`; `evidence` ledger | one synthetic adapter into same owner; never write Evidence from executor/edge/normalizer |
| Access/lifecycle | `app/authorization.py`: `AuthorizationCoordinator`; `app/evidence_coordinator.py`: worker, observer, `PostgresPipelineDeliveryStore` | synthetic observer invokes same current authorization owner; fresh authority before release |
| Active roots | `app/source_{poll,raw_normalizer,evidence,webhook}_runtime_environment.py`, `app/{ingestion_runtime,worker,commands}.py`; source activation modules | reuse roles; qualification root composes actual adapters, then minimal explicit synthetic wiring |
| Runtime permissions | `deploy/release/{database-access-v1.json,policy.json,migrations.sha256}`; Helm values/schema and migration job | no schema/DB grant change expected; verify noncanonical roles remain denied |
| Secrets | existing credential references, standard S3 SDK credential chain, Kafka TLS paths, deployment-managed provider secret resolution | no secret values in contracts/receipts; edge has local provider credential and gateway identity only |
| Deployment | `deploy/local/ingestion/{compose.yaml,topics.txt}`, `deploy/helm/fyralis` | separate synthetic topics; isolated TLS proof topology and distinct edge image if needed; no real deployment |

Global V3 producer search preserves connector owners for Ashby, AWS, Discord, Figma, Fireflies,
GitHub, HiBob, Jira, Miro, Notion, Signal, Slack and Telegram; activation, gateway hydration,
GitHub-code, Notion-visibility and normalized-retirement producers also remain. No existing provider
connector, migration, custody contract or canonical owner is superseded. If the shared V3 helper
changes, its actual affected native callers and V3 recovery witnesses must be checked, rather than
running unrelated connector suites.

Exact planned additions (not all phase prerequisites have passed):

- `src/fyralis/connectors/erp_synthetic/{types,synthetic,acquisition,normalization}.py` and package
  exports: strict fixture, bounded execution, deterministic normalization.
- `src/fyralis/ingestion/erp_synthetic.py`, `src/fyralis/app/erp_synthetic_authority.py` and a narrow
  ERP qualification composition: existing snapshot/authorization/canonical owners only.
- `src/fyralis/connectors/erp_synthetic/edge.py` and `spool.py`, plus a minimal edge artifact:
  outbound authenticated transport and encrypted bounded fsynced custody.
- `tests/connectors/fixtures/erp_synthetic/v1/`, focused synthetic/acquisition/normalization/spool
  tests, `tests/ingestion/test_erp_synthetic_adapter.py`,
  `tests/app/test_erp_synthetic_authority_postgres.py`,
  `tests/e2e/test_erp_synthetic_backbone.py` and a focused qualification command/receipt.

Planned modifications: additive acquisition `guard_leased_io`; closed Kafka synthetic source catalog;
ingestion trusted-authority union, coordinator entry and exports; canonical worker typing only if
needed; existing role composition only where required; local topic manifest; `Makefile`; exact
affected contract snapshots/tests; architecture/runbook/engineering records. No dependency change,
database schema, migration, provider registry, generic ERP model, permanent business projection or
new central service is planned. No feature flag, dual-write, dual-read or temporary compatibility
route is introduced. Retirement/deletion now: none. Preserve all failed runs and historical evidence.

## Phase 0 contract decisions

Internal cloud execution uses existing lease/resource/cursor/command API and explicit numeric
bounds. It must demonstrate why a remote contract is needed before implementing the edge seam.
The current objects omit transport page/record/payload bounds, provider-config reference and typed
outcome, so one versioned assignment/completion wrapper is justified for the remote phase; it wraps
the existing acquisition identity, never replaces raw custody or central authority.

## Reviewed implementation amendments before further code

Two observed current requirements justify additions to the original no-migration expectation.
This is implementation review within the authorized provider-free task, not new model/runtime
allowances, production activation or human approval of unrelated policy changes.

1. Fresh synthetic resource-scope reads failed under the actual `identity-repair-redrive` role.
   Add only `SELECT` on `connector_runtime.ingestion_resources` to that existing principal in
   `deploy/release/database-access-v1.json`, its exact expected-policy construction/digest in
   `app/database_access.py`, and its named contract assertion. No write permission or other role
   expands. Preserve the inherited WhatsApp inventory rejection.
2. A process-local attempt counter would reset for the same capture after restart. Existing raw
   attempts start after response bytes exist; fence/eligibility/operator fields are not retry
   storage. Add migration `connector_runtime/057_erp_provider_attempt_budget.sql`, one bounded
   `ingestion_resources.provider_attempts_for_cursor` integer (0–3), native fenced reservation and
   explicit correction/reset methods. No table, schema, registry or alternate work owner is added.

Retry owner/reset semantics: reserve atomically under current generation/lease/cursor before
credential/provider I/O, outside any held SHARE guard; then freshly guard actual I/O. A reserved but
unused slot counts conservatively. Success resets only in the same native successful cursor CAS;
completed duplicate receipts cannot reset the next cursor's budget. Exhaustion durably pauses to
action-required. Only an explicit operator correction for this fabricated synthetic installation
may reset without cursor movement and resume it; no human-paused real run is resumed.

Affected producers/consumers: `ErpCloudExecutorV1` before provider reads; `ErpGatewayMount.authorize`
before local-credential permits; new `erp_synthetic/scheduling.py` typed failure/action-required
handling; existing `PostgresAcquisitionState.advance_cursor` CAS. Existing resource registration
uses the zero default; public cursor/envelope/custody shapes remain unchanged. All native V1/V2/V3
completion wrappers consume `advance_cursor`, but their unused budget remains zero; their provider
implementations and authority contracts are preserved. New tests must prove fresh-process durable
reservation, concurrent attempts never over three, successful CAS reset, duplicate/no-reset,
exhaustion denial and explicit synthetic correction through actual native custody. Update the
forward migration hash manifest and run the focused affected acquisition/edge/native gates before
requalification. Earlier executed receipts remain historical proof, not a passing final candidate.

Lifecycle: add the one forward idempotent migration, scheduler and focused witnesses; modify native
acquisition owner, ERP cloud/edge call sites, migration hash manifest, the exact read-only role grant,
affected policy assertions/digest, architecture implementation plan and engineering records. No
historical migration, receipt, source connector, canonical owner, existing test assertion, secret or
real deployment is superseded/deleted. No temporary compatibility path or policy bypass is added.

Synthetic source identity is `erp_synthetic`; never alias Jira/Ashby or widen their authority.
`AuthorizationCoordinator` remains the transition writer. The narrow fixture adapter is not a new
canonical owner. `captured_at` is reloaded from the durable original `capture_command` during replay.

## Mixed workload implementation budget

### Fresh SQL authority amendment before repair

Independent audit found Python-only release checks did not close the existing SQL read/admission
path: `evidence.current_native_source_authority_valid(text,text)` still returned the old-source
bypass for `erp_synthetic`. After a positive release, native pause/digest/generation/resource changes
could leave `EvidenceLedger.get` and outbox claim/acknowledgment usable until Python reevaluation.
The requirement is fresh authority on every authorized read and downstream release, before any
reevaluation side effect masks stale READY heads.

Add forward idempotent migration `connector_runtime/058_erp_synthetic_current_authority.sql` to the
same existing invoker-rights guard, preserving every existing provider branch/signature/grant and
historical migration. Validate current tenant/source/installation/generation/digest, enabled scope,
durable normalized authority witness and existing authorization/lifecycle heads for the synthetic
branch. No new function owner, writer, table, service or security-definer bypass is added.

Exact affected consumers: `EvidenceLedger.get`/current/list reads through
`evidence.current_document_evidence_visible`; `evidence/postgres.py` outbox claim paths and their
acknowledgment fence; `AuthorizationCoordinator.route_is_currently_authorized`. Existing document,
Notion coverage, GitHub code and Fireflies/Calendar guard callers retain their old-source behavior.
The existing invoker-rights metadata-read principals require the new resource-scope SELECT wherever
they can read/release synthetic Evidence: identity-repair-redrive, assimilation, reconciliation,
document-projection and notion-aggregate. Add only that read to the existing native-read policy
group, with exact policy digest/contract witnesses; no write/secret permission expands.

The audit corrected one consumer detail before repair: `evidence/postgres.py:1163` is exact event
claim, while generic single/batch ACK methods at 1227/1250 had no current-native guard. Modify only
those ACK UPDATE predicates for routed `erp_synthetic` descriptors to call the same fresh SQL guard,
retaining other providers' existing behavior and atomic batch rejection. This adds one existing
runtime file to the repair lifecycle; no outbox owner, schema or transport is replaced. Claim while
allowed, revoke native authority, then reject single/batch ACK before reevaluation without partial
batch acknowledgment.

New focused proof must first reproduce positive release→native mutation→direct read/claim/ACK
denial BEFORE `evaluate`, preserve unaffected positive reads/releases, and cover missing authority,
pause/disable, generation/digest/resource withdrawal and missing durable witness. Preserve denial
controls and one existing native positive witness. Freeze058 and its manifest/hash before dependent
tests. Earlier Python-only authority receipts remain narrower historical proof, not closure of this
finding.

C14/C19 require actual runtime scheduling, rather than a test that merely submits live work first.
Add `connectors/erp_synthetic/mixed.py`, a bounded runner over the already approved ERP cloud
executors: at most four active pages globally and two per installation, one page per resource at a
time, FIFO requeue after completion, and a hard 64-page retained workload bound. Add the exact native
capacity gate in `tests/e2e/test_erp_synthetic_capacity.py`; extend only the existing shared synthetic
test registration helper for explicit live/backfill resource IDs. The edge artifact's bounded worker
loop exercises the same approved concurrency bounds through central assignments. This adds no
registry, schema, persistence owner, configuration flag or provider behavior. Existing normalized
and canonical workers remain unchanged. Test both profiles serially on the final frozen candidate,
including actual 30-second edge outage and complete durable results; no capacity pass is claimed yet.

## Frozen semantic corpus

Two companies, four explicitly tagged resource shapes, one record/page and opaque cursors.
Per company: eight initial pages, one invoice update, one invoice cancellation/retraction, one
product deletion, one party access revocation, one empty inventory control and one malformed page.
Total: 28 raw pages/objects; 18 snapshots (16 distinct items, 18 revisions), six transitions,
two controls and two DLQs. Independent manifest SHA-256:
`17c93588d9b7cacf14a278eedc1e3fcdbbf3686a184bae69d1bb4a60cba5790e`.
The distinct 64-page/512-record capacity manifest SHA-256 is
`b47bf04d5fa377f2c3408803b9f0e2a7a944299fbd4f4d29a1256e52400769f1`.

Both manifests are under `tests/connectors/fixtures/erp_synthetic/v1/`. Master review independently
verified every exact raw digest/length, capture seed and identity, 16 capacity lane groups of 32
records, and JSON Schema validation: 26 valid semantic pages plus exactly two deliberate malformed
pages, and 64 valid capacity pages. The initial all-live capacity expansion failed review and was
corrected before freeze. No runtime behavior was built against that rejected expansion.

Before Phase 2 implementation, review found the invoice update advanced revision/time without
changing an invoice business field. Both update pages and their independent expected totals were
amended from 100 to 150 minor units. The original semantic hash
`2d7c23c09cec1d0882df217b26d8851df17f5a04c4d06d013f23173d56a42f03`, exact prior manifest and
two old fabricated pages remain under
[corpus amendment history](artifacts/erp-ingestion-core-20261125/corpus-amendment-before/README.md).
The current semantic hash above replaces that input pin; capacity and the executed Phase 1 party
page are unchanged. All 92 raw entries, counts, bounds and schema outcomes were rechecked.

Phase 0 exit review passed with the exact inventories, lifecycle, contract decisions, crash map,
approved numeric profile, independent corpus/counts/digests and scoped baseline above. This passes
the preparation gate only; it does not pass any mandatory integrated qualification row.

## Mandatory crash matrix

| Stop point | Durable state / permitted provider repeat | Replay identity and final proof |
|---|---|---|
| lease/assignment before I/O | lease only; bounded provider read may start after recovery | generation/resource/lane/fence; unchanged cursor before custody |
| response before preparation | cloud bytes volatile: read may repeat; edge exact spool survives only after fsync | assignment/capture identity; changed bytes conflict; final one semantic page |
| prepared before object | digest, command, successor intent; cloud may reread if no bytes survive | original command/timestamp + digest; no silent replacement |
| object before publication | immutable exact bytes; no provider reread | object key/digest/length; confirmed publication then one cursor CAS |
| publication before receipt/CAS | object and raw key exist; publication may repeat, provider must not | raw identity + prepared attempt; same receipt and exact final cursor/version |
| normalized publication before raw offset | all confirmed outcomes; normalization may replay | deterministic output keys/bytes + raw position; expected corpus counts |
| canonical commit before normalized offset | Evidence/transition and durable delivery receipt | normalized position/digest; no additional semantic revisions |
| edge fsync before upload | encrypted bounded spool; no provider reread | exact assignment + bytes; one matching central result |
| central custody before edge ACK | central durable receipt; spool retained | exact duplicate upload returns matching ACK, then removal |
| revocation/replacement outstanding | old generation permanently rejected, including restart | no credential read/new object/cursor from stale assignment; positive successor completion |

Each executed crash receipt must include its raw/semantic count and digest; a planned row is not a
passing receipt. Full corpus recovery expects the counts above. Single-page Phase 1 recovery expects
one immutable object, one capture receipt and one cursor-version increment; duplicate raw broker
delivery is possible and must retain the same message identity.

## Requirement-to-proof map

Exact planned test nodes below are acceptance obligations; they are not claimed to exist/pass yet.
All mandatory rows remain open until production-shaped execution is recorded.

| ID | Planned exact proof owner | Required result |
|---|---|---|
| C01 | `test_erp_acquisition_postgres.py::test_installation_isolation`; backbone cross-company test | foreign reads/dispatch/custody/normalize/deliver denied; own path succeeds |
| C02 | `test_erp_acquisition_postgres.py::test_generation_fence_before_io_and_custody`; edge stale-restart test | zero stale credential/provider calls/objects/cursor changes; successor succeeds |
| C03 | `test_erp_synthetic.py::test_bounds_and_typed_failures` | explicit limits/lane/expiry; oversized/mismatched scope contained |
| C04 | `test_erp_acquisition_postgres.py::test_real_v3_exact_custody` | actual PostgreSQL/S3/Kafka identity/digest/length match |
| C05 | `test_erp_acquisition_postgres.py::test_acquisition_crash_recovery` | all acquisition crash points, exact cursor once, explicit provider-read counts |
| C06 | `test_erp_acquisition_postgres.py::test_duplicate_and_conflicting_completion` | same bytes/result; changed bytes quarantined/conflicted, original preserved |
| C07 | `test_erp_synthetic_normalization.py::test_manifest_replay_is_byte_identical` | every immutable object; exact lineage and producer versions; no credential |
| C08 | `test_erp_synthetic_backbone.py::test_every_input_has_durable_outcome` | 28 raw outcomes; each normalized/control delivery has durable receipt |
| C09 | synthetic composition / source-runtime DB policy checks | existing canonical owner only; no Think in executor/normalizer/edge |
| C10 | `test_erp_synthetic_backbone.py::test_offset_crash_recovery` | real consumers restart after publish/commit, exact semantic counts |
| C11 | `test_erp_synthetic_backbone.py::test_cloud_corpus` | exact frozen corpus raw/canonical counts/digests |
| C12 | `test_erp_synthetic_backbone.py::test_edge_corpus_equivalence` | exact raw and canonical counts/digests; pin nondeterministic capture/delivery coordinates in isolated runs and assert byte equality, never substitute stripped-lineage equality |
| C13 | `test_erp_edge.py::test_disconnect_restart_lost_ack_and_capacity` | encrypted fsynced retained pages, bounded stop-before-read, exact drain |
| C14 | `test_erp_synthetic_backbone.py::test_capacity_live_backfill_independence` | lane cursor separation, live≤2s and backfill progresses |
| C15 | `test_erp_synthetic.py::test_failure_correction_and_bounded_retry` | rate/expiry/malformed/timeout/denial; bounded schedule then explicit corrected success |
| C16 | `test_erp_synthetic_authority_postgres.py::test_transitions_and_fresh_release_authority` | update/retraction/deletion/revocation via current owners; fresh release authority |
| C17 | focused synthetic privacy/encrypted topology/spool checks | no sentinel content/secrets; TLS/mTLS, object encryption and spool encryption executed |
| C18 | `test_erp_synthetic_backbone.py::test_content_free_trace_and_bounded_metrics` | generation→durable receipt joined; lag/age/failure/DLQ/spool bounded labels |
| C19 | `test_erp_synthetic_backbone.py::test_approved_capacity_profile` | both modes exact approved workload; throughput/lag/memory/spool report |
| C20 | final source/contract/wiring global search + focused route assertion | one route, no unowned temporary bridge, historical evidence intact |

## Lifecycle budget before implementation

Phase 0 adds this tracker and exact fabricated corpus/manifest only. No schema or service is added.
Runtime implementation remains dependent on the exact corpus manifest and Phase 0 exit review;
normalization and edge remain dependent on the real Phase 1 PostgreSQL/S3/Kafka gate. No absent or
skipped mandatory proof can be relabelled as qualification.

## Final complete-operation execution boundary (frozen before first run)

The two C19 profile nodes now collect. C18 native observers are composed into the complete
raw→normalization→durable canonical pipeline. The agreed ≤2s scheduling bound is measured
from native eligibility while the selected transport/gateway is operational, through actual
provider admission after native guard and credential resolution. Cold setup and the real 30s
gateway outage remain separately recorded unavailable intervals; every native eligible time,
provider admission time and full eligible age is retained. No workload, 4/2 concurrency, 30s
outage or 60s drain bound changes. The parent confirmed this interpretation before execution.
Complete-profile execution and final qualification remain open until actual receipts pass.

### Complete cloud candidate v1: observed scheduling failure

The first actual 64-page capture completed without typed faults, but live admission reached
9.280157s versus ≤2s. Canonical stages were not reached because the early assertion failed.
This is a retained failure, not a complete-operation baseline. The assertion moves after durable
completion/receipt retention so the unchanged workload can establish its full trace before any
scheduling optimization. FIFO/backfill eligibility is the next measured boundary; no limit changes.

### Observed live-admission repair lifecycle (before implementation)

Violated requirement: ERP-C14/C19 live scheduling ≤2s on the agreed unchanged64-page mixed
workload. Complete unchanged baseline retained64raw/512canonical results in178.222s; live7.763946s.
Content-free capture diagnostic64pages/17.624s confirms FIFO wait dominates live eligibility→lease;
median fresh admission/read/provider0.318s, response→preparation0.247s, custody0.102s, receipt0.072s,
CAS/release0.123s. These are nested parallel spans, not additive host-wall claims.

Affected producers/callers: ErpCloudExecutorV1.process_one (cloud mixed/semantic and focused crash
tests), public complete (direct untrusted completion, duplicate recovery, central edge gateway),
run_mixed_cloud_v1 and built edge entrypoint FIFO. Native prepare_capture/guard_leased_io/
record_custody/advance_cursor and all raw/normalization/canonical owners remain preserved.
Add: a private bound-completion helper and a workcount assertion. Modify: process_one reuses only
its already-loaded corpus entry, decoded page, resource identity and cursor-before binding instead
of repeating resource_for_lease/cursor/capture_attempt in public complete; public complete retains
its full native reads and byte/scope validation for direct/edge callers. Fresh native preparation,
lease generation/expiry checks, object+confirmed broker guard, custody receipt and cursor CAS remain.
All fault stage callbacks remain at the same boundaries. Modify bounded mixed dispatch to select
a four-live/one-backfill admission share when both are ready, preserving finite backfill progress
and4global/2installation limits; actual agreed gates decide acceptance. No authority cache, native
shared helper alteration, schema/migration/configuration/credential/budget change or canonical
optimization. Supersede only duplicate same-page reconstruction and FIFO selection; retire/delete
no public contract, provider, migration, receipt, test or recovery path. Edge scheduling remains
unchanged until actual artifact profile evidence identifies its impact; no automatic promotion.
The named complete-operation node remains acceptance; diagnostic termination is not qualification.

### Edge complete baseline v1: exact offset observation startup failure

Both built agents completed32nativeACKs (64total) after the asserted30–35s outage and same-image
SIGKILL/restart. Per-agent and summed conservative spool peaks passed the agreed whole-operation
bounds. Before canonical processing, the newly added measurement helper's committed-offset lookup
raised Kafka NOT_COORDINATOR16. No canonical completion or capacity pass is claimed. The failed
infra receipt confirms owned-resource retirement; compact events are preserved. The only repair
is bounded observation retry for Kafka coordinator codes14/15/16/-180, at most3attempts within5s,
recording exact codes/retries/time. Authorization and all other errors propagate; actual message
commit and receipt controls are untouched. Two focused measurement tests cover recovery and
authorization nonretry; the same complete edge operation must rerun.

The second same-profile edge attempt again completed64rawACKs but the bounded initial offset
observation exhausted3 coordinator16 responses. Exact fresh-broker isolation showed committed()
before the consumer's first poll could time out/return16, while initiating native poll allowed
committed=-1001. The repair therefore primes each actual native raw/canonical consumer by its
first real delivery, retains that uncommitted delivery in a one-item observation wrapper, observes
lag, and passes the exact delivery once to the original worker/commit owner. It does not commit
or deserialize outside the native owner, and delegates retry_uncommitted. All four full profiles
share this helper. Startup waits are included in complete-operation timing and separately retained.
Added focused native first-delivery/no-premature-commit/original-normalizer positive witness;
preserved fixed3-attempt/5s coordinator observation bound and every noncoordinator error. No
transport, policy, provider attempt allowance or production consumer changed.

The next edge attempt stopped before outage because the provider's asynchronously refreshed50ms
health file still reported3reads after both fresh agents had emitted2fsynced-page events. This is
a measurement snapshot race. All affected read-count consumers are capacity4/64, semantic28 and
focused-private1. They now wait at most2s for the actual snapshot count and fail on overcount or
timeout; catch-up wall time is retained. No count is synthesized, no provider request/attempt or
profile bound changes. Runtime/image remain unchanged.

### Complete edge unchanged FIFO baseline v4

After readiness repairs, the actual built3.11 artifact completed64raw objects/captures/ACKs and
512canonical outcomes with exact raw input and canonical material digests equal to the complete
cloud baseline. Total206.841129s; normalization/canonical/replay/health142.749238s; actual outage
30.033089s; post-outage rawACK/spool drain18.335699s≤60. Native consumer startup raw1.606545s/
canonical0.380642s is included. Actual provider64reads, global4/company2. Each agent peak2items/
9602bytes; conservative aggregate4items/19204bytes. Same-image SIGKILL/restart succeeded. All final
positions/replay/reconciliation pass, but operational live dispatch6.637528s fails≤2s. Receipt
retained before assertion. Qualification remains open.

The edge repair affects only the built entrypoint's existing bounded resource FIFO: replace its
selection with the same four-live/one-backfill admission share under the existing thread lock.
Preserve pending-spool-first resource membership, exact resource/lane/cursor identities, provider
reads/budgets, two workers/company, encrypted-spool reservation/ACK and actual native completion.
No new module/schema/flag/role/credential or alternate writer; retire only FIFO selection. Rebuild
the selected artifact, pin actual source/image/runtime, and rerun actual private/process/capacity
gates; no old artifact proof is promoted automatically.

The selected edge entrypoint is now included explicitly in actual image probe/source equality
checks (historical embedded source hashes covered package files only). Private topology and
qualification reject a stale entrypoint image; the actual poisoned-environment artifact witness
checks the same digest. This is required by the changed artifact dispatch, not a new runtime mode.
No complete-operation numeric latency target was separately agreed: later comparisons report
measured wall intervals only, not whole-operation optimization/performance qualification.

### Cloud fairness candidate v3 and precise next repair boundary

Same64/512/results/digests passed in163.304349s (capture13.542863s, native canonical/replay/health
148.248851s), but live4.085664s still fails≤2s. Actual response→prepare median0.075s confirms
removed duplicate reconstruction; first custody span1.743s and oldest eligible waiting remain.
Next: bind existing poll-role readiness to native S3 check_ready and Kafka topic/client check_ready,
without publishing warmup data. Operational readiness means those actual native probes completed;
all cold wait/full native eligibility age remains in total timing and separate receipt fields.
Initial resources retain their native eligible timestamps. Dispatch compares known operational
eligibility, updating it from actual returned cursor.next_eligible_at, rather than completion order.
Preserve explicit4live/1backfill progress and4/2 limits. The existing mixed measurement callback
currently adds an extra assert_lease read solely to recover cursor.next_eligible_at; add an internal
on_position callback after process_one's existing native resource/cursor reads and consume that
same snapshot for timing. Fresh provider/custody guards, prepare/receipt/CAS remain mandatory;
no authority read is replaced with a cache. Public complete and edge completion unchanged.
Affected paths are only new ERP factory/mixed executor, all4factorycallers, existing workcount
witness and cloud semantic/capacity composition. No schema, migration, policy, provider work,
concurrency or allowance change. Stage/capture/whole-operation latency remains measured only,
with no independently declared whole-operation latency acceptance target or optimized claim.

### Native publisher finding and correction/recovery mapping

Capture diagnostic v6 rejected successful-callback metadata as not matching its request under4
concurrent native captures. The original failed field was not instrumented. Predicate diagnostics
were added to the same rejection (boolean validity only, no key/payload); seven bad-metadata
cases and the scoped32Kafka unit cases pass. A four-thread32publication native probe and the
original64capture v7 then passed exact receipts; this does not isolate the original cause or prove
lower incidence. No semantic publisher patch was made.

The controlled native incident witness subsequently passed: an actual successful broker delivery
with deliberately wrong callback identity is rejected; prepared/noACK/cursor0 and the immutable
SSE-KMS object remain. Explicit correction reuses original object/version/ETag with one provider
read total, obtains original native receipt and CAScursor1. Both real raw offsets pass original
normalization/canonical owners and converge to one item/revision. Its first test observer wrongly
included normalized-topic deliveries in a raw-only comparison; preserve that failure and corrected
raw-topic observer proof. The named qualification adds this one exact case in an isolated backend
because its two-publication expectation must not consume prior probe traffic. Original root cause
remains open separately from tested containment and durable positive recovery.

Cold-publication hypotheses are retained: PIDAssigned before any publication did not remove2.023s
first publication; explicit per-topic metadata (all3leaders/in-sync/noerror) plus PIDAssigned still
took1.500s. Neither is accepted as a sufficient fix. Topic-handle/cache distinctions follow pinned
[Python2.14.2 metadata code](https://github.com/confluentinc/confluent-kafka-python/blob/v2.14.2/src/confluent_kafka/src/Metadata.c#L326-L379)
and [librdkafka topic lifecycle](https://github.com/confluentinc/librdkafka/blob/v2.14.2/src/rdkafka_topic.c#L440-L499);
all-topic metadata can also populate cache, so no stronger causal claim is made. Native request/
queue/ACK latency is the next diagnostic. No fake warmup publication enters acceptance.

### Native usable-leader provisioning amendment (before implementation)

Actual native message latency2.172808s included19Produce requests, mostly2msRTTs, while the sole
leader connection was alreadyUP. Code-only diagnostics then isolated repeated broker6
NOT_LEADER_FOR_PARTITION until success. A read-only ListOffsets probe returned6 for declared
partitions despite metadata leader/ISR claims, became usable after2.273644s, and predicted first
publication0.105898s with zero retry errors and no preceding data. This is an evidenced topic
provisioning readiness gap, not justification to shift operational clocks or publish warmup data.

Modify only native provision_ingestion_topics_v1 readiness: preserve exact75-topic return/catalog,
partition/replica checks, existing native client security/error policies and all publication owners.
After metadata checks, require actual read-only offsets for every declared catalog partition
(default225; configured1partition caller remains75). Use a single remaining existing admin_timeout
deadline, never an allowance increase, and reject authorization/unknown errors immediately. Add
controlled metadata-ready/leader6→success, perpetual6deadline, authorization/error/privacy and
actual fresh-broker/firstpublication/readback witnesses. Added no schema/migration/service/flag/
credential/role/grant/producer transaction or alternate architecture; supersede only metadata-only
provisioning readiness, retire/delete nothing historical. Active non-test caller is
scripts/qualify_local_github_recovery_load.py; qualification central process and27 total native
test/call sites are inventoried by the acquisition specialist. Existing publisher/consumer
check_ready remains metadata-only; no stronger proof is claimed for that method.

Kafka4.0 authorizes both METADATA and LIST_OFFSETS with Topic Describe, already required for the
provisioner's inventory; no group authorization, join, commit or data write occurs.
[Apache Kafka4.0 authorization table](https://kafka.apache.org/40/security/authorization-and-acls/).
Original intermittent callback identity incident remains unisolated; it is separate from the
now-isolated broker6cold readiness cause and retains its containment/recovery witness.

### Status after the user requested progress

The status interruption did not cancel or pause implementation. Resumed master actual runtime
remains gpt-6.1-sol/high (all3turn contexts); specialists remain requested/verified medium. No
owned ERP proof/private containers were active at resumption. The native provisioner amendment
was recorded before interruption and is now delegated for implementation. Complete64/512 cloud
and edge material results match; latest full cloud163.304s/live4.085664s and edge206.841s/
live6.637528s fail2s. Edge30.033s outage/18.336s drain pass. The rebuilt edge image9e879fa…d168
has passed exact entrypoint/dependency/environment probe only, not new native capacity. Exact
28-page matched comparison, final umbrella execution, meaningful final records/cleanup/commit
remain pending. Original callback mismatch cause remains open with actual containment/correction/
duplicate canonical convergence proved. No whole-operation optimization or core qualification.

Final C19 receipt closure before the next candidate freeze: retain actual initial/final provider
health catch-up waits; assert each company's backfill admission occurs before its last live
admission; record edge process peakRSS in its existing bounded content-free event stream and
report per-agent/conservative aggregate peaks. This adds observations/assertions only, no memory
allowance or workload limit. Existing fixed8-resource queue/2workers/company/one bounded page
per job and whole-operation spool bounds remain. The changed launcher must be rebuilt/pinned
again before any dependent proof.

The first post-fix original64capture attempt (v8) failed closed before captures on actual broker75
UNKNOWN_LEADER_EPOCH. Kafka4.0's protocol defines this retriable state as request epoch newer
than the broker's epoch; installed2.14.2 identifies the same code. Add only this evidenced
readiness synchronization class alongside6, with controlled75→ready/permanent75deadline and
unchanged auth/unknown rejection. Pending-only retry and the one original admin deadline remain;
no publication or allowance change. The earlier v1 unidentified rejection is not retrospectively
claimed to be75 without its missing evidence.
[Kafka4.0 protocol error table](https://kafka.apache.org/40/design/protocol/).

### Frozen candidate advances to the complete named target

Native readiness v4 passedall225 usable partitions under the original cumulative deadline;
observed6/75 recovered, no priorrecords. Provision3.589637s; Python enqueue1 and native
broker.req.Produce1 are distinct measured units; InitProducerId2 is retained. First publication/
Message.latency1.155239/1.154934s, exactreadback, no producer error callbacks, ownedinfra retired.
Original64capture v9 then observed64 captures/zero faults/actual4global2installation/live1.910488s
≤2. Capture10.029523s; raw publication max0.282680s versus S3max0.020385s. The diagnostic
intentionally stops before canonical and is not a whole-operation/core qualification. Current
candidate now freezes for the named serial target containing usable-leader, focused boundaries,
controlled identity correction, offset recovery, both exact28semantic profiles and both complete
64page512record capacity profiles. All mandatory skips/open rows fail qualification.

Named target qualification-v1 stopped before native stages because its static Ruff input builder
passed a selected pytest node suffix as a file path. Correct only that orchestration path to strip
`::node` for file linting; selected execution nodes are unchanged. Preserve v1 pins/failure/open
criteria; start a new versioned candidate receipt, never overwrite or claim its stages ran.

### Credential-inclusive edge scheduling endpoint correction

Frozen qualification-v2 completed usable-leader proof and155focused cases/zero skips in604.60s.
Preserve those receipts; the following runner was deliberately interrupted during import, before
infra/tests, for this safe source handoff. Overallv2 remains open. Audit found edge capacity
measured central authorization return before local credential resolution. Replace only that
measurement endpoint: an existing after_stage(provider_admitted) hook after local secret return
and final local expiry validation, immediately before adapterI/O. Existing authorized/reserved/
spooled/ACK hooks and all authority/cancel/spool/custody semantics remain. Producers: edgeagent
credential closure and generic built event recorder; consumer: capacity admission timing; proofs:
slow valid resolver ordering/native completion, expired resolver no-admission/no-provider-read,
and actual private-artifact ordered event. No new public/schema/migration/service/config/role/
credential/cleanup or renewal contract. Expired encrypted reservations retain current behavior;
no clock rollback or expired-positive recovery claim. Rebuild package/launcher image pins and
execute final mandatory candidate gates; no old endpoint may establish an edge2s claim.

Credential-inclusive edge ordering gate passed3/3 on owned nativeTLS infra: blocked valid secret
resolution emitted no provider admission/read until release, then native completioncursor1; expiry
after resolution emitted no admission/read and retained encrypted reservation. Actual rebuilt
private artifact709fbdef…75c0 emitted ordered authorized→provider_admitted→spooled→ACK events,
with source/launcher hashes and actual3.11runtime retained. All earlier fault hooks remain. Owned
infra retired. No expired-assignment recovery or production claim. Current candidate now refreezes
for qualification-v3; v2's focused155pass remains preserved but v2overall is intentionally open.

### Semantic-cloud ordering regression: failure evidence before repair

Qualification-v3 passed usable-leader, focused157, controlled native identity correction and
28-page native offset recovery. Its first matched semantic-cloud node failed strict per-item
lifecycle authority projection at authorization.py:294. No routing repair has been applied. Both
ERP raw and normalized outputs currently omit explicit partition affinity; all snapshot/update/
access/lifecycle authority mutations use the normalized topic, whereas empty controls do not
mutate heads. Failed item/current/proposed versions were not retained by the success-only helper.
Add only a content-free proof observer: retain last native delivery, failed item hash/versions/
head digests and actual raw/normalized coordinates before fixture cleanup, then rethrow the
original error. No sorting, stale suppression, digest weakening, schema or runtime guard change.
Rerun only this failed semantic node to establish the exact ordering witness before repair.

### Demonstrated ordered-transport repair lifecycle (before implementation)

Native semantic repro v4 retained exactfailure before fixture cleanup: companyB invoices0002
snapshotv1 capture5e28… rawpartition1/offset5/normalized1:3 was consumed at index17 after cancelv3
capture9719… rawpartition2/offset10 at index10. Current lifecycle head3/retracted correctly rejects
stale1; item access remains absent after atomic rollback. Failure JSON survived ownedinfra
retirement and an executable postcondition verified these facts. No authority bypass is accepted.

Affected producers: ERP process_one and gateway._complete build RawCaptureCommandV3; both join
_complete_bound/capture_raw_page_v3, which currently omits existing partition_key. Normalizer
snapshot/update/access/lifecycle outputs all share normalized.erp_synthetic but currently hash each
wire as the message key with no affinity. Empty controls, shared DLQ and redrive audit also need
transport affinity; sourcecontrol-v1 lacks rawpartition, so changing its payload is unnecessary if
broker binding occurs at the native delivery boundary. Consumers remain actual KafkaManualConsumer,
RawNormalizerWorker and EvidenceCoordinatorWorker/AuthorizationCoordinator, with strict stale/
conflict guards and unchanged offset/receipt rules.

Add a pure ERP resource/lane affinity key using existing tenant/source/install/generation/resource
identity. Modify the single ERP custody owner to pass it separately from immutable message_key.
Modify existing KafkaNormalizationBroker with an optional fixed partition_key and existing
RawNormalizerWorker with an optional per-delivery broker factory; default behavior/callers are
preserved. ERP composition binds all outcomes to their validated raw partition using that same
native publisher API, including empty controls/DLQ; explicit ERP redrive uses the same bound
factory. No mutable context cache, worker clone, consumer sorting, forced single partition, new
registry/domain/schema/migration/role/secret/policy or generic payload-field change. No source
control-v1/version changes. Supersede only per-message accidental routing for ERP; retire/delete
no provider, guard, migration, record, failedbundle or receipt.

Acceptance: native multi-partition/resource ordering with unique identities; normalized/control/
DLQ/redrive affinity; publicationfailure/nooffsetadvance and staleauthnegative preserved; full
28cloud/edge exactcoordinates+wire/material comparison, both64/512 fixedprofiles/live2s, native
offset/recovery/authority gates and current namedtarget. Preserveall prior one-partition/component
proof scope and failedv3/reprov4 evidence. Finalselectededgeimage709… remainsunchanged because
modified affinity/composition modules are central-only, verified by actual selected-source probe.


### Ordered transport focused native correction passed; final candidate v4 begins

The original failing three-partition semantic-cloud node now passes on frozen repaired sources:
28 raw objects/pages,18 snapshots,6 transitions,2 controls,2 DLQs and all26 durable canonical/control
outcomes. Observed raw partitions are0/1/2; each company/resource/lane stays on one partition with
manifest sequence matching increasing native offsets, and every normalized/control/DLQ publication
retains that actual raw partition. The strict old-snapshot-after-v3 negative remains executable.
Receipts `erp-semantic-cloud-repaired-v5.json` and its infrastructure pair preserve observed digests,
full coordinates/wire and successful owned-resource retirement. This is the repaired cloud node,
not cloud/edge equivalence or complete capacity qualification.

Scoped transport/default checks21, failure-observer actual PostgreSQL gate1 and qualification
mechanics6 passed; current named selection collects195 cases. The existing named serial candidate
now reruns all mandatory stages under unchanged2s/4global/2installation/30soutage/60sdrain and
aggregate1MiB/16items bounds. No cache, stale suppression or single-partition substitute was added.
Image709…75c0 remains byte-matched to its actual maintained selected sources; central-only affinity
changes require no artificial edge rebuild. Whole-operation optimization remains unclaimed.


### Candidate-v4 matched semantic and cloud capacity results

Both actual native semantic stages passed. Executing the existing `compare_profiles` against their
retained receipts verifies all28 raw coordinates and complete normalized/control/DLQ wire digests
equal, plus the expected canonical material digest. The compact
`qualification-v4/semantic-comparison-observed.json` binds both receipt hashes; models called0.

Complete cloud capacity passed:64 provider reads/pages/objects,512 durable revisions, actual
concurrency4global/2perinstallation, maximum operational live scheduling1.764208s≤2, exact raw
digest040a20…70539 and canonical materialc2b164…3f34d. Observed operation142.832813s and capture
9.583669s include their declared setup/native-readiness and durable completion boundaries. These
are bounded-profile observations; no total-latency acceptance target or optimization claim exists.
The final actual edge512/outage/restart/spool/drain profile is running; all-core qualification
remains open until its results and the named target's full comparisons/pin checks pass.


### Candidate-v4 complete edge failure retained; attribution diagnostic before repair

The complete edge operation produced64 exact raw objects/captures and512 expected durable
revisions with matching digests, actual30.032751s outage, same-artifact kill/restart,14.511036s
drain and conservative aggregate4items/19190bytes spool peak. Total191.004543s. The unchanged
2s live gate FAILED at5.088696s; qualification-v4 ends OPEN. All inputs/sources/image/full traces,
JUnit and cleanup receipts remain versioned. No whole-operation optimization claim exists.

Worst companyA parties-live: nominal native nexteligibility restore+.069391s, previous pending
ACK+3.296614s, next job+4.859925s, provider admission+5.158087s. Transport failures recur at10s
POST deadline+1s retry and leave an outstanding request until restore+2.243494s. Exact native
custody/CAS/release availability is not retained: next_eligible_at is frozen before custody;
updated_at uses caller time before transaction/commit and resource updates overwrite it. Do not
replace eligibility with ACK time or declare the first3.227s irreducible.

Before any semantic repair, add only bounded content-free observation at the existing private
qualification central process: completion entry/return, executor custody stages, actual native
advance_cursor return and release_lease return. Preserve/delegate every original method and
exception; add no schema, service, role, secret, policy, provider operation or edge-artifact change.
A small actual private/outage capture diagnostic uses the same native owners and current image
with existing event records, without a competing full benchmark. This separates native completion
from residual transport/retry and FIFO delay. Keep2s/4global/2installation and all agreed full
profile bounds unchanged; a later repair still requires the identical full64/512 operation.


### Evidenced completion-transport repair lifecycle (before implementation)

The actual16-page/outage attribution probe passed with the unchanged709 artifact and exactly16
provider reads/commits. All four initial native cursor transactions returned by restore+.449s;
lease release and completion returned by+.471s. Edge ACKs arrived+2.57..3.19s, leaving2.11..2.72s
of avoidable residual HTTP wait/retry after native completion. The original immutable bytes and
current-authority/cursor owners are correct. Preserve baseline/compact/full source/retirement
receipts; this does not retroactively attribute the earlier complete run's unmeasured native span.

Modify only ErpGatewayClient.post completion transport: allow its existing encrypted /complete
request to remain connected across the already-approved30s interruption plus an engineering10s
response grace, capped40s (within assignmentTTL60s and unchanged runner120s deadline).
Other four routes remain10s; provider timeout/three-attempt budgets, native publisher deadline30s,
leases/authority/CAS/ACK/spool bounds and all agreed numeric gates remain unchanged. This is a
synthetic gateway engineering choice, not human approval of a new provider allowance or real
runtime policy. An intact connection avoids unnecessary duplicate upload requests after recovery.
No new contract field, schema, migration, service, registry, configuration flag or alternate route.
Rebuild/pin the actual edge artifact because selected edge.py changes. Existing server, payload,
identity, expiry and matching-ACK checks remain deliberately preserved. Delete/retire no history.

Require exact route-timeout component controls, same actual16-page30s outage with native-return→
ACK gap/duplicate-request work counts, then the identical complete64/512 edge operation under2s.
Do not change FIFO/quota policy simultaneously: first measure this largest evidenced avoidable
span; the retained1.563s queue span remains a separate candidate if the full gate still fails.
Only after the current complete profile passes run the unchanged named full qualification target.

The implementation inventory corrected an initial prose assumption immediately: native Kafka
publish_timeout_seconds is30s, not10s. Completion40s is an engineering response-grace choice,
not a guarantee that30s outage plus the entire native30s maximum fits40s. Native deadline30,
assignment60 and operator120 remain unchanged; retry/recovery still handles a timed-out response.


### Transport-only full operation measured;2s remains open

The16-page native correction reduced uninterrupted completion requests from2 to1, removed all
transport deferrals, and reduced native-return→ACK delay from2.11..2.72s to.0015...0414s. Exactly16
provider reads/commits and the original4/2 caps remained. Same complete64/512 edge operation then
finished with exact expected digests and preserved outage/restart/spool/drain behavior, but live
2.139536s still FAILS2s (prior5.088696s). Total181.014894s, outage30.030926s, drain12.209319s.
This is a measured local transport correction, not all-core or whole-operation optimization.

Worst remaining companyB products-live: previous ACK restore+.438s; pending invoice/inventory
then forced backfill job+1.132..1.903s; products job+1.903s→provider+2.209257s against nominal
eligibility+.069721s. Other companyB live resources repeat2.09s delays. The remaining pattern is
queue-share interference, independently of the now-absent timeout recovery. Preserve the full
transport candidate profile/infrastructure and original source/artifact pins before any scheduler
change; both numeric target and workload remain fixed.


### Edge fresh-dispatch fairness lifecycle (before implementation)

Violated requirement: same complete64/512 operation still has live2.139536s>2 after removing
transport deferrals. Existing forced backfill held a worker.770539s before the oldest queued
products-live admission. Add no eligibility protocol/DB read or clock adjustment. Change only
the selected edge launcher's engineering share from4dequeues:1backfill to8fresh live capture
dispatches:1backfill, bounded and work-conserving. Completed startup spool uploads do not consume
fresh-read quota; uncaptured reservations still do. Reuse exactly the existing startup pending
scan and queue lock; no per-dispatch decrypt scan/cache, new model/API/config/flag/schema/service/
registry/migration/role/secret/policy allowance. Cloud4:1 already passes and stays unchanged.

Affected active callers: actual edge Docker agent entrypoint; PrivateErpTopology.create_worker
(semantic1worker/14pages, capacity2/32), direct built-artifact kill/restart1/1, private1/1 and
partial attribution2/8. Preserve exact configuration/payload shape, bare-kind semantic FIFO,
2worker installation bound, slots/page/group counters, requeue/retry/ACK/expiry/fresh native
guards and all approved corpus/bounds. Supersede only edge dequeue-based4:1 accounting; delete
no provider, contract, historical artifact or migration. Rebuild/pin actual launcher artifact.

First execute a small RED gate through the actual original entrypoint loop with only I/O boundary
stubs: completed-vs-uncaptured startup reservation, exact fresh quota, finite backfill progress
while live remains,32ACKs and no additional startup scan. Then patch/green and run the identical
complete actual64/512 edge gate. Do not claim2s or operation optimization from component counts.
The final unchanged named target still requires both capacity profiles/exact28/current pins.


### Eight-live full operation still fails; preserve margin instead of rounding

The actual8fresh-live:1backfill artifact completed64/512 with expected digests, outage30.029223s,
drain12.026786s, aggregate4items/19154bytes, zero transport deferrals and total184.485738s.
Maximum live2.000760587s still FAILS2s; do not round or repeat unchanged runs until one passes.
Worst companyB inventory nextcursor nominal eligibility restore+2.360817s→admission+4.361578s.
The forced backfill at+2.567914..3.266659s occupies a worker while older live resources queue;
other near-limit resources confirm inadequate scheduling margin. Full v6 profile/retirement
receipts and f84… artifact/source/RED/GREEN receipts are preserved unchanged.

Smallest next engineering selection:12fresh-live:1backfill, retaining upload-only exclusion, same
one startup scan/locks/slots/2workers and every human-approved bound. This remains a finite
backfill opportunity after at most12fresh live captures; the same full mixed workload must prove
backfill begins while live remains and every backfill cursor completes. It changes no page,
provider effort, count, timestamp definition or target. No new metadata/protocol/registry/schema/
service/role/secret/allowance; cloud4:1 stays unchanged. Replace only the inadequate8quantum;
preserve historical artifacts and add actual-launcher RED/green before rebuilding. Require the
identical full64/512 gate with real margin, then the named whole-core target. This is a local
engineering scheduling choice, not a human profile amendment or production fairness claim.


### Complete quantum12 edge operation passed; final named candidate-v5 begins

Actual image158a3e26…df824e completed the same64-page/512-record edge workload with exact
expected raw/canonical digests. Maximum credential-inclusive operational live scheduling
1.907239s≤2; actual30.037466s outage, same-image process restart,12.140230s drain and conservative
aggregate4items/19226bytes spool peak passed. Actual provider reads64/global4/installation2,
zero transport deferrals and backfill progress before the last live admission were checked.
Observed full operation180.561770s is not a declared whole-operation optimization/SLO claim.
The former5.088696/2.139536/2.000761 failures remain preserved; none was rounded or discarded.

Current source, actual artifact and operator documentation are frozen for the named serial
`make qualify-erp-core` candidate-v5. It must freshly pass all mandatory stages, both complete
capacity profiles and exact28 comparison on these same pins, with zero mandatory skips. Earlier
standalone profile passage does not yet establish all20 final qualification.


### Final-v5 failure retained; fenced native position read lifecycle (before implementation)

Final-v5 freshly passed static, usableleader15, focused182, controlled identity recovery, native
offset recovery, exact28semantic comparison and cloud512/live1.868851s. Its complete current
edge64/512 still FAILED live2.060947s despite standalone1.907239s. Outage30.031295s, drain12.317435s,
aggregate4items/19154bytes and exact durable results passed. Full target remains OPEN; preserve
all203 selected-case evidence, failed profile/source/image/runtime pins and cleanup receipts.
Keep quantum12 fixed; do not tune another share or repeat unchanged runs for a lucky pass.

Concrete duplicate work at the existing native owner: gateway._issue and public executor.complete
each perform resource_for_lease followed by cursor, opening2 connections and executing4 SELECTs
for the same installation/resource row. Existing assert_lease already returns the needed cursor
in1connection/2SELECTs, so gateway uses that existing API. Public completion also needs the exact
native resource range/enabled fields; add only leased_resource_position to PostgresAcquisitionState
returning the existing Resource and Cursor DTOs from the same freshly fenced row. Preserve literal
aware-clock/authority validation, current-installation(require_ready=True) FOR SHARE, _lease_row,
_assert_lease_row and both native conversions. This is one logical authorized metadata read, not
a retained permission cache; later provider/custody guards and prepare/receipt/CAS/release remain
fresh and unchanged. Independent canonical review confirmed the second old cursor read adds no
new expiry clock or I/O grant. No schema/migration/role/secret/config/registry/DTO-field change.

Modify only those2 ERP callers. Preserve cloudprocess_one and its existing1resource/1cursor/1attempt
workcount witness, all other native resource_for_lease/cursor/assert_lease callers, and existing
V1/V2/V3 capture helpers. The inventoried callers include GitHub/Jira/Grafana/Notion/Gmail/Calendar/
Drive/Slack/Telegram/Fireflies/Ashby/Figma/Discord and source activation; none is promoted to the new
API. No obsolete public method is retired or compatibility bridge added.

Before patch execute an actual-owned-PG counter witness: old pair2connections/4SELECTs; existing
assert_lease1/2 with identical cursor. Then new API1/2 with identical resource/cursor, exact caller
wiring and fresh foreign/expired/generation/pause/fence denials plus corrected positives. Counters
record no SQL values/DSN. After native focused gates freeze central sources (edgeimage158 unchanged)
and rerun the identical complete edge64/512 then final named whole-core gate. No total-latency
optimization/production claim is authorized by helper work counts.


### Native position correction and complete profile passed; final-v6 frozen

Pre-patch actual native owner baseline2connections/4SELECTs was preserved. New live/backfill
resource/cursor reads return the exact same DTOs in1connection/2SELECTs. Fourteen native focused
cases passed: five fresh authority/expiry/fence denials with explicit correction, active caller
wiring, native cursor completion, unchanged cloud reconstruction counts and original completion
forgery/conflict controls. Existing image158…824e selected files remain unchanged and verified.

The first subsequent attempt failed before workers/captures on the fresh broker's final topic
manifest verification; exact missing/unexpected counts were not captured. Its fail-closed result
and successful retirement are retained, with no causal/reduced-incidence claim. One unchanged
fresh attempt entered the actual workload and passed all64/512 results: maximum operational live
1.804400s≤2, outage30.029591s, drain10.546723s, aggregate4items/19226bytes and exact digests; total
176.781434s. This is the complete bounded profile, not an all-core or total-optimization claim.

Final named candidate-v6 now freezes these sources and includes explicit current native work-count
and attribution receipts in the existing stage environment/receipt inventory. It still executes
every mandatory case freshly, both full profiles and exact28 comparison; missing/skip/open data
fails. All20 final qualification and closeout remain open until this run finishes.


### Final candidate-v6 qualification and lifecycle closeout

Executed `make qualify-erp-core ERP_CORE_OUTPUT=docs/reports/artifacts/erp-ingestion-core-20261125/qualification-v6`
exited0: all20 ERP-C01–20 rows,8stages and211 executed cases passed with zero failures/errors/skips.
The final receipt and independent source verification bind actual runtimes, model selections,
corpus, selected source hashes and unchanged edge image158a3e26…df824e. All8 infrastructure child
processes exited0 and retired their owned resources. No application tests were rerun for final
report/record edits.

| Complete retained operation | Live admission maximum | Complete wall | Other observed bounds |
|---|---:|---:|---|
| Cloud64pages/512records | 1.915004s≤2s | 139.759241566s |64 provider reads;global4/installation2 |
| Actual edge64pages/512records | 1.694838566s≤2s |178.815817890s |30.027610501s outage;10.715243760s drain; aggregate4items/19226bytes |

Both profiles have identical raw-input digest
`040a20ea8bc3a9c8470147823b5a911fb7c09d308914db146f0b5ee0b5700539` and canonical-material digest
`c2b1646a2c51a6a42fbe11a5032696291c52527fe4e7557d9bf368148203f34d`.
The exact28-page comparison includes complete raw coordinates and normalized/control/DLQ wires
with lineage, plus canonical material; no stripped semantic-only substitution. Its raw coordinate
digest is `bbf3d97fbbe4517ca0b20684145bb0256b77d9ffd912af1af46002737f3d13b2`, full-wire digest
`9c14deec064b4590dbb73842fcbb1d856ab32f6280e5bb0926babd00c91b9a21`.
Operational admission includes credential resolution through the final pre-provider hook; setup,
full eligible ages, outage and whole-operation wall remain separately retained. No declared
whole-operation numeric optimization target existed; these measurements do not qualify such a claim.

Requirement→affected paths→executed proof→remaining gaps is consolidated in the reviewed
[proof map](erp-ingestion-core-proof-map-20261125.md). Current production environment onboarding,
poll/normalizer/Evidence registration remains unchanged; qualification executes existing role
composition. Full target release admission retains inherited WhatsApp inventory debt. Original
intermittent callback-identity and distinct startup-v8 topic-drift causes remain UNISOLATED;
controlled native rejection→object correction→canonical convergence passed without a lower-incidence
claim. Provider selection, live calls and deployment require their separately reviewed scope.

Removed now: six superseded owned edge images, all completed owned stage containers/networks and
synthetic catalogs through their OID/client-checked fixtures. Retained: the exact qualified image,
historical migrations, failed bundles/receipts, compact model/source/runtime evidence and unrelated
or unclassified Docker images/build cache. No full database copy was made. Final host inventory
found zero owned containers/networks; free space was9.248GiB. Exact resource checks and image IDs
are in `owned-resource-closeout-v1.json`; final source/qualification verification is in
`final-source-verification-v1.json` under this report's artifact directory. No temporary dual
architecture, feature flag or obsolete active ERP contract remains. Existing provider APIs and
public completion paths are intentionally preserved.

Records reconciled: journey current position and dated implementation entry; material decisions;
reusable ordering/readiness/acknowledgement lessons; explicit provider-integration TODO status.
The provider handoff is a prepared draft requiring human review and a separate approved integration
plan. Final Git commit/status and no-push/no-PR closeout are reported with delivery, avoiding a
self-referential commit hash in the tracked report.
