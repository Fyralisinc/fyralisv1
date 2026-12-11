# Gateway Core V1 phased implementation plan

Date: 2026-12-07. Architecture: **locked by owner** in
[Gateway Core V1](../architecture/gateway-core-v1.md).
Status: **P0-P7 engineering COMPLETE for the selected full-standard OFFLINE profile**.
Inventory baseline: 38598d44413c83799e62e5e805d61296b09a8408, atop consolidated 8af2bf75.
Use the actual incoming revision and current user changes when execution begins; this baseline is
an inventory reference, not permission to restore old directories over newer work.

## 1. Objective and scope

Deliver a shared gateway platform with ChannelPort and SourcePort, web and WhatsApp channel
plugins, and a thin SAP B1 source plugin. Reuse current application, native action and ingestion
owners. Preserve current permissions, complete native reviews, exact message/command/capture
identity, correction paths, durable recovery, source lineage and SAP profile guarantees.

At the original planning checkpoint this document added no runtime modules, migrations,
dependencies, grants, worker activation or deployment. Subsequent authorized engineering now
implements the candidate; the checkpoint below records executed proof and remaining gates.
OFFLINE engineering proceeds without partner access. Real model quality, handset delivery, vendor engines,
Windows SDK/company, exact partner environment, production write-role installation and capacity
remain separate qualification. Existing CI skip, paused runs, allowances and ERP 3.507275s/2s
performance hold remain unchanged. Do not run held performance/qualification commands to execute
this plan. No SAP write-back, VPN provisioning, recurring scheduler or external staff sender.

## Engineering checkpoint: 2026-12-07

P0-P7 selected-profile engineering acceptance, exact candidate/installed checks, external proof
custody and local cleanup are COMPLETE. [Final acceptance](../reports/gateway-core-v1-20261207/final-acceptance.json)
exits 0 in 44.746s, explicitly reusing matching already-passed native leaves rather than claiming a
full repeat. The original phased laws/history below remain unchanged. Commit identity is supplied
in the final handoff/retained branch.

| Phase | Final engineering disposition |
| --- | --- |
| P0 | Owner/route/profile/source/witness inventory retained; active old physical-path scan zero |
| P1 | Distinct typed port families and fixed native handoffs pass current/installed checks |
| P2 | Native state/cutoff/claim/adoption/cold recovery preserved; no second journal/schema |
| P3 | Selected web/native/session/identity/origin checks pass; analytics implicit approval outside selection |
| P4 | Original 89 Python/four edge plus new native/channel/review/outcome checks pass |
| P5 | Source 30-case continuation, native helper/protocol/encrypted-factory and installed call-through pass |
| P6 | Actual four-wheel/source/sdist/pin/negative controls pass; 1,008 core members match; 650 runtime/plugin origins installed |
| P7 | Current integrated 11 and qualified installed four cases pass; native IDs/counters, exact reuse, custody and cleanup retained |

The [implementation report](../reports/gateway-core-v1-20261207/implementation-report.md) gives exact
counts, failures/corrections and the capability matrix. [Candidate pins](../reports/gateway-core-v1-20261207/final-source-candidate.json),
[identities](../reports/gateway-core-v1-20261207/final-native-journey-identities.json),
[cleanup](../reports/gateway-core-v1-20261207/cleanup-proof.json) and
[runbook](../runbooks/gateway-core.md) close the operational ledger. All 109 original obligations
remain, plus the new 110th gateway guarantee; no original test/setup obligation was removed.

Global architecture remains FAILED at 43 inherited baseline 807/current findings, with zero new and
no baseline allowance. Restricted actual Jagadamba web/WhatsApp startup remains NOT QUALIFIED at
`REAL_CONFIG_ADAPTER`, independently reproduced by baseline 807 build/install; package matching does
not qualify that profile. Existing live/paid/handset/vendor-HANA/Windows-SDK/partner/production-writer/
performance/CI holds remain. No expanded grant, scope repair or new human deferral is implied.

## 2. Existing-work inventory and reuse ledger

The table below is the retained pre-implementation inventory. Historical web/edge physical paths
map to the current plugin locations in the implementation report; their native ownership and
preservation obligations remain unchanged.

