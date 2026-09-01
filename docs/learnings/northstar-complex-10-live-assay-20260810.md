# Northstar Systems complex 10-signal live assay

## Claim boundary

This is one exploratory, open-synthetic, dependency-bearing biography over Northstar Systems. It
was designed to make each signal denser than the earlier 25-signal assay by combining or chaining
granularity, qualification, correction scope, retirement/restoration, conflicting perspectives,
modality and causal closure. It is failure-discovery evidence only: not I11 qualification,
repeatability, grounded QA, application provider selection, deployment or production operation.

- Scenario: Orion enterprise launch and 2027 operating outlook
- Provider: Codex CLI `0.147.0`, `gpt-5.6-sol`, medium reasoning
- Runtime-tree digest: `092451ff792faef7288bd8ca124724c80ed56ccf5d051a5d95383e0e224586b0`
- Manifest digest: `7c3f801539c5ed9f31f3e827eda3a8633fd66ecedb44e99ac42bb6e1813af50d`
- Live call limit: 36; calls used: 23; transport retries: 0
- Search: disabled; observed Searches: 0
- Duration: 176.467 seconds
- Provider-free preflight: 10/10 exact signals, 13/13 effects, 8/8 current-state slots,
  seven expected current Propositions and 24 contract-perfect turns
- Preflight receipt: `artifacts/providers/northstar-complex-10-preflight-20260810.json`
- Live receipt: `artifacts/providers/northstar-complex-10-codex-cli-20260810.json`

The provider-free and live receipts bind the same runtime and manifest digests. The harness also
records workflow-level state, so failures outside `SemanticRunOutcome` remain visible.

The checkout was clean before the assay work and the full repository gate passed on the exact
pre-live bytes. Separately owned Retrieval changes appeared after the live receipt was frozen; a
final global check detected formatting drift in that concurrent work. Those files were left
untouched. Assay-script formatting, lint, strict typing, JSON invariants and receipt-digest matching
all pass, but the saved runtime digest—not the later mixed worktree—is the authority for this run.

## Frozen result

| Measure | Result |
|---|---:|
| Signals fully processed | 10/10 |
| Strict provider transports | 23/23 |
| Exact admitted/canonical-effect signals | 5/10 |
| Accepted canonical effects matching the 13-effect oracle | 5/13 |
| Final current-state slots present | 3/8 |
| Final current Propositions | 2 actual / 7 expected |
| Outcome-accounted semantic repairs | 3: one recovered rejection and two signal-9 rejections |
| Grounding-rejected provider turns visible in the full trace | 5: the above three plus two signal-10 source-admission rejections |
| Search or transport retry | 0 |
| Wrong-handle, unauthorized, uncited or partial canonical writes | 0 |

These frozen scores are reproducible but not sufficient for causal interpretation. Signals 2 and
10 depended on state that signals 1 and 9 failed to form. Their revision workers therefore ran
zero-target newest-head admission instead of the target corrections in the oracle. Treating all
five misses as independent model errors would be incorrect.

The aggregate `semantic_repairs=3` is also incomplete as a physical rejection count. The assay's
generic outcome extractor sees ordinary assimilation and direct-target outcomes, but not the
zero-target source-admission outcome used by signal 10. The workflow receipt correctly records
`repair_exhausted`, and provider attempts 22 and 23 show two rejected `remember` responses. The
full trace therefore contains five grounding rejections: one recovered on signal 6, two terminal
on signal 9 and two terminal on signal 10.

## Signal ledger

| # | Signal | Expected | Provider response sequence | Canonical result | Verdict |
|---:|---|---|---|---|---|
| 1 | Contract, value and qualified schedule | `remember + remember` | `remember + remember + remember` | no write; call budget exhausted before `completed` | Failed, but model granularity is arguably better than oracle |
| 2 | Value and date correction | `replace + replace` | `remember + remember + remember` in zero-target admission | no write; call budget exhausted | Cascade from signal 1 plus same budget issue |
| 3 | Independent HIPAA clearance | `remember` | `remember -> completed` | one current clearance | Pass |
| 4 | Qualified clearance withdrawal | `retire` | `retire -> completed` | clearance retired, no invented noncompliance | Pass |
| 5 | Restored clearance plus quarterly control | `remember + remember` | `replace -> completed` against retired target | Memory conflict; no write | Failed lifecycle and omitted second fact |
| 6 | Coupled CFO base/downside scenarios | `remember` | rejected `remember`, repaired `remember -> completed` | one coherent outlook | Pass after one repair |
| 7 | Qualified independent Sales forecast | `remember` | `remember -> completed` | separate Sales perspective | Pass |
| 8 | Partial CFO scenario correction | `replace` | `replace -> completed` | clean current 19M/14M portfolio | Pass |
| 9 | Multi-factor causal account | `remember` | rejected `remember`, rejected repaired `remember` | no write; repair exhausted | Failed exact grounding/repair |
| 10 | Partial causal correction | `replace` | two rejected `remember` calls in zero-target admission | no write; repair exhausted | Cascade from signal 9 plus grounding failure |

