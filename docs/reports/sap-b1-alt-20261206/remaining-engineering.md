# Remaining SAP adapter engineering — 2026-12-06

The owner now authorizes actual COM/HANA adapter implementation, documented real-schema
profiles, four-resource mapping and installed packaging without partner access. This resumes
A4/A5/A6 engineering; the initial Items OFFLINE acceptance at316004e7 remains historical evidence.
OFFLINE, CLIENT_IMPORT, ENGINE, SDK and REAL are separate qualification states.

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
unchanged. Complete cutover/rollback, installed packaging and independent COM/native QA acceptance
remain in progress until their final receipts are reviewed here.