The 89-Python/4-edge WhatsApp gate and SAP OFFLINE extension reports are historical executed
baseline evidence, not new passes for the future gateway. Preserve the full original tests,
fixture inputs, failed receipts and all109 consolidation obligations. P0 refreshes this ledger
against the exact candidate before any affected code is changed.

| Current producer/owner/consumer | Preserve and reuse | Planned treatment |
| --- | --- | --- |
| src/fyralis/product/ask.py: ProductAskApplication, ProductAskHttpApp | Native routing, admission/read/run/cancel/report/citation, response and authorization branches, loop isolation | Keep application semantics; connect the web transport to ChannelPort |
| src/fyralis/product/questions.py and answering/product_requests.py | One question contract, journal, native request IDs, history, claims, canonical replies, 64-turn limit | Import/delegate; no parallel application request store |
| product/conversation.py, workspace_actions.py, goals.py | Current actor/policy, installed native owners, Work and business record context | New product/gateway_application.py wraps these exact owners |
| app/whatsapp_gateway.py, whatsapp_questions.py | Admission, digest/duplicate checks, immutable cutoff, native reference mappings, feedback, stored reply recovery | Extract reusable channel behavior once; retain a bounded compatibility facade until cutover gates pass |
| app/whatsapp_media_runtime.py | Voice input provenance, approved media Evidence, finite perception budgets, shared question handoff and suppression settlement | Delegate through the plugin; preserve one shared response owner |
| app/whatsapp_workspace_outcomes.py | Native Work/trial references, later-version updates, same-chat deduplication and recovery after suppressed/oversized initial reply | Bind existing native update producer to shared delivery |
| services/whatsapp-gateway/src/index.ts, contracts.ts, postgres-custody.ts, control-delivery.ts | Baileys, encrypted auth/replay, owner leases, exact native Sent receipts, unknown-send ambiguity | Keep transport implementation; physically move to plugins/whatsapp/edge only in P6 |
| web/src/api/client.ts and API modules, product HTTP adapters/session owner | Authenticated web requests, explicit native review references, request recovery, HTTP/SSE and existing response schemas | Preserve wire/UI behavior first; move transport into web plugin and browser folder only after parity |
| app/sap_b1_source_composition.py; connectors/sap_b1/ | Explicit config/decoder selection; Service Layer, database, HANA/ODBC, DI/COM, V1/V2 extraction and real mapping | Thin plugin delegates; do not duplicate drivers, mapping, config validation or native helper |
| connectors/runtime/acquisition.py; connectors/sap_b1/acquisition.py; connectors/erp/capture.py | Approved resources, leases, attempt slots, exact prepared commands, custody receipts and cursor CAS | Remain sole acquisition/custody owners; SourcePort read binding runs inside these checks |
| connectors/sap_b1/{normalization,evidence}.py; ingestion/sap_b1.py (contracts); app/sap_b1_ingestion_capability.py | Raw/normalized/control identities, registered producer tuples and canonical Evidence handoff | Existing deterministic path, not gateway-owned normalization or SQL writer |
| app/sap_b1_authority.py, sap_b1_grounding.py, sap_b1_cutover.py | Fresh resource authority, grounding, manual withdrawal/restoration, shared/exclusive effect guards and atomic generation cutover | Invoke native APIs; do not synthesize authority from generic plugin metadata |
| app/sap_b1_sync.py and sap_b1_runtime.py | Bounded foreground sync callbacks, coverage verification and model-disabled role composition | Reuse; new source runtime only binds ports and approved profiles |
| services/sap-b1-di-helper; pyproject.toml; real_schema_v2.json | Actual COM implementation, approved factory/helper pins, Hatch build/force-includes and exact schema bytes | Keep existing owners and hashes; installed tests prove imported origins |
| Makefile; scripts/consolidation_guarantees.json; packaging/deploy/CLI consumers | Current gates, complete witnesses, startup/import paths and reviewed release policy | Add scoped gates and reviewed path mappings; no assertion deletion or baseline reset |

Runtime/path consumers to include in the P0 search: scripts/run_whatsapp_gateway_core.py,
scripts/serve_company_preview.py, scripts/serve_company_work_team.py, scripts/company_release.py,
scripts/jagadamba_release.py, scripts/qualify_sap_b1.py, scripts/qualify_sap_b1_grounding.py,
deploy/local/erp-core/sap_b1_demo.py, deploy/jagadamba/whatsapp.md, Docker/build contexts,
.github/workflows/current.yml, public facades, package-data and qualification source/runtime pins.
Listing a workflow here does not authorize running CI or modifying its permissions.

