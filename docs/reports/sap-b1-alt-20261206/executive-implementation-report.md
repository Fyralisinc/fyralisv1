# SAP B1 alternate ingestion — initial engineering acceptance

This is the historical initial Items checkpoint. The subsequently authorized actual COM/HANA,
four-resource and packaging delivery is accepted separately in the
[current extension report](remaining-engineering.md) and [independent assessment](extension-qa-assessment.md).
Statements below about then-unimplemented engineering remain historical, not current status.

2026-12-06. Branch: `codex/fyralis-saurya`. Execution base: `1d257239`, containing planning ancestor
`116e7bde`. Accepted production source: `9b61331be1fc2948af289c8f733dbac70563f7f1`; subsequent commits
add independent QA and records. Master personally reviewed every changed integration boundary. The master final engineering
decision accepts the initial OFFLINE core; independent QA acceptance is linked below.

**ACCEPTED — OFFLINE CORE COMPLETE** for the directive's initial A0/A1/A2/A3 Items objective.
SQL-shaped and compiled fake-DI acquisition each reach 32 ordinary authorized application originals
through the existing native architecture. Independent QA Lead and all three testers reported.
No unresolved demonstrated critical security or integrity defect remains in this accepted profile.

| Required final distinction | Decision |
| --- | --- |
| OFFLINE CORE COMPLETE | Yes, initial Items profile; source/fixture limits below |
| ENGINE QUALIFICATION COMPLETE | No; SQL Server/HANA/B1 schema/grants/TLS not executed |
| SDK QUALIFICATION COMPLETE | No; actual COM backend/profile engineering and Windows/SDK/company proof remain |
| REAL PARTNER QUALIFICATION COMPLETE | No; no selected/approved partner installation or customer acceptance |
| BLOCKED — ENGINEERING | Real B1 query/projection profiles, official HANA factory, actual COM, wider A5/A6 delivery |
| BLOCKED — INFRASTRUCTURE | Actual source engines, Windows/licensed SDK/test company unavailable |
| BLOCKED — AUTHORIZATION | Exact external company/partner access and production activation not authorized |

The accepted fake profile does not establish connectivity to an actual SAP company. The optional
ODBC18 factory is implemented and instrumented with fakes; it is not engine-qualified. Actual COM
is explicitly unimplemented and refuses before credential access/process creation. These are
engineering gaps as well as unavailable qualification environments.

## Final architecture

```mermaid
flowchart TB
    CFG[Approved closed method binding] --> EX[Existing native SAP executor]
    EX --> LEASE[Existing current lease and single durable attempt slot]
    LEASE --> SL[Service Layer V1 reader]
    LEASE --> DB[Fixed SQL Server / HANA dialect reader]
    LEASE --> DI[Supervised local DI reader]
    DI --> IPC[Private bounded framed IPC]
    IPC --> FAKE[Compiled .NET fake backend]
    IPC -. future qualified profile .-> FUT[Actual COM backend: not implemented]
    SL --> RAW[Existing guarded raw V3 custody: encrypted S3 and confirmed Kafka]
    DB --> RAW
    FAKE --> RAW
    RAW --> CURSOR[Existing receipt-first recovery and cursor-last advance]
    CURSOR --> EX
    RAW --> NORM[Registered decoding and normalization]
    NORM --> CAN[Existing sole canonical Evidence owner]
    CAN --> GROUND[Existing deterministic grounding]
    GROUND --> AUTH[Fresh native authorization]
    AUTH --> APP[Ordinary issued application original read]
    CTRL[Independent member / content / extract controls] --> VERIFY[Existing native coverage verifier]
    RAW --> VERIFY
    LEASE --> VERIFY
```

All methods remain explicit. Exact config, company, source, resource, generation, format and cursor
bind acquisition and handoff. A returned callback's metadata cannot choose cursor progress: native
acquisition decodes the captured original bytes. Prepared command headers are checked before
receipt-only advance, which performs zero source/object reads. Later normalization still reads
the retained original object. No second custody store, cursor, canonical writer or checkpoint exists.

The observer and canonical adapter independently enforce the approved alternate resource and the
same strict six-field record codec. Observer metadata additionally requires exact decoded ItemCode
identity. Retained raw decoding is credential-free and can proceed while paused; fresh canonical,
grounding and app fences control publication/release. This does not erase prior raw custody.

## Implementation and lifecycle

