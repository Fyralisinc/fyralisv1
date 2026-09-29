# Local review for State revealed after identity

2026-09-29. V08 batch 59 stopped before its second physical model call. The
first response was saved and all 12 routes stayed pending. Applying its
identity decisions changed the frozen State routing view: one existing belief
on a proposed State owner became visible. The first-call view had already used
7,933 of its 8,000 detailed-State text characters. Comparing that newly
revealed question with saved proposed decisions requires semantic judgment.

The host correctly requested review, but its local selector accepted only
byte-equivalent question text. Batch 59 had three State decisions on the same
owner and no exact question match, so the review allowed zero edits and could
force a complete proposal rewrite.

## Executable correction

Select saved State decisions on the newly revealed entry's Object, plus rows
that explicitly name it as a contextual participant. Let a selected new
belief reuse any newly revealed issued belief on that same owner when the
reviewer judges them to be the same question. Likewise, select new Goal rows
on a newly revealed Goal's owner without requiring identical desired-state
wording. Preserve all other proposal rows; the existing complete validator
checks the amended result. The review may still request full repair if an
unselected or deleted decision is necessary.

## Lifecycle

- Modify: native joint local row selection, same-owner reuse permission,
  focused tests and current-position records.
- Supersede: exact-question-only local selection for late State/Goal context.
- Preserve: the 8,000-character State selection budget, semantic review guard,
  durable v26 policy, source/identity authority, full validator, and V04–V08
  failed bundles, databases and receipts.
- No new schema, migration, public API, configuration, persistence writer,
  feature flag or compatibility path.

Gate: focused tests and lint, then replay the saved first proposal in an
isolated clone where the one permitted live call is a localized review.
Exact publication is the mechanical run gate; answer quality is unreviewed.

## Gate result

Forty-four focused tests and scoped lint passed. V09 used one localized live
review call for the saved batch-59 proposal, completed the batch, and
published exactly 12/12 routes. The worker continued to batch 60. V08 remains
preserved. No runtime path or artifact was deleted. Semantic answer quality
remains unreviewed under the user's qualification instructions.
