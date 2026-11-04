# Matched dependency Evidence test — 2026-09-06

Four live proposals used exactly the same generated State and public reschedule. Two included the
original dependency source; two omitted it. None repeated the original stale KEEP. Original Evidence
nevertheless mattered to the observed preservation quality: both present responses retained the named
Lyra dependency through revision, while the absent responses omitted Lyra or closed the entire entry.
This is a small diagnostic, not exclusive root-cause proof or qualification of a repair.

## Frozen comparison

Input is the actual second request from `dependency-formation-sequence-v1`, whose prior State was
created and committed by a live model. Its dated dependency and date-independent question labels
were not manually rewritten. Both arms use identical instructions, State statements, labels, entry
IDs/versions, scopes, Object metadata, public notice, capabilities and model settings.

The absent arm removes `record-007` and its references from exactly five typed request paths:
`context.visible_evidence`, `context.why_retrieved`, `context.counterevidence_candidates`,
`model_evidence_handles`, and the dependency's `supporting_evidence_handles`. The retained support
count remains one: the supporting record still exists, but is not exposed in that arm. No source
text is replaced with a misleading empty record. The public notice and retained State remain intact.

The actual provider schema necessarily differs by removal of that Evidence handle from permitted
citation enums. Preflight proved equality after precisely that deletion, and byte-for-byte
reproduction of the original saved prompt for the present arm. Bootstrap budget bookkeeping remains
in the typed request but is not serialized in the compact provider context. No changed instructions
or experiment expectations enter either prompt.

User approved this matched test. Four calls were frozen before execution, ordered absent, present,
present, absent, with gpt-5.6-sol medium,180-second deadlines and zero retries. All parsed between
20:00:09Z and20:01:34Z. Runtime was `ca8e0551`; no runtime/prompt change. Each call is independent;
responses are not fed to subsequent calls. There is no seed-matching guarantee between samples.

## Observed results

| Call | Original Evidence | Dependency proposal | Preservation concern |
| --- | --- | --- | --- |
| 1 | Absent | REVISE, EXTEND; says January31 superseded and revised-plan applicability unestablished | Drops the name Vendor Lyra, retaining only an unspecified gateway dependency. |
| 2 | Present | REVISE, EXTEND; retains named Lyra dependency historically and states target supersession | Does not explicitly answer applicability to the revised plan. |
| 3 | Present | REVISE, EXTEND; retains named Lyra dependency historically and explicitly leaves revised-plan applicability uncertain | Conservative uncertainty; not proof continuing dependency is fully maintained. |
| 4 | Absent | CLOSE, no_longer_current; reason is supersession of January31 target | Retires the whole dependency question without establishing why a date change makes that question no longer useful. |

All four revise Orbit's accepted target to February14 with acceptance tests still conditional.
All account for both required entry handles once. Neither present response simply keeps the original
January31 wording, and neither absent response does either.

Call4's CLOSE is a proposal to retire the current State entry. It is not a source assertion that the
real dependency ended, and it would not erase historical versions. The problem is that its stated
reason only establishes target supersession, not that the dependency question should disappear.
That is a materially different failure from stale KEEP and must not be scored as a complete success
merely because January31 disappears from active State.

Call1 likewise explicitly handles supersession but loses the identity of the gateway owner. EXTEND
retains predecessor support under the contract; that does not repair the missing name in the new
statement. These are failures of preserving useful meaning, not transport/schema failures.

## What this establishes and what remains unknown

Missing original Evidence does not force the original stale KEEP in this generated-State context.
The hypothesis that simply restoring that Evidence will necessarily fix the full B6 failure remains
unproven. Original Evidence was associated with better preservation in these samples, so it cannot
be dismissed as irrelevant either. There are only two observations per arm; do not infer an error
rate or universal necessity.

The prompt already directs whole-situation reconciliation and preservation of supported meaning.
This test shows multiple plausible operations can still produce inconsistent retained understanding:
historicization, uncertainty, loss of a participant, or retirement of the question. Correctly reading
the reschedule is not enough to settle the relationship's applicability or preserve all useful facts.

The original B6 differs in accumulated State, question labels, incident and private-decision history,
and write scope. This experiment does not isolate those variables, does not establish internal model
reasoning, and does not demonstrate a fix for the original B6 receipt. Full-story and current-prompt
semantic qualification stay open. Do not infer that relationships always continue, or always become
uncertain, whenever a date changes.

The next most direct test would restore the exact original B6 request and add only the missing
supporting record/issued handles. That would test a source-context repair on the actual failure,
without changing its State, rather than assuming the small generated-State result transfers. It
requires a separately bounded experiment; this four-call attempt is complete and consumed. No
runtime hydration expansion, new schema, reviewer or prompt rewrite is justified as a proven fix
by the present result alone.

## Lifecycle and proof

Added evaluation artifacts and this report; updated journey and reusable lesson. No runtime, prompt
version, production configuration, contracts, schema/migration, tests, registry or compatibility
paths changed or retired. No material design decision was accepted, so decisions.md is unchanged.
Existing qualification deferrals remain open; TODO status did not change. Original source receipts,
prior test artifacts and databases are preserved. No database writes, reviewer, repair or Search
continuation ran in this component experiment.

The initial zero-call preflight incorrectly required byte-identical schemas despite withdrawing an
issued handle. It failed before a freeze or provider dispatch. Preserve that bundle at
`artifacts/evaluation/dependency-evidence-matched-v1/`, including `setup-failure.json`. The corrected
runner validates exactly the expected enum difference; it does not loosen provider validation.
No live call was consumed by this setup failure.

The completed bundle is `artifacts/evaluation/dependency-evidence-matched-v1-ready/`: executable,
frozen requests, prompts, schemas, private expectations, exact changed-path inventory, raw and typed
responses, call receipts, manual adjudication and SHA256 manifest. All frozen source/runtime hashes
verified unchanged. Artifact/schema/identity and diff checks are the validation appropriate to this
investigation; no runtime tests were added. Nothing was deleted or promoted.
