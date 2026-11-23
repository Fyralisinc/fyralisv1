# Learning operation reuse repair — 2026-10-31

Implementation of the [complete-operation audit](learning-end-to-end-audit-20261031.md), using
existing preparation, authorization scopes, canonical exposure, material delivery and stores.
This report separates executed native mechanics from retained-data measurements and unqualified
live-model/production behavior. No paid calls or Alpen continuation were started.

## Requirement → affected paths → proof

| Requirement | Producers, consumers and changed ownership | Executed proof |
|---|---|---|
| One check per unchanged input in a genuine uninterrupted read | Frontier Goal orientation; completed Goal metadata/roles; Question preparation and feedback; Learning current State/provider checks; capability original basis | Accumulated two-cycle acquisition test, primitive work counts, identical receipt reuse and changed-request rejection; fresh standalone/failed-boundary controls |
| Use exact canonical preparation without broad rediscovery | Saved Question closure → runtime → Postgres exposure reader | Existing CanonicalExposure is a resolution hint, never authority. Batch exact frozen snapshots, then project and compare every original context separately; mixed-snapshot equality and one namespace load per snapshot |
| Reads check their own dependencies without reconstructing unrelated inputs | Capability read → issued providers → capability store | Native late uncited source withdrawal does not prevent an independent capability read; final publication still rejects that same withdrawn full input; restoration completes |
| Preserve current review, versions and full uncited support | Existing capability record map; current support/component review; Question release; Goal completion | Record bodies reuse within the existing boundary; current review queries still run. Current/historical, withdrawal/restoration, before-yield/after-save and atomic rollback controls stay active |
| Avoid unchanged journal writes | Native repeated capability read → learning_conversations | Same xmin/digest after repeated reads; changed durable issued_digest rejects even the no-op; explicit restoration succeeds |
| Reuse delivered capability bodies; preserve exact reads and restore | Capability read/publication → existing LearningMaterialDelivery → actual MCP SDK | A full publication receipt remains complete and marks delivered records. Repeated catalog pages return exact references and reuse instructions; exact rereads and explicit full restore return complete records; changed review content is delivered |
| Retain explicit correction, atomic publication, acknowledgement recovery and cold replay | Actual worker/coordinator → frontier → SDK → capability/research → Gap → Next → fresh process | Scripted native fault → actionable nested feedback → correction → canonical publication. Both direct and actual production-composition roots exercised; cold process forbids providers and data writes |

The checks above do not establish semantic completeness, optimal person routing or a lower rate
of autonomous mistakes. The worker fixture inserts five completed scheduling receipts; it does
not claim to execute five assimilation batches or resume a real campaign.

## What was removed

- Repeated acquisition/historical-feedback traversal of identical publication bases in one
  uninterrupted read. Current-head checks remain distinct from historical access.
- Repeated identical Question-input verification inside the same existing boundary. Its key
  includes tenant, complete principal, request snapshot, current/historical purpose and full receipt;
  failed checks clear tentative reuse. No grant crosses a model wait or canonical save.
- Repeated reverse resolution and candidate-state loading for overlapping contexts at one exact
  frozen snapshot. Existing known IDs bound resolution; each original namespace remains separate.
- Repeated immutable capability record decoding/original-basis reads in a fresh boundary,
  including when a current review is requested. Current support/component review is retained.
- Whole-question reconstruction before an independent capability read. Returned records retain
  their full original authority; complete original question inputs are checked at restore/admission.
- Rewriting an unchanged large issued context merely to acknowledge the same read. The existing
  durable digest/CAS check remains, including legacy normalization whose durable digest differs.
- Redundant full Gap read used only to choose whether Next should be prepared. Next.prepare owns
  its complete Gap/Goal check; routing uses the existing current Goal reader.
- Repeated full capability catalog delivery after complete records have already been delivered.

## What remains necessary

Fresh source access, exact snapshot binding and canonical content comparisons; Goal metadata and
independent roles; current-version/State checks; original uncited support; required existing-Goal
comparisons; per-question recipient eligibility; current capability review; current Gap/Goal/watch
consistency; native publication/read CAS; atomic canonical writes and receipts; rollback; release
checks after writes; explicit recovery and cold historical custody. Similar-looking checks are
retained where their freshness, purpose or transaction boundary differs.

No authority scope spans a model wait or canonical write. Preparation is not permission. The
new grouped reader does not union the caller's exposed namespaces, erase a context comparison,
or accept forged known canonical IDs as authority.

## Retained Alpen measurements

Both probes use retained stopped384, exact OID606772605, server READ ONLY, a write-rejecting
cursor, statement timeout and forbidden provider/subprocess launch. They do not claim/save a
frontier, change source records or resume the campaign. Probes run serially with native DB tests.

| Actual retained-data operation | Earlier audit | Repaired current path |
|---|---:|---:|
| Acquisition Goal orientation | 23.809s; 3,401 SQL; 506 connections; 27 basis checks | 5.424s segment (5.524s including saved-input decode); 707 SQL; 144 connections; eight basis checks for eight distinct bases |
| Next.prepare + native compute/answer preparation + separate fresh completed read | 28.271s | 19.381s; 2,544 SQL; 488 connections |

