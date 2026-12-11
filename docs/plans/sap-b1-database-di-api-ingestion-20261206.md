# SAP B1 direct database and DI API ingestion implementation plan

Date: 2026-12-06. Planning baseline: `codex/fyralis-saurya`, `116e7bde`.
Current status: **defined OFFLINE extension lab profile accepted**, production source `f8990f1c`.
Actual COM source, HANA factory, V2 four-resource profiles/mapping, native atomic cutover/rollback
and installed Linux-role/source package are implemented and independently reviewed. See the
[current implementation, tests and explicit limits](../reports/sap-b1-alt-20261206/remaining-engineering.md).
Actual client/ENGINE/Windows SDK/REAL qualification and unselected deployment/scale profiles remain separate.

Historical initial checkpoint:
Status: initial A0/A1/A2/A3 OFFLINE Items core accepted after the December 6 execution directive.
Final production source `9b61331b` passes SQL-shaped/fake-DI native app/replay and preserved Service
Layer gates, independent QA and deterministic security/recovery checks. ENGINE/SDK/REAL and wider
A5/A6 remain unqualified; actual COM and HANA/real-schema engineering gaps are explicit in the
[final report](../reports/sap-b1-alt-20261206/executive-implementation-report.md).

Add two read-only acquisition methods to the existing SAP B1 pipeline: direct SQL Server/HANA
reads and a Windows DI API reader. Build and prove each smallest path through an ordinary authorized
application read before expanding resources, packaging or operation. Preserve one native custody,
cursor, canonical Evidence, grounding and authority architecture. No partner is required to begin
engineering; available infrastructure determines which verification levels can actually pass.

This plan supplements the [partner-hosted plan](sap-b1-partner-hosted-ingestion-20261205.md).
It does not resume its G4–G11 packages, CI, held ERP performance work, model calls, live credentials,
production deployment, recurring schedules or SAP business writes. The later implementation directive
authorizes these adapter packages without granting real environment access or production use.
The [execution register](../reports/sap-b1-alt-20261206/implementation-tracking.md) and independent
QA records supersede planning-only status; acceptance tests below retain their original obligations.

## 1. Verification levels and achievable support

Record a separate result for every method, resource, engine, schema/B1 patch, driver/SDK build,
OS and topology. Each result includes source/runtime pins, workload, exact executed cases and
limitations. Unexecuted profiles remain **NOT RUN**. The accepted initial profile is recorded
separately from those gaps; no aggregate test count establishes support.

| Level | Inputs | What a pass establishes | Can proceed without a partner? |
| --- | --- | --- | --- |
| OFFLINE | Independent fabricated rows/objects, fake DB/DI sessions, existing native Fyralis infrastructure | Contract, mapping, authority, custody, replay, coverage and correction behavior under specified faults | Yes; no SAP SDK or company credentials required |
| ENGINE | An authorized actual SQL Server or HANA instance, official driver and fabricated B1-shaped schema | Actual dialect, type conversion, TLS, grants, transactions, paging and cancellation for that engine | SQL Server can use an appropriately licensed local development instance; HANA needs a legitimately available instance/client. Neither is assumed installed |
| SDK | Windows, matching authorized DI API installation and an accessible licensed B1 test company | Actual COM activation, company login, object enumeration/reads, errors, cleanup and SDK mapping | A company-owned licensed sandbox can substitute for partner access. Windows alone or an installed SDK without a company cannot pass this level |
| REAL | Approved exact customer/partner deployment and independent controls | Identity, permissions, schema/localization, network, licensing/account approval, operational and customer acceptance for that profile | Requires actual environment access; a different sandbox does not qualify the hoster |

OFFLINE DB fakes are not SQL Server/HANA tests. A local non-B1 engine is not a B1 schema test.
A fake DI object is not an actual COM/SDK test. Report partial availability explicitly, with no
silent skip labeled as a pass. Partner refusals remain unsupported/blocked access outcomes.

## 2. Current owners and required changes

