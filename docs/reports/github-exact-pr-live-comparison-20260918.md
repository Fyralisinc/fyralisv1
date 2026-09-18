# GitHub exact-PR live comparison — 2026-09-18

## Result

The authorized PR #3 pair executed, but it did not pass the frozen eligibility gate. Both arms ran
the same six-Evidence batch using `gpt-5.6-sol` at medium reasoning. Control completed in one call
with no code search; candidate completed in one call with one required in-session code search. Two
of the authorized ten maximum physical calls were consumed. No retry, repair or protocol correction
occurred, and no additional run is authorized.

The strict verifier produced no success receipt. Candidate retrieval selected PR #3 and returned
seven excerpts at the 30,000-character ceiling: both changed PR-head files plus five unchanged files
from the default generation. The frozen plan required every excerpt to match the PR head commit and
generation, so the pair is not eligible for a formal quality-uplift judgment.

## Read-only semantic review

For the target PR #3 claim, code context helped materially:

- Control preserved the author's report that a bounded retry policy exists but correctly stated
  that exact delay and exhaustion behavior required implementation inspection.
- Candidate correctly derived three default attempts, a two-second exponential base, a ten-second
  cap, retries after failures one and two, and exhaustion after failure three.
- Those candidate details agree with the exact PR-head implementation and focused tests.

The candidate was not unambiguously better overall:

- its search included five unrelated, very large default-branch files and was truncated at the
  character ceiling;
- it retained fewer explicit open-lifecycle and do-not-merge/close-after-qualification details than
  the control;
- its one State effect contained three entries, while control produced three effects containing
  seven narrower entries. Counts alone are not a quality metric, but the content shows a focus and
  completeness tradeoff.

The defensible conclusion is narrow: exact code access improved the correctness and specificity of
the implementation-dependent PR #3 claim, while current retrieval precision and State selection
prevent an overall uplift claim.

## Preserved artifacts

Artifacts are retained under
`/home/sarthak/fyralis-github-live/comparison-pr3-generation-2/` with private permissions:

- control and candidate Think receipts;
- empty control code journal;
- one source-free V4 candidate code-use journal;
- separate disposable control and candidate PostgreSQL databases.

The immutable plan, preflight and overlay artifacts remain under
`/home/sarthak/fyralis-github-live/composed-20260918-pr3-generation-2/`. No eligibility receipt exists
because verification failed safely.

## Next gate

Do not rerun the model yet. First choose and prove provider-free either:

1. changed-head-only retrieval for a narrowly isolated PR-code assay; or
2. a versioned effective-view comparison contract that binds base commit/generation, head
   commit/generation and the changed-path partition.

The first option is recommended for the current question because it isolates whether exact changed
code improves reasoning and prevents unrelated default files from consuming the context budget.
Any new paired run requires fresh model-egress and call-ceiling authorization.