| Category | Added or modified | Preserved / remaining |
| --- | --- | --- |
| Contracts | Closed method configs, readiness declarations, exact typed extraction, bounded key cursors and operation budgets | Service Layer V1 schema/digests/public contracts remain unchanged; readiness grants no activation |
| Database | Fixed SELECT-only templates, engine byte key order, typed conversion, supervised driver phases, optional pinned Linux ODBC18 | No arbitrary SQL, writes, stored procedures, offset scan or automatic retry; HANA official factory and real schema profiles remain |
| DI | Actual compiled .NET fake helper, private frames/permits, serialized owner thread, bounded process/watchdog cleanup, complete managed support pins and minimal child environment | No SAP interop package/binary, public endpoint or write dispatch; Windows STA/COM/SDK not qualified |
| Native integration | Existing acquisition, format registration, trusted alternate authority, coverage, replay and runtime builder binding seams | One native architecture; ordinary configured CLI still supports legacy SL only pending A6 |
| Security | Before-secret refusal, before-import bridge pins, strict canonical resource/content/key checks and fixed numeric-error conditions | Fresh authority and exhausted-slot laws retained; no permission cache, source fallback or automatic method switch |
| SQL/dependencies/CI | No historical migration, Python lockfile, CI configuration or existing SQL-guard change | .NET build tooling is isolated outside Git; no scheduler, VPN, outbound agent or production activation |
| Retired now | Eleven clean temporary worktrees and all current proof topologies; empty test cluster smart-stopped | Donor branches, failed receipts, final binaries/SDK and reproducibility inputs retained |
| Superseded | Earlier misleading selected-key iteration claim is explicitly invalidated | Original failed-run evidence is preserved; no temporary dual-read/dual-write compatibility path introduced |

The fabricated six fields are ItemCode, nullable ItemName, Valid, nullable UpdateDate/UpdateTime and
nullable exact Decimal38 AvgPrice. They deliberately do not claim actual OITM names/widths/precision
or SDK Double/null fidelity. Richer existing SL records are preserved; no implicit projection cutover
or inferred deletion is performed.

## Executed proof

[Independent final acceptance](qa-consolidated-assessment.md), [traceability](requirement-test-traceability.md)
and [final master receipts](final-native-receipts.json) retain exact scope and commands.

| Executed proof | Result and meaning |
| --- | --- |
| Final Service Layer full native case | 1 pass, 0 skips; 128 fabricated originals/four resources, actual TLS/KMS custody and app reads; JUnit98.692s |
| Final SQL-shaped Items full native case | 1 pass, 0 skips; 32 Items/five pages through actual reader, custody, canonical/app and replay; JUnit65.049s |
| Final compiled fake-DI Items full native case | 1 pass, 0 skips; 32 Items/five pages/52 top-level phases through actual helper and same native/app/replay owners; JUnit46.648s |
| Independent native QA | Source-held36 passes plus separately executed4 actual-worker withdrawal interleavings, no skips; wrong records produce zero Evidence/metadata and corrected inputs succeed |
| Independent retained SL semantics | Four current four-resource replay/canonical cases pass, no skips |
| Independent database reader | 32 spawned-reader/instrumented-driver cases pass; literal separate query/metadata/order/value oracles |
| Independent DI security | Historical43 pass/1 meaningful failure; separately corrected startup subsets and portable positive pass; no invented final44-run aggregate |
| Shared canonical handoff owner | Four passes: crash after native Evidence append plus three transactional handoff points; Jira fixture at the common owner, not SAP SDK proof |
| Scoped engineering checks | Strict affected-file mypy, changed-file Ruff/format/architecture/public-owner identity/cold SAP runtime checks and static consolidation preservation pass |

Each final native topology used production source9b61331b with all 4,298 tracked input bytes and six
artifact hashes unchanged before/after, including its proof wrapper. The runs were serial and their
owned infrastructure retired. Native source after those runs has no production-file delta; later
independent test additions have their own exact executed hashes. Counts across historical/scoped
runs overlap and are not a coverage percentage or performance comparison.

DI nested work is truthful and separate from source phases: 160 enumeration candidate/key reads,
1,024 lookup candidate/key reads, 32 selected keys, 192 getters, 32 serializations and five releases.
These are fake-backend operations, not network packet or actual SDK-call measurements. Source
bounds and the held ERP 3.507275s against 2s performance requirement were not relaxed or rerun.

