# Reviewed live qualification — 2026-09-06

The newly authorized run on `29ca1c9a` stopped cleanly at Q2 after forty records, two completed
width-20 batches and twelve physical calls. Full live semantic qualification remains failed.
The question selector exposed all six durations; the first answer compared them correctly.
A citation-support repair then produced an incomplete final answer despite retaining those facts.

## Exact scope and evidence

- Implementation: f2682ece; harness checkpoint review: 15eaa430, formatting: 29ca1c9a.
- Runtime digest: `988764ed2dce757550197567dee3ce75c70c9f4a50f5588d711ebd3cf264fc65`.
- Corpus digest: `611bc729e2735142d37a8e8e1e594db81c7fdd9effd0a8c7c935fc8c49b5dd7c`.
- Model gpt-5.6-sol medium, 180-second timeout, zero transport retries, 128-call ceiling.
- Fresh exact-commit provider-free preflight passed all 161 records, eight width-20 batches,
  thirteen questions, Search and call-free replay in 44 scripted calls:
  `artifacts/evaluation/changing-company-story-v2/provider-free-20260906T055311Z/receipt.json`.
  Its disposable database was removed only after dump hash/catalog and zero-session verification;
  separate cleanup and artifact manifest preserve the original receipt.
- Live artifacts: `artifacts/evaluation/changing-company-story-v2/live-20260906T055342Z/`.
  Preserved database: `fyralis_changing_story_11e2f8e64fa3`.
  Verified 360,642-byte dump SHA-256:
  `c8cc3e5aeaa4bfd0bcbdb4e6c9cf5d875e583bbbf7b5074d8b9348fc526b071a`.
  Receipt, frozen inputs, raw responses, checkpoint reviews, separate semantic adjudication,
  exact citation-set diagnosis, dump/export and self-excluding manifest remain immutable evidence.

## What passed and failed

B1 passed: all six ownership-at-entry conditions and pending outcomes remained represented; Orbit's
conditional January 31 acceptance was preserved; Learning opened inquiries without premature belief.

B2 State and Learning passed this checkpoint: all six durations A3/B4/C5/D0/E0/F0 were present.
Learning persisted a bounded association and resolved the original inquiry. The database contains
20 observed versions plus one synthesized version, fifteen active entries, one open inquiry and
one resolved inquiry.

Q2 first response (call 11) gave the correct complete numeric comparison and inferential limits.
Trusted admission rejected it with `answer_state_support_incomplete`. Re-evaluating the exact
frozen cited/support/model-visible sets identifies one violated support set: the synthesized
belief `olstev_f70160b769aa45a99e42364687214d27`. Twelve of its thirteen supporting records were
cited. The omitted handle `h_31c594e93faa42ab7c74ec64` supports the vendor gateway/deployment
acceptance entries, not a January review duration. This broad synthesized basis and the global
support-overlap rule require investigation before changing the authority contract.

Call 12 received only a generic support-incomplete diagnostic. Its context still contained all six
State durations and their support handles; Question State truncation was false. Raw Evidence
retrieval was truncated, a distinct boundary. Repair disabled Search (zero remaining rounds,
answer/abstain only), although the initial question had two unused rounds. The repaired answer
omitted A/B/C durations and claimed the comparison/association could not be established. It passed
citation shape checks but failed the frozen semantic rubric. No context-loss claim is made for
this repair: the model discarded facts that were still present.

## Stopping and lifecycle

The prior attempt demonstrated that terminating a provider child did not stop the harness. This
run added an evaluation-only checkpoint boundary and required completed database batches, not
just cursor advancement. Four tests cover continue, stop, invalid decision and timeout; scoped
Ruff/diff checks pass. At each live boundary, the operator writes a reasoned continue/stop record.
That record never enters Assimilation or Learning. The Q2 stop raised through normal receipt/dump
handling, so no third batch or extra provider call occurred. The receipt's runtime-failure field
reflects this intentional semantic gate stop, not an unprompted provider crash.

Added: harness review helper, four tests and review artifacts. Modified: runner assertions and
qualification records. Removed/replaced: unreviewed live batch advancement and cursor-only batch
completion checking. Preserved: runtime code/prompts/contracts from f2682ece, production composition,
registry, all earlier receipts/databases, and original main. No schema, migration or new model call
was introduced into product runtime; no automatic retry or transfer followed.

Records updated: journey current position and dated entry, decision 280 for harness evaluation
stopping, TODO status, reusable lesson, qualification plan and this report. The next unqualified
boundary is citation-support/repair coherence. Later outage/acceptance, access changes, source
correction, cross-Object targets, February learning revision and full replay were not reached.
