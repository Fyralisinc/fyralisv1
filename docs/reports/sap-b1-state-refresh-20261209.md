# SAP State refresh and inherited fixture closure — 2026-12-09

Work branch: `fix/sap-b1-ceo-e2e-20261209`, starting at `c91d77b1` after the earlier
synthetic company investigation. Consolidated ancestry: `ec66b92b`.

The previous report and its failed receipts remain historical evidence. This report records the
new implementation and positive acceptance of the previously blocked native State path. Final
executed results and cleanup are recorded below and in the companion proof JSON.

## Requirement and implementation

An accepted SAP successor must refresh the same maintained State entry with current source
support. Ordinary Ask, web, WhatsApp and Evidence reads must continue to hide superseded originals.
Reconciliation must preserve current source permissions, reviews, lease ownership, custody,
attempt history, atomic publication and cold recovery.

The old source-head guard was correct. Reconciliation was incorrectly using an ordinary read for
its predecessor. Supersession also parks the mutable old authorization/readiness head, so merely
relaxing that current-head test would not establish safe historical authority.

Add only forward migration `security/033_sap_reconciliation_history.sql`. Preserve public function
OIDs and the complete pre-existing ordinary policy. An INVOKER predicate permits formerly READY,
custody-backed history for exactly one leased SAP source item, under the current successor's
installation, generation and configuration. It checks tenant, viewer, compartments, route or
scope/attempt/target lease, present successor authority, historical immutable ready decision and
its complete required-compartment union. Missing/malformed purpose, unrelated item, unaccepted
history, stale owner or revoked successor denies access. No table, worker, engine, public API,
permission grant, credentials or source backend is added.

`RuntimeDatabaseScope.reconciliation_revision` carries the purpose through native route,
admission, retrieval and publication transactions and removes it on exit. It invalidates prepared
publication tokens across nested purpose changes. Route delivery may select the latest authorized
head of that exact item while retaining the original immutable event digest. History can precede
the immediate route predecessor when a rejected generation left State supported by an older head.

Candidate retrieval previously issued non-document Evidence handles without the canonical source
visibility predicate; exposure then rejected them. Apply the complete visibility predicate before
issuing those bounded candidates. No selection bound or identity closure is removed. Published
SAP routes with pending source admission retain principal-filtered incomplete coverage, without
releasing historical contents to Ask.

Repeated capture also advances unchanged invoice heads. Reuse native REPLACE to refresh support
only when the complete set of source-item lineages is preserved and every changed basis is a
strictly newer issued trigger snapshot. Preserve entry identity and version history. Same-basis
no-ops, unrelated-source substitution and unchanged EXTEND still fail; independent SUPPORT and
KEEP assessment receipts retain their original meanings. The authored prompt explains this
boundary. A source pause or advance after model read blocks publication. Convert the resulting
identity-access denial into the existing bounded State-admission correction path, preserving
zero stale writes and durable attempt history.

## Three inherited fixture fixes

| Witness | Producer/setup correction | Preserved acceptance |
| --- | --- | --- |
| Native shared-runner explicit recovery | Opt-in JSON wire serialization and explicit scripted author assessment of the exact issued Project Lantern August 7 claim. Remove unsupported checkpoint/cancellation wording from this fixture's claim. | Original failed receipt retained, identity prefix preserved, one canonical State publication, cleared current failure coverage and idle replay without another model call. Default corrupt-wire/helper paths remain. |
| Coverage authorization/work oracle | Compare the optimized query to the complete current scalar policy, require INVOKER, derive producer parameters from actual placeholders, and delete via native document tombstone instead of mutating a serving projection alone. | Every original substantive permission, group/private/cutoff, exact aggregate/digest, candidate/work-count, withdrawal/restoration, revision and deletion assertion remains. Only obsolete equality to migration010's function body is replaced explicitly. |
| SAP forward-upgrade witness | Build a dependency-complete prior migration prefix: later security convergence cannot precede the connector tables it references. | Original native-authority function OID/INVOKER, preservation of old policy body and repeated forward migration assertions remain. No historical migration edited. |

The synthetic company author now chooses the exact issued customer/item identifier, rather than
the first of several native bindings, and accounts for all required review entries. This corrects
the fixture; it does not bypass runtime review or State admission.

## Verification and acceptance

The current gate `test-sap-state-refresh` includes the repaired exact-owner follow-up, base author
publication and three cold restart points, and is a prerequisite of `test-gateway-integrated` and
retains the three repaired witnesses. The complete company witness requires same-entry State
lineage, an increased version and exact current invoice support before both-channel Q/A and
reviewed Work. The retained original gateway journey is unchanged.

Acceptance includes leased/private scalar and set readers, source pause/restoration, wrong
principal/item/owner, malformed purpose, expired lease, immutable historical labels, missing ready
or normalized-custody proof, independent runtime/thread isolation, nested rollback, migration
fresh/forward/reapply and unchanged public/native policy OIDs. Crash after canonical State commit
but before acknowledgement is recovered by a new runtime with exactly one committed effect.
Rejected unchanged-basis proposals remain rejected; a later accepted generation repairs the same
entry using older accepted State support. Post-proposal source pause and head advance produce
zero stale State writes and then successfully recover against the new current source.

