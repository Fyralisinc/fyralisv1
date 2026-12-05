# ERP ingestion core: observed proof map, 2026-11-25

**Current reviewed result: provider-free ERP core QUALIFIED on candidate-v6.**
The final [qualification receipt](artifacts/erp-ingestion-core-20261125/qualification-v6/qualification.json) passes all20 mandatory rows,
8of8 serial qualification stages and211 executed cases with zero failures/errors/skips. All eight owned
infrastructure receipts record child exit0 and retirement=true. The
[matched semantic comparison](artifacts/erp-ingestion-core-20261125/qualification-v6/semantic-comparison-observed.json) proves exact28-page
cloud/edge raw coordinates, complete normalized wires/lineage and canonical material equality;
both complete64-page/512-record profiles also match raw and canonical digests.
[Candidate pins](artifacts/erp-ingestion-core-20261125/qualification-v6/candidate-pins.json) and the
[active route inventory](artifacts/erp-ingestion-core-20261125/qualification-v6/route-inventory.json) bind this result to the executed candidate.

| Final complete profile | Credential-inclusive operational live maximum | Measured complete operation | Other observed approved bounds |
|---|---:|---:|---|
| Cloud64pages/512records | 1.915004s≤2s | 139.759241566s | 64 provider reads;4global/2installation; exact durable results |
| Edge64pages/512records | 1.694838566s≤2s | 178.815817890s |30.027610501s outage;10.715243760s drain; aggregate spool4items/19226bytes; same-artifact restart |

Current edge image is
`sha256:158a3e26601aeadda7430652d279ad69588c2d5089fe66f938d0136fa0df824e`,
actual Python3.11.16; central native execution uses Python3.12.13. Completion transport40s,
other gateway routes10s, native publish30s, assignment60s and runner120s remain separate bounds.
The edge uses12fresh-live:1backfill with completed startup uploads excluded from fresh-read quota;
all human-approved2s/4global/2installation/30soutage/60sdrain/1MiB/16item bounds remain unchanged.
The2s measure includes local credential resolution through `provider_admitted`, from operational
eligibility after actual readiness/restoration when applicable. Full native eligible age, setup,
outage and complete-operation duration remain separately reported; this is not a2s full-age claim.

This is **provider-free integration qualification**, not deployment, live-provider, production,
sustained reliability or declared total-performance/whole-operation optimization qualification.
Production onboarding and poll/normalizer/Evidence environment registrations remain unchanged;
the inherited full release-admission WhatsApp inventory debt remains open. Component and native-PG
redrive witnesses remain distinct from actual profile Kafka/canonical traces. Canonical custody is
pending grounding; separate explicit completed-grounding fixtures prove release checks without
inventing a synthetic grounding runtime or Think path.

Original intermittent callback-identity cause remains **UNISOLATED**: actual rejection containment,
immutable-object correction and duplicate canonical convergence passed, without a reduced-incidence
claim. The distinct startup-v8 `KafkaTopicDrift` cause also remains **UNISOLATED** because exact
missing/unexpected set counts were not captured; one unchanged fresh success did not close it.
All failed timing baselines, artifacts and historical receipts remain preserved below.

**Administrative resource closeout verified:** all owned containers/networks are absent; six
superseded owned edge images were retired after consumer checks, with the qualified image retained.
`owned-resource-closeout-v1.json` records the exact inventory and9.248GiB free space. Final source
verification remains matching. Records are reconciled; the branch commit/git report accompanies
final delivery. Historical receipts and unrelated/unclassified images/cache remain preserved.
No provider selection, authentication/client implementation, paid/live call, rollout or push is
approved by this result. The separate provider handoff remains subject to its explicit plan approval.

This map supplements [the implementation report](erp-ingestion-core-20261125.md) and
[ERP-C01–20 criteria](../architecture/erp-ingestion-core-implementation-plan.md). The current lead
and table are authoritative; later sections are preserved **HISTORICAL** observations and scopes.

## Status and evidence rules

**Historical native** means an executed Phase 1/2 or focused native witness exists; later code,
migration, grants and edge-artifact changes still need the final matched candidate run.
**Component** means an in-memory adapter or bounded helper assertion, even if PostgreSQL also runs.
**Existing, pending** in the historical sections describes that earlier audit state; the current table supersedes it.
An infrastructure child exit of zero is evidence for its recorded invocation, not a substitute for
application counts, digests, exact selected-node/source pins or absence of mandatory skips.

All receipt names below are relative to
[`artifacts/erp-ingestion-core-20261125/`](artifacts/erp-ingestion-core-20261125/).
The short file aliases expand to these exact paths; `file::node` denotes a real pytest node:

| Alias | File |
|---|---|
| A | `tests/connectors/test_erp_acquisition_postgres.py` |
| N | `tests/connectors/test_erp_synthetic_normalization.py` |
| B | `tests/e2e/test_erp_synthetic_backbone.py` |
| E | `tests/connectors/test_erp_edge.py` |
| S | `tests/connectors/test_erp_scheduling_postgres.py` |
| U | `tests/app/test_erp_synthetic_authority_postgres.py` |
| F | `tests/connectors/test_erp_synthetic.py` |
| P | `tests/connectors/test_erp_private_network.py` |
| R | `tests/deployment/test_erp_synthetic_role_boundaries.py` |
| C | `tests/e2e/test_erp_synthetic_capacity.py` |
| Q | `tests/e2e/test_erp_synthetic_equivalence.py` |
| O | `tests/connectors/test_erp_operability_postgres.py` |

## Current ERP-C01–20 proof map — reviewed candidate-v6

All20 results below are **PASS at the stated provider-free scope**. Full selected parameterized
witnesses, stage receipts and additional comparison requirements remain in qualification.json.
Final record/cleanup/git closeout is separate and remains pending until the master reports it.

