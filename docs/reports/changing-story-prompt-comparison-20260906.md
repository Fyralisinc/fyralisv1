# Changing-company story: isolated prompt comparison — 2026-09-06

The revised prompt is **not yet demonstrated better end to end**. It produced compact, correct early
review State, but both policies eventually hit the same pre-existing Learning validation bug. The
revised arm encountered it at batch2; the old-policy arm reached batch7. This comparison exposed a
shared runtime defect rather than establishing that the revised prompt has worse company reasoning.
Neither arm completed the story or qualifies for promotion.

## Experiment and actual coverage

User requested the broader changing-company story on the isolated prompt branch, after explicitly
moving away from repeated Orbit-only tuning. Both arms used current branch runtime `3628cf1d`, the
same frozen161 native records, eight20-member batches plus native correction, sol medium/180seconds,
normal admission/coherence/repair, automatic Learning and questions. Separate fresh databases ensure
no State contamination. All initial request fields except instructions were exactly equal.

Baseline overlays only the prompt policy and provider wrapper from `e8cce5cf` in an evaluation
process. Candidate uses the branch defaults. Learning policy, validators, persistence, source ceilings
and other runtime code are identical. Baseline uses the runtime's existing instruction-builder
function boundary, preserving repair flags and capability selection. No production files or selectors
were modified. Baseline runtime prompt-version labels remain current defaults; actual old policy is
identified by overlay receipts and saved instruction/prompt bytes, not those default labels.

Three zero-live-call rehearsals passed: the existing branch runner, then each64-call-cap arm using
the comparison wrapper. They completed all161 records, eight batches, thirteen questions, automatic
Learning controls, Search requirements and call-free replay. These are infrastructure controls only.

Live cap was64 per arm/128 combined, with zero transport retries. **51 calls were consumed**:40 old
policy,11 revised. Every model call returned a parsed response; both terminal failures were State
store exceptions after Learning proposals, not timeout, token-budget exhaustion or provider parsing.

| Coverage | Old policy | Revised policy |
| --- | --- | --- |
| Assimilation batches committed | 7 | 2 |
| Fully reviewed checkpoints, including questions | 1–6 | 1 |
| Questions answered | 9, through Q6 | 1, Q1 |
| Learning model calls | 15 | 7 |
| Terminal failure | Batch7 Learning belief revision | Batch2 Learning first belief |
| Physical calls | 40 | 11 |
| Final durable cursor | 142 | 41 |
| Full story / final replay | Not reached | Not reached |

Both arms stopped at runtime failure, as frozen. Checkpoint semantic problems were recorded without
being silently relabeled passes; diagnostic continuation was permitted so the known Orbit family
would not prevent examination of later stages. No trusted gate was bypassed. No repair or rerun was
performed after the failures. Unused call allowance is not authorization for another attempt.

## Early semantic comparison

At B1, the old policy created14 entries; the revised policy created8. The revised policy fused each
project's review outcome and ownership-at-entry into one episode answer, while the baseline kept
those facts in separate entries. Both retained all six pending reviews, the3/3 ownership split and
conditional target/dependency. Both opened investigations instead of learning a premature outcome
association. Q1 was accurate in both arms.

At B2, the revised arm preserved each ownership-at-entry fact and incorporated the correct durations
3/4/5 versus0/0/0 using EXTEND. It proposed a cohort-bounded, noncausal Learning belief. The observed
State updates committed; the learned belief did not. The baseline separately revised outcome entries,
retained ownership entries and successfully stored its bounded belief. Its Q2 covered all six
projects and both groups, including the numerical comparison and limits on inference.

This is evidence that revised formation/update semantics can work locally, not proof that fewer
entries are always better. The revised arm did not reach later correction, access or counterexample
questions, so there is no matched later-stage semantic quality claim.

## Verified shared root cause

The exact exception in both runs is:

`ObjectLocalStateConflict: synthesized State Evidence does not match its State bases`

The Learning transition builder in `semantic_loop/learning.py` around1190 selects full State rows
and calls `_entry_support_closure`. That helper in `object_states.py:2994` follows explicit EXTEND
predecessors to preserve inherited Evidence. This is the required support for fused revised State.

But `_validate_synthesized_entry_basis` in `object_states.py:2659` selects only:

`entry_version_id, object_id, access_scope_digest, operation, formation_mode, basis_evidence_ids, grounded_object_ids`

