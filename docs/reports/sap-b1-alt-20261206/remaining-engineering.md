# Remaining SAP adapter engineering — 2026-12-06

The owner now authorizes actual COM/HANA adapter implementation, documented real-schema
profiles, four-resource mapping and installed packaging without partner access. This resumes
A4/A5/A6 engineering; the initial Items OFFLINE acceptance at316004e7 remains historical evidence.
OFFLINE, CLIENT_IMPORT, ENGINE, SDK and REAL are separate qualification states.

**ACCEPTED — DEFINED OFFLINE EXTENSION LAB PROFILE COMPLETE.** Implementation and independent
acceptance are complete for the bounded profile below. Production source is frozen at `f8990f1c`;
subsequent changes are QA/records. [Independent final decision](extension-qa-assessment.md#final-independent-decision--2026-12-06)
and [Git/resource closeout](extension-git-closeout.md) retain exact proof and limits. No real SAP
qualification is implied.

## Lifecycle and affected paths

Add versioned V2 declarations, one shared fixed schema/query manifest, strict native-field codec,
actual optional official-client/COM adapters and focused offline witnesses. Modify the existing
executor, approved authority, native decoder/normalizer/replay/coverage, configured composition and
packaging only where V2 explicitly requires them. Reuse existing custody, cursor, canonical,
grounding and authorized-read owners. No new persistence, migration, second ingestion architecture,
scheduler, VPN, write-back or model/provider call is selected.

Preserve Service Layer V1 and accepted synthetic Items V1 bytes/digests/replay. Neither contract is
silently superseded. V2 is explicit and never a fallback. Resource approvals remain exact; a method
switch must drain/fence old work and account for omitted richer SL content. Retain historical failed
proofs. Retire only new owned proof topologies, empty databases and clean worktrees after receipts;
keep donor branches and immutable source/tool evidence. No SAP binaries enter Git or wheel.

## Review and acceptance register

| Boundary | Implementation / OFFLINE requirement | Other qualification |
| --- | --- | --- |
| V2 declarations | Exact installation/resource/version/auth/bounds; no silent V1 coercion | Approval references remain declarations |
| HANA | Pins before import; explicit TLS/identity; selected metadata/keys; fixed bounded queries; cancellation and supervised termination | CLIENT_IMPORT held for actual license review; ENGINE/REAL not run |
| COM | Actual late-bound Windows activation; read-only pinned registration preflight; STA, fixed text queries, GetByKey identity, exact null/decimal and release ledger; same production algorithm exercised with fake automation | Windows SDK/license/company/SQL syntax remain SDK/REAL not run |
| Four resources | Items/BP/Orders/Invoices native fields; parent/line keys, sentinels, exact Decimal19.6, dates, enums and explicit UDF exclusion | Documented structural profile is not engine certification |
| Native integration | Same raw/cursor/canonical/replay/coverage owners; exact authority; correction/recovery; explicit cutover and rollback evidence | No remote consistency/visibility claim |
| Packaging | Installed wheel/helper outside checkout; correct resources/origins, optional dependencies, explicit method/readiness, bounded foreground lifecycle | No distribution of SAP client/SDK materials |

Root owns shared facades/integration/records. Six specialists retain their prior responsibilities;
QA Lead independently owns three test domains, progressively within four active slots. All actual
model/effort metadata must match the authorized root high and child medium configuration before
acceptance. Independent tests freeze source and QA before/after execution. Test counts overlap;
passing mocks do not qualify the actual engine or SDK.

CI remains skipped. The held ERP3.507275s/2s performance gate and unrelated paused work remain held.
No push/PR is requested. Current implementation and QA receipts will be recorded here as reviewed.

## Reviewed integration so far

V2 declarations (59 cases), optional HANA V1 API construction (14 mocked cases), shared production
COM row materializer (seven linked-source console cases) and real-schema mapping (45 cases after
root correction) pass focused root checks. These are component results; source/runtime overlap
prevents aggregation. No actual HANA client or Windows COM activation was executed.

Public facade review exposed the expected missing snapshot entries for eight newly exported V2
models. All1024 old model schemas are byte-for-byte equal as JSON; only the eight new schemas were
added. Exact public identity/cold import and architecture contract tests pass; all93 inherited
facade Ruff diagnostics remain identical, with no additions.

Root review reproduced an empty comparison corpus accepting an unknown current format. The pure
cutover preflight now checks closed format and both bounded tuple corpora before iteration; five
fault/corrected cases pass. This does not grant activation authority. Mapping scalar/query/child,
SL comparison and loss checks initially used business manifest SHA
`6fbc8bb09cfc0f314b81e78775ff6e94eb522eb5c1cc6e647c5c923a3dd0eaa0`.
The current shared projection/query manifest is73578bytes, SHA
`01ed44ddeb78cbb2925a02f4ec1f592a4d517e2ad8578d10bc3c4f1460b980d4`.
It adds the same selected-metadata SQL templates for Python and C#; all prior business entries
remain exact after removing that addition. This projection hash differs from the separately
pinned Windows SDK registration-manifest hash. No accepted historical V1 extraction is rewritten.

## Reviewed current implementation and executed checks

Actual optional factories now construct supervised V1/V2 SQL Server and HANA sessions. The HANA
factory pins the complete installed wrapper/native-client layout, version, origins and explicit
trust/key material before import, disables reconnect/topology fallback and preserves trailing
spaces. Identity checks bind both tenant database and company schema. Fixed selected metadata,
parameterized header/child queries and strict native codecs cover all four resources. No actual
HANA client import has occurred; SAP client license review remains an explicit prerequisite.

The production Windows COM source includes pinned registration/Windows identity preflight,
late-bound STA activation, a bounded session/RCW release ledger, fixed Recordset text/null-flag
queries, GetByKey identity checks and a strict private V2 helper protocol. Scalar Unicode is
serialized as exact UTF8, avoiding false page overflow from supplementary-character escaping.
The Linux OFFLINE automation backend substitutes the COM automation boundary while executing
the same production session, row, projection and protocol code. This does not execute Windows COM.

DB and DI supervisors preserve a fully acknowledged page when cleanup transport is lost and mark
cleanup required; truncated/malformed/trailing output and authorization denial cannot create a
candidate. Confirmed unsent cleanup permits do not count as source contacts, and cleanup is never
retried implicitly. Original failure bundles and corrected-success receipts remain separately pinned.

Cached canonical publication and authorization metadata now use one fresh native shared effect
guard. Installation replacement, explicit pause/resource withdrawal and automatic cleanup pause
serialize through its exclusive counterpart. A retained worker delivery can recover after an
explicit authorized resume without source or raw-object refetch. The paused-predecessor CAS binds
the exact installation, latest operator event and all native resource state before a disabled
successor can replace it. No new persistence or migration was needed.

The configured runtime now selects explicit versioned methods, passes all resource bindings and
loads provider files only for a fresh source read. Local artifact inspection performs no client
import, helper launch, secret resolution or source connection. Root review found and corrected the
HANA parser/factory package-member mismatch: package pins use safe relative package members,
while trust/key paths remain absolute. The supported configured Python role is Linux; Windows
Python ACL handling/outbound deployment is not qualified by POSIX file checks.

| Executed proof | Result / source scope | Evidence |
| --- | --- | --- |
| Independent DB reader gate | Exact current four-file55PASS once; unchanged DB source through15598fd1 | [Tester1 report](extension-tester1-db.md) |
| Independent DB oracles | Initial20PASS/14FAIL from invalid Orders fixture retained; corrected34PASS, then added wide-catalog2PASS separately | Same report; no36-case aggregate claim |
| Root native authority/CAS | Final29PASS in63.44s on frozen c902c44e: five profiles, withdrawal/correction, read-only role, lock ordering, worker recovery and predecessor CAS | Private `root-native-c902c44e/{native.xml,before.json,after.json}` |
| Retained capture extraction | Existing coverage13 plus new corruption/correction2PASS, frozen32535e46 | Private `native-cutover-retained-reader` receipts; identical old ordering/checks |
| Runtime/public seams/snapshot | Root67PASS; global repository architecture test1FAIL on inherited debt | Private `root-runtime-seams.xml` |
| Architecture preservation | Baseline316004e7 has125 unbaselined violations; current123, no added path/message multiplicity | Private `architecture-baseline-316004e7/receipt.json`; baseline unchanged |
| Strict typing / facade debt | Four changed runtime/DI modules pass; facade retains93 inherited Ruff diagnostics | Private root receipts; no blanket formatter/baseline waiver |

These counts overlap earlier component runs and are not added together. The root runtime aggregate
includes48 deployment cases. The whole-repository architecture gate remains red; the two removed
violations came from replacing private runtime imports with exact public owners. Unrelated debt is
not repaired or hidden by this SAP task. CI remains skipped and the held ERP performance gate is
unchanged. The complete native/cutover/installed acceptance that followed this checkpoint is below.

## Complete native and installed evidence

Production freezes at `f8990f1cbdf013415c8f4672da315e65bd4ae894`; later additions are QA and
records. The reviewed actual source adds [cutover assessment/activation](../../../src/fyralis/app/sap_b1_cutover.py)
to the existing [configured runtime](../../../src/fyralis/app/sap_b1_runtime.py),
[native state](../../../src/fyralis/connectors/runtime/acquisition.py),
[HANA factory](../../../src/fyralis/connectors/sap_b1/database_hana.py),
[V2 DB reader](../../../src/fyralis/connectors/sap_b1/database_v2.py),
[V2 DI supervisor](../../../src/fyralis/connectors/sap_b1/di_api_v2.py) and
[production Windows COM facade](../../../services/sap-b1-di-helper/ComWindows.cs).

| Gate | Actual executed result | Distinction |
| --- | --- | --- |
| Independent actual reader → native app | One operation91.482s: spawned SQL-shaped DB reader and compiled production COM automation, four resources × nine records each;16 captures and72 Evidence observations/issued originals | SQL Server profiles; external DB/COM boundary fabricated, native TLS/KMS S3/Kafka/PG and app are actual |
| Independent cutover/rollback | One corrected operation171.204s: DB(SQL)gen1 → COM(HANA)gen2 → actual local TLS Service Layer richergen3 → DB(HANA-shaped)gen4;144 observations,36 stable logical keys,32 retained captures | HANA-shaped fake vendor and COM automation, not actual HANA/SDK; source identities and history persist |
| Cutover adversarial correction | Actual generic worker's36 wrong-topic quarantines cannot drain pending SAP publication; exact-topic resume succeeds. A real staged resource INSERT interruption rolls back; SAME assessment retry succeeds | No hand-seeded completion receipts in this independent native proof; old source/raw/canonical/app remain fenced |
| Root-reviewed cutover component corrections | Six native cases pass on frozen1c3a55e4: invalid operators, two activation interruptions, wrong-topic drain | Original REDs retained; no source read or new custody write during correction |
| Additional retained-boundary gates | Five cases pass63.10s after test-helper reuse: pending raw, pending grounding, empty control,257 actual retained cycles, four-resource SL↔DB positive | Explicit resume/drain/correction;257-capture case refuses before any partial object audit and retains all rows |
| Final installed current wheel | `1f3c62932405de2448a82630668b85d4bed43af98a87a927c7e891a9e13c2106`:576 module origins under installed target; exact15 helper source files/manifest/cutover/runtime bytes; four resources × nine compiled-reader records, pages8+1 | Outside checkout; no optional vendor client import or native-pipeline claim in this installed reader probe |

The original failed cutover attempt was a QA import from the wrong facade, before source execution;
it and its fully retired owned topology remain a separate failed harness receipt. The corrected
node alone was rerun. Existing component and native counts overlap and are not added together.
Elapsed walls above describe these functional workloads, not a latency qualification or performance
improvement. Think and route-outbox consumption remain zero.

Assessment uses one exclusive native effect guard while already paused. It validates exact retained
custody through the same coverage reader, regenerates normalizer outputs and requires completed
canonical/control/grounding effects. Passive eligible model-route rows are retained, not consumed
or cancelled. It compares each alias's latest complete cycle against the declared target corpus with
the single existing semantic/loss gate. The assessment hashes source/target declarations, corpus,
loss paths, scope equivalence, approval and explicit extract/cutoff references; those references
attest declarations and do not observe a remote company or grant external authority.

Activation CASes the paused predecessor's exact installation, latest operator event and resource
state, then runs the existing registrar/resource/pause owners on one connection and outer transaction.
Inner transactions are savepoints; the registrar owns the exclusive lock. A failure leaves the
original paused generation/token/grants/history intact, so the corrected same assessment can retry.
No new SQL writer/store, nested connection guard or migration is introduced. Rollback creates a
strictly newer generation, including return to richer Service Layer records. Old leases, source
executors, raw bindings, canonical delivery and app access remain fenced until newly approved data
is captured and grounded. Logical keys persist while each generation's observations remain history.

## Delivered profile and remaining qualification

| Area | Delivered engineering limit / remaining obligation |
| --- | --- |
| Resources | Items/OITM, BusinessPartners/OCRD, Orders/ORDR+RDR1, Invoices/OINV+INV1; selected core fields only, explicit `exclude_all_v2` UDF policy |
| Values | Exact Decimal19.6, all three document amount bases, native typed keys, nullable values, dates, enums, ordered parent/line membership; no FX or financial reconciliation inference |
| Source bounds | Eight records/page plus ninth-header sentinel;16 lines/document,128/page,64KiB capture; DB6 top-level operations/16s, DI14/32s, no retries; counts are not packets or hidden SDK reconnect guarantees |
| Audit bounds | At most12 exact aliases,256 retained captures/16MiB and512 proposed members/resource. Exceedance refuses; it never partially approves, deletes history or resets slots. Larger-history/volume operation remains an engineering/scale profile limit |
| Direct DB profile | Linux ODBC18 or pinned hdbcli2.28.22; dedicated database credentials, explicit approved TLS material and selected schemas/queries. Actual dialect, grants, casts, isolation, TLS and cancellation remain ENGINE/REAL NOT RUN |
| DI profile | Local Windows helper, approved identity/SID and exact SDK registration, declared SQL2019 or HANA/SLD endpoint. Actual registry/activation/marshaling/RCW behavior, SDK text/null fidelity, login/license and company permissions remain SDK/REAL NOT RUN |
| Runtime/package | Linux file-based configured roles and portable helper sources are delivered. The Windows helper/backend is implemented; Windows Python file ACL/CLI profile and service/outbound installation are not implemented/qualified by POSIX checks. No VPN, scheduler or automatic fallback |
| Actual client imports | Python pyodbc5.5.0 bridge CLIENT_IMPORT passed separately with no DB connection. HANA client installation/import remains NOT RUN pending license review; no SAP materials redistributed |
| External approval | No partner/company selected, credentials used or hoster access approved. Exact scope/visibility, B1 patch/localization, network/account/license, consistency, Finance controls and volume/recovery acceptance require the actual approved environment |

The delivery closes the requested core engineering for this declared profile. It does not claim
universal B1 deployment, unlimited company sizes, all fields/authentication schemes, actual Windows
role deployment or partner production readiness. Historical SL V1/synthetic alternate V1 bytes,
all1024 prior model schemas, all old external lock entries and every historical migration remain
unchanged. The11 new snapshot entries add eight V2 and three already-existing V1 contracts. Old
test definitions were not removed; reviewed fixture extensions only select an isolated helper binary
or add exact V2 digest/ingress branches. Physical proof resources are retired after receipts, with
donor branches and immutable original failed evidence preserved.

## Final ownership, lifecycle and closeout

Root reviewed actual source and assertion diffs; six specialists and three independent testers
reported under the requested QA Lead. All11 actual latest session configurations were verified:
root GPT6.1Sol/high, ten children GPT6.1Sol/medium. The final independent decision is accepted at
the defined OFFLINE level. Source/test pin manifests and failed approaches remain immutable audit
evidence outside Git; named report links preserve their exact attribution.

Added explicit V2 contracts/codec/profile manifest, optional client factory, production COM source,
mapping, cutover API, lazy role selection and exact source-wheel inventory. Modified only existing
native custody/normalization/authority/recovery owners where required. Removed duplicated retained
validation by sharing its original owner; no old protocol, test definition, migration or store was
retired. Existing SL/synthetic V1, immutable SQL, prior receipts and donor branches remain preserved.
No compatibility bridge, extra scheduler, VPN, write-back or second canonical architecture remains.

Every owned fixture database was retired after exact OID/client checks. The final owned PG17 catalog
contains only postgres/template defaults and its original lab role; zero other clients preceded a
successful smart stop. No database files were manually deleted. All three QA3 owned topology attempts
retired their containers/networks and preserved all79 preexisting container identities/states. All10
new clean worktrees were removed; nine compiled proof/support files were archived outside Git before
removal. Branches, source snapshots, tool inputs and compact proofs remain. No company data copy or
owned live proof process remains. The original CI skip, ERP3.507275s/2s hold and other pauses persist.