Repository inspection at the baseline found no `pyodbc`, `hdbcli`, `SAPbobsCOM` or database/DI
acquisition implementation. The `database_engine` setting on the existing SAP config does not
create such a connection. Important existing bindings are Service Layer-specific:

| Boundary | Existing implementation | Planned reuse or necessary change |
| --- | --- | --- |
| Config and admission | [SAP types](../../src/fyralis/connectors/sap_b1/types.py), [partner declarations](../../src/fyralis/app/sap_b1_partner_onboarding.py) | Keep V1 Service Layer validation/digests unchanged; add closed method-specific configs and a versioned onboarding profile |
| Acquisition and recovery | [SAP executor](../../src/fyralis/connectors/sap_b1/acquisition.py), [native state](../../src/fyralis/connectors/runtime/acquisition.py) | Reuse leases, attempt slots, prepared commands, receipt recovery and CAS; add DB/DI readers and exact method bindings |
| Custody | [ERP completion](../../src/fyralis/connectors/erp/capture.py) and native S3/Kafka owners | Same exact-byte object/broker receipt boundary and sole cursor handoff; no second capture store |
| Decode, normalize and replay | [normalizer](../../src/fyralis/connectors/sap_b1/normalization.py), [replay](../../src/fyralis/connectors/sap_b1/replay.py) | Currently decode OData pages with V1 configs. Add explicit versioned DB/DI decoding and replay bindings; retain old exact replay |
| Canonical ingestion | [SAP snapshot adapter](../../src/fyralis/connectors/sap_b1/evidence.py), [normalized contracts](../../src/fyralis/ingestion/sap_b1.py), [capability registration](../../src/fyralis/app/sap_b1_ingestion_capability.py) | Current ingress, producer version and topic checks are explicit. Register reviewed new formats/versions through this owner without bypassing assertions |
| Authority and grounding | [SAP authority](../../src/fyralis/app/sap_b1_authority.py), [grounding](../../src/fyralis/app/sap_b1_grounding.py), immutable SQL 059/060/064 | Preserve fresh exact installation/resource guards, withdrawal/restoration, ordinary reads and claim/ACK |
| Coverage and foreground scan | [coverage verifier](../../src/fyralis/connectors/sap_b1/coverage.py), [sync runner](../../src/fyralis/app/sap_b1_sync.py) | Verifier currently imports Service Layer decoder and concrete executor. Introduce only the small typed seam required by the new readers; preserve native controls/final freshness checks |
| Runtime | [SAP role composition](../../src/fyralis/app/sap_b1_runtime.py) | Explicit method selection, driver/SDK readiness, credential isolation and content-free outcomes; no automatic fallback |
| Optional private agent | Existing [ERP edge](../../src/fyralis/connectors/erp_synthetic/edge.py), assignment/gateway and encrypted spool | Reuse laws and owners after removing evidenced synthetic assumptions through reviewed public contracts. Current synthetic edge is not a ready SAP or Windows agent |

Before editing a shared owner, inventory its other producers/consumers and map retained assertions.
Use public facades with exact owner identity. Do not add another app-level canonical writer or
weaken the ingestion adapter's current wire checks to accept arbitrary new payloads.

## 3. Proposed connection and record contracts

### Method and authority binding

Keep source type `sap_b1`; introduce explicit `service_layer`, `database` and `di_api` method
selection in new versioned bindings. Hash the method, exact endpoint/company/database or schema,
engine, credential reference, mapping/query-set version, visibility policy, extraction protocol
and relevant driver/SDK profile into approved authority. Resource grants remain explicit.
Secrets remain outside config, receipts and diagnostics.

For database access require a pinned engine/driver profile, host/port, database and schema,
verified TLS settings, credential reference, approved view/query-set identifiers, isolation or
stable-extract policy and bounded read settings. No free-form connection-string/SQL API, discovery
that expands grants, wildcard host/schema permissions or cross-company joins.

For DI require the exact Windows/bitness/B1 patch/SDK profile, company, server/SLD requirements,
credential reference and approved objects/fields. Confirm account and licensing requirements
against that installation; do not infer them from an API login or redistribute SAP SDK binaries.

