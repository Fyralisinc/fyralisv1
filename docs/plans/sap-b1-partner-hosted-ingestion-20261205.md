# Partner-hosted SAP Business One ingestion implementation plan

Date: 2026-12-05. Baseline: `codex/fyralis-saurya`, `74e39b11`.
Status: G0 offline gate and G1–G3 declared-profile LAB verification complete. All REAL qualification remains pending.

The [direct database and DI API extension plan](sap-b1-database-di-api-ingestion-20261206.md)
proposes additional read-only acquisition methods and separate OFFLINE/ENGINE/SDK/REAL gates.
These methods are not implemented or covered by the existing Service Layer LAB pass. Its versioned
admission work must preserve this plan's original partner, visibility and release prerequisites.

## 2026-12-05 execution amendment — lab verification and real qualification

The owner explicitly authorizes G1–G3 engineering and local verification without partner access.
This supersedes the original planning-only scope and the earlier offline-G0-only execution limit
for this bounded work. It does not authorize G4–G11 implementation, real SAP credentials/endpoints,
CI resumption, paid application inference, production activation or deferred ERP performance work.
Keep the original real-installation acceptance criteria below; do not mark them passed by simulation.

Every package now records two independent gates:

| Gate | Meaning | Required inputs / dependencies |
| --- | --- | --- |
| LAB | Engineering behavior under an independently specified fabricated protocol, data and controls | Labeled lab profile; existing native TLS simulator, PostgreSQL, encrypted object/broker custody and ordinary app/authority owners |
| REAL | Qualification of the exact SAP/partner installation and customer workflow | Actual G0 agreement, authorized access, exact engine/patch/auth/network/resources and independently confirmed real controls |

LAB dependency order: **G0-LAB → G1-LAB → G2-LAB/G3-LAB**; G3's authorized-read exit also
requires G2-LAB. The completed G0 declaration checker and an explicit fabricated test profile
satisfy only engineering prerequisites. They never create a partner approval or production grant.
REAL dependencies remain **G0-REAL → G1-REAL → G2/G3-REAL → G4 → G5/G6 → G7 → G8**;
conditional G9/G10/G11 still require an evidenced actual requirement. No real G0 is fabricated.

The `sap-b1-g1-g3-lab-v1` profile uses only the independent checked-in FIXTURE_ALPHA/BETA
corpus or explicitly declared test mutations. Each standard collection has 32 records, 8/page,
4 pages, at most 65,536 response bytes/page, 2 seconds/contact and 3 lifecycle contacts/page. A
four-resource unmutated scan is 16 pages/48 contacts; existing hard 64 pages/resource and 256 pages/cycle
limits remain unchanged. Test-specific faults, empty sets and mutation controls declare exact
membership/content and finite contact expectations before execution. Native leases remain 60s.
These are test envelopes, not production volumes, company-scale targets or latency qualification.
The profile is test metadata, not an accepted input to the production partner-onboarding checker.

G1-LAB reuses current one-record TLS → exact encrypted custody → normalization/canonical →
ordinary grounding/fresh authority → issued app-read witnesses. G2-LAB adds only missing native
security actions/proofs, including explicit resource-level withdrawal/restoration across all
registered lanes, with old Evidence and claim/ACK denial and unaffected-resource positives.
Upstream permission loss is modeled explicitly; no automatic SAP permission-mirroring claim.
G3-LAB adds only missing coverage/recovery behavior: derive scan evidence from current native
attempt/cursor receipts, verify exact original raw bytes and independent membership/content/cutoff
controls, distinguish partial/unreconciled/verified coverage, retain old observations and recover
without duplicate effects or new provider reads after confirmed custody. Missing rows never imply
deletion. Multi-resource verification requires compatible independently declared cutoffs.

Acceptance IDs remain `CON-01..05`, `AUTH-01..06`, `DATA-01..07`; record LAB and REAL outcomes
separately for each. CON-03-LAB tests v1/v2 wire decoding only; engine/patch support is REAL-only.
LAB failure injection must include corrected success through native boundaries. Existing passing
work is reused with exact behavior/source mapping; no duplicate pipelines, cursor, canonical
writer, coverage database or speculative compatibility infrastructure. Any necessary new public
contract/mutation requires the master's explicit architecture review; prefer existing receipts.

The [G1–G3 lab execution report](../reports/sap-b1-g1-g3-lab-20261205.md) owns current proof and
the [overall register](../reports/sap-b1-partner-execution-20261205.md) retains package-level status.
Completion update, 2026-12-06: native recovery/security/coverage changes and independent LAB
proof are integrated. One justified forward audit-constraint migration is registered and packaged;
all historical SQL remains unchanged. The 18 G1–G3 IDs map to executed/reused LAB witnesses in the
report/matrix. Their REAL columns remain pending, including actual engine/patch/load-balancer,
upstream permission and source-history evidence. G4–G11 and held performance work are not resumed.

## 1. Outcome, scope and authority