The repaired callback probe retains the exact prepared request digest
`3f3e390082632e5b62e5c21c714394b28ec34b0934a195b522516118a582207a`
and exact saved14 completed answer. The three fresh segments take6.515s,6.134s and6.731s.
One additional narrowly scoped acquisition parity check reproduces the complete saved15 Goal
context exactly, including its authorization inputs:4.973s segment/5.075s including saved-input
decode, again707 SQL/144connections/eight distinct bases. This is output parity, not a new full run.
The read-side probe still spends13.731s in SQL and5.811s process CPU, with instrumentation;
these are diagnostic measurements, not an assertion that all remaining queries are duplication.

These are same retained-head bounded probes, not a controlled production benchmark. Neither
adding these timings nor scaling small-fixture durations proves a complete operation below45s.
A complete Alpen qualification was deliberately not launched: actual acquisition, all model-tool
callbacks, atomic publication and final read have not yet been measured together with a credible
complete budget. No new independent full database copy was made.

## Verification, preservation and remaining requirements

The main named gate passes39 cases in92.228s; seven additional directly affected relevance,
interrupted-completion and known-ID controls pass24.410s. All46 cases have0failures/errors/skips.
The added seven are now included in `make test-learning-operation-reuse`; the final runtime was
tested across the two invocations rather than repeating the already-passing39. Final consolidation,
architecture/public contracts and10 modified-source typing checks pass. Scoped lint has no new
findings; four runtime findings match the exact prechange baseline and remain outside this
implementation's changed function. The three principal native cold receipts each preserve144
scopes with0provider/datawrites; exact publications/unknowns/versions are asserted before cold.

[Main native receipt](../../artifacts/learning-operation-reuse-fix-20261031/operation-reuse-gate-v2.xml),
[relevance/recovery receipt](../../artifacts/learning-operation-reuse-fix-20261031/recovery-relevance-gate.xml),
[cumulative preservation mapping](../../artifacts/learning-operation-reuse-fix-20261031/preservation-review-total.json)
and [retained-data profiles](../../artifacts/learning-operation-reuse-fix-20261031/) retain proof details.

All67 incoming consolidation IDs and their incoming evidence rows remain. The68th guarantee
binds acquisition, native ownership, actual production root, correction/publication/cold, no-op
CAS and exact/restore delivery. Changed instrumentation counts the underlying canonical State
check rather than its memo wrapper; the one-check assertion is retained. Identical same-scope
Question verifier work changes four calls→one, with fresh-scope/failure/withdrawal and changed
request controls. Independent Goal-grounding fixture changes were compared with exact frozen15
prechange bytes and mapped without overwriting that chat's work.

Small test-authoring mistakes were caught before any paid run: an old saved catalog query
still contained a now host-owned offset; two work spies targeted the new memo wrapper rather
than the actual primitive. Those fixtures were corrected while preserving complete publication,
withdrawal and one-primitive-check assertions. The underlying runtime checks were not weakened.

Still unproven: complete-operation45s; real backend2M tokens; autonomous first-attempt publication
and semantic/routing quality; all concurrent production interleavings. Shared conversation policy
and allowances remain unchanged. Deltas reduce repeated visible delivery; they do not erase earlier
backend conversation history. Whether the corrected combined conversation fits2M requires an
explicitly authorized qualification, with a Goal-only session decision only if evidence requires it.
No automatic paid retry or policy change was introduced.

## Lifecycle and record ownership

Added: focused native tests, one named gate/non-removable consolidation obligation, this report,
plan and compact proof/profile/custody artifacts. Modified: existing Goal/Question/read/preparation,
Learning authorization/journal/delivery and capability-store paths. Superseded active duplicate
work listed above is removed rather than run beside a second architecture. No new schemas,
migrations, database tables, external contracts, service, registry, reviewer, feature flag, model
policy, allowance or frontend path. Existing historical migrations, failed bundles, complete
receipts, exact-read/full-restore behavior and independent dirty work remain.

Current/Journey/Learnings/Decisions record the implementation and its limits. TODO requires no
new entry: no additional implementation deferral was agreed; unmet scale/live qualifications
remain explicit release requirements here. Owned empty native fixtures use exact-OID/no-client
ordinary DROP/final-absence teardown; their closeout and protected-file hashes are recorded in
`artifacts/learning-operation-reuse-fix-20261031/custody-closeout.json`. Original stopped320/384,
pauses, budgets and3864 captured frozen/control files remain protected.

Closeout independently rechecks16 explicitly recorded empty native fixtures absent, both retained
original OIDs exact with0clients,3864 captured protected file hashes exact and48.18GiB free. Other
standard fixtures assert exact-OID/no-client/DROP/final absence in their passing teardown; their
names were not retained for a separate named recheck. No owned full Alpen copy or serving worker
was created. The check does not claim to inventory another chat's independently owned databases.