Initial authentication scope is dedicated database credentials with verified TLS, and explicit DI
company credentials under an approved Windows service identity. Integrated Windows/Kerberos, HANA
certificate/SSO and alternative DI authentication remain separately qualified profiles; admission
must refuse an unimplemented scheme. Auth support is not inferred from engine support.

Use one active acquisition method per logical resource and generation. Never silently fall back
from Service Layer failure to broader database access. A switch requires explicit approval,
successor-generation fencing, independent company/visibility confirmation and compatible record
coverage. Preserve the opaque source identity only after proving it denotes the same source.
Do not derive it from hostnames or CompanyDB. Distinct companies with equal IDs stay isolated.

### Raw capture and normalized records

DB/DI have no original HTTP response. Capture a versioned deterministic typed read-result envelope
containing native field names/types/values, ordered native keys, method, extraction/query/SDK mapping
version and cursor/window metadata. Retain DI object XML as original content when used; parse with
external entities/DTD disabled and explicit size/depth limits. Preserve decimal precision, nulls,
Unicode and dates without locale-dependent conversion or invented defaults. Hash and retain these
exact extraction bytes before normalization. They are a recorded driver/SDK result, not network
packet evidence or proof that the remote source was complete.

Use `RawCaptureCommandV3` and the existing raw SAP topic where its contract permits. Proposed new
ingress names are `sap_b1_database_poll` and `sap_b1_di_api_poll`; explicitly allowlist them only
with their matching decoder/config/producer versions. A DB envelope must never masquerade as a
Service Layer page. No new broker topic is needed unless an actual isolation requirement proves it.
Version the new normalization contract; do not change the meaning of historical V1 bytes/digests.

Start with a documented bounded field projection for each resource. Compare semantic projections
across methods, not whole raw-response hashes: DB rows, DI XML and OData JSON differ legitimately.
On a source-method switch, required fields/children must be preserved. A smaller projection cannot
replace a richer current record silently; block the switch or explicitly agree the changed data
contract. Old observations and raw lineage remain readable under current authority.

| Initial resource | Native key | Proposed DB origin | Proposed DI read path |
| --- | --- | --- | --- |
| Items | `ItemCode` string | Approved projection over `OITM` | `Items.GetByKey` |
| BusinessPartners | `CardCode` string | Approved projection over `OCRD` | `BusinessPartners.GetByKey` |
| Orders | `DocEntry` integer | Approved `ORDR` header and explicitly mapped child rows | `Documents(oOrders).GetByKey` |
| Invoices | `DocEntry` integer | Approved `OINV` header and explicitly mapped child rows | `Documents(oInvoices).GetByKey` |

