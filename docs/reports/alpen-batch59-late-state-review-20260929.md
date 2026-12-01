# Alpen batch 59: late State review scope

2026-09-29. V08 completed batches 53–58 with one call each and exact route
publication. Batch 59's first call took 397.702 seconds and reported 875,631
input tokens (777,600 cached) and 11,180 output tokens. It stopped before a
second call; 12 planned routes remain pending in the preserved V08 database.
No model answer quality was reviewed.

The saved first-call request presented 12 detailed beliefs totaling 7,933
question-and-answer characters against the 8,000-character State budget.
After the proposal's identity decisions were applied, one additional existing
belief became visible on an Object receiving three proposed State decisions.
Two of those decisions were new beliefs. This is a legitimate semantic
comparison: the host cannot infer whether differently worded questions have
the same meaning. The review selector nevertheless chose zero editable rows
because it required exact question text, and its same-owner reuse rule had
the same restriction. That could turn a bounded comparison into a full batch
rewrite.

The selector now offers the three decisions on that owner for local review,
including differently worded questions. A selected new belief may reuse a
newly exposed issued belief on the same owner; unrelated Object and Goal rows
remain frozen. The analogous late-Goal selector uses the issued owner rather
than exact desired-state wording. Forty-four adjacent provider and atomic
validator tests and scoped Ruff pass. An isolated V09 clone resumed the saved
batch-59 proposal. Its one live model call was a localized review prompt of
43,832 characters, compared with 158,341 in the original first-call prompt.
The review call took 7.084 seconds; the batch completed in 55.531 seconds and
published exactly 12/12 planned routes. The worker advanced to batch 60.
This proves mechanical admission and publication, not answer quality.