## 3. Delivery order and ownership

~~~text
P0 inventory/profile freeze
  -> P1 minimal core/port executable gate
  -> P2 durable channel coordination and adoption
      -> P3 web plugin ---------+
      -> P4 WhatsApp plugin ----+-> P6 grouped installed packaging
      -> P5 SAP source plugin --+-> P7 integrated acceptance and retirement

Q: separately authorized live/vendor/production/capacity qualification
~~~

One integration owner owns the ledger, contracts, cross-port boundaries, runtime pins and phase
acceptance. Web, WhatsApp and SAP owners own their bounded adapters and native parity evidence.
An independent reviewer checks authority, recovery and lifecycle before each gate is accepted.
P3-P5 may proceed independently after their prerequisites pass; serialize shared-file edits,
cutovers and timing/scale work. Do not introduce parallel competing company benchmarks.

No estimate or deadline substitutes for a passing gate. All phases started NOT STARTED at the
planning checkpoint; current status is recorded above. A package
is accepted only with exact candidate/input/runtime pins, declared exercised cases and unresolved
qualifications. Later layers stay unimplemented until their prerequisite core gate passes.

## P0 — Freeze actual owners, contracts and selected profiles (P0 priority)

Deliver:

- Refresh the reuse ledger and enumerate every active producer/consumer: issuance, decode,
  authorized read, native effect, staging, publication, edge delivery and cold recovery.
- Freeze the selected CEO host capability matrix. Classify every web route as gateway user flow,
  authentication/static transport, admin/configuration or an explicit out-of-profile API. No
  in-scope business bypass may survive unnoticed; optional unported APIs are not advertised.
- Inventory schemas, encrypted AAD/installation IDs, native command/request/reply/capture mappings,
  leases, ambiguous sends, pending reviews, Work, raw/canonical receipts and source generations.
- Select exact OFFLINE SAP method/resource/profile cases and one feasible existing native action
  for end-to-end proof. Freeze independent literal data controls and original model/tool budgets.
- Inventory full tests/setup bodies and active Make/package/deploy consumers. Record retained
  implementation, reviewed replacement or explicit retirement for each obligation.

Acceptance:

1. Every current in-scope action has an owner, route and substantive positive/negative witness.
2. Each persisted identity/state has exactly one authoritative writer and a defined recovery path.
3. No source profile, action or production capability is claimed merely from metadata/registration.
4. Baseline code/fixture hashes and immutable historical receipts are retained. Existing passes
   are reused when unchanged; new code requires new proof. No full unrelated rerun is required.

Exit artifact: candidate-specific ownership/consumer inventory, capability matrix, preservation
mapping and frozen scenario. No runtime changes in this phase.

## P1 — Prove the smallest shared core and two port families (P0 priority)

Prerequisite: P0 accepted. Add only contracts/ports, explicit registration, minimal core and the
product/ingestion bridge seams needed by this slice; no production schema or background worker yet.

- ChannelPort adapters normalize verified transport input, render output and verify native delivery
  evidence. Application bridge delegates questions/controls to existing Ask/actions.
- SourcePort exposes the registered bounded read binding used under native acquisition authority.
  The ingestion bridge resolves approved native operations and selects existing owners. It does
  not make a generic HTTP message an approved source operation or expose arbitrary SQL/cursors.
- Inject existing principal resolution, application dispatch and release authorization. Plugins
  cannot supply their own role grants. No generic operation-name-to-arbitrary-callable executor.
- Use in-memory transport fakes only for the minimal contract gate, then one actual native
  application boundary; label component versus native proof. Do not add a new testing framework.

Acceptance:

1. Equivalent web/WhatsApp fixture inputs produce the same application request semantics; stable
   native references remain unchanged. A tiny test adapter works without adding core channel branches.
2. Unknown family/version/installation, cross-tenant/sender spoofing and forged native authority
   are rejected before unauthorized application/provider effects, followed by corrected success.
3. SAP-like records containing command text cannot enter the conversation/action port. A human
   channel request cannot invoke SourcePort by changing a JSON family field.