| ID / result | Exact existing witnesses | Current retained evidence | Proved scope / remaining limits |
|---|---|---|---|
| C01 Installation isolation — PASS | `A::test_installation_isolation`; `E::test_company_b_certificate_cannot_read_company_a` | [focused/tests.xml](artifacts/erp-ingestion-core-20261125/qualification-v6/focused/tests.xml) | Own path succeeds; cross-installation/company requests deny. |
| C02 Generation fencing — PASS | `A::test_generation_fence_before_io_and_custody`; `E::test_gateway_process_kill_releases_permit_and_restart_fences_old_assignment` | [focused/tests.xml](artifacts/erp-ingestion-core-20261125/qualification-v6/focused/tests.xml) | Fresh native fencing and actual gateway process recovery; no stale I/O grant. |
| C03 Bounds — PASS | `F::test_bounds_and_typed_failures`; `A::test_completion_revalidates_exact_untrusted_bytes` | [focused/tests.xml](artifacts/erp-ingestion-core-20261125/qualification-v6/focused/tests.xml) | Assignment/resource/lane/expiry/page/record/byte limits and typed rejection. |
| C04 Exact raw custody — PASS | `A::test_real_v3_exact_custody` | [focused/tests.xml](artifacts/erp-ingestion-core-20261125/qualification-v6/focused/tests.xml); [focused/raw-application.json](artifacts/erp-ingestion-core-20261125/qualification-v6/focused/raw-application.json) | Actual PostgreSQL, HTTPS/SSE-KMS S3 and mTLS Kafka exact bytes/identity/receipts. |
| C05 Cursor last — PASS | `A::test_acquisition_crash_recovery`; `A::test_real_v3_exact_custody` | [focused/tests.xml](artifacts/erp-ingestion-core-20261125/qualification-v6/focused/tests.xml); [focused/raw-application.json](artifacts/erp-ingestion-core-20261125/qualification-v6/focused/raw-application.json) | Custody/publication before cursor CAS; injected executor stops are distinct from process kills. |
| C06 Duplicate/conflict and identity correction — PASS | `E::test_mtls_edge_native_encrypted_custody`; `E::test_concurrent_duplicate_uploads_share_one_durable_receipt`; `tests/connectors/test_erp_delivery_identity_recovery.py::test_native_delivery_identity_rejection_then_object_recovery_and_canonical_convergence` | [focused/tests.xml](artifacts/erp-ingestion-core-20261125/qualification-v6/focused/tests.xml); [delivery-identity-recovery/delivery-identity-recovery.json](artifacts/erp-ingestion-core-20261125/qualification-v6/delivery-identity-recovery/delivery-identity-recovery.json) | Changed-byte containment, matching duplicate ACK and controlled native rejection→object recovery→two raw publications→one revision. Original intermittent cause UNISOLATED. |
| C07 Deterministic replay — PASS | `N::test_complete_semantic_corpus_is_strict_deterministic_and_credential_free`; `N::test_fresh_process_replay_without_provider_credentials_is_byte_identical` | [focused/tests.xml](artifacts/erp-ingestion-core-20261125/qualification-v6/focused/tests.xml); [semantic-cloud/profile.json](artifacts/erp-ingestion-core-20261125/qualification-v6/semantic-cloud/profile.json) | Fresh-process credential-free replay; full lineage and producer versions retained. |
| C08 No silent drop — PASS | `Q::test_cloud_semantic_profile` | [semantic-cloud/tests.xml](artifacts/erp-ingestion-core-20261125/qualification-v6/semantic-cloud/tests.xml); [semantic-cloud/profile.json](artifacts/erp-ingestion-core-20261125/qualification-v6/semantic-cloud/profile.json) | Observed28 raw→18 snapshots+6 transitions+2 controls+2 DLQs; all canonical/control outputs durably accounted. |
| C09 Canonical owner — PASS | `R::test_erp_native_roles_complete_without_acquisition_canonical_write_authority` | [focused/tests.xml](artifacts/erp-ingestion-core-20261125/qualification-v6/focused/tests.xml) | Sole existing writers, explicit canonical/authority connections and actual scoped role denials. Full release admission/deployment debt remains open. |
| C10 Offset recovery — PASS | `B::test_cloud_complete_corpus_and_both_native_offset_restarts` | [offset-recovery/tests.xml](artifacts/erp-ingestion-core-20261125/qualification-v6/offset-recovery/tests.xml); [offset-recovery/offset-application.json](artifacts/erp-ingestion-core-20261125/qualification-v6/offset-recovery/offset-application.json) | Actual same-group consumers reconstructed after publish/commit-before-offset; not an OS-killed canonical host proof. |
| C11 Cloud corpus — PASS | `Q::test_cloud_semantic_profile` | [semantic-cloud/tests.xml](artifacts/erp-ingestion-core-20261125/qualification-v6/semantic-cloud/tests.xml); [semantic-cloud/profile.json](artifacts/erp-ingestion-core-20261125/qualification-v6/semantic-cloud/profile.json) | Current candidate cloud28 exact raw/canonical results; pending-grounding custody remains separate from release fixtures. |
| C12 Exact edge equivalence — PASS | `Q::test_edge_semantic_profile` | [semantic-edge/tests.xml](artifacts/erp-ingestion-core-20261125/qualification-v6/semantic-edge/tests.xml); [semantic-comparison-observed.json](artifacts/erp-ingestion-core-20261125/qualification-v6/semantic-comparison-observed.json) | Both actual28 profiles match full raw coordinates, normalized wire/lineage and canonical material digest; no stripped-lineage substitute. |
| C13 Outage/spool — PASS | `C::test_edge_approved_capacity_outage_and_process_restart` | [capacity-edge/tests.xml](artifacts/erp-ingestion-core-20261125/qualification-v6/capacity-edge/tests.xml); [capacity-edge/profile.json](artifacts/erp-ingestion-core-20261125/qualification-v6/capacity-edge/profile.json) | Actual30.027610501s outage, same-artifact restart, encrypted bounded spool and10.715243760s drain; no lost bytes. |
| C14 Live/backfill and native work — PASS | `C::test_cloud_approved_capacity_profile`; `A::test_native_lease_position_old_api_work_baseline`; `A::test_native_combined_lease_position_exact_results_and_select_bound`; `A::test_combined_position_rejects_fresh_authority_change_and_explicit_correction`; `A::test_gateway_issue_and_public_complete_use_single_position_owner` | [capacity-cloud/tests.xml](artifacts/erp-ingestion-core-20261125/qualification-v6/capacity-cloud/tests.xml); [capacity-cloud/profile.json](artifacts/erp-ingestion-core-20261125/qualification-v6/capacity-cloud/profile.json); [focused/position-baseline.json](artifacts/erp-ingestion-core-20261125/qualification-v6/focused/position-baseline.json); [focused/position-combined.json](artifacts/erp-ingestion-core-20261125/qualification-v6/focused/position-combined.json) | Actual4global/2installation, independent lanes/backfill progress; cloud1.915004s and edge1.694838566s operational admission≤2. Native baseline2connections/4SELECT→1/2, exact LIVE/BF tuples and fresh-denial/correction witnesses; all later fences unchanged. |
| C15 Fault/correction — PASS | `E::test_remote_failure_feedback_explicit_correction_native_completion`; `S::test_transient_budget_survives_restart_exhausts_and_explicit_correction_completes` | [focused/tests.xml](artifacts/erp-ingestion-core-20261125/qualification-v6/focused/tests.xml) | Durable per-cursor≤3 attempts,1/2/4s deadlines, action-required persistence and explicit corrected native completion. |
| C16 Lifecycle/access — PASS | `U::test_actual_release_reloads_authority_after_canonical_custody`; `U::test_resource_withdrawal_fences_only_affected_read_and_atomic_batch_ack` | [focused/tests.xml](artifacts/erp-ingestion-core-20261125/qualification-v6/focused/tests.xml) | Strict stale/conflict checks, native pre-reevaluation read/claim/ACK denial, unaffected and corrected positives; no authority bypass. |
| C17 Security/privacy — PASS | `F::test_malformed_error_traceback_is_content_free`; `E::test_built_edge_clears_poisoned_central_environment_and_dependencies` | [focused/tests.xml](artifacts/erp-ingestion-core-20261125/qualification-v6/focused/tests.xml); [focused/private-application.json](artifacts/erp-ingestion-core-20261125/qualification-v6/focused/private-application.json) | Actual test encryption/trust/credential-dependency/privacy controls. No production security audit claim; historical fabricated business diagnostics are separate. |
| C18 Operability — PASS | `O::test_native_health_fault_stale_correction_and_reconciliation`; `O::test_confirmed_trace_dlq_redrive_and_privacy` | [focused/tests.xml](artifacts/erp-ingestion-core-20261125/qualification-v6/focused/tests.xml); [capacity-edge/profile.json](artifacts/erp-ingestion-core-20261125/qualification-v6/capacity-edge/profile.json) | Actual profile lag/age/receipt joins and bounded process-local counters; deliberate drift/correction and fault/stale/redrive positives. Dedicated redrive adapter/native-PG scope remains distinct; no persistent-monitoring claim. |
| C19 Capacity — PASS | `C::test_edge_approved_capacity_outage_and_process_restart` | [capacity-edge/tests.xml](artifacts/erp-ingestion-core-20261125/qualification-v6/capacity-edge/tests.xml); [capacity-edge/profile.json](artifacts/erp-ingestion-core-20261125/qualification-v6/capacity-edge/profile.json) | Both complete64/512 profiles pass exact raw/canonical digests and unchanged bounds. Measured complete durations are139.759241566s/178.815817890s, not a total-performance optimization/SLO claim. |
| C20 Lifecycle/route — PASS | `tests/app/test_erp_synthetic_poll_role.py::test_retained_workload_dispatches_once_through_existing_poll_backfill_role` | [route-inventory.json](artifacts/erp-ingestion-core-20261125/qualification-v6/route-inventory.json); [contracts](artifacts/erp-ingestion-core-20261125/qualification-v6/static/contracts.log); [consolidation](artifacts/erp-ingestion-core-20261125/qualification-v6/static/consolidation.log) | Existing poll/backfill RoleProcess qualification route and sole native writers; only public complete→leased_resource_position and gateway issue→existing assert_lease metadata calls changed. Cloud process_one/default APIs/providers remain; production roots unchanged; historical evidence preserved. |


