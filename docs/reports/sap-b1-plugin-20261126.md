# SAP Business One simulator plugin implementation

Date: 2026-11-26. Current status: STOPPED at the owner's request; checkpoint requested.
The SAP plugin is implemented, but final current-source qualification is incomplete.
The latest full `qualify-erp-core` attempt, shared-core-qualification-v5, failed cloud capacity:
3.507275s live scheduling exceeds the unchanged2s bound. It retained64pages/512durable outcomes
and exact replay. All preceding stages passed; edge capacity and final comparisons did not run.
The narrower candidate2 edge workload passed at1.578350021s with708connections/2248SQL;
that is not a current full-core pass. Final seven-stage SAP qualification has not run.
Earlier SAP qualification-v1 passed before the contact-fence, opaque-source and trace changes;
it remains historical evidence. No real SAP or production qualification is claimed.
[Plan and initial lifecycle](../plans/sap-b1-erp-plugin-20261126.md).

## Authorization, base and actual models

The owner selected SAP B1 cloud-hosted first and expressly authorized design and implementation
against a strict local Service Layer simulator. This resumes the provider-specific TODO only for
that mock-provider scope. It does not authorize live SAP credentials/calls, write-back, paid/model
calls, production rollout or paused company runs.

Clean starting base: qualified core dc4ef60b8e32acf24cc885440ae0d86d28cd9d78 on
feat/erp-ingestion-core; working branch feat/sap-b1-erp-plugin. The explicit dependency base is the
owner-directed exception to historical trunk convention. No unrelated merge/rebase/consolidation,
push or PR is performed.

Actual selected rollout metadata, rather than spawn arguments, identifies:

| Agent | Actual session | Model / effort |
|---|---|---|
| Master /root/sap_b1_orchestrator | 01a215be-b172-76b1-b600-547c7147330e | gpt-6.1-sol / high |
| Protocol/runtime specialist | 01a215c1-71dd-7d31-a473-286da94d6165 | gpt-6.1-sol / medium |
| Independent simulator/proof specialist | 01a215c3-8d4d-77d3-82b1-10366195ef87 | gpt-6.1-sol / medium |

Root independently verified these actual agent paths/contexts. Named qualification rereads every
complete turn_context and rejects another model/effort or missing metadata; it stores only selected
safe metadata and source pins. A stale historical pending master initially occupied a slot; it did
no SAP work, returned an administrative final and retired before the second specialist spawned.
There was no model substitution.

## Current implementation and lifecycle

| Boundary | Added / modified / preserved |
|---|---|
| SAP protocol | Added connectors/sap_b1/types.py and service_layer.py: fixed four resources, approved HTTPS root/company, strict bounded protocol/session lifecycle and typed content-free outcomes |
| Native acquisition | Added sap_b1/acquisition.py; existing native installation/resource/lease/prepared/raw/cursor owners remain. Added a source-specific one-slot reservation method using existing provider_attempts_for_cursor; no synthetic retry/reset permission |
| Shared custody seam | Added connectors/erp/capture.py, used by both ErpCloudExecutorV1 and SapB1CloudExecutorV1. Removed synthetic-local duplicate private fenced object/broker wrappers and custody boilerplate; all prepare/custody/receipt/CAS owners and stage hooks remain |
| Session uncertainty | New forward060 nullable provider_condition on existing raw_capture_attempts. Exact prepare/compare/read retains only sap_session_cleanup_required for SAP. Existing CAS atomically pauses/fences the installation and writes existing operator event; non-SAP SQL/read/lock path is unchanged |
| Normalization | Added SAP normalizer/replay command: exact raw lineage and full generic record JSON including UDF/cancellation fields, Decimal numeric preservation, deterministic snapshot/control/DLQ outcomes |
| Canonical authority | Added source-specific ingestion/sap_b1.py, app/sap_b1_authority.py and capability; separate trusted type/reference namespace/compartments. Same existing EvidenceCoordinatorWorker/IngestionCoordinator/canonical ledger; no business landing model |
| Fresh release | New forward059 INVOKER source branch preserves058 and every older provider branch. Modified shared Python authority snapshot, redundant route guard and both Evidence single/batch ACK predicates to include SAP; current reads/claims still reload native state |
| Static application wiring | Added app/sap_b1_runtime.py public configured CLI consumed by existing poll-backfill/raw-normalizer/evidence-coordinator role factories. Models and route release disabled; raw/evidence need no provider secret/session/network. No automatic approval/grant |
| Catalog/config | Added exactly4 sap_b1 topics to existing closed catalog/local manifest (79 total); current migration manifest/hash lock includes059/060. Existing DB role policy/grants and dependency lock are unchanged |
| Tests/proof | Independent HTTPS simulator/static fixtures/digests, scoped semantic/acquisition/authority/migration/role tests, serial named qualifier and content-free receipts |