4. Core imports no product controllers, SAP/COM/client drivers or Baileys implementation. Cold
   import succeeds with neither plugin's optional external dependencies installed.
5. One native reviewed action follows prepare -> review -> explicit confirmation -> native receipt;
   plugins/core never invent domain authority or report admission as completion.

Gate proposed for this phase: test-gateway-contracts. It is NOT PRESENT at the baseline; implement
its exact recipe and real assertions before claiming it passes. P1 success authorizes P2 engineering,
not rollout.

## P2 — Extract durable channel coordination and safe adoption (P0 priority)

Prerequisite: P1 accepted. Implement gateway/store.py and channels/conversations.py/delivery.py by
extracting current behavior. Keep application history/native journals and physical-send custody
with existing owners. Reuse a native store through a facade first; add shared gateway metadata
only where web/WhatsApp mapping proves the need. No second raw, Evidence or Work store.

- Bind canonical ingress to tenant, plugin/install/generation, external event, principal and immutable
  body digest. Map existing native IDs once before handoff; a new gateway ID must not repeat old Work.
- Persist before ACK, claim/recover fairly with existing lease laws, retain exact output bytes and
  support explicit request status/cancel without blocking behind a long-running answer.
- Freeze original-time cutoff and typed observed Work/business/review refs. Preserve selected-scope
  source freshness, native64 limit, explicit reset and intentional authorized cross-channel linking.
- Application-issued mandatory review blocks define presentation completeness. Core retains exact
  render-plan/part digests and native receipt references; assurance is channel-specific, not a
  generic delivered boolean. Reuse edge Sent authority; define honest browser presentation proof.
- New SQL, if necessary, is forward-only/idempotent with old/new compatibility. Review object and
  function inventories, forced tenant RLS, backups and narrow required role grants. Do not widen
  source/coordinator privileges to make tests pass; production writer qualification stays explicit.

Acceptance:

1. Same ID/same body recovers once; same ID/changed body refuses, and corrected original resumes.
   Crash before/after native handoff, native commit, outbox stage, transport ACK and receipt recording
   recovers without a second native effect or duplicate synthesis under an uncertain model attempt.
2. Exact confirmed delivery before original cutoff is required for implicit review, selected version
   and reset. Pending/retry/ambiguous, tampered, wrong-chat/generation and delayed/coarse-time cases
   cannot approve unseen work. A fresh presented review and explicit new confirmation succeeds.
3. Source/role withdrawal after stage suppresses protected bytes; restoration never resurrects old
   approval. Explicit fresh read/status/review corrects the request. Stale versions do not auto-bump.
4. Work/trial outcomes still arrive after an initial acceptance was suppressed/oversized; old
   undisplayed versions confer no cancel authority. Actual outcome and requested objective differ.
5. More than64 native turns yields actionable reset; reset preserves Work/history/budgets. Selected
   record -> why -> source revision change -> fresh read -> corrected answer passes with exact members.
6. Fresh and upgrade schemas, idempotent migration replay, nonowner tenant isolation, backup read
   scope and denied unrelated-role writes pass. Known pending/ambiguous legacy rows adopt once with
   original IDs/bytes and one active writer. Code rollback against expanded schema remains safe.

Gate proposed: test-gateway-channel-core (including actual PostgreSQL/fault cases). Preserve
current WhatsApp witnesses while behavior moves; map full source/setup changes independently
before updating any consolidation fingerprints.

## P3 — Web channel plugin (P0 priority)

Prerequisite: P2 accepted. Add plugins/web/python and bind through the configured product host.
Initially keep current wire responses, URLs, browser session semantics and UI location.

- HTTP/ASGI parsing, authenticated identity references, JSON/SSE, uploads and browser presentation
  belong to the plugin. Existing application/native services continue to authorize reads/actions.
- Preserve /ask admission, status, cancel, report retry, citation access, thread/history/draft and
  selected-scope behavior. Inventory existing explicit Work/authoring/preset/followup control routes
  and route the selected in-scope operations through the same application port.
- Define presentation evidence bound to authenticated session, response/render digest and nonce
  where implicit review/context requires it. Preserve explicit native review tokens. Add only
  necessary browser acknowledgement wiring; no UI redesign or unrelated frontend cleanup.

Acceptance:

1. Existing HTTP/thread/native review witnesses retain their full assertions. Session/logout/CSRF
   and authorization behavior remain equivalent; unauthorized response/history/citations are denied.
2. HTTP202, response-start, disconnect and an unauthenticated/fabricated browser ACK never establish
   presentation. After valid presentation an exact review confirmation produces one native effect.
3. SSE disconnect and cold browser/worker restart recover the same request, not a newly submitted
   effect. Pending cancellation and stale-scope correction complete through actual native owners.
4. Web and WhatsApp can read the same authorized Work; unlinked conversations/reviews do not merge.
   Explicit authorized continuation works; another user/company/channel cannot borrow its approval.
5. Run frontend contract tests/build only for changed acknowledgement/API wiring. Preserve current
   response compatibility and explain any reviewed extension; no automatic frontend suite expansion.

Gate proposed: test-gateway-web. Native HTTP parity and any concretely changed client contracts
must be included. No production session/credential activation is implied.

## P4 — WhatsApp channel plugin (P0 priority)

Prerequisite: P2 accepted. Add plugins/whatsapp/python and delegate existing Baileys edge transport.
The TypeScript source can stay at its current location until P6; logical ownership is already one
WhatsApp plugin, with one connection to core. Keep physical encrypted custody authoritative.

- Preserve restricted bot/self-chat identity binding, unknown/group/JID exclusions, intake-only
  isolation, message limits, exact event/generation IDs, optional legacy prefix and DLQ/feedback.
- Move common request/context/delivery behavior to core; map WhatsApp-specific input/output only
  in the adapter. Current direct control syntax remains a supported transport/application mapping.
- Reuse media capture/perception, exact approved Evidence and one shared question reply. Preserve
  mic-as-input, default summaries, finite budgets and no uncertain perception recontact on restart.
- Reuse existing Work/authoring-trial notifications and physical sent/ambiguous receipt owners.

Acceptance:

1. Original 89-case/four-edge behavior coverage remains mapped, including native source selection,
   all three preset-review producers, why/status/stale cancel/correction/reset, voice/caption and
   genuine source withdrawal/suppression settlement. Counts alone cannot substitute for assertions.
2. Text, voice and approved upload reach the same configured app/coordinator. Bare/unbound and
   intake-only senders cannot acquire action access. Source content never becomes execution authority.
3. Review prepared -> physically pending/ambiguous -> early yes produces zero effects. Exact Sent
   receipt -> fresh explicit confirmation -> one native effect succeeds. Match wire hash, JSON,
   event, response ID, principal/conversation, installation/generation and cutoff, including restart.
4. Provider disconnect before send is distinguishable from unknown send outcome. Kafka ACK loss
   replays retained bytes; an uncertain physical send is not blindly retried or called exactly-once.
5. Queued/running Work is not called completed. Native waiting/failure/completion updates return to
   the original chat after restart, including suppressed initial replies, without replaying Work.

Existing gate: make test-whatsapp-workspace (currently89 Python/four edge at baseline, not a
promise of future counts). Proposed test-gateway-whatsapp wraps mapped current witnesses plus
new core integration. Update active gate paths in the same change as any file move.

## P5 — SAP B1 source plugin over existing ingestion (P0 priority)

Prerequisites: P1 and the P2 identity/recovery contracts accepted; no channel production access
required. Add plugins/sap_b1/python/{adapter,registration} and ingestion/gateway_application.py.
Use a separate source-worker composition with the existing disabled Think/route-release guard.

- Registration describes explicit already-supported methods, formats and bounded profiles.
  SourcePort delegates approved read binding to sap_b1_source_composition and existing executor
  callbacks under native leases/attempt slots. A high-level bounded sync request delegates to
  SapB1SyncRunnerV1; no generic scheduler, independent cursor or extra canonical writer is created.
- Reuse Service Layer V1, database/DI V1/V2, HANA/ODBC factories, actual COM helper sources,
  mapping/schema/extraction, normalization, authority, grounding, coverage and cutover owners.
- Preserve the native source-read command/header/resource/cursor identities and existing checkpoint
  ordering. Gateway metadata stores native references, not another acquisition state machine.
- Keep onboarding/access/cutover approvals and driver/SDK rights separate from installable plugin
  status. Refuse unavailable methods/auth schemes explicitly; no automatic broader-method fallback.