## HISTORICAL — C18 focused observations and remaining integration assertions

The new `operability.py` reads at most eight resources/64 retained captures per explicit fabricated
installation, selecting no credential, cursor or business field. It exposes native eligible-work
age, latest durable cursor-progress age (unknown before first progress), rate/eligibility delays,
and independent expected-vs-durable capture/revision reconciliation. Process-local observer labels
are limited to4resources ×2lanes ×6events. Explicit confirmed outcome hooks make no persistent
counter or automatic production-instrumentation claim.

`O::test_native_health_fault_stale_correction_and_reconciliation` observed native ages7s/9s,
rate delay1s, no read during deferral, corrected acquisition, native stale-lease rejection, and an
independent digest/revision mismatch yielding `reconcile_required` before corrected `healthy`.
`O::test_confirmed_trace_dlq_redrive_and_privacy` executed the sole existing redrive owner after an
explicit adapter-registration correction, confirmed its audit without recommitting raw offset,
then used the actual PostgreSQL EvidenceCoordinator worker to complete the full receipt join.
It rejects missing durable outputs and checks payload/credential/token absence in snapshots and
captured logs. The confirmed normalization broker here is an in-memory adapter; full profiles
must compose the same observer with their actual Kafka confirmation/durable receipts.

Use the existing `tests/support/erp_capacity.py` owner and capacity/equivalence nodes,
not a telemetry framework or unrelated suite. These are proposed assertion labels, **not existing
pytest nodes or executed proof**:

- **`native_lag_and_age`**: sample actual Kafka high-watermark minus matching committed offset,
  raw oldest-uncommitted capture age and native eligible/cursor age before/during/after drain.
  Report observed maxima and final zero lag. The latest helper now derives initial raw and
  normalized lag from actual watermark/commit positions, replacing earlier workload/batch-size
  proxies. That new calculation still needs final execution; oldest raw age remains to be integrated; native eligibility/progress age now passes the focused O witness and must be included in profile snapshots.
