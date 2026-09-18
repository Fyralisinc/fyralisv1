# GitHub CocoIndex live Think comparison — 2026-09-18

## Outcome

The authorized post-CocoIndex pair completed operationally, but it is **not eligible** as the
preplanned exact-PR controlled comparison. Both arms processed the identical frozen six-Evidence
batch successfully in one physical model call. The candidate retrieved the exact PR #3 head code
needed to state the retry policy correctly, but the same tool call also retrieved default-branch
code for two other needs. The frozen V1 comparison plan authorizes only the PR #3 head commit and
generation, so the strict verifier rejected the mixed-snapshot journal as designed.

This run is useful operational and semantic evidence. It is not proof that CocoIndex caused an
overall quality uplift, and no eligibility receipt was created.

## Frozen authority and execution

- Model: `gpt-5.6-sol`, medium reasoning.
- Input: identical immutable six-Evidence preflight and exact PR #3 overlay.
- Authorized ceiling: five physical calls per arm, ten aggregate.
- Consumed: one clean physical call per arm, two aggregate; no retry or repair call.
- Plan SHA-256:
  `bb4dd307c8e40f772dc544d5845e7f0802c422ad61a873093071553e4da9ec82`.
- Preflight SHA-256:
  `c75810b53fdfa389c27da64ce43cc8c2941ee23f04056a217a71cbd9a40ed845`.
- Overlay SHA-256:
  `c6ebb9fd8899bd4e097d3c950260971038224d1335d5badd1ede2678eb8114da`.
- Control receipt SHA-256:
  `b0fe372a10b68663a61b20f2f3d689bc2143a76944b584538d5837b22719e99d`.
- Candidate receipt SHA-256:
  `0e7babe54d4df597b205b7103f0d7dd3f10ce351de1e0a1914e422cff85c1c11`.
- Empty control code-journal SHA-256:
  `e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`.
- Candidate code-journal SHA-256:
  `50f86536f8515cdd38b07c9b3879988d8fb47074cf0f7fbd6e7ab07da9eac052`.

The paired-run authorization is closed. Its eight unused ceiling calls do not carry forward, and
this report authorizes no additional model call.

## Retrieval result

The candidate made one `search_code_v2` call containing three needs and received 12 unique bounded
excerpts totaling 17,058 characters:

1. The PR #3 need selected the unmerged head overlay, returned both changed files, was not
   truncated, and used exact head commit
   `d434db476b335140dd72b40d32423acdb2cb3067` and generation
   `gix_v1_8f8db83d8e59f47942a962ef7ca55d34b28be1e9ab51a4116c76f6fd84982c04`.
2. Two other needs selected the default branch. Each reached the ten-excerpt per-need bound and was
   explicitly marked truncated. Their de-duplicated excerpts used exact default commit
   `a20340c4d6bced681b869a20950f3a5fc494cd6f` and generation
   `gix_v1_47f070dfd724e588b984cea2612524ea1609c13f10c85d358e6fefe7e81e9e16`.

The PR path demonstrates the intended snapshot selection and retrieval value after the CocoIndex
profile switch. The broad default searches demonstrate operational multi-need retrieval, but their
truncation and flattened de-duplicated receipt do not establish per-need relevance for every
default excerpt.

## Why the eligibility gate rejected the pair

The immutable `github-exact-pr-comparison-plan-v1` binds only the PR Repository, pull number, head
commit and head generation. Its verifier requires every candidate need and excerpt to use that
exact head. The candidate's first need satisfies the requirement; needs two and three deliberately
use the default branch. Verification therefore failed with
`comparison candidate did not use the exact PR overlay`.

The verifier was not relaxed after observing the result. The plan contains no trusted default
commit/generation authority against which mixed excerpts could be checked. Accepting those excerpts
retroactively would invalidate the frozen experiment rather than repair it. A future mixed-snapshot
comparison would need a new plan version that freezes both allowed snapshot identities and preserves
per-need provenance before any model call.

## Semantic comparison

Both arms created one State effect with six entries.

The control retained all three explicit lifecycle facts (`PR #1/#2/#3 is open`) and one attributed
scope statement for each PR. It correctly did not invent PR #3's implementation-only retry values.

The candidate recorded two detailed attributed statements for PR #1, three for PR #2 and one for
PR #3. Its PR #3 statement correctly says that the qualification fixture defaults to three total
attempts, waits 2 seconds before attempt two and 4 seconds before attempt three, caps configurable
exponential delay at 10 seconds and permits no retry after the final failure. Those details match
the exact PR-head source and focused test.

Compared with the earlier post-GH-K28 candidate, the current candidate no longer collapses the
six-item batch to one State entry. However, it still used only the three descriptive Evidence items
as State bases and omitted the three separate lifecycle facts. The v35 trigger-coverage
acknowledgement proves that all six issued handles were considered; it does not require material
State to preserve every Evidence item. The result is therefore richer in implementation detail but
weaker than the control on explicit lifecycle coverage.

## What this proves

- The selected CocoIndex graph can serve a real bounded live Think tool call over the retained
  private V1 snapshot.
- Exact PR-overlay selection still returns the correct changed source and test with exact commit and
  generation provenance.
- The retrieved implementation lets the model state the requested retry defaults correctly while
  keeping State grounded in canonical Evidence.
- One mixed batch, one Repository and one model execution are not a production-quality or broad
  customer-scale result.
- This pair cannot isolate CocoIndex as the cause of semantic change because GH-K30's coverage
  contract also changed after the earlier eligible pair.

## Lifecycle and remaining gates

- Added: this content-free qualification report; retained external receipts remain outside Git.
- Modified: plan and lifecycle records only.
- Source/runtime/schema/migration/configuration: unchanged.
- Superseded, retired or deleted: nothing.
- Preserved: strict verifier behavior, immutable failed-verification evidence, graph/access/overlay
  authority, Evidence-only State grounding and all production gates.
- Deferred: a correctly frozen mixed-snapshot quality experiment, current live-provider history and
  lifecycle qualification, customer-scale resource/SLO evidence, broader symbol semantics,
  deployment and production activation.