Acceptance:

1. Through the actual plugin/runtime binding, fabricated Service Layer, SQL-shaped and fake-COM/DI
   records reach existing raw custody -> normalizer -> canonical Evidence -> grounding -> ordinary
   freshly authorized app original read. Prove Items, BusinessPartners, Orders and Invoices,
   headers/children, native ordering, exact decimals/nulls/Unicode and source/method identities.
2. Preserve independent content/member/window controls and literal sentinels. Terminal paging,
   empty results, missing bank/aging inputs or absent keys do not establish complete coverage,
   zero balances or deletion. Two companies with equal native keys never join accidentally.
3. Crash after prepared slot/read/custody/publication/canonical/grounding boundaries recovers through
   current native receipts. A retained receipt requires no provider/object refetch; exhausted and
   uncertain allowances/slots remain retained. One approved native observation is not duplicated.
4. Malformed extraction/trailing bytes, method/decoder/schema/header/cursor mismatch and forged or
   withdrawn authority fail at both canonical and observer/effect boundaries. Explicit corrected
   input succeeds under the original budgets; shared/exclusive withdrawal interleavings remain safe.
5. Valid DB/DI page plus cleanup EOF/confirmed-unsent distinction retains only allowed bytes;
   invalid data or revoked cleanup authority never becomes a candidate. Gateway adds no implicit retry.
6. Use native assessed cutover: changed source/visibility/mapping blocks activation; injected failure
   rolls back staged native changes and the SAME assessment can succeed after correction. Rollback
   uses a newer generation, retains history and preserves richer-field/loss approvals and audit bounds.
7. No SAP DDL/DML/write-back, actual client import, provider/model contact, source policy expansion,
   cursor reset or native allowance reset occurs in OFFLINE proof. Registration does not enable
   managed polling, recurring refresh, an outbound agent or a partner environment.

Reuse exact scoped existing witnesses before adding new wrappers: tests/connectors/test_sap_b1_service_layer.py,
test_sap_b1_acquisition_postgres.py, test_sap_b1_real_native_postgres.py,
test_sap_b1_cached_effects_postgres.py, test_sap_b1_cutover_postgres.py,
test_sap_b1_database_cleanup_transport.py, test_sap_b1_extension_qa_di_com.py,
tests/e2e/test_sap_b1_lab_verified_cycle.py, test_sap_b1_extension_qa_native.py,
test_sap_b1_source_isolation.py and tests/deployment/test_sap_b1_runtime.py.
P0 selects exact affected nodes and existing installed/source packaging witnesses; do not run
unrelated suites or wholesale qualification commands without inspecting their actual scope/pins.
Gate proposed: test-gateway-source-sap. OFFLINE, CLIENT_IMPORT, ENGINE, SDK and partner REAL statuses
remain separate for each method/resource/OS/runtime profile, including every NOT RUN case.

## P6 — Group and install all three plugins (P1 priority)

Prerequisites: P3-P5 accepted. Now move services/whatsapp-gateway to plugins/whatsapp/edge and
the existing browser app to plugins/web/client. Preserve SAP connector/DI-helper locations;
the SAP plugin imports them. Avoid concurrent semantic refactoring while moving files.

- Build/install three explicit Python packages compatible with the same exact core candidate.
  Use the existing root Hatch build and version source; no manual release/version bump or SDK
  redistribution. Optional drivers/COM remain optional, with approved local artifact pins.
- Update actual import/build consumers, TS fixture paths, Docker COPY/workdirs, scripts, local
  packaging, release inventories, docs and current gate commands. Do not silently edit CI policy
  or resume CI; disclose any workflow source-path edit needed by the physical move.
- Reuse encrypted session data/leases/AAD and source/native IDs unchanged. No physical folder name
  becomes a new installation identity or a reason to re-pair or reingest.

Acceptance:

1. Installed core plus each selected plugin imports outside the checkout with proven module origins.
   Core and web/WhatsApp start without SAP optional drivers; SAP cold import needs no COM/HANA import.
   Inert approved adapters/native fake helper prove configured call-through; real imports remain held.
2. Node build/decoder/delivery/custody tests and web build/affected transport tests pass from new paths.
   Native DI helper wheel contents and exact real_schema_v2.json bytes remain valid outside checkout.