- **`native_fault_observation`**: after actual rate-limit and stale-generation/lease rejection,
  observe bounded outcome counter deltas and next-eligible deadline; show no additional provider
  I/O before eligibility and corrected native completion. The focused O witness now measures positive fault/stale counters; it does not demonstrate every active cloud/edge path invokes the observer.
- **`native_dlq_redrive`**: observe exactly the two malformed semantic DLQ publications, then use
  the existing authorized raw redrive owner for explicit corrected replay and confirm durable
  receipt/offset/result with zero unexpected provider reads. Keep immutable original bytes and
  original failure receipt. The focused O witness now proves resolved redrive/audit and canonical completion with a confirmed broker adapter; retained malformed-corpus native Kafka redrive remains a distinct unexecuted integration boundary.
- **`native_spool_age`**: sample actual retained encrypted spool items/bytes/oldest capture age
  across the30s outage and drain; verify health rises then returns to zero without losing data.
  `health()` now exposes oldest age; existence of that field is not an executed age observation.
- **`native_reconciliation_drift`**: compute differences between independent manifest expected
  identities/revisions/fields, native capture receipts, observed outputs and durable canonical
  receipts. Introduce one scoped missing/extra fixture observation and prove a nonzero detected
  difference, then exact zero after completion. The latest helper replaced literal zero with raw-page/revision/object count differences and
  independent expected field assertions. The scoped O witness now proves nonzero actionable digest/revision drift and correction. Full-profile execution remains pending; preserve early assertion failure as actionable drift rather than emitting false zero.
- **`native_trace_join`**: verify every acquired capture's generation/resource/lease/fence/attempt
  joins its exact object/message position, normalized/control/DLQ output and matching durable
  outcome. Keep identity in content-free traces, never metric labels; account for DLQ's distinct
  durable boundary rather than inventing canonical Evidence for malformed data.

## HISTORICAL — Qualification boundaries and current command

`make test-erp-core-phase1` runs cloud fixture/acquisition checks and cannot qualify the complete
core. The newly wired `make qualify-erp-core ERP_CORE_OUTPUT=<new-directory>` is the serial
C01–20 command; its full passing execution is not yet retained at this snapshot.
The final target must fail on missing mandatory infrastructure/skipped mandatory nodes, bind exact
candidate source/migration/image/edge artifact and corpus pins, and retain application receipts.
The master owns that target and serial native/private/capacity execution; this audit ran no tests.

The approved capacity manifest is
`b47bf04d5fa377f2c3408803b9f0e2a7a944299fbd4f4d29a1256e52400769f1`:
2companies ×4resources ×2lanes ×32records=512, 64pages, page≤64KiB, global4/install2,
spool≤1MiB/16entries, outage30s, drain≤60s, operational live scheduling≤2s. The semantic manifest is
`17c93588d9b7cacf14a278eedc1e3fcdbbf3686a184bae69d1bb4a60cba5790e`:
28raw pages →18snapshots/6transitions/2controls/2DLQs, 16items/18revisions; invoice update150.
The fixed2s scheduling endpoint is credential-inclusive `provider_admitted`, after local credential
resolution and final expiry validation, never the earlier gateway `authorized` event. For cloud,
operational eligibility is `max(native next_eligible_at, actual dependency readiness)`; edge uses
the same readiness floor and, for work spanning the controlled central outage, actual restoration.
The receipt separately reports full `provider_admitted - native eligible` age, startup/unavailable
time and the complete operation. A2s operational pass does not claim a2s full age or total latency.

These are independent expected inputs, not observed final results. The superseded invoice corpus
and rejected all-live review history are preserved in the implementation report.

Receipts contain fabricated identifiers, hashes, coordinates and counts; they must not contain
credentials or business payload. Fabricated resource bytes live in the explicit fixture directory;
content-free receipts and actual fixture payloads are different artifact classes. Selected existing
Phase2 receipts include canonical material rows for the fabricated corpus and should not be
represented as a production log-export format.

The new capability, private provider, local TLS topology and edge qualification helper are test
composition. The existing production environment roots were not switched to ERP. Full release
admission still has the inherited migration056 WhatsApp repair-table inventory gap; the scoped
three-role proof deliberately does not bypass that deployment admission or establish production
operation. No generic ERP schema, alternate Evidence writer, synthetic grounding runtime or
Think dependency was introduced.

## HISTORICAL — Reviewed supplemental receipts and lifecycle

During review, the master added actual semantic equivalence/capacity nodes and replaced the
helper's initial lag/drift placeholders with native-coordinate/count calculations. These are
recorded as existing but pending final execution; earlier inspection findings are not current
source defects.

The initial documentation task added this map and eight uniquely named compact JSON files; no existing
receipt was overwritten, runtime file changed, test run or database touched. Safe review checked
JSON contents and excluded DSNs, private keys, central credentials, raw bytes and lease digests:
`authority-bypass-before-v1.json`, `authority-guard-native-v2.json`, `authority-ack-final-v1.json`,
`authority-reads-final-v1.json`, `budget-share-concurrency-v1.json`, `c15-native-correction-v1.json`,
`c15-native-correction-infrastructure-v1.json`, `c15-wire-decode-failure-v1.json`.

The C15 application receipt predates the SHARE-compatible admission amendment; the latter's
focused native concurrency receipt proves that amendment, but only the final matched candidate
run can close their integrated qualification. The authority infrastructure receipts accompany
reported exact focused invocations; they do not themselves embed a full selected-node manifest.
Preserved failed witnesses explain the SQL bypass and strict wire-datetime decoder correction.
Historical migrations, prior receipts and original human pauses remain intact. No cleanup bridge
or runtime flag was added by this documentation task; master tracker/learnings remain master-owned.

## HISTORICAL — C18 implementation amendment

After the initial read-only audit, the master authorized exactly two runtime/test additions:
`src/fyralis/connectors/erp_synthetic/operability.py` and
`tests/connectors/test_erp_operability_postgres.py`. Both focused nodes passed on owned TLS
PostgreSQL; the infrastructure receipt records exit0 and complete owned-resource retirement.
Ruff, formatting and module mypy passed. No schema/table/service/registry, gateway or selected
edge-artifact file changed; all existing writers and the sole redrive owner remain preserved.
The two new compact receipts above preserve exact source hashes and the test-only enum-selector
failure/correction. Master owns full-profile composition and final qualification.