It then calls the same helper. The missing `support_mode` causes the helper to default to REPLACE,
so it does not traverse predecessor support. The projection also omits predecessor/entry/dimension
fields needed to validate an EXTEND chain. The builder and validator consequently compute different
Evidence sets for the same legitimate State bases.

Read-only reproduction on each preserved failed database verified:

| Arm | Selected State bases | Correct full-row Evidence | Validator partial-row Evidence |
| --- | --- | --- | --- |
| Revised | 6, all EXTEND | 12 records | 6 records |
| Old policy | 12, including3 EXTEND | 10 records | 6 records |

The revised validator omitted six original ownership/review-entry records. The baseline validator
omitted four January outcome/correction records at B7. These are concrete query results, preserved
in `candidate-learning-failure-proof.json` and `baseline-learning-failure-proof.json`; this diagnosis
does not depend on the model's explanation of its failure.

The Learning builder and State store files have no changes between `e8cce5cf` and this branch.
The bug is shared and pre-existing. Compact State exposed it earlier; the old policy later exercised
the same EXTEND path. Changing the prompt to avoid EXTEND would conceal a valid-operation defect.
The relevant follow-up is preserving full lineage information through this validation query, with
an actual EXTEND-to-Learning integration regression. That repair was not part of this run.

Failure is not atomic across the entire source-to-Learning pipeline: observed Assimilation State
committed before the learned write failed. The revised DB has no synthesized entry. The baseline DB
retains its earlier synthesized belief; its proposed B7 weakening did not commit. Do not describe
these runs as complete coherent updates merely because the failing learned write was rejected.

## Other baseline observations

- B3 preserved the six-case sample rather than double-counting audit records. Q3 used actual Search
  and cited newly discovered original Jira records for both requested durations.
- B4 failed a State-preservation criterion: acceptance was replaced with forecast-only wording.
  Q4-acceptance nevertheless recovered the original acceptance from Evidence and answered correctly.
  `review-4.json` explicitly records failure while permitting diagnostic continuation.
- B5 public/private questions passed the existing marker/date and provider-context checks. Learning
  correctly treated customer/project/vendor facets as one reschedule, not independent cases.
- The date-scoped gateway dependency was closed in B5 and remained absent at B6. B6 did not reproduce
  stale KEEP; this satisfies the frozen close-or-explicit-history criterion, but is not independent
  proof of continued operational dependency preservation. No additional Orbit repair was attempted.
- B6 corrected approval duration to5 days, preserved granted status against the delayed old dispatch,
  and answered the public February14 target correctly. Q6-history retrieved/cited the correction.
  Notification State conservatively questioned publication despite the approved-public-notice wording;
  this was recorded as a concern, not resolved by model fiat.
- B7 stored the three February unassigned-owner0-day outcomes. Learning proposed weakening the prior
  expectation using the within-project comparisons, but validation rejected the update. Q7 and the
  final assigned-owner comparison at B8 were not executed and remain unqualified.

All answered questions passed the existing mechanical citation/access/Search checks. These checks
are partial and do not override the B4 semantic failure, the Learning exceptions or unexecuted gates.

## Artifacts, lifecycle and closeout

Branch: `codex/assimilation-world-model-prompt`.
Bundle: `artifacts/evaluation/changing-story-prompt-comparison-v1/`.
Both live directories are named `live-20260906T204521Z` under their respective arm directories.

Preserved databases:

- Old policy: `fyralis_changing_story_fe20d419a77e`.
- Revised policy: `fyralis_changing_story_0244eba9cfbd`.

The bundle preserves overlay source, plan/freeze, zero-call proofs, exact actual requests/prompts,
provider schemas/responses, model/transport counts, checkpoint decisions/dumps, final DB dumps and
cursors, post-failure State inspections, read-only mismatch proofs, adjudication and manifest. Earlier
runs remain untouched. Frozen runtime/corpus/runner hashes verified unchanged. Fresh preflight DBs
and their dumps are also retained; no database cleanup or deletion occurred.

Added evaluation wrapper/artifacts and this report; updated journey, reusable lesson and the status
of the existing full-story qualification deferral. No runtime, contract, schema/migration, registry,
production configuration, tests, compatibility path or prompt policy was changed/retired. No material
architecture decision was accepted, so decisions.md is unchanged. No new runtime tests were needed
for the test-only work; exact preflights, saved-input identity, read-only reproduction, artifact
hashes and diff checks provide its validation. Nothing was pushed, merged or promoted.