3. Package/version mismatch or unknown plugin refuses before acquiring active ownership. Disabled
   plugins do not import/activate optional provider code or expose advertised operations.
4. Full producer/consumer search shows no active references to superseded source paths. Historical
   receipts/docs remain intentionally labeled. Temporary compatibility imports have a named owner,
   current consumer list and the exact P7 removal gate; they do not become a second executor.

Gate proposed: test-gateway-packaging. Physical moves are not justified by a helper-only import
probe; actual installed entrypoints and affected consumer builds must work.

## P7 — Integrated OFFLINE acceptance, cutover and retirement (P0 release gate)

Prerequisites: P3-P6 accepted. Reuse existing native fabricated-company harnesses and actual
PostgreSQL/custody/dispatcher owners. New tests must exercise the changed boundaries, not a
second mock-only business engine.

Complete-operation acceptance:

1. A permitted change in fabricated SAP data enters through the plugin/native acquisition path,
   publishes and grounds normally, and becomes visible to an ordinary authorized app read.
2. CEO web and WhatsApp questions reach the same configured app and identify the changed literal
   record/fields with exact native source membership. If derived State is required, use the existing
   provider-free application-role harness; do not seed a precomputed answer or enable Think in SAP roles.
3. From the selected company/record, an existing supported native action is prepared, fully reviewed,
   explicitly confirmed and executed once. Native source/role/version checks remain decisive.
4. A duplicate input/confirmation, cold worker restart, staged reply and transport ACK loss retain
   IDs and bytes; another user/company cannot see/act. Revocation and stale review return correction,
   then an explicitly fresh read/review/confirmation succeeds without relaxed permissions/budgets.
5. Actual native progress and settled result return to the originating channel; shared Work is
   readable through the other authorized channel. No automatic review borrowing/history merge.
6. Prove zero duplicate native command effects, zero unauthorized source reads/writes and exact
   expected source/capture/Evidence/control membership. Preserve existing read/call/page bounds.
   These are correctness/work-count claims, not unmeasured latency/capacity claims.

The action/scenario must be feasible with existing registered capabilities selected in P0. If
Collections is used, independently approved aging/bank fixtures remain explicit inputs; four SAP
resources are not payment/aging proof. Do not invent a new domain feature to make the test pass.

Safe adoption/rollback sequence:

- Expand only required compatible metadata. Stage immutable native references and prove legacy
  pending/ambiguous recovery with synthetic rows through native public owners.
- Quiesce affected installation workers through their existing ownership/fences. Adopt each native
  identity once, compare-and-swap activation where the owner supports it, and run one active path.
  Do not run old and new consumers as competing writers or replay completed external effects.
- Exercise code rollback against the expanded schema and pending new/old receipts. Keep routing
  ownership singular and use native generation rules; source cutover uses the existing SAP APIs.
  Schema rollback or reset of source/command state is not an option.
- Before retiring a facade, prove no active producer/consumer depends on it and map full original
  assertion/setup behavior. Remove superseded active orchestration; keep historical decoders,
  migrations, encrypted custody and audit receipts under their existing retention rules.
- Add the current gateway acceptance target to the relevant current gate only when all declared
  test paths exist. Preserve old gate recipes and full obligations; never refresh pins only to
  silence checker failures. Every temporary path must be retired or listed with owner, consumer,
  blocking evidence and exact cleanup gate. An unresolved in-scope competing writer fails acceptance.

Gate proposed: test-gateway-current, composed of the affected current contract/native/port,
channel/source, installed-package and integrated journey gates. Run make consolidation-check first
and make test-consolidation-behaviors when acquisition/paging/routing laws are actually affected,
with their static/mutation controls. No production switch is authorized by this engineering gate.

## 4. Qualification, verification and evidence rules

| Evidence level | Can be built/run without partner access | What it cannot claim |
| --- | --- | --- |
| Component/contract | Typed ports, registration/isolation, rendering, IDs, deterministic fakes | Native SQL effects, provider fidelity or environment support |
| Provider-free native | Actual application/Work/ingestion owners, owned PostgreSQL, native custody, scripted model/transport, fake DB/COM, installed packages | Live model quality, physical handset delivery, actual vendor drivers/engines/SDK/hoster |
| Actual client/engine/SDK | Only separately available and authorized licensed runtime/company profiles | Exact partner deployment, other patches/OS/auth schemes or broader visibility |
| Partner/production | Exact approved environment, credentials, independent controls, gateway write-role and operational acceptance | Other environments or unmeasured sustained capacity |