These origins follow SAP's [Items](https://help.sap.com/doc/089315d8d0f8475a9fc84fb919b501a3/10.0/en-US/SDKHelp/SAPbobsCOM~Items.html),
[BusinessPartners](https://help.sap.com/doc/089315d8d0f8475a9fc84fb919b501a3/10.0/en-US/SDKHelp/SAPbobsCOM~BusinessPartners.html)
and [Documents](https://help.sap.com/doc/089315d8d0f8475a9fc84fb919b501a3/10.0/en-us/sdkhelp/SAPbobsCOM~Documents.html)
documentation. Exact columns, joins, line keys, UDFs and localization are profile-specific mapping
work, not a promise of complete financial data from four tables. Never page a fan-out join as if
each joined row were one document. Bound headers and child expansion independently; reject an
oversized document with actionable feedback rather than silently dropping its lines.

### Security, consistency and recovery

For DB ingestion use a dedicated principal restricted by the DBA to SELECT on approved objects or
filtered views. An application `read_only` flag or read-only connection hint is not sufficient.
No runtime DDL/DML, stored procedure execution, table creation, CDC enablement, index installation
or source configuration changes. DBA setup is a separately reviewed script, never executed by the
reader. SAP's [database security guidance](https://help.sap.com/docs/SAP_BUSINESS_ONE_ADMIN_GUIDE_SQL/f6fb230cc90949d8b66586a39189992b/41da14e000664d689e1d1adf80c8fe6d.html?locale=en-US&version=10.0_SP_2611)
describes company-scoped database accounts; it does not grant Fyralis an external account.

Direct SQL can expose data beyond SAP application restrictions. Require independently approved
company/resource/field/row visibility and filtered views where needed. If that policy cannot be
enforced, reject the DB profile. Retain explicit collection withdrawal/restoration; no automatic
SAP ACL mirroring claim. Treat DI visibility similarly: test the actual account/object/query scope.

Use fixed reviewed parameterized keyset queries, strict key ordering/collation, unique tie-breaks
and schema fingerprints. Engine-specific adapters handle quoting, page limits, types and metadata.
No `SELECT *`, arbitrary SQL, `NOLOCK`, dirty reads or offsets over mutable joined datasets.
Update timestamps are not a reliable change log; initial delivery is bounded full snapshots,
not exactly-once CDC, historical completeness or inferred deletion.

First supported consistency profile: an independently identified stable extract/read-only snapshot
provided by the source owner, or the immutable fabricated fixture. An ordinary SQL view or replica
is not automatically stable; replicas also need an approved lag/cutoff control. A transaction snapshot
lost at process death cannot be reopened by remembering a last key. An interrupted scan of mutable
data must remain incomplete/unreconciled or restart under a newly approved extract identity without
combining windows. Do not hold an unbounded transaction across native page handoffs. A later live
transaction-snapshot profile needs its own bounded owner and proof. SQL Server snapshot isolation
requires database configuration and provides transaction-scoped consistency; statement-level
row versioning alone is not a cross-page/cross-resource guarantee.
[Microsoft snapshot-isolation documentation](https://learn.microsoft.com/en-us/dotnet/framework/data/adonet/sql/snapshot-isolation-in-sql-server).

DB query or DI call retries consume explicit native attempt budgets. Disable driver/SDK reconnect
loops that could conceal extra reads. Reuse recorded custody before any new provider/SDK call;
never reset an exhausted allowance on restart or method switch. Do not copy the Service Layer
three-contact budget onto a different protocol. Register and test finite operation budgets at the
same native owner; new provider conditions require an explicit versioned contract/forward migration
only if current constraints cannot express the evidenced correction path.

## 4. Prioritized work packages and acceptance tests

P0 establishes the usable core for both methods. P1 completes engine/platform, four-resource and
deployment coverage. P2 is conditional expansion. The owner later explicitly activated the hierarchical agent roster for execution.
Acceptance IDs below remain the original obligations; actual commands, results and verification
levels are in the execution report and traceability matrix.
Every refusal with an intended correction includes an explicit corrected-success witness.

| Package | Priority and owner | Dependencies | Deliverable and acceptance |
| --- | --- | --- | --- |
| A0 Profile and native contract | P0, connector/security owner | Current source inventory | Versioned admission, method bindings, mapping specification, native budget and raw/decoder registration. `ALT-01..03` |
| A1 SQL Server Items slice | P0, DB connector owner | A0 | Fixed query → typed captured bytes → native custody → normalization → grounding → ordinary app read. `DB-01..03`, `CORE-01` |
| A2 DI Items slice | P0, DI connector owner | A0 and proven shared capture path | Bounded helper protocol and fake SDK backend through the same native app path; Windows COM backend isolated behind it. `DI-01..03`, `CORE-01` |
| A3 Security, recovery and coverage | P0, security/runtime owner | A1/A2 smallest paths | Native authority, explicit correction, receipt-first recovery, independent controls and no duplicate canonical effects. `CORE-02..05` |
| A4 HANA and actual DI runtime | P1, engine/Windows owner | A1/A2/A3 | HANA reader/dialect and authorized real engine proofs; actual Windows/SDK login/read/cleanup proofs. `DB-04`, `DI-04`; unavailable prerequisites stay pending |
| A5 Four-resource mapping and method cutover | P1, data owner | A3 and relevant A4 profile | BP/order/invoice projections, child integrity and safe source-method change. `MAP-01..03` |
| A6 Packaging and optional local agent | P1, runtime/deployment owner | Proven relevant slices | Explicit runtime selection, installed artifacts, driver/SDK readiness and required topology. `OPS-01..03`; outbound mode is conditional, not an additional canonical architecture |
| A7 Exact SAP and hoster acceptance | P1 release gate, SAP admin/data owner | Relevant OFFLINE/ENGINE/SDK and existing REAL prerequisites | `REAL-01..03`; exact support matrix, operational targets and customer approval |
| A8 Further resources/change feeds | P2, only evidenced scope | A7 plus explicit need | Payments/credits/stock, incremental feeds or automatic network provisioning need separate contracts/gates; not prerequisites for bounded snapshot engineering |

Recommended order: A0 → SQL Server Items OFFLINE/native → DI Items OFFLINE/native → A3 → available
ENGINE/SDK work → A5 → A6 → A7. HANA and unavailable SDK work do not block SQL Server/fake-DI core
engineering. No production route is enabled until its own gates and applicable original G0–G8 pass.

### A0 admission and transport ownership

- **ALT-01:** unknown methods, missing company/schema/driver profiles, broad SQL, embedded secrets,
  insufficient budgets or missing visibility controls produce fixed actionable diagnostics with
  no credentials resolved or I/O. An explicitly corrected fabricated profile reaches OFFLINE readiness.
  Readiness grants no production authority. Old Service Layer V1 profiles/digests remain unchanged.
- **ALT-02:** wrong company/tenant/source/method/generation/query version or alias is refused before
  source access and again at native handoff. The valid exact binding completes. Method switch fences
  old leases/deliveries without losing old raw/attempt history or granting new resource scope.
- **ALT-03:** each ingress accepts only its registered envelope/version. Cross-format confusion,
  corrupt length/hash/type fields and unknown normalizer versions are rejected; corrected exact
  bytes replay cold without any DB/SDK credentials. Existing Service Layer replay still matches.

### A1 and A4 database acquisition

- **DB-01:** independently specified Items including Unicode, case-sensitive keys, nulls and exact
  decimals cross multiple pages with no missing/duplicate key and correct terminal/empty behavior.
  Fake-driver call counts and ENGINE query counts match the declared finite budget. DB cursor order
  uses the approved engine collation and cannot discard distinct keys through Python case folding.
- **DB-02:** fixed allowlisted templates bind hostile key values as values. Reject unapproved tables,
  schema substitutions, cross-database targets and runtime DDL/DML/EXEC before submission. ENGINE
  tests with the dedicated principal prove prohibited writes and out-of-scope reads fail while the
  approved SELECT succeeds. Fakes prove app containment only, not actual grants.
- **DB-03:** invalid certificate/hostname, wrong database, denied object, schema/column/type drift,
  timeout, dropped connection and changed extract identity stop the scan without a verified label
  or cursor leap. Explicit credential/schema/extract correction succeeds under the approved native
  generation/budget. Mutable-page insert/update/delete faults cannot produce verified completeness.
- **DB-04:** execute the same fixed corpus on each claimed actual engine with pinned official
  driver, TLS, grants, key ordering, numeric/date conversions, isolation and cancellation. HANA
  syntax fixtures alone remain OFFLINE. SQL Server results do not qualify HANA or a real B1 schema.

### A2 and A4 DI API acquisition

Use a small Windows .NET helper with a closed length-bounded request/response protocol and a
read-only session interface. A local Fyralis runner supervises it over private local IPC. No public
COM endpoint, arbitrary SQL/method dispatch, general remote shell or SAP write command is exposed.
The fake backend needs no SAP interop package and can exercise framing/serialization without SAP.
An actual Windows backend uses the locally installed authorized SDK with the pinned profile.

SAP documents DI API as COM and not supporting multithreading. Use one serialized company session
per worker process on its owning COM thread; do not share COM objects across threads. Proposed
implementation uses a dedicated STA thread, deterministic object release and bounded subprocess
termination if a COM call hangs. [SAP DI API documentation](https://help.sap.com/docs/SAP_BUSINESS_ONE/a2c93a1c88a24f1faeee3d3f62fbde7a/1c66e99da4864964ac11bb74e49786b8.html?locale=en-US).

Enumerate bounded keys through reviewed SELECT-only SDK queries, then read explicit objects by key.
Do not assume `GetByKey` enumerates a collection. Pin enumeration and object-read call counts and
detect a key disappearing or mutating between them. SAP's `Recordset` can perform DML; it is not a
read-only security boundary. SAP also says core-table modifications through it are unsupported.
Use only fixed SELECT templates. HANA's `RecordsetEx` blocks DML/DDL but is HANA-only; a SQL Server
implementation must use an appropriate separate path.
[Recordset](https://help.sap.com/doc/089315d8d0f8475a9fc84fb919b501a3/10.0/en-US/SDKhelp/SAPbobsCOM~Recordset.html),
[RecordsetEx](https://help.sap.com/doc/089315d8d0f8475a9fc84fb919b501a3/10.0/en-US/SDKHelp/SAPbobsCOM~RecordsetEx.html).

- **DI-01:** fake session trace is connect → bounded key enumeration → explicit reads → disconnect/
  release on the owning thread. Valid Items reach native app reads; attempted Add/Update/Remove,
  arbitrary query, unknown object or cross-company request has no callable protocol path.
- **DI-02:** unavailable SDK/COM registration, unsupported bitness/profile, failed company login,
  authorization/license error, missing object, malformed XML and secret-bearing vendor errors yield
  fixed safe conditions. Declared correction succeeds; no passwords or raw vendor messages leak.
- **DI-03:** process death/hung read/cleanup failure, revoked assignment and lost IPC response retain
  the exhausted read slot and correct custody state. Recovery uploads/replays retained bytes without
  SDK refetch after custody; unresolved session cleanup is action-required. A new helper cannot
  reuse stale lease authority. Fake/helper proof is separate from actual COM-process proof.
- **DI-04:** on an authorized Windows/B1 sandbox pin OS, SDK patch/bitness, engine, user and server/
  SLD profile; prove activation, company identity, bounded enumeration/reads, denied operations,
  cleanup and restart. Only this executed result can claim SDK compatibility. SDK installation
  alone cannot pass login, licensing, permissions or actual numeric serialization acceptance.

### A3 common native guarantees

- **CORE-01:** for each adapter take an independent 32-Item fixture through exact encrypted object
  custody/Kafka, canonical Evidence, ordinary grounding/fresh authorization and 32 issued app
  original reads. Preserve raw lineage and semantic expected values. Think/outbox consumption is off.
- **CORE-02:** withdraw access during source read, custody, normalization, grounding and app read/
  claim/ACK. Current native fences reject stale work, unaffected resources still succeed and explicit
  restoration succeeds without cursor/allowance reset. Row-filtered DB fixtures never ingest excluded
  records. Test distinct companies sharing native keys and local reported permission loss.
- **CORE-03:** inject crashes after response, prepare, object write, broker acceptance, receipt,
  cursor advance and canonical commit. Preserve each stage's original observations/receipts;
  repeated recovery is idempotent. Receipt-persisted cursor-handoff recovery makes zero DB/DI/object
  reads and uses fresh native fences; later normalization still needs the retained original object.
  A response lost before durable custody is not silently re-fetched with
  the same exhausted slot. Prove the explicit approved correction path as well as containment.
- **CORE-04:** empty/unknown controls, missing/extra keys, equal-count wrong membership, changed
  content/children, mixed cutoffs, pending refresh, schema/query drift, replica lag and final scope
  changes cannot verify. Correct independent controls and a genuinely stable extract succeed.
  Never generate expected controls from actual capture; no counts-only proof or inferred deletion.
- **CORE-05:** verify the new small decoder/executor seam against unchanged Service Layer TLS,
  session, custody recovery, scope withdrawal, coverage, source isolation and cold replay witnesses.
  Run only affected shared-native and non-SAP guards when their actual bodies change. Review all
  consolidation witness/input deltas before updating a fingerprint; retain original failures.

### A5 mapping and cutover

- **MAP-01:** each of four resources has independent expected fields/children, stable native keys,
  precise money/currency/null/date/enum handling, cancellation-as-content and explicit UDF policy.
  Missing/unmapped required fields and oversized children fail with correction guidance. Optional
  omitted fields are documented; no fabricated whole-resource or Finance-completeness label.
- **MAP-02:** read the same stable fabricated corpus through SL, DB and DI; compare the declared
  common semantic projection and exact resource membership. Retain distinct raw formats and replay
  hashes. A versioned mapping difference is visible and cannot silently truncate current content.
- **MAP-03:** drain/fence an approved method change; old in-flight work cannot overwrite new state.
  Same-source keys remain stable without duplicate logical objects; a new capture remains a new
  observation. An unresolved company/field/scope mismatch blocks cutover. Explicit rollback uses a
  newly approved generation, preserves audit/history and never restores stale credentials/leases.

### A6 packaging and deployment

Two DI topologies may be qualified separately: a Fyralis-managed Windows worker with an approved
private route and existing central role credentials, or a partner-local Windows agent that holds
only local SAP credentials and uploads outbound through an authenticated gateway. The latter must
not receive central PostgreSQL/S3/Kafka credentials. DB ingestion similarly needs either an approved
direct/private route or the separately qualified outbound agent. This does not provision a VPN.

- **OPS-01:** installed packages outside the checkout expose explicit methods and fail readiness
  when a required driver/SDK is absent. Pin dependencies, checksums, licenses, supported platforms,
  CA/auth configuration and secret handling. Drivers are optional method dependencies; existing
  Service Layer/Linux installs must not import Windows COM or require DB drivers. No SAP binary is
  checked in or redistributed without the required rights. Fresh and upgrade migration/package
  checks apply if an evidenced new schema is necessary.
- **OPS-02:** if outbound topology is selected, prove the actual new artifact through the existing
  assignment/gateway/spool laws: mTLS, exact source/method/resource/generation/expiry, fresh permission,
  encrypted fsynced bounded spool, no central secrets and no inbound listener. Lost ACK/network and
  restart drain original captures exactly once at the canonical boundary. Stop source reads before
  spool overflow. Do not claim the synthetic edge already establishes any of this on Windows/SAP.
- **OPS-03:** manual foreground scans have bounded status, pause/resume, secret rotation, process
  cleanup and content-free actionable diagnostics. Preserve pending work on shutdown and explicitly
  retire owned test databases/containers/workers after proof, retaining compact source-pinned receipts.
  No scheduler or performance claim is introduced by packaging.

### A7 real qualification and release

- **REAL-01:** SAP admin/hoster approves exact route, company identity, database views or SDK account,
  field/row visibility, software/licensing and permitted query load. Independently known records
  and denied records agree with controls. Missing DB access or permission to install a DI worker
  remains blocked; an export or Service Layer choice requires its own approved profile.
- **REAL-02:** compare all declared resources/children with a stable independent SAP extract at
  agreed cutoffs, including permissions, schema/localization/UDFs, source restore/clone and replica
  history/lag. An indistinguishable silent restore needs external attestation. Customer/Finance
  accepts the supported data meaning; ingestion success alone is not financial reconciliation.
- **REAL-03:** on the exact approved topology meet numeric import/refresh/query-load/memory/spool/
  recovery targets, then prove credential rotation, maintenance, outage/restart and rollback.
  Define targets and complete-operation timing before a separately authorized run. Preserve the
  held 3.507275s/2s ERP failure and CI skip; no adapter proof overrides those release prerequisites.

## 5. Offline work and bounded first delivery

The first authorized engineering batch can implement A0, A1/A2 OFFLINE and A3 without waiting for
a partner: new closed configs, fixed query builders, independent relational/DI fixtures, helper
protocol/fake backend, typed serialization, explicit normalizer/replay dispatch and native app
proof. Use the existing [fabricated corpus](../../tests/connectors/fixtures/sap_b1/v1/records.json)
as semantic input, with separately authored relational/XML fixtures and independent expected
controls. Do not derive the expected rows by running the same mapper under test.

Start with 32 Items, 8 per page and at most 64 KiB captured page bytes for each method, retaining
existing native page/lease limits. Before implementation pin method-specific deadlines and maximum
connect/identity/schema/enumeration/query/object-read/cleanup calls; count all of them, including
failed cleanup. A DI per-item read is not one HTTP GET. Exceeding these bounds is action-required,
not permission to raise them. These are finite correctness fixtures, not production capacity goals.

Add these proposed tests only where an existing file cannot own the new boundary:
`test_sap_b1_database.py`, `test_sap_b1_database_engine.py`, `test_sap_b1_di_api.py` and a helper
test project next to the Windows helper. Extend existing acquisition, coverage, authority, sync,
contract and native e2e witnesses through the new method parameter. Keep independent expected
fixtures separate from implementation fixtures. These proposed paths/commands are not installed.

Then, when the relevant legitimate infrastructure is available, run SQL Server ENGINE, HANA
ENGINE and Windows SDK separately. Missing infrastructure does not halt the remaining OFFLINE
packages. A self-owned licensed B1 sandbox advances SDK/SAP engineering qualification without
qualifying an unknown partner. Record exact profile support; do not promise all B1 installations.

## 6. Lifecycle, integration and closeout

| Category | Planned change | Preservation and cleanup gate |
| --- | --- | --- |
| Runtime/contracts | Add only two reader implementations, explicit versioned bindings and necessary shared decode/capture seams | Service Layer V1 remains a supported permanent path; old-format replay is deliberate, not an unnamed temporary bridge |
| Persistence/custody | Reuse native tables, raw V3, broker and canonical owners | No new cursor, coverage table, duplicate writer or second checkpoint store; forward migration only after a failing native constraint proves the need |
| Config/dependencies | Optional official DB clients and a bounded Windows helper with pinned requirements | No global dependency upgrade, arbitrary SQL endpoint or runtime flags for speculative modes; secret values stay in existing custody/local agent custody |
| Authority/grounding | Extend registered versions/bindings only as necessary | Keep INVOKER/current-generation/resource/read/claim/ACK fences; historical SQL and audit events immutable |
| Tests/proofs | Add missing transport tests; extend shared witnesses and actual installed native path | Preserve meaningful original assertions and failures; exact source/environment pins; no relabeled simulator/ENGINE/SDK/REAL proof |
| Operations | Direct/private worker initially; outbound adapter only for selected topology | No new scheduler, VPN automation, source-side DB objects or broad source privileges; stop/retire all completed owned lab resources |
| Documentation | New plan and current-position entry now; runbooks/support matrix with implementation later | No implementation, schema, dependency, source registration, deployment or qualification changes in this planning commit |

Nothing is superseded, retired or deleted by this planning task. No temporary dual-ingestion path
is approved. For implementation, the connector owner must map producer → decode → canonical →
grounding → authorized read → recovery for each method, run the smallest affected gates, commit
meaningful learning records and report exact remaining ENGINE/SDK/REAL gaps. Preserve the existing
partner plan's security, business, operations and release acceptance; the new methods add profiles,
not exemptions. No partner information or permission question is needed to finish this plan.

Planning validation completed: reviewed current source dependencies and official SAP/Microsoft
references; checked 25 unique acceptance IDs, nine prioritized packages, four verification levels
and 26 existing local links across the edited documents. Historical journey text is unchanged and
scoped whitespace/diff checks pass. Application tests, CI, SDK/driver installation and infrastructure
runs are not needed for this documentation-only task. The new acceptance cases have not been executed.