The full company source controls cover Items, BusinessPartners, Orders and Invoices. NPR and USD
remain separate. Invoice 7101 moves from NPR 8300.25 to 6300.25 outstanding; the selected NPR
aggregate moves from 10300.25 to 8300.25, with USD 100.01 unchanged. Each origin completes one
reviewed artifact write and independent readback. Permissions, full exact review, delivery cutoff,
source withdrawal and durable Work/custody replay remain required. This proof writes the configured
lab artifact; it does not establish SAP write-back.

Preservation review: `sap-b1-state-refresh-20261209-preservation.json`. All 110 previous guarantee
IDs remain. Only the named obsolete coverage-body assertion is mapped to a current replacement;
all other prior substantive assertions remain. Exact changed implementation/input pins were
reviewed before replacement. Add a non-removable 111th guarantee for the new positive, denial,
correction, review and recovery witnesses. Static mapping is not execution or performance proof.

The earlier broad joint-file attempt additionally reached an old negative witness,
`test_invalid_joint_response_cannot_publish_state[forged]`. It also fails on the exact unmodified
pre-task `c91d77b1` checkout (strict wire array/type mismatch before canonical State publication).
Preserve that historical witness and its assertions; it is outside the three named inherited
failures and is not declared passing. Specialized legacy fixture protocols retain their previous
helper path; the complete known-claim author alone opts into source assessment. The newly reached
exact-owner positive fixture now explicitly assesses its issued August 9 claim and emits the
current done:true terminal acknowledgement, preserving every original assertion.

Executed receipt groups (the companion JSON retains individual cases and failed experiments):

| Check | Result |
| --- | --- |
| Integrated SAP/company/web/WhatsApp/required-decision selection | 25 passed |
| Actual `make test-sap-state-refresh` | 16 passed; 30 distinct requested closure cases across these first two groups |
| Additional authority/source/retrieval/transaction/State/outcome regressions | 124 passed |
| Initial generic Reconciliation/coverage/recovery regressions before the old specialized fixture | 28 passed; newly reached exact-owner positive fixture subsequently repaired and verified in the 16-case gate |
| Gateway architecture | 15 passed |
| Packaging, web contract and separately invoked qualification-dependency checks | 25 distinct cases resolved passing; initial missing-cache and combined-process harness errors retained |
| Baileys/edge build and native outcome/control JavaScript checks | Build passed, 4 tests passed; cached Baileys bytes unchanged |
| Changed Python lint / focused type / owned formatting / whitespace | Passed; focused mypy reports no issues in the 3 changed runtime modules checked |
| Actual `make test-consolidation-behaviors` | 253 passed in 729.21 seconds; 18 JUnit `record_property` compatibility warnings |
| Installed root plus three matching plugin wheels | 4 native journeys passed; 650 Fyralis modules and 21 evaluation-harness modules verified outside checkout |

`make consolidation-check` passed with all 111 guarantee IDs. Full repository CI,
paid/live/scale and all retained historical fixture variants are not qualified by this selection.

## Evidence and lifecycle

Compact proof: `sap-b1-state-refresh-20261209-proof.json`. Marked raw custody remains outside the
repository at `.sap-state-refresh-proof-20261209` beside the working checkouts, including failed
experiments, test logs/XML and database cleanup receipts. Fabricated company data only; no partner
credentials or tenant data. Historical failure bundles and previous report are preserved.

Cleanup is complete: temporary Python/Node links and owned web caches are removed; edge build
output and four matching wheel files are retained only in marked external proof custody. The
installed proof directory, global owned pointer and 214 MB exact-base comparison export are
retired. All completed PostgreSQL runs restored the baseline three databases and 16 roles, with
zero other clients; the owned cluster is smart-stopped and no synthetic databases remain.
Free space after cleanup: 14,513,344,512 bytes. Cached Baileys and the original dirty web lockfile
match their pre-task hashes; the consolidated checkout remains clean.

The preservation tests also wrote 12 synthetic fixture readbacks beneath an old live-named
artifact prefix. These were moved to marked offline custody, with hashes, after their test consumer
finished; they are not live qualification evidence. Database cleanup checks exact
OID and active clients, without force; each runner verifies catalog/role equality and smart-stops
only its own cluster start. Preserve the original checkout's dirty web lockfile and consolidated
checkout. No push, PR, merge, deployment, paid model contact or real SAP/WhatsApp contact is made.

No latency, accumulated-history scale, live-model quality, partner SAP qualification, vendor-engine,
Windows COM, HANA, physical WhatsApp delivery or CI qualification is inferred from these offline
checks. Existing held qualifications remain held. Direct database, DI API and Service Layer source
implementations remain the existing native plugin paths.

## Git handoff and remaining qualification

Branch: `fix/sap-b1-ceo-e2e-20261209`, task base `c91d77b1` (consolidated ancestry `ec66b92b`).
The repair and its records are committed together; the commit identity is in the final chat closeout.
No push, PR, merge or deployment was requested or performed. Apply the new forward migration before
running the repaired application during a separately authorized rollout; a code rollback leaves
ordinary source visibility intact and does not reverse schema history.

Updated `docs/learnings/journey.md`, `decisions.md` and `learnings.md`. No TODO edit was needed:
there is no existing TODO for this blocker, no newly agreed deferral, and the dated journey entry
closes the previously open requirement without erasing history. Owner actions for this offline
handoff: none. Current requested SAP/three-fixture closure is complete in the measured offline
profile. One retained legacy forged-joint negative fixture is still failing on both the exact
pre-task base and the candidate; no assertion is disabled or passing result claimed for it.
Real SAP, physical WhatsApp, live-model quality, full repository CI and scale/performance
qualification remain unexecuted, separate from this closure.