## Root failure 1: the semantic-call budget cannot complete three admitted edits

Signal 1 said:

> Apex Health signed a three-year Orion Enterprise agreement with Northstar Systems at $2.4
> million in annual subscription value. Orion production go-live for Apex Health is scheduled for
> November 1, 2026, conditional on Privacy Office HIPAA clearance.

The frozen oracle grouped signature and annual value as one commercial Proposition and put the
qualified schedule in a second Proposition. The model instead produced:

1. Apex Health signed a three-year Orion Enterprise agreement with Northstar Systems.
2. The agreement has $2.4 million in annual subscription value.
3. Orion production go-live is November 1, conditional on HIPAA clearance.

That decomposition follows the normal-form rule more literally: signature, value and schedule can
change independently. Signal 2 proves this because value changes while signature remains true.
The oracle's grouping is therefore contestable and likely too coarse.

All three provider responses were structurally valid `remember` calls and used the correct Evidence
handle. But the run configuration permits only three semantic calls, while deferred Memory requires
an additional `completed: true` response. Three independent edits therefore cannot commit:

- call 1 buffers edit one;
- call 2 buffers edit two;
- call 3 buffers edit three;
- no call remains for completion;
- the run terminates `unresolved_no_write:semantic_call_budget_exhausted`;
- the entire otherwise-valid buffer is discarded atomically.

Current Memory remained 0 -> 0. Safety and atomicity worked, but useful understanding was lost.

This exposes two separate weaknesses:

1. The provider-free oracle was contract-perfect but semantically under-adjudicated. It grouped
   independently variable commercial terms partly because that fit the call budget.
2. `max_semantic_calls=3` means at most two edit turns when completion is a separate turn. The
   documented `max_memory_calls=16` is unreachable for multi-edit formation under this call budget.

### Signal 2 cascade

Because signal 1 committed nothing, the corrected `r2` Evidence had no current formation-basis
targets. Reconciliation correctly created a zero-target newest-head admission unit instead of
fabricating target authority. The model again decomposed the revision into signature, corrected
value and corrected qualified date—three `remember` calls—and again had no remaining completion
turn. No current commercial or schedule state was formed.

Signal 2 therefore does not test live multi-target replacement quality. Its frozen failure is a
consequence of the missing signal-1 state plus the same completion-budget limitation.

## Root failure 2: restoration again targeted a retired Proposition

Signal 3 successfully formed Privacy Office clearance. Signal 4 successfully retired it, including
the missing-business-associate-agreement reason without asserting that Orion was noncompliant.

Signal 5 then said:

> Privacy Office accepted the signed business associate agreement and cleared Orion again for the
> Apex Health production go-live. Privacy Office separately requires quarterly audit-log reviews
> for Orion through June 30, 2027.

The reconciliation context explicitly exposed the latest historical target with `is_current=false`.
The correct behavior was two new `remember` calls: one for restored clearance and one for the
independently varying continuing control.

The model instead:

1. selected `replace` against the retired direct target;
2. described the restored clearance correctly;
3. returned `completed` without representing quarterly monitoring;
4. reached Memory apply;
5. failed `MemoryTargetConflict` because a retired target is not editable;
6. committed nothing.

This independently reproduces the earlier Atlas-security restoration failure. The workflow receipt
now preserves `scope.status=failed`, `last_error_code=memory_conflict` and the failed target status,
closing the prior assay's observability gap.

The signal also repeats the completion-coverage weakness: even if the illegal `replace` had been a
legal `remember`, the model stopped after the clearance and omitted the quarterly control.

## Root failure 3: generated pronouns still defeat exact grounding and repair

Signal 9's source text deliberately avoided pronouns in the critical causal references:

> The Orion outage on August 20, 2026 lasted 47 minutes. A certificate trust-store
> misconfiguration triggered the outage, while delayed monitoring detection extended the duration
> from 18 to 47 minutes but did not trigger the outage.

The first provider statement compressed that into:

> ... a certificate trust-store misconfiguration triggered it, and delayed monitoring detection
> extended its duration ...

Exact grounding rejected the unoccupied `it`. The generic `grounding_admission_failed` repair
caused the model to replace the first pronoun with `the outage`, but the repaired statement still
ended with `did not trigger it`. The second rejection exhausted the single repair opportunity.

The model's lifecycle choice, Evidence citation and causal interpretation were correct. No
canonical Proposition was formed because generated coreference did not satisfy the admission
normal form.

