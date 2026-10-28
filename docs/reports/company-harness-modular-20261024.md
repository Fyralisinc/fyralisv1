# Modular company harness — implementation and qualification

Date: 2026-10-24. Branch: `codex/company-harness-20261023`.
Baseline: `09154c36be6d7188629f214f9439816a7fdbdbcd`, with 43 already modified tracked
files preserved before work. C0-C12 local implementation is complete, with three actual-app
workflows, independent artifact review, bounded correction/recovery, fresh persisted readback
and owned-resource retirement. Browser/native proof distinctions below remain explicit.

## Outcome and boundaries

The release extends the existing modular monolith: one capability/binding store, native
Evidence/Objects/State/Learning, one admission and plan, one work runner/worker, one dispatcher
and one action journal. Parameterized bindings replace ordinary per-case WorkRequest builders.
New modules provide opaque immutable local files, tables/documents, fixed local repository
operations and a closed qualified tabular-function profile. Scoped demonstrations can revise
the same capability; neutral finite mandates maintain outcomes; native source-backed
measurements distinguish adoption, no observed improvement and observed results on named cases.

All qualification decisions, company procedures and people are authored fixtures. Actual file,
PostgreSQL, native authority, Learning publication, tool, work and action boundaries run.
There are **zero physical model, embedding or external company API contacts**. No original
company account, database, allowance, ledger, human pause or serving host is changed. This is
provider-free software qualification, not autonomous semantic quality, real employee delivery,
causal business benefit, latency reliability or production readiness.

## Requirement → paths → executed proof → remaining boundary

| Requirement | Main affected paths | Executed proof | Remaining boundary |
| --- | --- | --- | --- |
| C0 preserve active work | baseline hashes and byte copies; owned empty test databases only | 43 original tracked dirty files captured before edits; preservation inventory | 35 original files stay byte-identical; 8 intentional extensions have exact byte backups and diff/hash accounting; unrelated work is untouched |
| C1–C2 one grounded preparation | execution/preparation_contracts.py, preparation.py, grounding.py; app/preparation.py, capability_execution.py; Ask/Goal/Request adapters | old-byte codecs, full-payload replay/conflict, concurrent admission, missing/ambiguous/stale/type correction; native three-domain binding workflows | Authored selection does not demonstrate live language interpretation |
| C3–C5 useful local operations | app/work_artifacts.py; tools/artifacts.py; workbench/local_formats/repository modules; product/artifacts.py | immutable A→B→A, CAS and correction, root/symlink confinement, actual XLSX/DOCX/PDF/MD, fixed checkout/patch/check/packet and exact cleanup | No arbitrary scripts, project test execution, macros/formulas, OCR, remote repo mutation or cloud files |
| C6 typed composition | binding publication; execution/handoffs.py; runner/contracts/dispatcher | native XLSX reconciliation→inspect→nested DOCX paragraph→extract; wrong predecessor/missing parent feedback→same-work correction; exact source provenance | No second executor or general DAG/expression language |
| C7 normal installation and common origins | app/company_work_installation.py, compose.py; product work/Goal/artifact routes; WorkHub/GoalWorkLaunch | shared-store identity assertions; native Ask/Goal/committed Request; browser initial commands completed with original native origin pins | Business commitment/report/acceptance remain distinct explicit native actions |
| C8 teaching and transfer | demonstrations service/capture HTTP; native Learning and binding basis; WorkHub | native one-action trace/correction→same capability v2/binding1→unseen PO500/600 test passed; actual app capture saved | Final09 PO500/600 app cases and fresh readback pass; authored Learning is not open-ended interpretation proof |
| C9 built qualified operation | tools/tabular.py, artifact_qualification.py; stable qualified tools; migration 008 | bad candidate→server feedback→corrected qualification→activation→actual invocation→independent verification within original scope | Closed tabular profile; not general generated code isolation |
| C10 neutral maintenance | conditions.py/maintenance.py; service/store/runner; condition_observer.py; installed probes | native supplier ready→source change→invalidation→repair→ready; release R2/R3 correction→ready→actual R4 commit/source advance→repair→ready, original 24/50 decisions, 15/32 tools, 5/8 repairs | Final09 source change/outage/restoration/Stop/expiry rows pass within original limits; no scheduler starts on construction |
| C11 sourced improvement | app/improvement.py; existing execution/improvement.py; product/UI projection | exact adoption and source-valid facts before arithmetic; freeze/reopen/coverage negative controls | Final09 comparison and adoption source open; two matched cases cannot establish economic causality |
| C12 app and restart | normal authenticated app with finite authored worker, actual client build; independent saved-byte reviewer | Supplier, corrected release and rich onboarding complete; final09 security/currentness gates and fresh readback preserve 18 frames/219 files | No proof transfer from older dirty candidate to final loaded code |

