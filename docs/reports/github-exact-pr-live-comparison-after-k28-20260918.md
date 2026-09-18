# GitHub exact-PR comparison after GH-K28 — 2026-09-18

## Outcome

GH-K29 is the first eligible paired exact-PR comparison. GH-K28 removed all cross-route base
fallback from the model-visible context. The candidate produced a correct implementation-grounded
PR #3 retry claim, while also omitting other material Evidence that the control retained. The
result proves targeted code-grounding value but does not establish overall Think-quality uplift.

## Frozen execution

- Model: `gpt-5.6-sol`, medium reasoning.
- Input: identical immutable six-Evidence preflight and exact PR #3 overlay.
- Starting state per arm: six pending routes, zero State effects, one active overlay.
- Authorized ceiling: five physical calls per arm, ten aggregate.
- Consumed: one clean physical call per arm, two aggregate; no retry or repair call.
- Control receipt SHA-256:
  `706f85a79cef9b65491021aac56e6d62d6fe265205d766db332c08ef8b31d343`.
- Candidate receipt SHA-256:
  `197cc942980bbab8ad584f642fbe3b2adfc65d1a84a6e2aaee18277c26a44e86`.
- Candidate code journal SHA-256:
  `c9a320ba7520e898914aca51099f5336c72923aaf8a2668ecfca26837e5b3e48`.
- Eligibility receipt SHA-256:
  `24e9d3c7b058c52dfb9c5810d07ef117ff51f61c084d2f3f3ebe153620fcf566`.

## Eligibility

The strict verifier passed:

- identical frozen input and one clean batch per arm;
- zero control code calls and one candidate code call;
- exact unmerged PR #3 selection;
- two candidate excerpts, both from the planned head commit and graph generation;
- 2,675 model-visible code characters;
- no default-generation excerpt.

Eligibility proves experimental comparability and exact provenance. The receipt deliberately sets
`quality_uplift_claimed=false` and `authorizes_model_calls=false`.

## Semantic comparison

The control produced one effect with six entries. It retained:

- PR #1 lifecycle and reported MCP Search scope;
- PR #2 lifecycle and reported entity-resolution scope;
- PR #3 lifecycle and reported disposable qualification purpose.

It did not state exact retry defaults, consistent with the Evidence saying implementation
inspection was required.

The candidate produced one effect with one entry. It correctly stated that PR #3's default policy:

- permits three total attempts;
- waits 2 seconds before attempt two and 4 seconds before attempt three; and
- allows no retry after the third failure.

These facts agree with the exact changed source and tests. The candidate omitted PR #1, PR #2, all
three lifecycle entries and PR #3's do-not-merge/close-after-qualification context.

## Conclusion and lifecycle

Exact PR-head retrieval is now proven to provide useful implementation detail with clean
provenance. The experiment does not establish an overall batch-quality improvement because the
candidate narrowed attention too aggressively.

- Added: immutable eligible comparison artifacts and this report.
- Modified: plan, journey, learning and TODO status only.
- Superseded/retired/deleted: nothing; both earlier failed pairs remain evidence.
- Preserved: retrieval implementation, Evidence/State contracts, frozen input, exact authority and
  every production gate.
- Deferred: decide the intended relationship between code investigation and broad batch coverage
  before any prompt/scheduling change; another model run requires fresh authority.