A named partner-hosted B1 company can be onboarded, imported and refreshed into authorized Fyralis
Evidence with verified coverage, recoverable checkpoints and observable freshness. A selected business
workflow must reconcile against independently supplied SAP controls before users rely on its figures.
Partner differences receive explicit supported, unsupported or pending-qualification outcomes.

The original plan did not authorize execution by itself. The amendment above records the later
explicit G1–G3 lab authorization. Preserve the
human's CI skip, paused runs, provider allowances and the existing ERP performance-work deferral.
Real tenant access, credential use, production deployment and any separately held performance work
need their own explicit scope. No model calls or SAP business writes are needed for ingestion proof.
Do not add P2 machinery before a named customer requirement and its smallest core gate exist.

Success claims are separate:

1. Provider-free component correctness.
2. Native PostgreSQL/object-store/broker integration and process recovery.
3. Qualification of one exact real partner/version/authentication/network profile.
4. Business-data reconciliation for one declared workflow.
5. Sustained operation of that exact deployment.

Passing one level does not establish another. This is SAP B1 only, not ECC, S/4HANA or ByDesign.

## 2. Reuse the existing core

| Boundary | Existing owner | Preserve / extend |
| --- | --- | --- |
| Configuration and protocol | `src/fyralis/connectors/sap_b1/{types,service_layer}.py` | Approved HTTPS/company/resource; v1/v2 decoding, bounded Login/GET/Logout, CA and cookie handling |
| Admission, lease, attempt and cursor | `connectors/sap_b1/acquisition.py`, `connectors/runtime/acquisition.py` | Fresh authority before secrets/I/O; durable budgets and cursor-last completion |
| Raw custody | `connectors/erp/capture.py`, `connectors/runtime/` | Exact object bytes plus confirmed broker publication; no alternate writer |
| Normalization / replay | `connectors/sap_b1/{normalization,replay,evidence}.py`, `ingestion/sap_b1.py` (normalized contracts) | Deterministic JSON/Decimal, lineage, control/DLQ outcomes and source-specific authority |
| Application workers | `app/sap_b1_{runtime,ingestion_capability,grounding,sync}.py` | Reuse native role composition, grounding, authorization and issued Evidence reads |
| Current release fences | `app/sap_b1_authority.py`, `evidence/postgres.py`, existing SQL guards | Preserve tenant/resource/generation, lease and read/claim/ACK rejection controls |
| Business consumers | `app/jagadamba_staff_presets.py`, `app/invoice_exports.py`, native workflow stores | Add an explicit SAP mapping; do not turn raw records into a second case store |
| Proof | Existing SAP qualifiers, independent simulator, native harness and tests | Extend scoped gates; preserve failed receipts and exact source/runtime pins |

Current capability is four collections: Items, BusinessPartners, Orders and Invoices. Qualification
is local-simulator based. Limits include eight records/page, 64 KiB/page, two-second contacts and
64 pages/resource/scan. Repeated full scans preserve observations; they do not prove a point-in-time
snapshot, deltas, deletion, source history or automatic mirroring of SAP record-level permissions.
Current SAP role factories explicitly require Think and route release disabled. Generic Evidence
reads have been demonstrated; production role activation and business interpretation are separate.
The edge image supports the synthetic ERP fixture, not SAP.