Every execution receipt identifies candidate/runtime/input hashes, exact command/nodes, pass/fail/
skip, native IDs/digests/counters, faults/corrections, remaining limits and cleanup. A skip is NOT
a qualification pass. Keep overlapping counts separate. Retain original failed/interrupted evidence.
New proposed Make targets above do not exist yet; current tests remain authoritative until actual
replacement recipes/assertions are reviewed and installed. Live/provider calls, paid models,
credential use, deployment, recurring polling and held performance need their separate authorization.

For channel changes start with the current WhatsApp native/edge and relevant HTTP/native action
witnesses. For source changes select actual affected SAP native/codec/authority/cutover/packaging
witnesses from P0. Scope typing/lint/import checks to changed boundaries; reproduce inherited debt
before classifying it. No frontend test expansion unless a concrete transport/path contract changes.
No application tests for this documentation-only planning commit.

Protect all109 current consolidation guarantees, original full test/setup/input fingerprints and
immutable SQL. If a moved defining symbol or input pin needs updating, independently map old/new
ownership and full behavior first. Record all active consumers before a compatibility facade retires.

Use fabricated companies and isolated owned fixtures, never original company/outbox/paused data.
Before dropping an owned fixture recheck exact OID and clients; never force disconnect or delete
cluster files. At closure record final catalog/roles, retained fixtures with current consumers,
free space and smart-stop status for an owned lab. Keep preexisting Docker/company resources intact.

## 5. Lifecycle and concrete deliverables

The following ledger records the original planned lifecycle. Current added/modified/retired and
intentionally retained native owners are itemized in the implementation report; the historical
“Removed now” row describes the planning-only checkpoint, not the subsequent engineering work.

| Category | Planned change | Preservation/retirement rule |
| --- | --- | --- |
| Runtime | New core, port-family bridges and three plugin bindings | Native engines/roles stay; one active owner per migrated path |
| Contracts | Versioned gateway metadata and channel/source ports | Existing external/native schemas remain until reviewed compatibility proof |
| Schemas/migrations | Only demonstrated gateway metadata needs in P2 | No historical SQL edit; native source cursor/Evidence/effect ledgers remain sole owners |
| Configuration | Explicit trusted plugin/profile registration and scoped composition | No automatic rights, live activation, driver download or inference allowance |
| Packaging | Three Python plugin packages; late web/edge directory grouping | Preserve trusted origins, helper pins, root build metadata and public facade consumers |
| Tests/gates | New meaningful boundary tests plus retained actual native witnesses | No counts-only replacement, deleted substantive assertions or weakened rejection controls |
| Documentation | Accepted architecture, this plan, phase evidence and implemented runbook | Historical plans/receipts kept; qualify each profile separately |
| Removed now | Nothing executable; planning records only | No runtime/package/schema/delete/rename action in this task |
| Removed later | Superseded active orchestration/import/startup paths after P7 proof | Named native/adapter owner and exact no-active-consumer gate; retained history is not an active duplicate |

Deliverables per accepted phase: code and substantive tests, exact ownership/consumer and config/
schema delta, preservation mapping, executed native/cold/correction receipts, remaining qualification
matrix and lifecycle disposition. Final handoff includes installed plugin usage, current capability
matrix, lease/cutover/rollback procedure and updated journey/decision/TODO/learning records as meaningful.

Q follow-up (NOT STARTED and not authorized by locking this plan): actual handset/SSO/session/
provider-model semantics, live SAP methods and partner/company profiles, production least-privilege
gateway writer installation, deployment and sustained recovery/capacity acceptance. Existing source
limitations (including Windows deployment and larger-history profiles) remain named in the
[accepted SAP extension report](../reports/sap-b1-alt-20261206/remaining-engineering.md).

V1 engineering is complete only when P0-P7 pass on the actual candidate, all in-scope paths use
the shared owners, recoverable legacy state is preserved, cleanup is complete and unresolved
qualification is explicit. Locked architecture plus a plan is not an implemented gateway.
