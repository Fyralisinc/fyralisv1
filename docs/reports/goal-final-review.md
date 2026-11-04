# Independent Goal review — 2026-09-16

Reviewed the current contracts, composition, admission/finalization, store, selected-Goal answering,
shared-source replay and qualification receipts. No extra provider calls were made for this review.

## Findings closed during review

1. **Rejected Goal updates now appear in selected-Goal answer coverage.** The regression starts
   with normalized source ingestion and automatic identity, then submits a malformed Goal revision
   with valid State. The source workflow completes and the old Goal remains readable, but selected
   QA now receives a scoped warning in its orientation and returns it in trusted metadata, coverage
   and rendered text. A warning change during answering blocks release. Warning access checks cover
   the complete recorded visible Evidence scope, not only public trigger Evidence.
2. **Operational QA configuration corrected.** The usage example now supplies the ordinary
   QUESTION configuration instead of the native State prompt/protocol.

Warnings conservatively preserve authorized historical rejection uncertainty; a later successful
revision does not automatically resolve a rejected group. Their scope is a shared grounded Object
scope, not proof that the rejection concerned this exact Goal. Explicit governed resolution is
future work. Records without complete warning visibility metadata do not disclose a warning.

## Boundaries that are implemented and evidenced

- Default composition remains State-only; `--goals` selects the additional capability in the same
  conversation, compiler and writers. Schema migration is still required by this candidate; existing
  databases were not migrated. Prompt/tool fixes made during qualification are separately recorded.
- Goal proposals receive complete-support and issued-reference checks. Inferred intent is rejected.
  Organizational declaration authority remains a model semantic judgment supported by original
  Evidence; grounding an owner ID is not proof that the author may decide for that organization.
- Invalid Goal groups preserve valid State, and rejected-only output is unresolved. Saved admission
  precedes sibling writes; before/after Goal publication crashes recover without another model call.
  Concurrent publication converts accepted to durable rejected; replay does not turn it into success.
- Store reads choose the head at the publication pin before checking current access. Selected QA and
  ordinary/shared receipt replay check complete current support, with no fallback to an older public
  head. Shared sessions now distinguish Goal-enabled capability selection.
- Goal QA uses original Evidence citations, pins version/publication provenance, and gets only Search
  and Answer capability. It does not grant business action authority.

## Proof claims that must remain narrow

The initial paired G0 answers succeeded in both lanes, so they do not establish accuracy uplift.
The separate discovery screen proves retrieval of omitted original material. Source pilot03 then
exercised normalized synthetic input, automatic identity, actual native assimilation, selected Goal
QA Search, injected crash recovery and replay. It preserved the exact run02 source while correcting
the stored absence-of-approval/nonoccurrence conflation. The failed receipt remains evidence.

Source pilot03 saved the pre-final shared-session-guard source: the on-disk change during that run is
recorded in its `post-run-source-drift.json`. Current guards have provider-free source-path proof,
not live proof in that receipt. Source pilot Investigations were explicitly disabled. Native lifecycle
qualification has preserved failed attempts; its final result must come from the final adjudicated
receipt, not a count of successful model responses.

No large-company scaling, broad extraction/nonregression rate, real-account deployment, inferred-Goal
quality or autonomous task execution is established. Same-run Investigation novelty, strict staging
shape and declared operation-shape fixes have their own tests and failed receipts.

Selected answering now supplies authorized target history at the same publication pin, capped at
8 versions and 8,000 target characters. Version gaps, hidden predecessors and truncation are labeled
partial in both orientation and released coverage. Final release rereads the exact supplied history.
Comparison guidance separates changes in intent from observed execution progress and uses the
existing State-history source pointers plus Search for original Evidence; no second State-history
subsystem was added. This extension has provider-free proof, not additional live semantic proof.

Bounded adoption is now implemented through `adopt_reviewed_goal_duplicates`: a human explicitly
selects exact observed State entries judged to be redundant current targets, after a durable active
Goal exists. Ordinary State close admission preserves independently meaningful forecasts, commitments,
facts and immutable history. It invokes no provider and does not infer duplication from similar text.
Exact reviewed selection and request bind replay; original support and current access are checked.
This is selective cleanup, not automatic company-wide migration.

Provider Goal lookup pages authorized catalogs at the frozen publication watermark, with opaque
scope-bound cursors, bounded history and eight lookups / 64,000 target characters per run. Complete
paging authorizes absence only for that owner; an unrelated owner remains incomplete. Lookups are
journaled and rechecked on recovery, finalization and terminal replay. Revoked lookup context rejects
its Goal group while preserving valid sibling State; read-only finalization denies release.
The shared-source early replay path also reloads journaled lookup receipts before returning.

Source-replaced or access-revoked predecessors intentionally fail closed. No hidden-data correction
privilege was part of the authorized declared-Goal requirement; this is an access boundary rather
than unfinished implementation. Lookup, history presentation and adoption have provider-free proof;
the saved live receipts precede these final bounded read/cleanup additions.

## External declaration boundary

The separately requested external creation service takes an authenticated principal from trusted
server code and a request containing only command ID, owner, desired outcome and selected grounding.
A server-owned owner-specific authorizer must map the principal to an accessible Person and grant
that declaration; read access, compartment membership and caller-supplied text grant no authority.
Default composition denies declaration until that authorizer is supplied.

Independent tests cover actor/tenant checks, forged authentication fields, owner-specific grants,
revoked permission on saved success, and permission drift before publication/commit. Private actor,
owner and grounding identities remain private when an empty grant is returned, because the declaration
inherits the caller's compartments. Principal-specific document identity cannot flow into a public
plain-event declaration: existing binding policy rejects it and the transaction rolls back. This is
an explicit supported-scope limit, not a claim that every document ACL has been translated.

The original Evidence, Goal, journal and acknowledged source route commit atomically, and no provider
is called. The first boundary run exposed concurrent nested transactions on the borrowed connection;
the write-transaction bootstrap now executes its existing programs serially while ordinary retrieval
retains independent parallel reads. Current authorization tests pass after that correction. This
proves the application boundary with injected authorization, not deployment of an identity provider
or authorization policy for any real company.

## Additional verification

`PYTHONPATH=src:. <shared-venv>/python -m pytest demo/rook/tests/test_server.py -q --tb=short`
passed **6 tests**. The production Goal QA suite passed **15 tests**; runtime passed **6 tests**;
lookup runtime passed **9 tests**, including real document-entitlement revocation. External declaration
boundary passed **16 tests**, with Ruff clean. Source pipeline
passed **2 tests**, including the shared-session guards present at that check. Relevant answering
source passed mypy, and owned source/test files passed Ruff. Root owns the final full repository gate,
latest shared lookup replay tests and final result counts. This final review did not rerun broad tests.