References: [current SAP contract](../reports/sap-b1-plugin-20261126.md#supported-contract-and-honest-compatibility-limits),
[simulator runbook](../runbooks/sap-b1-simulator-plugin.md),
[ERP provider handoff](erp-provider-integration-handoff-20261125.md),
[ERP architecture](../architecture/erp-ingestion-core-system-architecture.md),
[consolidation qualification limits](../reports/fyralis-saurya-consolidation-20261205.md).

## 3. Priorities, dependencies and owners

Owner labels are responsibilities to assign, not assignments to named people. No calendar estimate
is reliable until G0 identifies a partner, access constraints, volumes and the first workflow.

| Package | Priority | Accountable role | Dependency | Deliverable / exit gate |
| --- | --- | --- | --- | --- |
| G0 Partner contract | P0 | Integration lead + partner administrator + customer data owner | None | Exact access, resource, volume, control-total and support profile |
| G1 One-record native connection | P0 | SAP connector engineer | G0 + authorized sandbox | Correct company record reaches genuine authorized app read |
| G2 Identity and permissions | P0 | Authorization engineer | G1 | Company/resource scope and permission-loss containment |
| G3 Coverage and completeness | P0 | Ingestion engineer + data owner | G1–G2 | Durable per-resource coverage; incomplete data cannot be advertised as complete |
| G4 Scale and transport bounds | P0 | Connector/performance engineer | G0, failing complete-operation baseline | Declared realistic workload meets approved bounds without weakening correctness |
| G5 First business mapping | P0 for workflow launch | Domain engineer + Finance | G2–G4 | SAP originals reconcile to independently verified Collections inputs/results |
| G6 Supervised operation | P1 | Runtime/SRE engineer | G1–G4 | Scheduled bounded sync, safe correction and freshness/alert handling |
| G7 Packaging and recovery | P1 | Release/database engineer | G2–G6 | Exact deployed roles, migrations, rollback compatibility and restore proof |
| G8 Partner acceptance | P1; release blocker | QA + partner + customer owner | G5–G7 | Two accepted cutoffs and sustained operation on the exact profile |
| G9 Alternative access/authentication | P2 conditional | Connector + security engineer | G0 identifies a required variant | One narrowly supported additional protocol, gateway or auth profile |
| G10 Outbound-only SAP edge | P2 conditional | Edge/runtime engineer | G0 proves direct/private route unsuitable | Real SAP adapter in the existing outbound custody architecture |
| G11 Additional data/change mechanisms | P2 conditional | Domain + connector engineer | Named workflow or freshness requirement | Specific extra resources, custom objects, attachments or update strategy |

P0 = needed for trustworthy direct ingestion or the first declared workflow. P1 = needed before
unattended production use. P2 = conditional compatibility; a partner requiring it is blocked until
that package passes. P2 does not mean those scenarios may silently be ignored in a support claim.

Critical path: G0 → G1 → G2/G3 → G4 → G5/G6 → G7 → G8. G9 or G10 joins before G1 can pass
when access requires it. G11 joins before G5 or G6 when the workflow/freshness contract requires it.
First prove G1; do not build schedules, coverage projections or edge infrastructure around an
unproven provider connection. Independent engineering can overlap; complete scale runs stay serial.

## 4. Work packages and executable acceptance

The filenames below originated as proposals. G1–G3 acceptance IDs now map to actual existing and
new tests through the LAB report; do not create duplicate files to match an old proposed filename.
Other package test names remain proposed additions, not installed commands or completed tests.
Use fabricated independent inputs first. Every negative case must also prove a corrected successful
path where correction is intended, with original failures and budgets preserved.

### G0 — Declare the partner support profile

Record a private onboarding ticket referencing, rather than committing: partner contact, approved
sandbox, CompanyDB, source identity, environment designation, B1 version/patch/engine, API version,
endpoint/CA/network route, auth mechanism, integration-account restrictions, permitted resources,
visibility boundaries, expected counts, largest documents, reporting timezone/cutoffs, rate/session
limits, maintenance windows, freshness target, retention and incident owner.

Define numeric acceptance values before implementation: records/resource, bytes/record/page,
concurrency, physical calls, complete initial-import deadline, refresh deadline, maximum source age,
memory/spool/storage limits, recovery time and recovery point. Customer volumes must fit the test
workload. An unset value blocks qualification; it is not an unlimited default.

Tests `ON-01..04` (proposed `tests/app/test_sap_b1_partner_onboarding.py`):

- ON-01: classify standard access, partner-blocked access and required compatibility/edge variants;
  an incomplete profile cannot activate a connection.
- ON-02: distinguish production, sandbox and each company using partner-confirmed known records;
  deliberately supply a valid but wrong CompanyDB and require explicit correction before activation.
- ON-03: approve exact resources and visibility/control totals; a broad discovery result cannot
  expand an installation's grants.
- ON-04: missing API permission/network access yields an actionable partner task, not retry churn;
  enable the agreed access and complete the original onboarding attempt within its authorized scope.

### G1 — Smallest real connection through native owners

Reuse `SapB1CloudExecutorV1`; bind the approved configuration and mounted secret reference through
existing runtime owners. A capability probe may inspect only declared resources and may not
activate them. Never persist passwords, session cookies or raw business values in public receipts.

Tests `CON-01..05` (extend service-layer, acquisition and runtime tests):

- CON-01: independent TLS simulator and separately authorized real sandbox each deliver one known
  record: approved lease → provider read → exact raw custody → normalization → canonical delivery
  → ordinary grounding/authorization → issued application read. No seeded readiness/primary rows.
- CON-02: wrong CA/hostname, redirected login, wrong prefix, foreign nextLink and unexpected HTML
  reject; corrected approved endpoint succeeds. Custom CA/reverse prefix positives must run too.
- CON-03: test each advertised v1/v2 and HANA/SQL profile on its exact available installation;
  simulator labels never certify an unavailable engine or patch.
- CON-04: preserve B1SESSION and optional ROUTEID across the actual load balancer; verify logout,
  restart and independently read company identity. Never log cookie contents.
- CON-05: rejected approval, generation or resource scope resolves zero credentials and makes zero
  provider contacts. One successful logical page has exactly the declared lifecycle contact budget.

### G2 — Company isolation and permission changes

Use existing installation/resource/generation authority, source compartments and INVOKER SQL
fences. Specify how upstream permissions are detected and reflected into current local read
eligibility. A successful API response does not establish complete visibility. Until that propagation
exists, require explicit local withdrawal on reported upstream permission loss and make the profile's
limitation visible; do not advertise automatic SAP permission mirroring.

Tests `AUTH-01..06` (extend native SAP authority/grounding tests):

- AUTH-01: two companies with identical record IDs, names and displayed document numbers remain
  isolated through capture, normalized replay, app reads, citations and business joins.
- AUTH-02: resource denial and deliberately partial record visibility are detected against declared
  controls. Zero rows cannot establish zero business activity without independent coverage proof.
- AUTH-03: pause/revoke installation or resource between every issuance, secret resolution, contact,
  custody, grounding, read, claim and ACK boundary. Deny the affected operation; preserve unaffected
  resources and the original durable bytes. Explicit authorized restoration succeeds.
- AUTH-04: shrink upstream visibility after ingestion. Previously visible affected records become
  ineligible according to the agreed withdrawal protocol; disappearance never proves deletion.
  Exercise both detected API denial and silently reduced results. No release if detection/coverage
  cannot meet the profile's stated permission-revalidation window.
- AUTH-05: rotate a credential while a worker is active; old generation cannot continue or replay
  into a new company, and the corrected generation completes without discarding old receipts.
- AUTH-06: invalidate a scope during business calculation/publication and cold source read. Native
  fences block stale totals/citations, not just acquisition. No persistent authorization cache.

### G3 — Import coverage, consistent cutoffs and update semantics

First define the smallest coverage contract: installation generation, resource, scan identity,
retained page receipts, start/end and observation times, cursor, completion/error and independent
controls. Reuse native scan/capture owners. Add durable coverage state only if native receipts cannot
express the required result; do not create a second cursor or company-wide business-data mirror.

Coverage is per resource. Publishing useful individual Evidence must not imply a complete scan or
an atomic multi-resource snapshot. A downstream workflow selects a compatible completed coverage
set, or shows an explicit gap and cannot publish a verified amount.

Tests `DATA-01..07` (proposed `tests/app/test_sap_b1_coverage.py` plus native sync tests):

- DATA-01: complete import matches an independent ID/count/digest oracle, including an empty
  collection with affirmative zero-coverage evidence. Partial permissions are not a passing zero.
- DATA-02: fail page N, restart, recover exact custody and finish. Prior valid Evidence survives;
  incomplete coverage remains visible until completion. No duplicate accepted record/effect on replay.
- DATA-03: insert, edit and remove records between offset pages, including offset-boundary changes.
  Either meet the declared consistent-extract protocol or mark the scan unreconciled and repeat
  within an authorized window. Never claim snapshot completeness from stable ordering alone.
- DATA-04: one resource is late while another refreshes. Cross-resource totals remain unverified
  until their required cutoff/coverage controls agree; last verified results carry their old date.
- DATA-05: repeat unchanged scans and exact capture replays. Observation revision behavior is
  explicit; exact replay has no duplicate effect. Preserve original source bytes and IDs.
- DATA-06: cancellations, missing rows, upstream access loss and actual deletion have distinct
  outcomes. No automatic deletion/retraction from absence or cancellation flags alone.
- DATA-07: restore an older SAP backup, change CompanyDB/endpoint or replace the tenant with reused
  native IDs. Fence continuity until explicit source-successor reconciliation; never rewrite history.

Choose consistency from actual partner capabilities: stable export/read window with independent
controls, or a separately proven update/version strategy. An ETag alone is not collection history.

### G4 — Scale, payload and failure budgets

Retain the current simulator profile and its historical bounds. Introduce a versioned production
profile only after G0 and a failing end-to-end workload establish its need. Do not globally raise
existing limits or silently reset the native single-slot SAP retry policy. Reuse durable allowance
owners; any extra retry policy needs explicit finite reservation and crash/restart proof.

Tests `SCALE-01..05`, using the existing native harness:

- SCALE-01: independent 10,001-record fixture crosses the old 512-record boundary and verifies the
  last record, exact membership and cold replay. Also run the larger of that workload and the
  declared customer qualification volume. This small fixture alone is not company-scale proof.
- SCALE-02: boundary and boundary+1 tests for page bytes, record count, pages/scan, document size,
  deadline and memory/spool limits. Fit the partner's largest required document; oversize results
  have actionable feedback, no cursor advance and a successful explicitly corrected import.
- SCALE-03: ignored Prefer, unexpected nextLink/skiptoken, duplicate/out-of-order keys and malformed
  numeric/UTF-8/JSON responses cannot silently truncate or skip records. Qualify supported server
  pagination positively; unsupported paging must block that profile.
- SCALE-04: slow DNS/connect/TLS/headers/body, numeric and date-form Retry-After, 429/5xx and expired
  sessions consume only approved contacts/time. No hidden re-login, unbounded retry, overlapping
  scanner or restart-based budget reset. Permanent 401/403 needs explicit correction, not backoff.
- SCALE-05: measure complete admission through durable app-readable completion plus selected
  business publication, including setup, transport, normalization, cold reads and finalization.
  Pin inputs/runtime and count SQL, connections, reads, bytes and retries. Meet G0's numeric targets
  and unchanged correctness/authority/recovery witnesses on repeated serial runs.

The historical shared ERP core failure remains 3.507275s against 2s. Its performance work is still
human-deferred. Do not rerun it under this plan alone or redefine that target; production qualification
must record this open prerequisite and obtain separate authority before attempting its closure.

### G5 — SAP-to-Collections mapping and independent Finance controls

Keep raw SAP Evidence and native workflow state as existing authorities. Define source-scoped native
keys, not display numbers, and identify the exact records behind invoices, allocations, credit notes,
reversals and cutoffs. Extend SAP collections only when those inputs require them. Compare SAP's
actual available semantics rather than assuming a field named balance is gross or net.

Tests `BIZ-01..05` (proposed `tests/product/test_sap_b1_collections.py`):

- BIZ-01: Finance independently specifies a partially paid invoice and expected balance before
  implementation. Derive the same exact decimal amount from accepted SAP originals, with row/record
  citations readable under the user's own current permissions.
- BIZ-02: partial payment, correction, reversal, credit note, cancellation, duplicate allocation,
  another invoice's payment and repeated displayed numbers have independent expected outcomes.
  Only the exact matching contribution changes the balance; corrected postings can reopen a case.
- BIZ-03: gross-vs-net basis, currency/exchange rate, unit, tax treatment, document/posting dates,
  fiscal period and timezone are explicit. Missing/incompatible inputs yield unknown, not zero.
- BIZ-04: mapping/UDF errors can be corrected through existing review/import commands, preserving
  original revisions. A custom object/add-on/attachment requirement blocks launch until G11 passes.
- BIZ-05: Feed the existing Collections setup/case/Finance–Sales–CEO lifecycle without hand-built CSV
  intervention once the mapping is accepted. Verify source withdrawal, correction, share renewal and
  cold recovery. SAP ingestion still performs no SAP business writes or external sends.

The export workflow remains supported until its users and proof have migrated deliberately. It is
not an accidental dual writer. Name the mapping owner and removal gate for any temporary adapter;
retire it only after exact parity, permission, correction and recovery checks pass for its consumers.

### G6 — Supervised operation and incident handling

Deploy the existing native role responsibilities under the current runtime/service supervisor;
reuse scheduling primitives if suitable. Add only SAP-specific production wiring, finite execution
windows, protected configuration and health signals. First run manually supervised before adding
recurring activation. Pause and operator correction remain distinct from transient retry.

Tests `OPS-01..05` (proposed `tests/deployment/test_sap_b1_partner_service.py`):

- OPS-01: only one eligible scanner owns a resource. Competing workers, lease expiry and repeated
  supervisor restarts preserve finite contacts, exact checkpoints and live/backfill separation.
- OPS-02: due schedule, maintenance exclusion, missed run and source-age breach produce the agreed
  state/alert. Reading health never triggers a scan. Restore service and verify freshness recovers.
- OPS-03: expired credentials, missing CA and partner outage identify the right incident owner.
  Exercise correction to completion and real alert delivery; an exit code alone is not delivery proof.
- OPS-04: bounded retries retain attempt accounting through crashes. Successful GET plus failed
  Logout retains custody, pauses correctly and completes explicit cleanup/replay without refetch.
- OPS-05: receipts/logs/metrics omit secrets, cookies and raw business bodies; labels have bounded
  cardinality. Long-running memory/storage stay within G0's declared profile over retained history.

### G7 — Package, migration, restore and rollback

Inventory all changed runtime imports/public contracts, role configuration, topic registrations,
least-privilege grants, forward migrations and release lock/hash consumers. No historical SQL edits,
ledger bypass, new canonical writer or Think activation. Onboarding must select a qualified package,
not import local demo supervisors into production.

Tests `REL-01..05` (extend deployment SAP runtime and migration/package tests):

- REL-01: installed wheel/image outside the checkout contains all declared runtime, SQL and config;
  exact migration inventory/digests and public contract snapshots match the candidate.
- REL-02: prove fresh and explicitly selected predecessor-database upgrades preserve original rows,
  constraints and checksums. Reapply new forward SQL safely. Divergent source histories fail closed
  until a reviewed upgrade sequence exists; do not bypass the current prefix guard.
- REL-03: real non-admin process roles have only enumerated access. Normalizer/Evidence workers
  receive no SAP secrets/network access; acquisition has no canonical write or model authority.
- REL-04: restore database and retained objects/checkpoints/broker state to an isolated target; prove
  original IDs, citations, revoked grants and resume behavior within agreed recovery targets.
- REL-05: roll back application to the declared compatible predecessor without undoing migrations
  or duplicating accepted effects. Retire owned proof targets after compact custody and final checks.

### G8 — Exact partner acceptance and support declaration

Run only after explicit approval for the named endpoint, account, resources, date window and request
budget. Use a sandbox first. The partner and data owner must confirm controls independently.

Tests `LIVE-01..04`:

- LIVE-01: initial import and second-cutoff refresh match declared record membership and Finance
  controls; trace each accepted amount to original SAP records and the actual served release.
- LIVE-02: revoke/restore approved access, rotate a credential, restart a worker and recover a
  deliberately interrupted scan. No cross-company read or unauthorized continuation succeeds.
- LIVE-03: customer completes the selected workflow without engineer-created replacement inputs;
  verify corrected and stale data, outage notification and a recovered cutoff.
- LIVE-04: supervised operation for at least seven consecutive calendar days and three reporting
  cutoffs, including a maintenance/outage simulation, meets every G0 target. This is proposed minimum
  acceptance, not an achieved reliability result; extend for longer customer freshness cycles.

Publish a support record naming partner, B1 patch/engine, API/auth/network profile, resources,
volume/latency envelope, business mapping version, release, executed receipts, exclusions and owner.
Do not generalize one hoster/HANA/v2 pass to all partners, SQL versions or authentication schemes.

### G9 — Conditional authentication and network compatibility

Implement only the variant required by G0, using existing secret/credential ownership. No browser
login automation, borrowed employee cookies, global redirect following or arbitrary header injection.

Tests `COMP-01..04`:

- COMP-01: selected SSO/OIDC/token flow, token refresh, expiration, wrong audience/company and
  credential rotation. Unapproved resources cannot resolve tokens; corrected scope completes.
- COMP-02: selected API gateway key/client certificate/proxy route works; an invalid/revoked key,
  certificate or gateway route fails before leaking credentials or falling back to a public endpoint.
- COMP-03: approved gateway prefix and continuation rewriting preserve origin/resource/query scope;
  malicious cross-host continuation or redirect remains rejected. If compression is needed, prove
  both compressed and decompressed byte/CPU bounds against a decompression-bomb control.
- COMP-04: missing API access or interactive-only MFA produces a clear partner-blocked result and
  an agreed machine-integration requirement. No unsupported profile is marked connected/qualified.

### G10 — Conditional outbound-only SAP edge

Reuse existing ERP edge assignment, authenticated gateway, encrypted bounded spool and central
custody contracts. Replace only the fabricated provider acquisition with the qualified SAP adapter.
Prove the smallest SAP page across that boundary before expanding resources or adding supervision.

Tests `EDGE-01..04` (extend private-network/spool tests plus a new SAP edge integration file):

- EDGE-01: actual built SAP edge artifact reads a local approved TLS SAP-shaped endpoint and
  uploads outbound to the native gateway, normalizer and authorized app read. No inbound route.
- EDGE-02: runtime contains no central DB/S3/Kafka credentials or clients; assignment identity,
  expiration, certificate rotation, company/resource scope and revocation are enforced at both ends.
- EDGE-03: lost network/ACK, process and power-loss windows retain encrypted fsynced bytes. Spool
  capacity stops provider reads before overflow; upload-only recovery drains within approved bounds
  without source refetch or duplicate canonical effects.
- EDGE-04: exact real partner edge topology passes G8 and G0's footprint/recovery targets. Synthetic
  edge proof or a direct-connect SAP pass cannot satisfy this gate.

### G11 — Conditional additional resources and change mechanisms

Tests `EXT-01..04`, scoped to the required extension:

- EXT-01: required payments/credits/purchasing/stock resource has native identity, independent
  oracles, authority checks, custody/replay and positive business contribution tests.
- EXT-02: UDF meaning is versioned in the mapping; required UDO/add-on resources have their own
  explicit bounded decoder and permissions. Metadata inspection never grants automatic access.
- EXT-03: attachments have original-byte lineage, size/type/access limits and revoked-source denial;
  attachment interpretation is a separate scope and cannot supply authority or instructions.
- EXT-04: any incremental/watermark/webhook strategy proves out-of-order, duplicate, late/backdated
  and missing events, gap recovery, reconciliation and access loss against a full independent oracle.
  Retain the qualified full-scan mode until the replacement's coverage and removal gate are met.

## 5. Scenario-to-test coverage register

Each row is an onboarding/qualification obligation, not a claim that a partner exhibits it. These
IDs cover the preceding conversation's scenario inventory, including supported paths and blocked
outcomes. Multiple rows can apply to one installation.

| ID | Scenario | Priority/package | Acceptance |
| --- | --- | --- | --- |
| N01 | Standard reachable HTTPS API | P0 G0/G1 | ON-01, CON-01 |
| N02 | API disabled or external use refused | P0 G0 | ON-04, COMP-04; explicit blocked/export alternative |
| N03 | Desktop/browser access only | P0 G0 | ON-01/04; no false API-ready claim |
| N04 | Stable outbound IP allowlist | P0 G0/G1 | ON-04, CON-01; approved and unapproved egress cases |
| N05 | VPN/private route required | P0 G0/G1 or G9 | ON-01, CON-01, COMP-02 |
| N06 | HTTPS reverse prefix | P0 G1 | CON-02, COMP-03 |
| N07 | Corporate proxy/special gateway | P2 G9 | COMP-02/03 |
| N08 | Outbound-only private SAP | P2 G10 | EDGE-01..04 |
| N09 | No usable API; export-only agreement | P0 G0 | ON-04; preserve existing reviewed export workflow, no direct-sync claim |
| A01 | Standard CompanyDB/password login | P0 G1 | CON-01/04 |
| A02 | SSO/OIDC/token authentication | P2 G9 | COMP-01 |
| A03 | Interactive MFA/browser session only | P2 G9 | COMP-04 |
| A04 | Extra API key, mTLS or signed gateway scheme | P2 G9 | COMP-02/03; selected scheme only |
| A05 | Expired/locked/rotated account | P0/P1 G2/G6 | AUTH-05, OPS-03 |
| A06 | Login succeeds, resource forbidden | P0 G2 | AUTH-02/03 |
| A07 | Successful response has partial record visibility | P0 G2/G3 | AUTH-02/04, DATA-01 |
| A08 | Valid credentials for wrong company or sandbox | P0 G0/G2 | ON-02, AUTH-01 |
| A09 | Several company databases / reused native IDs | P0 G2/G5 | AUTH-01, BIZ-02 |
| A10 | Permissions shrink after ingestion | P0 G2 | AUTH-04/06 |
| A11 | Integration-account/license/session restrictions | P0 G0/G4 | ON-01, SCALE-04/05; partner confirms permitted use |
| V01 | HANA or SQL, different B1 patches | P0 G0/G1 | CON-03; exact profile support record |
| V02 | Old deployment without Service Layer | P0 G0 | ON-01/04; blocked or separately agreed export path |
| V03 | OData v1/v2 URL and response profiles | P0 G1 | CON-02/03, SCALE-03 |
| V04 | Private CA, expiry, hostname mismatch | P0 G1 | CON-02; corrected trust positive |
| V05 | Redirects, HTML login pages, rewritten responses | P0/P2 G1/G9 | CON-02, COMP-03 |
| V06 | Forced compressed responses | P2 G9 | COMP-03 |
| V07 | Load balancing and session stickiness | P0 G1 | CON-04, SCALE-04 |
| V08 | Foreign/unexpected continuation destination | P0 G1/G4 | CON-02, SCALE-03 |
| D01 | Small stable collection | P0 G1/G3 | CON-01, DATA-01 |
| D02 | More than 512 records / full historical import | P0 G4 | SCALE-01/05; last-page and exact-membership proof |
| D03 | Large page or single invoice | P0 G4 | SCALE-02 |
| D04 | Ignored page-size request / novel paging | P0 G4 | SCALE-03 |
| D05 | Slow but otherwise valid partner | P0 G4 | SCALE-04/05; declared profile, no hidden limit change |
| D06 | Insert/update/remove while paging | P0 G3 | DATA-03 |
| D07 | Interrupted/partial collection or mixed resource cutoffs | P0 G3 | DATA-02/04 |
| D08 | Empty response | P0 G2/G3 | AUTH-02, DATA-01 |
| D09 | Unchanged scan or duplicate delivery | P0 G3 | DATA-05 |
| D10 | Near-real-time/delta requirement | P2 G11 | EXT-04; full-scan latency must otherwise satisfy G0 |
| D11 | Cancellation/disappearance/deletion/access loss | P0 G2/G3 | AUTH-04, DATA-06 |
| D12 | Restored backup, moved endpoint or replaced company | P0 G3/G7 | DATA-07, REL-04/05 |
| B01 | Four existing SAP collections | P0 G1 | CON-01/03; one accepted original per resource |
| B02 | Required payments/credits/purchases/stock | P0 G5 + G11 | EXT-01, BIZ-01/02 |
| B03 | UDFs, UDOs and add-ons | P0 mapping / P2 extension | BIZ-04, EXT-02 |
| B04 | Attachments/documents | P2 G11 | EXT-03 |
| B05 | Duplicate displayed document numbers | P0 G5 | AUTH-01, BIZ-02 |
| B06 | Gross/net/open balance, partials and reversals | P0 G5 | BIZ-01..03 |
| B07 | Currency, units, taxes, dates/timezones/fiscal periods | P0 G5 | BIZ-03 |
| B08 | Populate actual Shaurya workflow | P0 G5 | BIZ-05, LIVE-03 |
| F01 | Failed login, expired session, permanent denial | P0 G1/G2 | CON-05, AUTH-03, SCALE-04 |
| F02 | 429/5xx, maintenance, connection timeout | P0/P1 G4/G6 | SCALE-04, OPS-02/03 |
| F03 | Failure before durable raw storage | P0 G1/G3 | DATA-02; unchanged cursor and authorized corrected success |
| F04 | Object success/broker failure or broker success/cursor failure | P0 G3/G7 | DATA-02/05, REL-04; no extra provider read after custody |
| F05 | Normalizer/canonical worker crash | P0 G3/G7 | DATA-02/05, REL-04 |
| F06 | Malformed/unsupported source content | P0 G4 | SCALE-02/03; exact DLQ/redrive or explicit supported correction |
| F07 | Logout fails after successful read | P1 G6 | OPS-04 |
| F08 | Pause/revocation mid-operation | P0 G2 | AUTH-03/06 |
| F09 | Clock regression or overlapping independently timed scans | P0 G3/G6 | DATA-07, OPS-01; explicit conflict, no invented source ordering |
| O01 | Supervised pilot vs recurring service | P0/P1 G1/G6 | CON-01 then OPS-01..05 |
| O02 | Maintenance windows and missed freshness | P1 G6 | OPS-02/03 |
| O03 | Partner upgrade or authentication change | P1 G7/G8 | CON-03, REL-01, LIVE-01/02; profile requalification |
| O04 | Endpoint/CA/credential change | P1 G2/G7 | AUTH-05, CON-02, DATA-07 |
| O05 | Users read old data during outage | P0/P1 G3/G6 | DATA-04, OPS-02, BIZ-03 |
| O06 | Backup/restore and rollback | P1 G7 | REL-02/04/05 |
| O07 | Customer withdrawal/offboarding/retention | P1 G2/G7 | AUTH-03/04/06; stop future I/O, deny withdrawn reads, verify agreed retention on an isolated fixture |

## 6. Proof wiring and release checklist

Extend existing simulator cases in `tests/support/sap_b1_simulator.py` and the existing service-layer,
normalization/acquisition, authority/grounding/sync, deployment and e2e SAP tests. Reuse ERP private
network/spool tests for G10 and the Collections source/import checks for G5. Preserve their meaningful
assertions and independent expected inputs; a renamed witness needs an explicit behavior mapping.

Proposed future Make selections: `test-sap-b1-partner-core` (G1–G3),
`qualify-sap-b1-partner-scale` (G4), `test-sap-b1-collections` (G5),
`test-sap-b1-partner-operations` (G6–G7), and `qualify-sap-b1-partner-live` (G8).
These names are not installed today. Add each only with existing, collected test nodes. Keep live
execution opt-in with an exact profile/grant, never a dependency of provider-free CI. Report supported
profile variants individually; unavailable variants remain pending rather than silently skipped.

For each package: requirement → affected producers/consumers → original failing proof → smallest
implementation → corrected success plus rejection/recovery controls → installed-runtime receipt.
Record source/contract/fixture/migration/release pins, actual executed nodes, retained counts and
independent control results, timing/work counts where applicable, failures and resource retirement.
Do not infer coverage from test counts, file presence, ancestry or a simulator label.

Production release requires all applicable P0/P1 packages, any required P2 variant, resolved mandatory
performance prerequisites, explicit source-history database upgrade proof and G8 sign-off. No
customer activation until required coverage, authority, business meaning and operational tests pass.

## 7. Lifecycle and cleanup inventory

| Category | Proposed change | Preservation / retirement gate |
| --- | --- | --- |
| Runtime | Extend current SAP/native owners; add production composition only after G1 | No second ingestion/cursor/canonical owner; remove superseded wiring only with mapped assertions |
| Contracts/config | Versioned approved profiles, coverage and selected optional mechanisms as needed | Existing defaults and historical decoding retained explicitly; no universal plugin registry |
| Persistence/schema | Prefer current receipts/roles; justify each necessary addition at its owning package | Forward-only idempotent migrations, package locks and predecessor proofs; no historical edits |
| Business mapping | Add source-bound SAP inputs for the declared workflow | Preserve native cases, staff replies, citations and exports until deliberate consumer migration |
| Dependencies | None selected by this plan | Add a library only for an evidenced protocol need, with scoped review and lock changes |
| UI | No redesign proposed | Change only existing onboarding/coverage/freshness consumers that the accepted contract requires |
| Tests/proof | Extend current harnesses and add scoped cases above | Keep old failures, custody, actual allowances and historical source pins; no fingerprint refresh to hide lost guarantees |
| Operations | Supervised roles, finite schedules, alerts and selected deployment profile | No automatic activation, allowance reset or paused-run resumption |
| Temporary compatibility | None authorized now | Any later bridge names its owner, current consumer, removal evidence and exact gate before implementation |
| Documentation | New plan now; package-specific runbook/support records later | Historical simulator qualifications remain historical; no retrospective live claims |

The original planning task changed no executable runtime. The later execution amendment permits
the scoped G1–G3 lab implementation and proof described above, with lifecycle accounting in its
execution report. It does not reopen explicitly deferred work.

## 8. Planning validation and authoritative references

Original planning validation: review scenario coverage and gate dependencies, validate existing local
links and named existing test files, and run scoped whitespace/diff checks. No application tests,
CI, provider calls or infrastructure are needed for this documentation-only change. Acceptance
criteria were future work at that checkpoint. The execution amendment and LAB report record later
authorized implementation/results; they do not retroactively certify REAL qualification.

- [SAP Service Layer API reference](https://help.sap.com/doc/056f69366b5345a386bb8149f1700c19/10.0/en-US/Service%20Layer%20API%20Reference.html)
- [SAP Service Layer deployment](https://learning.sap.com/courses/leveraging-the-sap-business-one-service-layer/installing-sap-business-one-service-layer)
- [SAP Business One Cloud authentication scopes](https://help.sap.com/docs/SAP_BUSINESS_ONE_CLOUD/c3a2e34ed796424a8817ad872bff4a79/bc66c71a21eb42298fc1543a93adc79f.html)
- [SAP data ownership](https://help.sap.com/docs/SAP_BUSINESS_ONE/68a2e87fb29941b5bf959a184d9c6727/623b455619f9ed10e10000000a44147b.html)