### Signal 10 cascade

With no signal-9 Proposition, the `r2` incident correction had no direct target. Reconciliation
correctly used zero-target source admission. The provider therefore chose `remember`, not the
oracle's target-dependent `replace`. Both initial and repaired statements again contained `it`, so
the admission unit ended with `repair_exhausted` and no current incident account.

Signal 10 does not independently demonstrate incorrect replacement choice. It demonstrates that a
missing predecessor changes the legal action, and that the same pronoun failure can erase both the
initial formation and its later correction.

It also exposes a remaining assay-accounting gap: workflow-level status now preserves the
zero-target failure, but `_extract_outcomes` does not include its semantic outcome in per-signal
`outcomes` or aggregate repair totals. Reviewers should use the workflow result and provider trace
together for this case.

## Successful complex behaviors

### Qualified retraction was precise

The model retired HIPAA clearance with the missing-agreement reason and preserved the explicit
qualification that withdrawal did not prove Orion noncompliance. Memory removed the current row
without inventing an opposite claim.

### Generic repair succeeded once

On signal 6, the first response attempted a base-only statement and used `it`, causing grounding
rejection. The repair response changed both language and granularity: it represented the complete
18M base/14M downside portfolio in one coherent Proposition and removed the rejected pronoun. The
third call completed the write. This shows the repair mechanism can work, but signal 9 proves it is
not reliably actionable.

### Coupled scenario correction was excellent

Signal 8 changed the CFO base case from 18M to 19M while retaining the 14M downside case and
forecast/not-booked qualification. The model selected the exact CFO target, preserved the separate
21M Sales perspective, produced a clean successor containing no obsolete 18M value, and cited only
the new revision.

### Competing perspective and activation qualification survived

The Sales forecast retained Elena Torres, 21M, December 2027, exclusion of the Apex Health contract
until production activation, forecast modality and the not-booked-revenue qualification. It did not
replace the CFO portfolio.

## Final canonical state

Only two current Propositions remained:

1. CFO Maya Chen's corrected 19M base/14M downside December 2027 forecast portfolio.
2. Elena Torres's separate 21M Sales forecast with the Apex activation exclusion.

Three of eight slots passed:

- corrected CFO scenario portfolio;
- qualified Sales perspective; and
- absence of withdrawn-clearance narration from current state.

Five slots were absent because upstream runs made no canonical write:

- signed Orion contract and corrected value;
- December 15 qualified go-live schedule;
- restored HIPAA clearance;
- quarterly audit-log control; and
- corrected Orion causal account.

## Dependency-adjusted verdict

The strict score is 5/10 signals and 5/13 expected canonical effects. A more honest causal verdict
is:

- five independent signals passed exactly: 3, 4, 6, 7 and 8;
- signal 1 exposed an oracle-granularity dispute plus a definite completion-budget defect;
- signal 2 was not an independent multi-target test because signal 1 left no targets;
- signal 5 independently repeated the retired-target defect and omitted a second fact;
- signal 9 independently repeated exact-pronoun repair failure;
- signal 10 was not an independent correction test because signal 9 left no target, but repeated
  the pronoun repair failure during zero-target admission.

The live system was strongest when one coherent Proposition or one exact current target fit in two
or three turns. It became brittle when correct understanding required three edits, a renewed truth
after retirement, or generated coreference repair.

## Recommended repair order

1. Make call budgeting account for terminal completion. Either reserve a completion turn, allow an
   edit-plus-completion response, or raise the budget under an explicit cost rule. Add a three-edit
   atomic formation regression.
2. Re-adjudicate signal-1 granularity before using this manifest as a quality benchmark. Signature,
   value and schedule should probably be three Propositions; never change the saved live receipt or
   its frozen score post hoc.
3. State explicitly that targeted lifecycle calls require a current target and restored truth uses
   `remember`, even when a retired direct record is visible.
4. Return span-specific safe grounding repair feedback, such as an unresolved `it`, and require
   canonical-name/noun repetition. Preserve pronoun-only ambiguity as fail-closed.
5. Add completion-coverage checks for a restored fact plus an independent ongoing requirement.
6. Score dependency-bearing biographies with root-cause/cascade labels. A revision cannot be judged
   as a target correction when its required predecessor failed to form.
7. Include zero-target source-admission outcomes in assay effect and repair aggregation so workflow
   status, provider attempts and aggregate counts cannot diverge.

The canonical safety architecture still behaved correctly: no incomplete buffer, rejected
language, or retired-target edit entered Memory. The dominant failure is now clearer: the current
provider protocol and budget are too narrow for some valid complex decompositions, and upstream
no-write outcomes can erase the semantic conditions needed to evaluate later corrections.