## Failures corrected and evidence retained

Independent native RED persisted 11 malformed/foreign-resource Evidence records per method under
broader native grants, with observer metadata. The unchanged challenge now refuses all eleven
before Evidence/metadata, then accepts exact integer-valued Decimal 17. A separate valid-content/
wrong-key identity challenge also denies before metadata and corrects successfully. Huge exponent
JSON now yields fixed codec/protocol errors. Known unimplemented COM refuses before credentials
or child launch. Helper IPC loss, hang and cleanup retain finite bounds and native recovery state.

Original trace undercount, startup error, strict projection preservation and evolving QA-file/
interpreter-receipt issues are retained with explicit corrected evidence. One early unaccepted DI
sanity pin file was overwritten; its complete original artifact-pin custody is not claimed. Final
master source/artifact receipts are complete and separate. A platform-filter interruption of QA
reporting was checkpointed; no declined action was bypassed or external system accessed.

Facade checks retain exactly93 inherited lint findings with zero additions/removals. An inherited
baseline-reproduced generic ingestion-first import cycle remains outside this change; actual SAP
cold runtime entrypoints pass. No global-lint, all-history test, sustained-operation or production
claim is made. Deterministic withdrawal interleavings are tested; arbitrary concurrency stress is not.

## Remaining delivery and qualification

| Work | Concrete remaining requirement |
| --- | --- |
| SQL Server ENGINE | Versioned actual B1 schema/query projection; installed pinned driver, TLS/grants/visibility, conversions, stable extraction and cancellation proof |
| HANA ENGINE | Official client factory, actual schema/query profile and independently pinned HANA execution; SQL results do not qualify HANA |
| Windows DI SDK | Implement actual COM/SDK adapter with exact numeric/null mapping, real endpoint/bitness/profile admission, login/licensing/permissions and owning-thread lifecycle proof |
| A5 / MAP-01..03 | BusinessPartners, Orders/Invoices with children, semantic parity, UDF/cancellation/currency policy and approved method cutover/rollback; not implemented for alternate methods |
| A6 / OPS-01,03 | Configured alternate runtime selection, optional dependency readiness, installed artifacts/platform matrix and packaged foreground lifecycle; existing injection/build seams are not this qualification |
| OPS-02 | Outbound topology not selected; no agent/gateway/VPN provisioning work claimed |
| REAL-01..03 | Approved exact hoster/company/version/patch, route/auth/visibility, independent Finance controls, operational targets and customer sign-off |

SAP’s [OITM reference](https://help.sap.com/doc/089315d8d0f8475a9fc84fb919b501a3/10.0/en-US/SDKHelp/oitm.html)
documents validFor, numeric AvgPrice19.6 and integer UpdateTS; its [Items UpdateTime reference](https://help.sap.com/doc/089315d8d0f8475a9fc84fb919b501a3/10.0/en-US/SDKHelp/SAPbobsCOM~Items~UpdateTime.html)
links the SDK property to UpdateTS. Fixed numeric-to-text/null-flag Recordset extraction plus explicit
GetByKey is a researched candidate, not implemented or qualified COM fidelity. Existing partner
G4–G11, CI skip, production/model/paid-run and ERP performance holds remain unchanged.

Preservation inventory: [58 unchanged existing test/class AST nodes and three reviewed helper
changes](behavior-preservation.json), no removed old nodes or weakened consolidation fingerprint.
New/edited local links pass; 90 pre-existing missing historical artifact links remain unchanged.

## Resource and Git closeout

[Cleanup receipt](cleanup-receipt.json): all 38 exact QA database targets plus fixture-owned common
handoff databases retired; final PG17 catalog contained only postgres/template0/template1 with no
other clients. Smart shutdown, absent PID and closed port verified. Eleven clean worktrees retired,
all donor branches preserved and nine helper artifacts archived. Approximately15.5GiB free afterward.
The stopped empty cluster files, pinned SDK/main helper and immutable receipts remain reproducible
build/proof inputs. No full company copy or new active worker remains. Pre-existing stopped November27
inspection resources were preserved outside this task's ownership.

Branch remains `codex/fyralis-saurya`; all reviewed source/QA and final records are committed locally.
No push or PR was requested/performed. All four learning records and the plan/status matrices are
updated. No owner action is needed for this accepted OFFLINE core. Wider engineering and exact
external qualification above remain open; this report grants no deployment authority.