## HISTORICAL — Final C20 active-composition audit (read-only)

The actual role dispatch remains `src/fyralis/app/local_role_entrypoint.py`:

| Active environment root | Actual composition and ERP status |
|---|---|
| `poll-backfill` | `source_poll_runtime_environment.py::compose_environment_source_poll_role_process` loads explicitly enabled approved source-onboarding configuration and existing source pollers. It does not import/register `ErpCloudExecutorV1` or the synthetic mixed runner. |
| `raw-normalizer` | `source_raw_normalizer_runtime_environment.py::compose_environment_source_raw_normalizer_role_process` builds activated-source registrations and calls `ingestion_runtime.py::compose_concrete_raw_normalizer_role_process`. It contains no synthetic registration. |
| `evidence-coordinator` | `source_evidence_runtime_environment.py::compose_environment_native_evidence_role_process`, selected by `compose_configured_evidence_coordinator_process`, builds existing native capabilities and calls `compose_concrete_evidence_coordinator_role_process`. Its canonical/authority database connections remain separate; it contains no synthetic registration. |

The qualification route is explicit rather than silently installed in those production roots:

- Cloud semantic/capacity tests instantiate `ErpCloudExecutorV1` and the bounded mixed runner;
  `tests/support/erp_private_gateway_process.py` instantiates the same executor behind the test
  gateway for private-edge qualification. `gateway.py` delegates central completion to that owner.
- `tests/support/erp_synthetic.py::native_workers` registers exactly
  `erp_synthetic_raw_registration_v1` with `RawNormalizerWorker` and
  `erp_synthetic_evidence_registration_v1` with `EvidenceCoordinatorWorker`. It uses real
  `KafkaManualConsumer`, `KafkaNormalizationBroker` and `PostgresPipelineDeliveryStore`.
  The general helper explicitly passes its admin fixture connection to both database arguments;
  this proves functional owner reuse, while the separate R witness proves scoped role separation.
- Both modes use existing `PostgresAcquisitionState`/`capture_raw_page_v3`/S3/Kafka custody,
  `deliver_raw_message_v1`, canonical `IngestionCoordinator`/`EvidenceLedger` and
  `AuthorizationCoordinator`. `redrive_raw_message_v1` remains the sole redrive owner.
  No acquisition/normalizer writer bypass, alternate canonical table/projector or provider alias
  was found in this named route. The synthetic authority adapter/observer is the explicit seam.
- Shared closed source/topic catalogs and public source-claim contract admit the honest synthetic
  source, and forward057/058 add its reviewed durable bound/current-authority behavior. Catalog
  admission does not imply production environment registration or a deployed ERP service.
  Historical migrations and existing provider branches are preserved, with executable prior-body
  and INVOKER preservation witnesses for058.

The synthetic fixture HTTP service, private provider, gateway process, temporary TLS topology and
edge artifact are qualification components with current consumers in the named tests. They are
intentionally retained for reproducible qualification, not compatibility bridges requiring removal
before provider work. No temporary dual writer or obsolete active ERP route was identified. A future
provider must supply its own approved adapter/authority composition and live gate; it must not alias
itself to `erp_synthetic` or promote the fixture service to production.

### HISTORICAL — Final command now wired, not yet qualified

The master added `make qualify-erp-core ERP_CORE_OUTPUT=<new-directory>`, which invokes
`scripts/qualify_erp_core.py` with runtime evidence. The earlier command-not-wired audit finding is historical and has been corrected in this map. Script existence and static node
mapping do not prove its complete serial run passed. The current retained
`erp-cloud-capacity-infrastructure-v1.json` has child exit1 and cleanup true; it is a failed
qualification witness with successful retirement, not a passing capacity result. New serial
baseline/final-candidate runs remain master-owned; this audit ran none.

### HISTORICAL — Phase5 deliverable gaps against the implementation-plan bullets

1. **Repeat producer/consumer search and remove proved bridges:** the named active-root inventory
   above is complete for this audit; no proved obsolete ERP bridge was found to remove. Bind this
   inventory and final source/artifact pins to the final C20 receipt after serial execution.
2. **Architecture/operator/deployment documentation from observed behavior:** the architecture is
   still a design specification; local runner/edge READMEs describe qualification operation.
   Final observed limits, actual command/output, failure/correction and cleanup handoff must be
   reconciled after the complete gate. The runner README's stale existing-administrator table
   cell was corrected to the current fresh invocation-owned isolated TLS PostgreSQL cluster
   before final runtime-manifest freeze.
   Do not add production deployment claims or require an unrelated deployment suite.
3. **Journey/decision/TODO/learning records:** master owns these records and existing amendments.
   They still need final candidate status, failed-baseline preservation, actual remaining limits
   and cleanup outcome after the full gate. This audit did not edit them.
4. **Separate claim levels:** focused component/native PostgreSQL, historical full provider-free
   integration and final candidate qualification remain distinct here. Target deployment/full
   release admission and live-provider/production operation remain unverified. Preserve the
   inherited WhatsApp repair-table release-inventory debt explicitly.
5. **New provider-integration plan:** the documentation-only
   [provider handoff draft](../plans/erp-provider-integration-handoff-20261125.md) now records the
   actual seam, minimum auth/discovery/paging/normalization contract, roles, runtime-promotion gap
   and exact next approval. It is explicitly BLOCKED until reviewed passage of all C01–20.
   No provider is selected and no auth/client implementation or live/paid call is authorized.
   Final provider-specific planning/approval remains a separate change after core acceptance.

### HISTORICAL — Owned-resource retention and privacy inventory