## Evidenced failures and corrections

1. **Native currentness versus historical custody.** An older observation was wrongly rejected
   after its source head advanced. Historical receipt authorization now checks exact custody;
   fresh publication/currentness separately runs current checks. Positive native repair passes.
2. **Native verifier lock cycle.** A verifier called ordinary WorkService.read while observation
   publication held that work's writer lock. New read_saved reads authorized committed custody
   without settling expiry. DB-enforced read-only/held-writer tests pass; ordinary read still
   settles expiry. Release R3→R4 repair passes through the former lock boundary.
3. **Array pointer contract mismatch.** Publication allowed nested array argument pointers while
   runtime assignment only accepted objects. Both now enforce canonical existing array indices.
   Real XLSX→DOCX nested-body composition corrects wrong predecessor/missing parent and succeeds.
4. **Lost checkout acknowledgment.** Native reconciliation now checks exact deterministic owned
   checkout, original intent/origin/branch/ready marker, HEAD and pristine status. Wrong intent,
   marker, incomplete/dirty checkout reject; explicit restoration succeeds after restart without
   another checkout invocation.
5. **Work UI continuity.** Slow periodic reads superseded every response; same-filter polling now
   has one in-flight read. Actor-scoped Goal pointers, post-response epoch fences and freshly
   authorized selected older receipts close the other observed continuity boundaries. Sixteen scoped
   UI checks, typecheck and production build pass.
6. **Real client response envelope.** The comparison endpoint returned `{improvement}` while
   the client expected a bare object, crashing its renderer. The client now unwraps the native
   envelope and tests the real adapter plus renderer. Actual comparison/source reads pass.
7. **Whole-entry previews.** Slicing serialized JSON made large previews invalid and let a thin
   onboarding consumer mistake a partial source for complete input. Whole-entry bounding keeps
   valid JSON and exact short outputs; incomplete sources ask for a narrower source before any
   document writes. A long native DOCX corrects and completes within original terms.
8. **File operation and original-source authority.** Normal file index/preview/download now
   check the exact current operation grant. Every captured manifest, including recursive original
   sources and stripped client refs, resolves native Evidence custody server-side. Native
   deny→restore checks preserve bytes/heads/history/actions; uncaptured drafts stay available
   under workspace authority.
9. **Qualification-only setup failures.** The first navigation-only host had no work; the next
   exposed a missing native GoalGraph reader in the fixture. Both owned databases were retired.
   A four-action teaching proof was interrupted and retained before a smaller one-action gate
   passed. These are not converted into successful workflow evidence.

## App evidence

Qualification used ordinary authenticated ProductGoalBrowserHttpApp, the native shared
installation and real PostgreSQL/local file effects. Model decisions/company procedures are
authored. The final loaded candidate09 uses the same owned database as app03, preserving every
intermediate failure and correction. Earlier mutating proofs and later saved reads are labelled
separately; they are not falsely described as one unchanged execution candidate. The final
client is `index-C-q4ilip.js`, SHA256
`97bbd6aa09af2e8ee1d8e5720d1dafa31511ba5a06789d873b64c890cf7af95b`.