No provider registry/marketplace/loader, new business schema/table, second raw/canonical owner,
new dependency, model, source history inference, production onboarding record or service was added.
No flag/dual-read/dual-write compatibility bridge remains. Historical migrations, failure bundles,
qualified synthetic edge artifact and every unrelated provider remain intact. SAP is not aliased to
erp_synthetic (the actual source identifier is sap_b1).

## Supported contract and honest compatibility limits

Official references: [SAP Service Layer guide v1.29](https://help.sap.com/doc/fc2f5477516c404c8bf9ad1315a17238/10.0/en-US/Working_with_SAP_Business_One_Service_Layer.pdf)
and [SAP OData client paging guide](https://help.sap.com/doc/138a52ba164b4c3197ff4d19621400a3/10.0/en-US/4e330dc617254c4e942ba42116bff90c.pdf).
These document protocol behavior; the simulator does not certify a real release or database engine.

- Selected protocol profiles: OData v3 /b1s/v1 and preferred v4 /b1s/v2; exact version-specific
  nextLink. Fixed Items, BusinessPartners, Orders and Invoices collections only.
- HTTPS with verified custom CA/reverse-proxy prefix is supported by the client; unapproved origins,
  prefixes/resources/queries, redirects, path traversal, duplicate parameters and unbounded Prefer
  are rejected before forwarding credentials. Real hoster/proxy/CA deployment remains unverified.
- Initial query uses unique-key order and bounded Prefer, never $top. $top limits the total result;
  the independent oracle proves $top8 is only8 of32, while server paging yields4×8. Offset paging
  under concurrent source mutation can omit records: source stability is an explicit completeness
  condition. There is no delta/changefeed/history/deletion/access inference.
- Login binds CompanyDB and preserves B1SESSION/optional ROUTEID; every logical page reserves one
  durable native slot and has at most3 physical lifecycle contacts (Login/GET/Logout), no automatic
  refresh/retry multiplication. A failed slot requires explicit corrected successor generation.
  Successful GET plus failed Logout under a still-valid native lease retains bytes, requires action
  and pauses further reads only after its durable cursor CAS. Actual expiry before custody still
  denies preparation; those bytes/session may require explicit correction and reread. Operator
  cleanup contacts are separate from native page contacts.
- At most8records/65536raw bytes per page; one page per assignment and64cursor positions per
  resource/generation. Public config is bounded64KiB; mounted credential16KiB, regular non-symlink
  mode0600. Socket/body contact timeouts are2s; adversarial slow HTTP headers do not have a strict
  total-wall deadline and are outside qualification.
- Full generic source record JSON is preserved as snapshot text; Decimal emits exact finite JSON
  numbers. Source-created/updated timestamps stay unknown. Local raw captured_at microseconds order
  observations; capture ID plus record digest identifies a revision. This is not SAP source order.
  Equal/retrograde observation clocks and overlapping independently timed lanes can conflict; those
  are not silently made reliable. Cancellation is retained source content, not deletion/retraction.
- Later live refresh is explicit --refresh, one-shot per invocation, retaining the old terminal
  cursor until the new page's custody/CAS; normal completed polls idle. Backfill remains terminal.
  No continuous-sync scheduler or source-history guarantee is claimed.
- OAuth/OIDC/SSO, metadata discovery, batch, SQLQueries/DI/direct DB, write-back, compressed payloads,
  attachment/UDO resources and webhook/EventNotification integration are unsupported in this plugin.
  SAP may have documented version-gated capabilities; unsupported here does not mean absent in SAP.
- HANA and SQL are API-shaped configuration labels. SQL Service Layer's documented10.0PL01+
  availability is not a simulator engine/version certification. All real SAP patch/hoster/security
  capability checks and live operation remain unverified. SAP edge composition/artifact is unverified;
  the preserved provider-free edge qualification is not SAP edge qualification.

## Requirement → affected path → exact executable proof

| Requirement | Executable nodes / current evidence |
|---|---|
| SAP01 protocol/paging/session | test_sap_b1_service_layer::{test_version_specific_continuation,test_independent_tls_simulator_exact_pages_and_closed_sessions}; simulator four-page independent byte/digest oracle |
| SAP02 source/company/credential isolation | test_one_login_one_get_cookie_scope_and_explicit_expiry_correction; test_denied_native_state_precedes_secret_and_provider; actual native stale/paused/resource denials |
| SAP03 endpoint/TLS/query/privacy | test_continuation_denied_before_credentials, test_config_rejects_unsupported_roots, test_bounds_tls_scope_and_redaction; verified native HTTPS/mTLS/PG/S3-KMS harness |
| SAP04 bounded exact raw + cursor-last/recovery | smallest native page-v5 passed:1705bytes, SHA a69a6e3d4c3411f15f56dfdface7571188f86bb9521dd0145ee6eef997894682, oneGET/threecontacts/cursor1. test_object_first_failure_recovers_from_immutable_bytes_without_new_contacts; test_changed_bytes_conflict_preserves_cursor_then_original_object_recovers |
| SAP05 strict schema/UDF/numeric/replay | test_native_outcome_boundary_empty_malformed_and_duplicate; test_independent_precision_fixture_preserves_exact_number_semantics; complete collections native cold-process replay nodes (pending named receipt) |
| SAP06 native canonical/offset completion | test_complete_sap_collections_native_canonical_and_cold_replay[v1,v2]: each2companies×4resources×4pages×8records; actual encrypted32pages/256snapshots per profile; pending named receipt |
| SAP07 fresh authority/read/claim/ACK | test_native_reads_claims_and_ack_reload_before_python_reprojection eight mutations; test_resource_withdrawal_preserves_unaffected_read_and_atomic_batch_ack; explicit completed-primary fixture separated from production grounding |
| SAP08 failure/correction/budgets | test_one_durable_slot_survives_restart_action_feedback_and_successor_correction; test_sap_cannot_use_synthetic_budget_correction; test_cleanup_condition_survives_object_replay_commits_then_pauses_until_explicit_correction including old duplicate/later-budget preservation |
| SAP09 cleanup-paused custody/canonical correction | test_logout_fault_retains_page_pauses_and_explicit_resume_replays_to_canonical: successful page retained, paused canonical quarantined, native resume plus existing raw-broker replay/normalizer yields fresh canonical delivery without provider refetch; pending named receipt |
| SAP10 real configured roles + refresh | test_configured_cli_runs_actual_role_once_with_source_identity_and_cleanup; test_actual_role_settings_disabled_models_and_no_dependency_use; test_configured_cli_two_live_cycles_update_without_reset_and_no_implicit_reads pending native receipt |
| SAP11 forward compatibility/source family |059 old body/INVOKER/idempotence test;060 preexisting attempt/cursor preservation/idempotence test; post060 consolidation static pass; changed shared core requires its current named qualification |
| SAP12 claim/lifecycle limits | source/hash/model pins and proof matrix; SAP live/provider/engine/deployment/production/edge claims explicitly unverified |

The qualifier runs backend component checks, native PostgreSQL authority/acquisition/migration gates,
then each complete workload in a separate serial owned TLS topology. It preserves setup and cleanup
in stage/whole-command walls; inner operation wall is separate, not a whole-operation optimization
or production latency claim. Test counts are diagnostic, not substitute evidence for the named rows.

## Preserved failures and corrections

1. Native-v1 failed before provider I/O because new059 was not in migration manifest.
2. Native-v2's shell sequence wrongly continued after a preflight hash mismatch;059 also counted
  058's comment `_BEGIN` as an actual BEGIN. New executable Python preflight stops before topology;
   newline-anchored migration marker preserves prior body. Both failure receipts survive.
3. Native-v3/v4 exposed credential-reference secret:// and explicit resource-lane setup mismatches;
   SAP wire resource kind also required lowercase SafeName. Pure native constructors now gate these
   before infrastructure. SAP resource IDs and canonical attributes retain provider case.
4. Semantic audit found malformed decoder Exception escaped native ValueError/DLQ containment,
   float parsing rounded numeric tokens, and Logout failure masked successful bytes. Native DLQ,
   exact Decimal snapshots and persisted cleanup condition now have positive/recovery witnesses.
5. Focused native-v1 exposed the true remaining shared ACK source-family omission: direct reads
   denied correctly, but single/batch ACK predicates still named only erp_synthetic. Both now include
   SAP. Eight failed mutation witnesses plus unaffected/atomic-batch cases remain as proof.
   The separate migration test failure was a non-prefix fixture applying060 without059; only the
   test's historical artifact boundary was corrected, preserving migration ordering controls.

Source-family review: synthetic authority adapters, namespaces, controls and fabricated3attempt/
reset permissions deliberately remain synthetic-only. Shared coordinator/authority/route/read/claim/
ACK/topic paths include honest SAP bindings. The redundant Python route predicate now correlates
runtime source type to the descriptor for both guarded sources. Historical058 remains unchanged.

Scoped consolidation review preserved169witnesses/14guarantees and every original Makefile target,
full test/parameter/setup/raise/assertion body. Only additive Makefile and migration-manifest input
hash/review pointers changed after exact base comparisons. Both receipts survive; post060
`make consolidation-check` passed. No unrelated Learning/model suite ran.

## Executed qualification-v1 and current final gates

Named qualifier exit0:573.759658562s whole command, including serial setup/cleanup. v1 and v2
collections each passed32pages/256canonical snapshots/96 lifecycle contacts/zero sessions plus
fresh-process replay; inner operation walls90.802287078s and92.875325031s are not whole-operation
or production SLOs. Canonical content digest matched exactly:
58cbd4bff9ebafd6b1637f3faa9bedc10cecf5bd0b7dc8da197d048f1dd5bc0f.
Actual configured CLI two-cycle update/idle and actual Logout503→retained page/pause→paused
canonical quarantine→explicit operator Logout/native resume→original broker replay→canonical
continuation each passed their own native node. These are distinct executed results, not collection
counts. See qualification-v1's per-stage JUnit/log/infrastructure receipts.

The first shared-core attempt stopped before native infrastructure on the expected public schema
snapshot. Review proved37additive changes only:36 repeated SAP relationship/namespace enum entries
and one nullable defaultNone attempt condition. Updated snapshot; no removed existing contract.
AcquisitionCaptureAttemptV1 is Python-exported/catalogued, but current governed/activation/gateway
consumers use attributes; global search found no attempt-model serialization on a remote/public
wire. Gateway constructs a separate ACK. Raw/normalized wire contracts remain unchanged.

The next core attempt stopped before native work at one additional preservation input:
evidence/postgres.py's two necessary ACK predicates. A scoped full-witness/input review must update
only that one hash after proving every legacy predicate truth value and untouched body/setup.
No Learning/model suite is authorized or needed for this source-specific addition.

## Remaining qualification and cleanup

The full changed shared core gate, final exact SAP qualification-v2,

final whitespace/source/secret inspection (scoped Ruff and17runtime-file strict typing passed), record updates, deliberate commit and full git
closeout remain. All infrastructure receipts name owned-resource retirement; no full database copy,
original run/paused company mutation or nonowned resource cleanup is authorized. Final catalog/free
space and retained-use evidence will be recorded at closeout. No PR/push/deployment is requested.

Static typing note: correctly invoking both qualification modules revealed7 pre-existing strict
errors in unchanged core-qualifier runtime_facts/central_python_facts/main bodies. The changed
route_inventory contains none; no unrelated repair was included. The SAP qualifier passes strict
typing with imported-module diagnostics silent, and all17changed runtime source files pass.
A wrong local manifest test selector was corrected to its existing exact node; both local topic
manifest/catalog checks passed. Neither invocation failure was represented as a pass.

### Current final-candidate amendments and core-v3 result

Core-v3 actual readiness stage failed5assertions, all old225partition counts versus current237.
No protocol readiness error was established; first Produce was behind the failed assertion.
Only three executable count sites consumed that old catalog dimension; they now retain fixed237,
exact closed79-topic×3 sets and exact failed-partition-only retry. Errorcode75/startup75s and
synthetic64page/512record/3partition/2s bounds stay unchanged. Controlled catalog checks passed6cases;
current core-v4 now runs the complete unchanged workload after all static reviews passed.

Source review also confirmed a real stale-contact gap in v1: SHARE locks do not stop clock expiry.
The final SAP-only hook calls native authority checks around credentials and before every physical
Login/GET/Logout, without exception masking or hidden contacts. Three controlled expiry boundaries
now return0/1/2 actual attempted contacts, original native denial and explicit successor positive.
A valid adapter page with refused expired Logout carries cleanup uncertainty, but expired native
prepare/custody still denies, leaves cursor/object/publication unchanged and may require reread after
explicit correction. This is distinct from valid-lease Logout503 exact-custody/replay proof.
Final native execution of the new three-case witness is pending qualification-v2.

Current selected scans must fit the fixed64cursor-position resource/generation profile; collections
above the bounded profile and arbitrary filters/skiptoken forms are unsupported. No claim of
universal collection size, repeated indefinite refresh or automatic larger allowance is made.

### Final source-identity correction (not yet applied during core-v4)

Read-only review proved no existing approval rejects2endpoint roots with the same CompanyDB, and
company-only source IDs plus prefixes alias canonical/source authorization keys. The chosen smallest
precommit correction reuses approved opaque installation.source_instance_id and the existing config
authority_digest. Full64source-ID hash consistently owns compartments, item prefix, locator and
resource-primary reference; the unused CompanyDB trusted-authority field is retired. No config
field, registry, shared SQL/schema or compatibility bridge is needed. Every active producer/consumer
will update after frozen core cleanup; original v1 evidence stays historical. A separate two-TLS-
endpoint same-name/same-key native isolation case is required in final SAP qualification.

Current core-v4 runtime/tests remain frozen. One append-only planning-prose edit during the run was
moved intact to contact-fence-plan-amendment.md and exact pinned plan bytes restored; runtime/test
bytes were never changed. Root independently verified the append reconstruction and pin.
The observed interval is disclosed in frozen-plan-metadata-review.json; no continuous freeze of
every planning artifact is claimed. Reports/learnings are explicitly excluded by the existing gate.

## Current shared core performance failure (OPEN)

`shared-core-qualification-v4` passed readiness, focused authority/recovery, delivery identity,
offset recovery, both semantic profiles and cloud capacity. Edge capacity retained all64 raw
pages/512 durable canonical outcomes and exact replay, global4/install2,30.0461s outage,13.1441s
drain and aggregate4items/19144bytes spool; it failed the unchanged live2s bound at2.319162762s.
Complete edge operation222.966725436s (normalization/canonical159.133700119s). This is not a passing
current core qualification or evidence that SAP caused the scheduling delay. Original qualified
core-v6 remains historical evidence.

The exact failed profile/pins and `shared-core-v4-edge-failure-attribution.json` preserve the
baseline. Worst live time: native eligibility→job start2.020430006s, assign/reserve0.123724380s,
authorize0.174491658s, local credential/admission0.000516718s. Native custody held worker slots
until ACK; a forced backfill dispatch preceded the waiting live resource. CompanyB has32 starts
and32 provider admissions; companyA34 starts/32 admissions. No hidden provider reread or causal
host-noise claim. Existing gateway/edge/entrypoint source matches the qualified base.

Before any optimization, a separate unchanged complete edge workload instruments actual native
route connections/SQL with test-only content-free counters and includes observer overhead. Its
focused original native authorization witness passed3connections/8SELECT+1UPDATE, forged cursor
and expiry denial with zero spent budget/provider/secret/write. Only complete-workload output can
establish repeated work, total-operation comparison and the fixed2s acceptance result. All native
workloads remain serial; no target, workload, allowance, queue eligibility or outage timing change.

## Final opaque-source and trace delta

Approved opaque source identities now bind all SAP item/primary/source-locator/compartment
prefixes using their full SHA-256. CompanyDB remains a login label bound with endpoint/resource
configuration by the existing authority digest. The final new native node uses two independent
TLS roots, the same CompanyDB and record keys, two approved opaque source IDs, distinct canonical
heads and same-principal cross-source read denial. It also rejects a transplanted config before
credentials/HTTP. At this writing that native node is collected, not yet executed.

The final SAP qualifier adds a seventh source-isolation stage and retains the exact original
collection/refresh/cleanup workloads. A proof-only observer writes immutable content-free maps
from actual raw coordinates/capture/object hashes through actual normalized publication receipts
and canonical durable commit IDs/hashes before owned database cleanup. It validates matching
coordinates and digests without replacing expected fixtures or sorting consumers. Provider-free
smoke is separately labelled; exact native coverage remains pending final qualification.

## Bounded shared edge acceptance and final gate status

The second measured candidate passed all14 scoped native cases with no skips, including all13
correction/context witnesses followed by the unchanged complete edge profile. Actual64pages/512
durable outcomes/exact replay,708gateway connections/2248explicit SQL, fixed live1.578350021s.
Whole operation193.768196414s; normalization/canonical137.401413406s. This is a scoped complete
profile pass, not the final named core qualification. `shared-core-qualification-v5` now runs the
exact current source; final7stage SAP qualification follows its owned cleanup.

The three failed edge profiles (core-v4, observed unchanged baseline, candidate1) remain intact.
The observed baseline had836connections/2568SQL and2.094259966s live; candidate1 had772/2376 and
2.005056735s live. Candidate2’s total wall is higher than candidate1’s191.433782847s despite lower
gateway work, so no monotonic whole-ERP latency improvement or all-bottlenecks claim is made.
The existing2s bound,64page/512record workload, concurrency, outage, spool and drain bounds were
never changed. Source review and actual owner counts are separate from executed current gates.

Selected backfill semantics are bounded native snapshot acquisition, not historical range queries.
The native executor proves completed backfill idles and cannot refresh; SAP historical range
filtering/continuous synchronization is not implemented. The configured CLI native proof covers
live scan plus explicit later refresh; mixed live/backfill selection is not qualified by that case.

## 2026-11-26 — Owner-stopped checkpoint

The owner instructed "stop" and then requested a commit of work to date. Agents were interrupted;
read-only process inspection found no remaining task qualification/test runners. Committing this
checkpoint does not resume implementation, qualification, company work or external deployment.

Latest requirement → affected path → proof → gap:

- Fixed2s live admission → actual synthetic cloud `ErpCloudExecutorV1.process_one` → core-v5
  completed64pages/512canonical outcomes/replay but failed at3.507275s; operation233.837834470s,
  capture15.623336731s, normalization/canonical210.349574838s. This remains a failed gate.
- Repeated native position work → cloud still calls resource_for_lease then cursor separately;
  existing leased_resource_position already supplies both. That cloud correction and a full-cloud
  native SQL/connect baseline were planned but NOT implemented/executed before the stop. No host
  noise or SAP causality is established.
- Edge admission/custody → measured candidate2 passed13 native guard/context/correction cases
  plus one complete edge workload,1.578350021s,708connections/2248explicitSQL,64pages/512outcomes
  and exact replay. Final core-v5 did not reach its edge stage, so this does not close full core.
- SAP protocol/source isolation/session recovery → implementation, static/component checks and
  historical six-stage v1 proof are retained. Final seven-stage current-source SAP gate, including
  actual two-TLS-endpoint/same-CompanyDB isolation and final trace coverage, remains unexecuted.

Remaining when explicitly resumed: measure/correct the active cloud read path without changing
workload/eligibility/budgets or2s target; pass full current core qualification including both
capacity profiles and matched28-page comparison; run final seven-stage SAP qualification; then
perform completion review/records. Live SAP, SAP edge, production and sustained reliability remain
unverified. Preserve every failed receipt and source pin. This checkpoint preserves the existing
runtime corrections and forward059/060; it does not promote production wiring or obsolete any
historical migration/evidence. No new compatibility bridge or cleanup flag was introduced.

## 2026-11-27 — Checkpoint commit review

The owner requested a commit of work to date; implementation/qualification remain stopped.
The interrupted commit attempt had staged321 reviewed task files, without creating a commit.
Current code retains the cloud3.507275s failure and pending full-core/final-SAP gates above.
Scoped Ruff/format checks passed for45 current Python files; syntax parsed51 Python files
including retained source snapshots. Reviewed secret/file patterns found no private keys, env
files or real credentials; URI matches were the inert u:p@sap.test rejection vectors.
Gitleaks was unavailable, so this is a scoped review rather than a Gitleaks pass.

Unrestricted staged whitespace inspection flags original whitespace in captured logs/XML and
two archived production diffs. Preserve those exact failed-proof bytes and their hashes; do not
rewrite evidence to normalize whitespace. Staged source/document whitespace inspection excluding
that exact proof directory passes, as does unstaged diff inspection. No hook is bypassed, no
application test or qualification is resumed, and no push/PR/deployment is performed.