The current runner creates an empty invocation-owned TLS PostgreSQL cluster, S3/Kafka containers,
network and temporary keys outside the repository; it never copies a source database. The
`tests/conftest.py::owned_postgres_database` fixture records the new database OID, checks exact OID
and active clients before DROP, and verifies catalog absence afterward. `run.py::infrastructure`
checks invocation ownership labels before Docker removal, verifies exact container absence, removes
its owned network and temporary directory, then writes `owned_resources_retired=true` only after
successful cleanup. `PrivateErpTopology.__exit__` removes its named containers/private network and
checks container absence, and deletes its central environment file. Host loss/SIGKILL can bypass
Python finalizers; current-running qualification resources remain intentional consumers until their
own finally/receipt completes. No independent catalog or Docker cleanup was performed by this audit.

Retained successful cleanup evidence includes:

| Receipt family | Recorded cleanup and scope |
|---|---|
| `native-tls-feasibility.json`, `native-tls-feasibility-v2.json`, `native-internal-topology-v1.json` | Owned infrastructure retired; topology/transport feasibility only. |
| `phase1-native-infrastructure.json`, `phase1-native-crash-infrastructure-v2.json` | Retired after actual acquisition/matrix witnesses. Earlier existing-cluster usage is historical. |
| `phase2-native-infrastructure.json`, `phase2-native-final-infrastructure.json`, `phase2-release-infrastructure.json` | Retired after full corpus/release witnesses; not final candidate qualification. |
| `role-boundaries-infrastructure-v3.json`, `edge-mtls-components-v1.json` | Retired after scoped roles/edge components. |
| `c15-native-correction-infrastructure-v1.json`, `budget-share-concurrency-v1.json`, `c18-operability-infrastructure-v2.json` | Retired after focused faults/bounds/operability witnesses. |
| `authority-guard-native-v2.json`, `authority-ack-final-v1.json`, `authority-reads-final-v1.json` | Retired after current-read/claim/ACK guard and correction witnesses. |
| `erp-cloud-capacity-infrastructure-v1.json` | Retired despite child exit1; failed workload evidence deliberately preserved. |

No retained owned database is named as a continuing consumer in these completed receipts. That is
receipt-based retirement evidence, not a claim that this audit queried the current whole host
catalog. The in-progress serial qualification has an active consumer and must not be pruned by
historical-name or age rules. No images, historical receipts or preexisting local data were deleted.

Privacy classes are explicit: `phase2-native-proof.json` and `phase2-native-final-proof.json` contain
historical fabricated canonical material rows, and `corpus-amendment-before/` plus the fixture corpus
contain fabricated business bytes. They remain diagnostic/input evidence, not ordinary operational
receipt formats. New source-pin files contain paths/hashes; new C18, authority, fault and
infrastructure receipts contain finite conditions, identifiers, digests, coordinates/counts and
transport/retirement facts. Final profile helpers omit canonical business rows. A scoped marker
review of retained JSON found no PostgreSQL DSN, PEM private-key block or AWS secret assignment;
that finite check is not a general secret audit or proof about uncaptured raw logs. The C18 test
separately checks payload/token/credential absence from its closed snapshots and captured logs.

Previously verified runtime selection remains gpt-6.1-sol/medium for this specialist. This audit
observed no selection issue, made no model/provider call and changed only this proof-map document.

## HISTORICAL — Native topic-readiness follow-up and finding separation

The current shared-owner amendment is
`connectors/runtime/kafka.py::provision_ingestion_topics_v1`, not a producer data warmup or a
protocol/configuration change. After the existing exact inventory/create/partition/replication
checks, it waits for read-only `ListOffsets(latest)` results for **every configured catalog
partition**, under one cumulative existing `admin_timeout_seconds` deadline (default30s) spanning
all phases. Only observed broker errors6 and75 are retried, only for their pending partitions;
other authorization/unknown/error/invalid-result paths fail closed. There is no extra retry budget,
producer record, group join, committed offset, grant or source-schema change. Existing75-topic
return and default3partitions/225 checks remain; the one-partition operational caller still checks75.

[The exact static caller/lifecycle inventory](artifacts/erp-ingestion-core-20261125/native-topic-provisioner-inventory-v1.json)
records the current source hash and **34 call expressions in19 files**:32 test expressions,
one private central qualification composition and one operational qualification script. Earlier
27-site messages predate added witnesses and are not the current count. The actual operational
caller is `scripts/qualify_local_github_recovery_load.py:231`, retaining
`KafkaRuntimeConfig(topic_partitions=1)` at227; it was not rerun. The central private caller is
`tests/support/erp_private_gateway_process.py`; remaining callers are enumerated with exact
line/enclosing-node in the artifact. There is no direct production `src/` composition caller.
The function definition and imports are not counted as calls.

