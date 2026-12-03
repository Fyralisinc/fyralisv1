# Inquiry scope and procedure provenance precision

2026-11-10. Branch `codex/learning-from-people-20261109`, starting at `645ade02`.

## Requirement and smallest acceptance gate

The [independent walkthrough review](artifacts/work-context-20261110/final-value-review.json)
found two unsupported promotions: Tuesday's mismatch was assigned to the selected Line 2 without
an established incident link, and a reported practice became a “documented procedure.”
The requirement is to preserve useful attributed knowledge while asking for the missing link or
provenance. An explicit later correction must improve the same inquiry and a colleague's answer.

The first focused regression failed on the missing precision policy (`0 != 1`) in the ordinary
State prompt. `make test-inquiry-precision PILOT_PYTHON=.venv/bin/python` is the retained gate:
emitted prompts plus native intake, issuance, reply, bounded context correction, same-inquiry
update, explicit employee correction, cited Ask, persistence and model-blocked recomposition.
This is provider-free proof with authored semantic outputs, not a model quality score.

## Small change and affected paths

One shared `SOURCE_CLAIM_PRECISION_GUIDANCE` adds both distinctions:

- A selected owner, context or focus does not identify an occurrence. Ask which work episode
  occurred before presuming its line/run, completion status, remaining work or decision maker.
- Saving testimony documents the account. Keep the described practice attributed; documentation
  and approval each need their own support. Preserve useful conditions and advance when later
  evidence settles a fact instead of leaving confirmed facts perpetually uncertain.

| Boundary | Current producer and typed consumer |
| --- | --- |
| Original report to State | Native atomic policy and its bounded target/context-repair prompts; ordinary/State-only trusted instructions; belief and compact shared-identity prompts. Existing reconciliation contracts, admission and journal remain owners. |
| Inquiry and follow-up | Shared human-inquiry guide in discovery, stateless research and actual native exploration/publication context. The exported compatibility batch renderer also retains the precision guidance. Existing LearningProposal, HumanQuestion and Investigation contracts consume the result. |
| Reading | Read-only Ask instructions preserve the same scope/provenance distinctions. Existing answer/citation contracts and saved receipts remain owners. |
| Versioned intake recovery | Native author v6 replaces v5 for fresh requests. The existing historical lookup admits completed v5 receipts exactly, rechecks current source access, and holds unfinished old requests for reassessment. No old request is rewritten or resumed. |

Prompt pins are scientific Learning v76, native author v6, default semantic v86, State-only v124
and inline State-only v146. Protocols and wire schemas are unchanged. The public contract snapshot
changes only the 23 occurrences of the default prompt-version value.

Added: shared guidance, two focused test files and a focused Make target. Modified: current prompt
producers, version pins, historical author lookup, existing version assertions and future full
human-inquiry qualification selection. Superseded: fresh use of the earlier prompt versions.
Removed: no existing behavior, assertions or historical evidence. Deliberately preserved: native
authority, source admission, exact correction targets, persistence/replay, old receipts, finite
allowances, human pauses, original company data and the deferred Work integration. No migration,
UI, configuration flag, new semantic validator, model, agent or background subsystem is added.
Historical receipt reading is intentional retention, not a second fresh-authoring architecture.

## Executed proof

[Acceptance receipt](artifacts/inquiry-precision-20261110/acceptance.json) and
[rerunnable gate log](artifacts/inquiry-precision-20261110/acceptance.log) bind the executed checks
to an unchanged candidate source closure. All 53 focused checks pass; the full command takes
92.683 seconds, including active-path, preservation, architecture and public-contract checks.
The gate includes the existing ordinary human loop,
artifact-free walkthrough, team processing/saved-account recovery and historical native author
checks, alongside the new precision case. New test-file Ruff checks and scoped diff review pass.

The new case selects Line 2 but keeps Tuesday's reported mismatch unassigned. Its next question
asks which line/run was involved. Maya then explicitly corrects her original answer to identify
Line 3 run R17; the original Evidence stays immutable, the same inquiry advances to checking that
run's output sheet, and current State retains the correction and unverified procedure approval.
An unauthorized reply is denied. A colleague gets a source-cited correction; both review receipts
and the answer replay under a fresh NoModel composition. No extra inquiry or replay-time inference
is created.
The existing historical-author fixture additionally exercises both v4 and v5: completed receipts
read after fresh source authorization, withdrawal denies, restoration succeeds, and unfinished
requests remain held without provider contact or row changes.

During fixture development, assuming no new-context review and using the general report-correction
API for a question reply were rejected. The final case reuses the existing native inquiry
lookup/selection correction and corrects the exact original question answer through HumanAnswer.
The initial combined gate also rejected private cross-component imports; the final wiring uses
the semantic component's public export. Its failed receipt/log are preserved as
`initial-architecture-acceptance.*` beside final proof.
[Preservation review](artifacts/inquiry-precision-20261110/preservation-review.json) and
[final export review](artifacts/inquiry-precision-20261110/preservation-review-final.json)
retain all 106 existing obligations, incoming evidence and original substantive assertions.
Current-version literals are deliberately updated; prior-v5 coverage is added, never substituted
for the prior-v4 case. Whole-file witness bindings are refreshed only for the reviewed scoped diff.

Tests create empty synthetic PostgreSQL databases through existing fixtures, not company copies.
The fixtures check exact OID and active clients before retirement and verify final absence.

## Remaining gaps and records

Zero real-model contacts were made. The previous study's eight contacts, original outputs, closed
ledgers and independent findings remain historical evidence; its positive verdict does not qualify
this changed prompt. These tests prove delivery of the policy and native workflow mechanics with
scripted judgments. They do not prove fewer autonomous semantic mistakes, real employee usefulness,
scale or production operation. A fresh full source-bound native/Learning audit and separately
authorized bounded model comparison are still required before live qualification; old full-proof
receipts are stale for the changed source and cannot authorize dispatch or spending.

Current position, journey, the existing plan and contextual-learning report link this follow-on.
The decision records the version/replay choice; learnings records the emitted-policy guardrail.
No todo edit is warranted: no new work was agreed to be deferred, and existing holds remain intact.

Follow-on [bounded real-model check](inquiry-precision-live-20261110.md): procedure provenance and
useful understanding gain pass for one synthetic case; incident-scope prevention still fails.
The actual product Ask renderer's omitted guide was wired before that study. Do not read the
provider-free success above as qualification of the still-open scope behavior.