| App requirement | Executed result and exact boundary |
| --- | --- |
| A1/A2 supplier work | Native upload/Ask→saved four-step plan→actual XLSX→independent arithmetic/coverage check; original sources/downloads retained. Original v1 policy mistakes are preserved, not called correct. |
| A2b large input | Final09 processes464,288-byte orders plus122,919-byte receipts into a138,795-byte XLSX. Independent reviewer verifies all 5,004 unique rows/Decimal quantities/units/statuses. Stored WorkFrame25,746 bytes, largest completed result577 bytes; full inputs remain outside the decision context. Original text preview is paged; XLSX truthfully says download exact bytes. No live model context-capacity or throughput claim. |
| A3 expected correction | Actual app bad receipt unit→explicit kg correction→verified same work; release wrong R3 tests/missing reviewer→upload exact R4 tests and Reviewer reply→three old results invalidated→verified R4 packet. |
| A4 grounded defaults | Native missing/ambiguous/stale/denied/type/corrected positive checks pass. App owner/reviewer and missing-end clarifications pass; a namesake choice was not separately exercised in this browser. |
| A5 common origins | Initial app03 Ask, Goal `6213e460…` and committed Request `request-work:9bd0…` each complete through the same engine. Goal/Request use exact native origin pins. Active business Request stays in progress with no delivery report/acceptance. |
| A6 teaching | Actual Start/Stop recording and two explicitly shared artifacts produce capture `ev_f2d51c05b2f37f6817e58c2c652ba94e`; one native authored Learning run publishes same supplier capability v2/binding1. Final09 unseen PO500 pending50/unflagged and PO600 overdue50/flagged complete 6 decisions/4 tools each; exact downloaded source/report bytes independently reviewed. |
| A7 built operation | Initial app bad spec→qualifier feedback→corrected spec→activate→invoke→verify. Final09 invokes the saved function after restart, then withdraws lifecycle revision3; next fresh invoke rejects with no output. Native registry/restart receipt retained. |
| A8 composition | Actual onboarding composes source artifact→DOCX/PDF/Markdown→extraction→independent verifier, preserving all 13 original clauses after human Owner reply. Native XLSX→nested DOCX positive correction gate separately proves cross-format typed array handoffs; this exact cross-format analysis was not repeated as a browser instruction. |
| A9 maintenance | Final09 current report→stable polls with identical frame/actions→uploaded extra PO200 receipt→exact3 dependent results invalidated→verified revision2. Source blob loss records unknown and hides Work details; restoring exact bytes plus explicit retry recovers history and readiness. Bounded repair returns waiting/ready at 18 decisions/10 tools, 6/8 repairs, same 50/32 limits/end. Metadata lists may retain historical filenames during byte unavailability; no claim all downloads deny on outage. |
| A10 recovery | Same saved Work continues across host rebuilds. Actual lost-ack write remains uncertain until explicit native Reconcile; one command, one revision, no repeated write. Checkout pre-ack recovery is a separate native gate; broader uncertain windows remain explicit. |
| A11 access/session | Final09 worker paused: revoke exact current grants→private Work/files/tools hide; existing download link returns artifact_denied. Restore grants→same native history; Observer reload has no private work; Preparer reload restores it. All16 frames and counters exactly unchanged. Delayed actor-response races are client-component proof, not broad browser timing qualification. |
| A12 Stop and expiry | Two actual tabs issue Stop on one waiting/ready mandate: one cancellation/version 91; the other stale-control feedback converges to cancelled through its next authorized read. No later effects. Separate new mandate at 20:01 sees old 19:00 sources as unknown without renewed time; at 21:01 actual saved-work GET settles needs_attention/ended. After worker resumes, frame/counters/actions remain exact. Original company/human pauses remain unchanged. |
| A13 other domains | Rich onboarding `product-ask:da3a283d…` produces real DOCX/PDF/MD retaining13 clauses and named Owner; both document renders visually reviewed. Release `product-ask:a3e92d4c…` pins actual clean R4 source HEAD `a9c56762…` and exact finding/tests. No project CI, security adequacy, employee delivery or release approval claim. |
| A14 improvement | Frozen non-demo PO700/800 pairs: v1 correct1/2→v2 correct2/2, manual actions6→6, elapsed89.702238→255.190921 seconds. Native status observed_on_cases. Actual comparison and source buttons work after real envelope correction. Slower results do not prove time savings or causal business benefit. |

A15 fresh process reopens supplier, release and all three onboarding outputs through the app.
All 15 native table snapshots,18 Work frames, Request history, grants, native Evidence and 219
managed files remain byte-identical; five new downloads exactly match their originals. The
readback has 0 authored Ask/Work decisions, 0 business POST/reexecution and 0 external contacts.
The application host is read-only by HTTP admission, not a claim that every company reader uses
a database-enforced read-only transaction. Full native
receipts and independent downloaded-byte reviews are in
[the compact proof directory](artifacts/company-harness-modular-20261024/).


## Lifecycle accounting