Both existing METADATA and added LIST_OFFSETS requests require **Describe on Topic**, according to
the pinned-version [Kafka4.0 ACL protocol table](https://kafka.apache.org/40/security/authorization-and-acls/#operations-and-resources-on-protocols).
This is not a new group/consumer permission. Code6 denotes a leader/replica routing error, while75
is `UNKNOWN_LEADER_EPOCH`; both are identified by the official
[Kafka4.0 protocol error table](https://kafka.apache.org/40/design/protocol/).
Those definitions alone do not prove which error an unrecorded earlier failure returned.

### HISTORICAL — Existing exact gates for this boundary

`tests/connectors/test_kafka_runtime.py` now contains these actual nodes:

- `test_provisioner_creates_exact_manifest_and_rejects_fyralis_topic_drift`;
- `test_provisioner_waits_for_actual_usable_offsets_despite_ready_metadata` (`code=6,75`);
- `test_provisioner_permanent_leader_unavailable_stops_at_one_existing_deadline` (`code=6,75`);
- `test_provisioner_authorization_and_unknown_offset_errors_do_not_retry`;
- `test_provisioner_rejects_missing_partition_or_invalid_offset`;
- `test_provisioner_inventory_and_creation_consume_same_admin_deadline`;
- `test_provisioner_rechecks_only_partition_with_observed_leader_error` (`code=6,75`); and
- `test_native_tls_provisioner_all_partitions_usable_before_first_single_produce`.

The master reports14 focused unit cases passed. The inspected native v4 compact receipt at
`/tmp/erp-native-usable-leader-v4-compact.json`, with matching infrastructure receipt
`/tmp/erp-native-usable-leader-infra-v4.json`, records passed status,225 usable partitions with
zero prior records, one actual producer enqueue, native broker `req.Produce` maximum1, exact
readback, provisioning3.590s and first confirmed publication1.155s. Both6 and75 were actually
observed during bounded offset readiness. Infrastructure child exit0 and retirement=true were
inspected. These temporary receipt paths still require master retention/source-pin binding in
final artifacts; they are not substituted for the complete64-page or semantic gate. PID request
count is a separate measurement and is not represented as one. This audit did not execute these
checks or rerun the operational GitHub workload.

### HISTORICAL — Three distinct known findings

1. **Original delivery-callback identity failure: cause UNISOLATED.** A later metadata/leader
   finding does not retroactively explain it. The controlled native witness
   `tests/connectors/test_erp_delivery_identity_recovery.py::test_native_delivery_identity_rejection_then_object_recovery_and_canonical_convergence`
   now passed and is retained in `erp-delivery-identity-recovery-v2.json`, its v2pins and v2infra
   receipts. It deliberately rejects an actual delivery identity, leaves the cursor unchanged,
   recovers from the exact existing encrypted object with provider reads1, permits2 exact raw
   publications, and converges through actual native consumers to1 canonical snapshot revision.
   This proves containment/object recovery/deduplication; it is not an identified cause or a
   repair of the original unisolated callback event. The earlier v1 controlled receipt remains
   open historical evidence.
2. **Unrecorded readiness v1 failure code: UNPROVEN.**
   `erp-native-usable-leader-v1.json` records open status without an error code. Do not label it6,
   75, a coordinator/PID failure or the delivery-identity failure based on neighboring runs.
3. **Actual cloud v8 error75: observed and separately addressed.**
   `cloud-capture-v8-leader-epoch-rejection.json` records `UNKNOWN_LEADER_EPOCH(75)` during
   readiness while the prior explicit allowlist was `[6]`. The owner now allows only observed
   `{6,75}` under the unchanged cumulative bound; the parameterized deadlines/fail-closed checks
   and native v4 offset receipt provide the focused bounded-retry proof. No semantic/cursor or
   delivery-identity repair is inferred from this amendment.

The master's completed capture-only v9 baseline observed64 captures, zero faults, actual4/2
concurrency, capture10.03s and maximum live admission1.910488s≤2s. It intentionally stopped before
canonical delivery and is not core qualification. The named umbrella v1 stopped before stages
because a `::node` selection reached Ruff as a filename; the master corrected only script path
stripping. Umbrella v2 subsequently passed usable-leader plus155 focused cases in604.6s with
zero skips, then was deliberately stopped during the next runner's import, before that stage
created infrastructure or ran tests, to correct edge admission measurement. Umbrella v3 later
failed semantic-cloud on strict stale item lifecycle authority; its evidence remains preserved.
The repaired cloud-v5 node subsequently passed, while named candidate-v4 has passed its15-case
usable-leader stage and is currently executing focused checks. Complete final cloud/edge profiles,
matched28-page comparison and all-row qualification remain **OPEN** until their actual stages pass. Partial capture counts, startup readiness,
one exact readback or14 unit passes do not close those operations. The original failed runs and
receipts remain preserved.

This follow-up changed only this proof map and the uniquely named inventory JSON. Current own
follow-up session metadata was checked using only `session_meta.agent_path` and the latest
`turn_context` model/effort: `/root/orchestrator_master/canonical_proof`, `gpt-6.1-sol`, `medium`.
No runtime/test/manifest source changed and no native workload or benchmark ran in this audit.


## HISTORICAL — Edge provider-admission measurement amendment (qualification v3)

The edge capacity boundary is the actual `after_stage("provider_admitted")` event, emitted only
after local credential resolution and the final assignment-expiry check, immediately before
provider read. The earlier `authorized` timestamp records gateway authorization and excludes the
subsequent local credential wait; it must not be reused or relabelled as provider admission.
Capacity now consumes the explicit provider-admitted marker. Existing stage hooks, authorization,
expiry, custody and spool/ACK behavior remain preserved; this amendment changes the observed
boundary and does not weaken the2s target or omit credential resolution from its elapsed time.

The exact inspected applied pins are:

- `edge.py`: `505676abbf2ae5044c39f892949fbe3fa05949907cece546f8789fe92d8799a3`;
- `test_erp_edge.py`: `18a03c4a1d63fc559eafeaa8dc2c871851d70241e0bc00cbcc76f5a05d4b2062`;
- rebuilt private edge artifact:
  `sha256:709fbdef2485a247d8e84d2f5d91b4d6a600e3bb0b5db857453e76d7782d75c0`.

Three exact native cases passed, as independently inspected in
[the XML receipt](artifacts/erp-ingestion-core-20261125/erp-provider-admission-v1.xml)
(3tests,0failures,0errors,0skips):

| Actual node | Observed boundary and limit |
|---|---|
| `E::test_provider_admission_waits_for_slow_local_credential_resolution` | Blocked valid local resolver permits `authorized` but no provider-admission event or provider read; unblocking resolution emits admission exactly once, then spool/ACK, clears spool and completes native cursor1. |
| `E::test_expired_during_local_resolution_has_no_provider_admission` | Credential resolution advances beyond assignment expiry; final check emits no admission, performs zero provider reads/object writes and leaves cursor0. Cancellation and encrypted uncaptured reservation are retained. This is a negative expiry witness, not a clock-rollback positive, renewal or corrected post-expiry completion claim. |
| `P::test_private_provider_requires_built_edge_and_native_custody` | Rebuilt actual edge runtime3.11.16 (central3.12.13) completes the private provider→native custody path, cursor1 and empty spool. Artifact events explicitly order job_started→reserved→authorized→provider_admitted→spooled→acknowledged. |

Retained evidence:
[private application](artifacts/erp-ingestion-core-20261125/erp-provider-admission-private-v1.json),
[infrastructure](artifacts/erp-ingestion-core-20261125/erp-provider-admission-infrastructure-v1.json),
[applied source pins](artifacts/erp-ingestion-core-20261125/erp-provider-admission-applied-pins-v1.json)
and [artifact events](artifacts/erp-ingestion-core-20261125/provider-admission-artifact-events-v1.json).
Infrastructure child exit0 and owned-resource retirement=true were inspected. These are the focused
actual admission/custody witnesses, not proof of all512 records in either final capacity profile.

That historical handoff began qualification-v3, which later failed semantic-cloud; the strict
failure and repaired cloud-v5 result are recorded below. Current candidate-v4 passed its15-case
usable-leader stage and is executing focused checks with frozen pins. Complete current-candidate cloud512/edge512 and the exact28-page
cloud/edge comparison remain **OPEN** until their respective stages actually execute and pass.
Earlier capture-only timing and the155 focused passes do not replace those complete operations.
The original unisolated callback-identity incident, controlled identity recovery, unproven v1
readiness code and observed v8 leader-epoch error remain distinct as recorded above.

This documentation-only amendment rechecked the latest own follow-up model/effort metadata:
`gpt-6.1-sol`/`medium`. It changed only the proof map; no runtime, tests, manifests, specifications
or workloads were modified or executed by this specialist.

## HISTORICAL — Executable stale-failure evidence and ordered-transport assertions

The semantic-cloud repro v4 now identifies a distinct demonstrated transport-ordering failure:
companyB invoice0002 cancellationv3 was processed before its snapshotv1. The retained lifecycle
head3/retracted correctly rejected stale1; this finding is separate from the original still
unisolated delivery-callback identity incident. The master recorded the exact lifecycle before
acquisition's central-only two-stage affinity repair. No stale guard, authority digest, schema,
consumer ordering, configured partition count or fixture expectation was weakened.

The new focused regression is the existing executable node
`tests/connectors/test_erp_capacity_failure_evidence.py::test_native_stale_delivery_failure_receipt_survives_cleanup_and_never_masks_fault`.
It passed once on owned TLS PostgreSQL using the actual migrations, current synthetic authority
observer, `AuthorizationCoordinator` and `EvidenceCoordinatorWorker`. Its raw/normalization brokers
and delivery queue are explicit in-memory adapters: this negative witness deliberately delivers
cancelv3 then matching snapshotv1 and is not a repaired Kafka-ordering proof.

The same `tests/support/erp_capacity.py::canonical_failure_evidence` context is now used around the
actual canonical worker step in `complete_native_workload`. It records the actual last failed
normalized delivery and its raw lineage, hashed item identity, proposed version and current
access/lifecycle head metadata before cleanup, then rethrows the original exception. A preexisting
immutable failure file or failed filesystem write cannot replace the native exception. Diagnostic
query/decoding errors remain finite type metadata; no exception message, business content, cursor,
lease proof or credential is added to the receipt.

The executed negative assertions proved:

- strict native `ValueError("authority version is stale")` survives by object identity;
- only the cancellation delivery commits; the old snapshot and its two replays never commit;
- current lifecycle remains3/retracted and the attempted snapshot access head rolls back to absent;
- the receipt uses actual failed-envelope capture/raw coordinates, not the outer loop's context;
- an existing failure file remains byte-identical, and an unavailable output directory does not
  mask the original native fault; and
- the metadata file still exists after the owned database owner completed its exact-OID/no-client
  DROP and catalog-absence checks.

Compact retained artifacts are
[failure-evidence-regression-v1.json](artifacts/erp-ingestion-core-20261125/failure-evidence-regression-v1.json),
[actual failed-delivery metadata](artifacts/erp-ingestion-core-20261125/failure-evidence-regression-observed-v1.json),
[selected source pins](artifacts/erp-ingestion-core-20261125/failure-evidence-regression-pins-v1.json)
and [infrastructure](artifacts/erp-ingestion-core-20261125/failure-evidence-regression-infrastructure-v1.json).
The infrastructure receipt records child exit0 and owned-resource retirement=true. The observed
JSON was inspected for payload/credential markers before retention; original repro v4 evidence is
preserved separately. Source/helper hash is
`ddfb23e1e325ac99949ba48f8182ee611a8c50c9e2185d95c0c4295fc732cc2a`;
focused-test hash is `b148a52c1d8b9ee26ea6b8288bf4bf76e2804c0755d38526aeeee1e5ce52db41`.

For the next actual three-partition semantic/capacity profiles, `complete_native_workload` also
asserts every normalized/control/DLQ publication's actual receipt partition equals its raw receipt
partition. Independent manifest company/resource/lane sequences must have one stable observed raw
partition and strictly increasing actual raw offsets. More than one distinct actual partition is
required, and the compact `transport_affinity` observation is returned. These are receipt
postconditions: no records are sorted before a consumer and no expected value replaces an actual
receipt. The helper is used by these three-partition profiles, not the one-partition backbone.
Its byte-replay path remains explicitly in memory; actual ERP broker binding belongs to the native
worker composition and the existing redrive owner, not a second route in this helper.

The master added final-qualifier affinity/trace receipt assertions, with six focused mechanics
cases rejecting single-partition or escaped-output evidence. The repaired actual cloud28 node subsequently passed as v5. Matched cloud/edge28 equality and
both complete final-candidate64/512 profiles remain **OPEN** pending their serial stages. The focused failure-evidence pass qualifies preservation of the failure path and
strict rejection, not successful transport repair. No additional native run was requested or run
by this specialist after its single allocated gate. Latest own safe model metadata remains
`gpt-6.1-sol`/`medium`.


### HISTORICAL — Current candidate-v4 status correction

Candidate-v4 has passed its15-case usable-leader stage and is executing focused checks; no final
all-row pass is claimed. The observed repaired semantic-cloud-v5 pass is narrow prior evidence.
The retained edge64/512 baseline is a complete-workload **failed scheduling** receipt, not absent
evidence or a pass. Final C12 exact28 equivalence and C19 both final capacity profiles remain OPEN.
The master will update all20 current evidence statuses only after their final stages execute.
This correction changes only this excluded report; frozen README/provider-draft/spec/runtime/pins
remain untouched. The original unisolated callback-identity cause remains separate from the
subsequently demonstrated and repaired stale-authority transport ordering failure.
