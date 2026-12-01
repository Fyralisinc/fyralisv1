# Learning and Goal reference continuity — 2026-10-30

Implemented the read failures identified in Learning10 using existing material delivery, exact
retrieval, authorization, Search journal receipts and canonical publication. No inference,
company API, Alpen continuation or original/frozen-data/budget change.

## Requirement → affected paths → change

**Previously shown references remain readable after reranking.** Native Goal delivery remembers
emitted source pointers by snapshot, without retaining old State bodies in the working brief.
Both ordinary delivery and context-page delivery record pointers. Restore/reranking no longer
silently revoke them. Known-source reads still resolve under the current frozen snapshot and
fresh original permission checks; old read credit still requires canonical identity/content
matching. Unknown, changed, partial and withdrawn sources retain their controls.

**Known-reference loading is not exploratory Search.** The native adapter now permits exact
known-ID reads after discovery exhaustion. The runtime reuses its existing authorized retrieval
and journal executor, including for ordinary external Goal conversations that previously counted
acquisition as another author turn. Exact reads retain canonical exposure and replay receipts,
without consuming discovery rounds or running broad State discovery/selected-State preparation.
All original discovery, question-count, retrieval-size, tool, time and resource limits remain.

The acquisition receipt ordinal can exceed four because it includes exact reads. Its public wire
ordinal bound was removed; the four-question information-need bound and configured exploratory
round bounds remain. No database schema/migration, new journal, service or cache framework.
Historical exact-read tool digests remain decodable under their original ordinal accounting;
new receipts use exploratory accounting. This is immutable-receipt decoding, not a second writer.

**Learning can reopen known material without silently widening publication support.** Existing
material delivery reuses Discovery/frontier, active derived and prior prepared records. The host
reauthorizes requested versions before returning bodies. Responses explicitly distinguish which
returned versions can support the current question. Outside-question reading does not mutate
that question or waive admission; existing Search can attach relevant material before publication.
Unknown version feedback identifies the offending IDs. The strict SDK `MaterialRead` response now
declares this optional eligibility/instruction metadata instead of treating it as a host defect.

**Qualified State does not require ritual original rereading.** Standalone Goal, unified
Learning/Goal, per-turn reading policy and current Goal guidance now agree on the existing
declared-State-version/full-support route. The native guard waives duplicate reads only for
complete declared qualified State support; raw-only factual support, pending-review flags,
capability inferences and explicit original audits retain verification. Supplied human feedback
remains mandatory even when uncited. Canonical State/evidence admission and final dependency
authorization still own publication correctness.

## Executed proof

Artifacts: `artifacts/learning-reference-continuity-20261030/`.

* `make test-learning-reference-continuity`: **60 passed in43.33s**. Includes actual SDK
  known/unloaded references with and without reranking at zero Search, permission withdrawal,
  unknown-reference correction, qualified/pending-review/audit State cases, Learning Discovery
  reopening and unchanged question eligibility, existing original identity/body/partial-read
  controls, pagination and real canonical publication/recovery boundaries.
* The native canonical actor performs five exact acquisitions per Goal phase after discovery
  reaches zero. Broad State Search is forbidden by a spy; new exploratory Search still rejects.
  It then explicitly corrects an invalid citation and publishes Gap and Next. Fresh-process cold
  replay proves exact saved results, zero providers, zero SQL write attempts and at least140
  unchanged synthetic database scopes. These are controlled native authors, not live models.
* Both normal/nested saved Learning model-request cases publish through current native boundaries;
  existing Goal callback withdrawal/restoration checks pass. These are part of the60, not extra
  independent qualifications.
* `test_model_host_ownership.py` plus consolidation checker regressions: **42 passed**.
  Final import-boundary verification: three qualified/pending-review/audit cases pass.
* Actual saved Alpen Goal calls37–43: **all seven now open through the SDK**, after issuing the
  earlier view then reranking at zero discovery. Existing exact reader and real Goal original
  authorizer read the retained database with PostgreSQL server-enforced READ ONLY. No canonical
  or journal write. `saved-reference-proof.json` preserves each original ID and delivered length.
  This read-only probe uses a controlled turn port; synthetic tests separately prove real
  journal/publication/replay. It is not an Alpen publication or new model run.
* Public contract and affected architecture checks pass. Mypy: no issues in the four changed
  typed owners. Ruff finds no new diagnostics; four existing runtime diagnostics are confirmed
  in the frozen baseline and deliberately left outside this fix. No whole-file clean-lint claim.
* Consolidation gate retains prior assertions and adds a non-removable known-reference
  requirement. Reviewed witness/input fingerprint changes are recorded; the old actor trace,
  source correctness, canonical publication and cold assertions remain. Static preservation
  checks do not substitute for the executed native gate.

The fail-fast gate caught fixture construction mistakes, the ordinary non-inline acquisition
path, the SDK metadata/schema mismatch and an internal-module import before closeout. Failed
logs remain. One pre-fix affected gate was interrupted after46 passes because it had imported
the old strict SDK response; the successful60-case run supersedes that incomplete attempt.
No paid run was used to discover or repair these interactions.

## Removed, preserved and unproven

Removed transient prompt-selection denial of earlier source pointers, exact-read dependence on
unused exploratory rounds/extra author turns, broad State rediscovery for exact reads, blanket
raw-first Goal guidance and untyped eligibility response fields. Preserved fresh source
permissions, snapshot/version/read-progress checks, question-scoped support admission, mandatory
feedback, bounded correction, canonical atomic publication and cold replay. No competing cache,
reviewer, registry or service was introduced.

Unproven: live model read/repair incidence, complete Learning semantics, token reduction, whole-pass
latency and production reliability. The saved Alpen read probe does not publish revised meaning.
Learning's existing Search-to-attach requirement remains; reopening an outside-question record
alone does not make its content valid support for the current conclusion.

## Preservation and lifecycle

All1863 files in the retained Learning10 qualification bundle, including its1824-file frozen
runtime and original call/usage/control records, match pre-change hashes. The only Alpen access
was server-read-only diagnostic retrieval. Existing data, budgets and pauses were not edited.
No full company copy was created. Empty synthetic test databases use existing fixture OID/client
checks and retirement on teardown; no test continuation is retained. This is scoped preservation,
not a new global database fingerprint. Alpen remains paused; company APIs remain off.

Added: focused tests, gate/guarantee and proof/report artifacts. Modified: native adapter/material
wire, runtime executor/accounting/replay, host material authorization, current guidance, dependent
public contract snapshot, fixture assertions and current learning records. Superseded behavior is
removed in the active paths; historical receipts and decoder compatibility are deliberately
preserved by the semantic-journal owner. No frontend/configuration/migration changes. No explicit
deferral agreement changes TODO status. Current/Journey/Learnings/Decisions record this closeout.