Reuse: native knowledge, identity, capability publication, authority/grants, admission, Work
plans and controls, action journal, finite worker, session/CSRF and the improvement calculator.
Add: parameterized preparation contracts, typed handoffs, immutable artifact service, local
format/repository/qualified modules, neutral observations, native teaching capture, sourced
adoption/measurement reads and the bounded Work/file/teaching UI. Change: Ask literal values,
Goal compact launch, Request preparation, source-currentness/recovery and ordinary composition.

Retired from the public Goal HTTP writer: browser-authored WorkRequest payloads. Normal installed
work supersedes per-case request factories and prose-copied handoffs. Preserve historical
migrations, saved bytes/digests, action/failed-run receipts, old codecs and paused mandates.
Legacy WorkTemplate/WorkPreparer, non-installed Request fallback, Python Goal launch and historical
Alpen review adapters remain explicit compatibility. The harness integrator owns removing their
writers only after all named controlled producers migrate and saved-history/replay gates pass;
historical readers remain while original receipts require them. No dual-write store or feature
flag is introduced. Migration 008 adds only the necessary operational qualification registry;
migrations 001–007 are unchanged.

The first release deliberately excludes live APIs, arbitrary generated Python/shell, package
installation, cloud delivery, project scripts, production deployment and automatic company
commitment/acceptance. Conservative pre-ack windows for export, qualification and pre-marker
patch writes remain uncertain; artifact-head and checkout recovery do not prove universal crash
recovery. No extra grants, resources, deadlines or work allowances are created during correction.

## Records and cleanup

The final saved source/static manifests match the loaded final09/fresh readback candidate.
All 43 saved preexisting modified files match their original backup hashes:35 current files are
byte-identical,8 are intentional extensions recorded in preserved-work-inventory.json. No
commit, staging, reset, stash or replacement of unrelated work occurred. current.md/journey.md
record the final position and dated result; decisions.md records the common engine/custody and
finite-installation decisions; learnings.md records the exercised consumer/custody/lock lessons;
todo.md resumes the old hold and assigns remaining compatibility cleanup.

Removed now: browser-authored full WorkRequest on Goal HTTP; normal-installation per-case builder
wiring; prose-copied invocation handoffs for prepared bindings; Alpen-specific condition fields
from newly installed neutral mandates; invalid JSON preview slicing and obsolete client envelope
assumption. No historical migration, failed bundle, ledger or codec was deleted. Compatibility
writers/readers listed above remain for named historical/controlled consumers with an explicit
owner and removal gate; no accidental parallel truth/execution store was introduced.

All temporary app hosts are stopped. Final owned database fyralis_modular_app_ecbcd55883dd,
OID 564366064, was dropped normally after exact OID and zero-client checks; final absence is
confirmed. Both owned checkouts were retired through their native ownership/status boundary.
No fyralis_modular database remains. Earlier navigation/fixture app copies and component-owned
copies have separate retirement receipts. Original serving hosts 5198 and 5176 still return 200.
Final free space recorded at 34,523,996,160 bytes (32.15 GiB); original compact/full run receipts
and source/output files remain, with no full backup created solely for deletion. See
[retirement receipt](artifacts/company-harness-modular-20261024/native/final-retirement.json).

## Explicit qualification limits

The complete local implementation is available on the current branch and compiled client.
Normal use requires reviewed native resource/ability mappings, an authenticated canonical actor,
existing current grants and explicit Work/worker authorization. No external integration is
connected or original allowance reopened. Real model interpretation, employee interactions,
physical delivery, business commitments/acceptance and production operation require their own
real evidence. Arbitrary generated code/cloud deployment remain outside the specified release.

The full work list incurred about 40 seconds in the operator-observed 15-frame fixture: each
saved frame reauthorizes every result/source and repeated native connections. This is an
observed performance limit, not a latency/reliability pass. No broad optimization was added
after the source freeze; artifacts/company-harness-modular-20261024/work-list-fanout.json records the affected call graph. A4
namesake resolution and A8 XLSX→DOCX typed correction are native positive gates; those exact
variants were not separately repeated as browser instructions. Rich onboarding and release
corrections, all three requested workflow outputs, source/grant recovery and the finite
lifecycle were exercised in the actual app.

![Actual saved onboarding receipt after fresh-process readback](artifacts/company-harness-modular-20261024/onboarding-app-readback.jpg)
