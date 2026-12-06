# SAP offline extension Git closeout — 2026-12-06

Branch: `codex/fyralis-saurya` (this request's base `316004e738b0401762c70c95e3ebfbcf56b8f0e0`).
Production source freeze: `f8990f1cbdf013415c8f4672da315e65bd4ae894`; subsequent changes are tests and records.
Status: final documentation is committed with this report; no unfinished implementation or detached HEAD.
Pushed: no push during this request. PR: not opened.

Decision: **ACCEPTED — defined OFFLINE extension lab profile complete**, independently reviewed by
QA Lead and all three testers. See [current implementation/qualification limits](remaining-engineering.md)
and [final independent assessment](extension-qa-assessment.md#final-independent-decision--2026-12-06).

## Checks run and actual results

- Independent DB current four-file gate55PASS once; corrected independent34PASS plus added2 separately.
  Original20PASS/14QA fixture failures retained. Actual vendor engines/clients were not used.
- Independent production COM kernel/IPC44PASS; existing protocol31PASS and console26PASS separately.
  Root full current legacy DI54PASS43.58s after the shared pipe change.
- Root native cached-authority/CAS29PASS63.44s on exact frozen source/body witnesses; later constructor
  annotation widening has explicit unchanged executable-body attribution, not an invented rerun.
- Retained coverage13 plus common-reader2PASS; six operator/topic/atomic correction cases pass.
  Final pending raw/control/grounding/history plus four-resource positive5PASS63.10s after fixture reuse.
- Independent actual-reader encrypted native/app operation:1PASS,72 observations/issued originals,
  16captures,91.482s wrapper. Independent four-generation operation:1PASS,144 observations,
  36logical source keys,32captures,171.204s wrapper. No Think or outbox consumption.
- Final installed wheel `1f3c62932405de2448a82630668b85d4bed43af98a87a927c7e891a9e13c2106`
  passes outside-checkout origins/asset/source-byte checks and four-resource compiled-reader execution.
  Earlier installed source-helper build32/resource and pyodbc5.5.0 CLIENT_IMPORT pass separately.
- Final49 deployment checks pass; root public seam/contract/runtime aggregate67PASS with one failed
  global architecture test. That full architecture gate stays red on123 inherited findings versus
  baseline125; no new path/message multiplicity. Facade Ruff retains93 inherited diagnostics.
- Scoped new source/test Ruff, format, strict typing and diff checks pass. `make consolidation-check`
  passes; all1024 prior public schemas remain identical (1035current), old external lock entries and
  migrations unchanged. Only optional pyodbc added; primary PyPI/OSV exact-version audit found no
  advisory in the reviewed response. No old test definition removed; three fixture extensions reviewed.

These runs overlap; they are not a combined test/coverage count. Native walls describe functional
workloads, not the held latency gate. Exact commands, original REDs, source/runtime pins, node IDs,
setup failures and corrected receipts are in the three tester reports and final assessment.

Not run: full CI (owner requested skip); held ERP3.507275s/2s performance; SAP HANA client import
(license review); actual SQL/HANA ENGINE, Windows SAP SDK/company and REAL partner/Finance release.
No model/provider calls, real credentials, SAP business writes, deployment, VPN or scheduler.

## Records and lifecycle

Updated all four `docs/learnings/` records (journey, decisions, learnings, TODO), the implementation
plan, tracking/architecture/qualification/traceability/agent records and runtime runbook. Preserved
historical initial Items acceptance and failed evidence. Root reviewed actual incoming diffs rather
than restoring a branch directory. [Preservation](extension-behavior-preservation.json) and
[cleanup](extension-cleanup-receipt.json) retain the scoped evidence.

All fixture databases were exact-OID/client checked and retired. The empty owned PG17 cluster was
smart-stopped with only defaults/original lab role and zero other clients. All three owned topology
attempts retired new resources; all79 preexisting container identities/states stayed unchanged.
All10 clean worktrees were removed after integration; all branches and nine compiled proof/support
files remain retained. No company copy or live proof process remains.

Owner actions needed for this completed offline delivery: none. Future actual qualification needs
an authorized licensed environment and exact account/network/visibility/Finance controls. Unresolved
engineering profile limits include unsupported Windows file-based Python CLI/service/outbound
installation, audit history above256captures and larger source/volume/authentication profiles.
No unresolved demonstrated critical defect remains within the accepted bounded profile. Existing
repository architecture/lint debt, CI skip, G4–G11 and all unrelated pauses remain explicit.

## Commits during this request

The following lists every revision through final independent acceptance. This report's own final
documentation commit follows the list to avoid self-reference; its ID is supplied in the final reply.

```text
f8d5ddbe docs(ingest): resume remaining SAP adapter engineering
01070cca feat(ingest): define versioned SAP real schema profiles
8cf3e270 fix(ingest): count DI child reads in source budget
a8b114b2 feat(ingest): add optional pinned HANA client factory
ef3379f6 feat(ingest): add bounded COM automation rowset core
5d2d492e docs(ingest): record resumed SAP adapter ownership
dab9b632 feat(ingest): expose exact SAP V2 profile contracts
04134462 test(ingest): snapshot new SAP V2 public profiles
a036e974 feat(ingest): define closed native SAP V2 projections
16de9b04 feat(ingest): compare SAP projections and gate field loss
c2ffbb54 fix(ingest): gate cutover comparison before empty iteration
2338dd06 docs(ingest): distinguish resumed SAP verification obligations
4f46ff5d docs(ingest): retain real SAP profile boundary lessons
8668c03a feat(ingest): add exact native SAP V2 extraction codec
b257cae0 feat(ingest): expose exact native SAP V2 codec owners
2699551e feat(ingest): validate SAP header lookahead without child defaults
a114b2e8 feat(ingest): validate selected SAP V2 database metadata
c612d520 fix(sap-b1): enforce exact V2 cursor and full pages
d5f336d4 feat(ingest): pin Windows SDK and add closed COM facade
3934443b feat(sap-b1): bind native V2 normalization to exact approved resources
75d79578 feat(ingest): share closed database and SDK metadata queries
9b1870ef feat(sap-b1): dispatch V2 through native acquisition and authority owners
871dffed feat(ingest): expose the native cutover preflight owner
3870a697 refactor(ingest): share bounded SAP database worker supervision
49b7dcc4 feat(ingest): read SAP V2 headers and bounded native document lines
6581f4b8 test(ingest): prove four-resource native SAP V2 recovery
0dbcd2e4 feat(ingest): expose pinned SAP source composition seams
c7248689 fix(ingest): retain database page after cleanup transport loss
c728cd42 feat(ingest): verify database artifacts without loading clients
fceb6e04 fix(sap-b1): serialize authority writers with guarded publication effects
6c48a0e5 feat(ingest): expose the single native publication guard
bc3ce5db fix(ingest): bind Windows worker identity and strict UTF16
03683a0a feat(ingest): execute bounded four resource COM session
bcd5a886 fix(ingest): verify HANA tenant before schema reads
53eaae96 fix(ingest): retain pages when cleanup permit delivery fails
47e11558 build(deps): add optional pinned Linux SAP SQL bridge
15598fd1 fix(ingest): fence cached SAP publication across native authority changes
65adf2b6 test(sap-b1): cover cleanup pause ordering and worker receipt recovery
b32045e4 test(sap-b1): name unused worker recovery fixture fields
38186e8d fix(sap-b1): serialize automatic session cleanup pause effects
027b70f3 feat(sap-b1): compare paused predecessor state before cutover registration
2a703838 feat(connectors): expose existing SAP projection and normalizer owners
bd0ba9e8 fix(ingest): preserve scalar UTF8 in exact COM projections
f9329219 feat(ingest): expose bounded production COM helper protocol
158c7d08 feat(ingest): supervise versioned production COM page reads
6da38b33 fix(ingest): retain acknowledged DI pages on cleanup pipe loss
9bce8d0a feat(connectors): expose exact versioned DI helper APIs
c902c44e test(ingest): independently verify SAP V2 database boundaries
991795ee feat(app): compose explicit SAP sources with local artifact checks
f4e5f752 test(connectors): retain exact public SAP runtime owners
81e113de refactor(connectors): share exact retained SAP capture validation
38bc20b6 feat(connectors): expose retained SAP custody reader
c34a2580 docs(sap-b1): record reviewed adapter and recovery verification
1d0aa111 build(app): package exact SAP helper sources for installed execution
9777f1f8 test(ingest): independently qualify production COM kernel IPC
69e79a22 docs(sap-b1): retain independent extension QA checkpoints
7e678e79 docs(sap-b1): separate extension evidence from historical qualification
555775c2 docs(sap-b1): clarify implemented protocol and current acceptance scope
2bbd789d docs(sap-b1): keep packaged helper references self-contained
4f329c62 docs(sap-b1): record native effects and adapter recovery decisions
f8990f1c feat(app): assess and activate SAP method cutovers atomically
9dc24b99 test(sap-b1): prove four-resource cutover and legacy rollback with history
15f77805 test(sap-b1): cover pending audit boundaries and retained history refusal
808cc483 docs(sap-b1): record complete offline native and installed evidence
c48bb6d2 test(ingest): qualify alternate four-resource native cutover
c5dbe9f3 docs: accept independently verified SAP offline extension profile
```
