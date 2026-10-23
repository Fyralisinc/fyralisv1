# Mechanical State validation — 2026-09-21

## Result

Removed the mandatory second semantic-review loop from State staging. The model compares incoming
Evidence with issued existing State during initial reasoning and Search. A mechanically valid staged
proposal now immediately returns its context-bound digest and `settled:true`; no pairwise comparison
list, removed-text analysis, semantic acknowledgment or reason for preserving every match is required.

This implements the user's agreed boundary. It does not establish that the model's chosen meaning is
correct or that live Alpen processing now completes quickly. Alpen remains paused; no live model
calls or operational database changes were made in this implementation turn.

## What changed

`semantic_loop/state_change_review.py` now manages one ephemeral proposal, wire normalization,
context-bound digest, exact candidate amendments and idempotent amendment replay. The lexical/ticket
matching, pairwise candidate ranking, cross-owner selection, before/after diffs, repeated Evidence
packets, review-item storage and acknowledgment state were deleted, rather than auto-acknowledged.
The old selector only inspected already-issued request Objects and Evidence: removing it does not
remove a retrieval step or hide newly discovered context.

`providers/state_review_session.py` retains canonical preflight admission and checks response shape,
issued inquiry references, opening allowances and Goal grounding. A valid full resubmission can replace
a prior proposal; rejected staging or amendments preserve the prior valid proposal. A stale digest
cannot finalize against changed context. Finalization still uses the staged proposal rather than a
second regenerated operation list. Store-level authorization, concurrency checks and atomic
publication are unchanged.

The `stage_state_changes` and `amend_state_changes` tools and `reviewed_draft` wire name are retained
as mechanical staging operations. `amend_state_changes` takes only digest/replacements; the obsolete
acknowledgements field is rejected. Successful packets contain only digest, readiness and compact
instructions. The exported `StateChangeReview` name remains the same; there is no alternate review
implementation or compatibility flag behind it.

Semantic instructions on source attribution, differing perspectives, historical scope, completion
versus acceptance, qualifications and uncertainty remain in initial reasoning. Native tools no longer
instruct the model to perform another semantic review. State/native prompt versions advance to
v94/v95. Old v92/v93 preflights remain readable historical records but cannot execute as the current
contract; a subsequent live qualification must freeze a new preflight.

## Preserved mechanical boundaries

- Issued reference, structural schema, write capability and source-grounding checks.
- Evidence accounting and existing trusted-lineage requirements when a source supporting a stored
  entry is corrected. These are explicit known dependency dispositions, not speculative lexical
  comparison against every candidate. No lineage/access/permission relaxation was introduced.
- Existing State delivery through bootstrap, identity acceptance and Search; scope and history.
- Digest freshness, invalid-amendment isolation, exact replay and canonical commit-time validation.
- Goal and inquiry grounding errors remain correctable before staging; full restaging also permits
  correction of Goal fields rather than limiting edits to State candidates.
- Independent product Goal-review UI, Learning support review and source-by-source reasoning contracts
  remain separate features; their similarly named fields are not this removed staging protocol.

## Verification

The synthetic response-size gate stages ten proposed changes with75 existing entries. The proposal
and issued context are unchanged, and the successful response is263 characters with zero generated
semantic-comparison items or acknowledgment obligations. This measures the mechanical response only;
it is not a before/after live token or latency benchmark. The preserved failed live run's153–156KB
review packets remain historical evidence, not a matched control run.

Focused regressions cover existing revisions, overlapping new answers, no-change/perspective
preservation, exact amendments and withdrawals, whole-proposal restaging, malformed proposals,
rejected full restaging, stale context, required capability fields, inquiry and Goal corrections,
real local native MCP responses, database atomicity/recovery and shared-source integration.
See [results](../../artifacts/mechanical-state-validation-20260921/results.json) for final counts
and static checks. No live-model quality claim is made.

## Cleanup and records

Modified the core, native adapter/tool descriptions, prompt contract, historical preflight reader,
scripted staging fixture and all active acknowledgment producers/consumers under source/tests/scripts.
Removed the heuristic-only `test_state_review_link_selection.py`; replaced tests requiring the old
semantic gate with mechanical contract and model-owned decision preservation tests. No schemas,
migrations, persistence readers/writers, feature flags, deployment configuration or Learning runtime
were changed for this task. Historical snapshots, reports and failed-run bundles remain intact.

The initial focused gate exposed one assertion requiring rejection of a corrected full draft; it was
updated to verify allowed replacement plus stale-digest rejection. Its intermediate failure is
preserved. Current/journey, decisions, learnings and the operational runbook record this boundary.
TODO is unchanged: no new user-agreed deferral was made and paused live qualification remains open.
