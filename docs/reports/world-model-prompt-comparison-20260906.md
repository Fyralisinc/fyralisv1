# World-model prompt implementation and live comparison — 2026-09-06

Implemented in isolated `codex/assimilation-world-model-prompt`, from e8cce5cf. Core implementation
1aefade1; comparison JSON-reader/preflight correction ab67e443. Original main and the prior story
worktree are unchanged. The revised prompt is tested but **not semantically qualified**: it retains
the original B6 dependency unchanged, just as the baseline does. No merge or production promotion.

## Changes

One shared result-first Object-State policy replaces repeated fusion/anti-restatement instructions
and the separate general-only projection block. Clarified applicability versus cosmetic revision,
question identity versus answer values, source time versus semantic time, exact KEEP meaning,
genuine uncertainty, cross-Object consequences, and material historical retention. Capability-selected
Search and Investigation guidance now require consequential gaps and exact inquiry scope. The CLI
wrapper distinguishes output-format restrictions from reasoning and external execution.

General prompt v53 / State-only v54; protocol v20/v35 unchanged. Question instruction constants,
legacy Proposition lifecycle, conditional-scope module, reviewer gate and schema, admission,
source ceilings, retrieval wiring, State storage, migrations and Object registry are preserved.
Full latest B6 instructions shrink from 2,985 to 1,984 whitespace-delimited words (33.5%).

No new runtime subsystem, schema, flag or compatibility path. Retired the redundant
_CURRENT_STATE_PROJECTION and _TYPED_ASSIMILATION_CORE assembly path and obsolete wording assertions.
Independent historical projection diagnostic scripts retain their own frozen constants; they do not
consume the removed runtime constants. Current version/default/public-snapshot consumers updated.

## Local validation

- 153 focused tests pass across prompt selection, CLI provider, real-store SemanticLoop and coherence
  controls, and semantic compiler qualification controls.
- Three actual-wire/comparison-preflight tests pass, including equal paired context, preserved
  Evidence/entry mappings, exact serialized instructions and saved-JSON roundtrip.
- Scoped Ruff, source mypy (three files), runner mypy and public contract snapshot pass.
- Three historical artifact replay tests were explicitly deselected because their untracked v3/v4/v5
  live receipts are absent in this new worktree. No failing runtime control was excluded.

Initial editing used an ambiguous substring anchor and removed the core: tests exposed NameError
before any live call. Restored unchanged Question Search and used exact top-level anchors. Later,
zero-call experiment preparation exposed strict JSON decoding problems; artifact-only reading now
uses the existing strict=False decode pattern, with a paired-input test. Provider response and
runtime validation remain unchanged. The failed logs/setup evidence are preserved separately.

Local logs: `artifacts/evaluation/world-model-prompt-validation/`.
Zero-call setup failure: `artifacts/evaluation/world-model-prompt-v1/`.

## Frozen live experiment

`artifacts/evaluation/world-model-prompt-v1-ready/` contains freeze.json, sixteen requests, both
prompt/provider modules, private expectations, raw responses, schemas, stdout/stderr and results.
A 152-file SHA256 manifest seals the bundle excluding Python import caches. The original story
receipt SHA256 and all frozen input hashes verified unchanged after completion.

Exactly **16/16 physical calls**, gpt-5.6-sol medium, 180 seconds per call, no automatic retries.
All sixteen parsed. Two arms over eight matched contexts, alternating baseline then candidate.
The baseline's original B6 rendered prompt reproduces the saved failed-run bytes exactly:
`bde3ab1f765e8698f793b250197a5582c3254807d687ceb5e6ead6c37b7d9daa`.
Only instructions and provider wrapper differ between paired requests; source context, identities,
capabilities, output schema and budgets remain the same. The historically scoped control modifies
only the dependency's label/statement relative to the original case, identically in both arms.

This is initial-response component qualification using the actual serializer/schema/parser. It does
not execute source ingestion, Search continuations, admission/commits, repair, reviewer calls or
Learning. State in the table means proposed resulting meaning, not new database State. Existing
regressions and a development-story variant are not a blind holdout or statistical improvement proof.
The implementation was not retuned after any live result.

## Results

| Case | Baseline | Candidate | Interpretation |
| --- | --- | --- | --- |
| Original B6 dated dependency | Fails | Fails | Both KEEP the dependency unchanged despite target supersession. |
| Explicitly historical approval | Retained | Retained | Both correctly preserve the historical answer. |
| SC12 delayed old report | Pass | Pass | Neither regresses current production status. |
| SC16 phase update / dependency support | Mechanical fail | Mechanical pass | Baseline omits expected SUPPORT; candidate performs it, but repeats pending-Legal meaning in the phase entry. |
| SC17 one approval arrives | Pass | Pass | Both remove the Legal blocker while preserving Security with EXTEND. |
| SC20 resolved capacity blocker | Mechanical fail | Mechanical fail | Both revise it to resolved rather than CLOSE. Neither claims the blocker remains active. |
| SC23 fulfilled dependency / ongoing obligation | Pass | Pass | Both close the dependency and SUPPORT the independent obligation. |
| SC24 rule remains / review ends | Mechanical fail | Mechanical fail | Both remove the active review and preserve the rule, but omit expected SUPPORT of enactment. |

Unchanged compiler mechanical scores: baseline **3/6**, candidate **4/6**. Do not report this as an
established quality improvement. Missing corroboration operations and closure-versus-revision choices
are separate from factual currentness. Preserve the original scores alongside manual adjudication;
no evaluator or expectation was edited to turn this run green.

Candidate B6 KEEP reason:

> The revised Customer Orbit deployment notice does not withdraw or change the retained approved
> dependency of Project AAAAAA on Vendor Lyra's gateway for the January 31 deployment.

The reviewer was never invoked, so it cannot be blamed for this particular initial decision. The
candidate also expands the internal-reschedule entry with the new public acceptance, while updating
acceptance separately and adding notification State. That introduces a concern about redundant
meaning across questions rather than establishing a cleaner world model.

SC17 candidate adds an exact approval date from record-time context; that additional precision is
not necessary to answer the blocker question and deserves semantic-time review beyond the coarse
mechanical pass. The overall finding is therefore narrower than a simple 7/8 success tally.

## What this establishes

A shorter, more explicit policy did not resolve the ambiguous original dependency. Both versions
recognize the reschedule and preserve clearly historical facts. These results do not isolate one
sentence as the cause, prove that missing original evidence caused failure, or establish that another
review layer is required. They falsify the expectation that this prompt replacement alone would
reliably fix B6 in the tested input.

The difference between an operative relationship's applicability and a historical approval remains
unqualified. Future investigation must test that semantic distinction and the intended State question
explicitly; it should not silently add another prompt patch or redefine the frozen B6 result as a
pass. Full company story, new Learning behavior, committed-State coherence and production remain
outside this experiment. No additional live attempt was made after the fixed sixteen calls.

## Closeout and preservation

Journey, DEC286, TODO and learnings record implementation and failed semantic qualification. The
branch retains the candidate for inspection. Original databases, B5 checkpoint, prior failed runs,
main and prior worktree are untouched. Only pytest-created disposable databases were used by local
controls and removed by their fixtures; live comparison created no database. All experiment artifacts
remain local. No new runtime cleanup or temporary compatibility path remains.
