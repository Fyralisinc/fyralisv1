# Assimilation: make the saved answer match the supported meaning

Date: 2026-09-07
Status: proposed implementation and qualification plan. This side conversation authorizes writing
this document only; no runtime changes, commits, database changes or live calls were made for it.

## 1. Objective

When new evidence changes the interpretation of an existing entry, persist the complete supported
answer, including any qualification needed to make it accurate. Preserve independently useful
historical facts. Do not rely on a KEEP explanation, retrieval metadata or downstream QA to repair
wording that remains ambiguous in State.

The central acceptance rule is:

> Any qualification necessary for the supported interpretation must be in the saved answer.
> KEEP must preserve an answer that is already adequate, not an answer made adequate by its rationale.

This is a repair to Assimilation's decision and write boundary. It does not establish exhaustive
company-wide dependency discovery or solve every type of semantic inconsistency.

## 2. Evidence and the actual failure

The evidence comes from the separate semantic-meaning worktree, not necessarily the current
Fyralisv1 checkout:

- Investigation report:
  `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-semantic-meaning-repair/docs/reports/semantic-meaning-repair-20260907.md`
- Completed continuation:
  `/Users/rachinkalakheti/Documents/ChatGPT/fyralis-semantic-meaning-repair/artifacts/evaluation/practical-company-story-v1/live-meaning-checkpoint6-recovery-20260907T180312Z`
- Actual failing operation packets: physical calls 18 and 24 in that continuation.
- The latest retained report identifies runtime `185d2a69`, digest
  `95c6dfe790cbb417f5b961e4a1c34774e0ebf6d43c7f0c286b24fe733eaa09b5`.

Five January entries retain wording equivalent to:

> The January review took five days; no later review episode had been measured.

February review outcomes are also present. The model correctly recognizes separate review events,
but its KEEP reasons claim an explicit earlier cutoff that is absent from the retained text.
Project AAAAAA is a useful positive control: its corrected entry actually includes an explicit
January 8 cutoff. The other five do not.

These are unresolved temporal-scope ambiguities. They are not five proven false historical
measurements, nor proof that Fyralis failed to connect January and February semantically.

Crucially, the inspected prompt already says that KEEP reasons must not supply missing historical
or uncertainty qualifications. Its shared temporal guidance also already asks for clause-specific
scope and persisted cutoffs. Repeating those instructions is not a sufficient implementation plan.
The experiment must change the decision procedure or output boundary and demonstrate better writes.

## 3. Desired behavior, end to end

### Ambiguous absence clause

Existing State:

> January review: approved after five days; no later review had been measured.

New evidence:

> A distinct February review completed in zero days.

Acceptable resulting State:

- January review: approved after five days.
- February review: approved in zero days.

Also acceptable, if the historical knowledge report is material and its cutoff is supported:

- January review: approved after five days. As of the January 8 report, that source had recorded
  no later review outcome.
- February review: approved in zero days.

A source's lack of knowledge must not become a company-wide assertion that nothing happened.
Do not invent January 8, or any other cutoff, from delivery order, an unrelated timestamp, or a
convenient interpretation. If a trustworthy cutoff cannot be established, preserve the supported
outcome and omit the incidental absence clause, or retain appropriately attributed uncertainty
when that uncertainty is itself material.

### Explicit historical scope

Existing State already says:

> As of January 8, the review register recorded one completed review.

A February review does not invalidate this statement. KEEP is appropriate if the answer remains
useful. Do not rewrite it solely because newer evidence exists.

### Genuine correction

New evidence corrects January's duration from three to five days. REVISE the January measurement
and affected comparisons; preserve February's distinct measurement. This is different from a new
event and different from a late-delivered old report.

## 4. Preparation and isolation

Before implementation:

1. Recheck the actual implementation worktree, branch, dirty state and latest prompt/protocol
   versions. The source worktree may have advanced since the report above.
2. Coordinate with the main thread's ongoing Learning reference-repair work. Do not edit its
   active files, change its branch, reset its checkout or interfere with a running experiment.
   Use an isolated implementation worktree from an explicitly identified suitable revision.
3. Read that checkout's AGENTS.md and current journey, decisions, TODOs and relevant plans.
4. Preserve the two failed provider packets, exact instructions, schemas, responses, checkpoint
   snapshots and original corpus hashes. Keep prior failures immutable.
5. Write a versioned evaluation manifest identifying baseline runtime, prompt composition, packet
   hashes, allowed outcomes, forbidden outcomes and the proposed experimental arms.

Deliverable: a reproducible baseline bundle with the five ambiguous entries and explicit-history
controls individually identifiable. Do not silently substitute a checkout prompt for the prompt
actually used in the saved run.

## 5. Freeze a small semantic test set

Start with the two actual failing packets. They exercise the real operation schema and broad
company context; the five entries inside them are related observations, not five independent
proofs of generalization.

Add contrasting cases across delivery, hiring, procurement and incident response:

| Family | Must change | Must remain unchanged |
|---|---|---|
| Knowledge cutoff | Unqualified absence made misleading by new evidence | An already explicit and useful as-of report |
| Separate events | Add the later event and repair an incidental absence claim | The earlier event's valid measurement |
| Correction | Replace a genuinely corrected old measurement | Uncorrected facts about other periods |
| Delivery order | Incorporate newly received evidence within its actual event scope | Later established outcomes when an old report arrives late |
| Visibility | Update publication status when public evidence arrives | A separate private-notification fact |
| Applicability | Update a currently operative blocker when its conditions resolve | A scoped historical blocker report or unrelated release condition |

Include two further negative controls:

- The source time does not establish the alleged knowledge cutoff: no invented as-of date.
- The same wording occurs in a quote or historical account: no keyword-based forced rewrite.

Separate development examples from fresh transfer examples before editing the candidate prompt.
Once a transfer failure informs a change, treat it as a regression and add a fresh counterpart.
Keep expected meanings outside model input. Permit semantically equivalent valid wording.

Grade saved or proposed final State for:

1. Required historical facts preserved.
2. Material new facts incorporated.
3. Necessary scope and attribution explicitly represented.
4. No unsupported cutoff, stronger absence claim, authority or causality introduced.
5. Valid historical entries not closed or needlessly rewritten.
6. Related answers remaining mutually compatible.

Report failures by category rather than reducing everything to an overall pass percentage. A
rationale mentioning a date is not a pass if that date never reaches the relevant stored wording.

## 6. Compare the smallest plausible interventions

### Arm A — current behavior

Replay the frozen packets using their actual supported current composition. Retain the original
failed receipts as historical evidence; a fresh baseline replay is an additional sample and may
vary. It must not replace the recorded failure.

### Arm B — focused prompt restructuring, existing wire contract

Replace redundant/conflicting instructions with one concrete order of work:

1. Read the actual stored wording and identify the independently changing claims it contains.
2. Determine the complete answer supported after this update, including necessary qualifications.
3. Compare that answer with the stored wording.
4. Choose existing ADD, REVISE, KEEP, SUPPORT or CLOSE operations accordingly.

Make the distinction explicit: metadata may justify a scoped interpretation, but it does not mean
that the scope is already stated in the saved answer. A necessary clarification is a semantic
repair, whereas optional stylistic rewriting is not.

REVISE still emits the complete replacement statement and its proper Evidence basis. KEEP remains
appropriate when the original text itself is sufficient. Use domain-varied contrasts, not a rule
special-cased to January, February, reviews or the phrase “no later.”

This arm adds no schema fields, model calls or runtime components. Because much of this guidance
already exists, success must be demonstrated rather than inferred from the revised wording.

### Arm C — proposed final answers before operation selection, evaluation-only first

If the model's operation choice continues to hide a missing qualification, test a small output
shape that asks for the desired complete answer for each affected existing entry before selecting
KEEP or REVISE.

A temporary proposal contains:

- The issued entry handle.
- The complete proposed statement.
- Evidence handles needed to support a changed statement and the existing support mode.
- Any existing required attribution/epistemic metadata.

For an adequate unchanged answer, require the original wording verbatim. This avoids asking the
model to reproduce every unaffected company entry and limits needless paraphrase.

In the evaluation adapter:

- Identical statement and relevant metadata produce KEEP.
- Changed statement or meaning-bearing metadata require the normal REVISE path and its authority,
  support and validation checks.
- Never copy a rationale into State automatically.
- Never fabricate Evidence support or infer a replacement date in code.
- Keep ADD, SUPPORT and CLOSE semantics distinct. String equality alone cannot determine whether
  evidence independently corroborates a fact or whether a question should cease to be active.

The adapter owns operation consistency, not semantic truth. A changed string is not proof of a
necessary correction; an identical string is not proof of adequacy. The model still has to propose
the right meaning, and the evaluator still checks it.

Keep this arm outside production persistence until it shows a material improvement over Arm B.
It must remain one normal Assimilation model call, not another reviewer pass. Avoid adding both a
redundant “intended statement” and an unrelated final operation that can disagree indefinitely.

### Selection gate

Choose Arm B if it reliably handles the exact failures and fresh contrasts while preserving valid
history. Choose Arm C only if its measured benefit warrants changing the operation contract.

Reject either arm if it merely rewrites everything, drops new facts, invents cutoffs, or hides
uncertainty. If neither passes, record that the proposal-generation problem remains unresolved;
do not compensate with a keyword guard, extra reviewer or unproved persistent claim taxonomy.
Do not keep tuning indefinitely against the same two packets.

## 7. Integration after the semantic gate

Inventory actual producers and consumers before selecting versions. Expected surfaces, to verify
in the chosen checkout:

- `src/fyralis/semantic_loop/prompts.py`: shared policy and prompt identity.
- `scripts/old_prompt_policy.py`: supported old-policy/current-contract composition.
- Provider rendering and schemas under `src/fyralis/providers/`.
- Semantic tool types, runtime admission, State mutation construction and any repair path.
- Scripted providers, evaluation adapters, public contract snapshots and affected tests.

For Arm B, keep the operation wire schema unchanged and increment the relevant prompt versions.
Update both supported prompt compositions. Preserve archived original prompts byte-for-byte.

For Arm C, align types, actual provider schema, serialization, validators and State writer together.
Specify exactly where proposed answers become existing operations. Version the changed protocol;
do not silently reinterpret historical operation receipts. Reuse existing State storage unless a
concrete executable requirement proves a migration necessary. No new persistent episode identity,
background job, embedding index or global graph is needed for this repair.

Retain access, snapshot and issued-handle boundaries. Scope repair does not authorize hidden
Evidence access, a different owner or a write to an unissued target. Invalid support must remain a
visible failed operation, not be silently accepted to keep the run moving.

## 8. Verification before the story continuation

Provider-free checks must exercise actual serialization and persistence:

- A required qualification reaches the saved statement, not just model output or KEEP reasoning.
- A valid explicit as-of statement survives unchanged.
- A corrected measurement and a distinct later event both survive readback.
- A late old report does not regress newer State.
- Changed wording cannot bypass Evidence, owner, scope or snapshot checks.
- The selected output path cannot omit required affected-entry accounting.
- Restart after a saved response makes no duplicate State write.
- Replay preserves the original receipt and makes no unnecessary provider call.

For Arm C additionally test deterministic mapping, metadata-only changes, missing basis, and
cosmetic rewrite pressure. Verify rejected proposals do not partially publish a mixed company
picture; use the existing transaction boundary and repair semantics.

Run bounded live packet tests using the production renderer/schema for both supported compositions.
Record all physical calls and failures. State the experiment's concrete call budget before execution;
this plan does not itself authorize live provider use. Do not replace a failed semantic result with
a mechanically green test or a changed gold file.

Gate: the exact original failures and fresh contrasts pass semantically, with unchanged valid
history and no authority or persistence regression. Only then proceed to the larger continuation.

## 9. Resume the company story from checkpoint 6

Use a disposable clone of checkpoint 6 from the retained completed continuation: it is immediately
before the February review transitions that exposed this issue. Do not mutate the original database
or overwrite its receipts. Verify the dump, source corpus and inherited prefix identities.

Continue the remaining two width-20 batches, automatic Learning and final questions using the
existing embedding system. Validate the latest zero-record recovery behavior in the selected
checkout before relying on it: recovery at an already reached ingestion cursor must not consume
one extra signal or create a partial batch.

Capture before/after State for all six review projects and the deployment participants. Confirm:

- Each January outcome remains correct, including AAAAAA's corrected five-day duration.
- All six February outcomes are incorporated under their appropriate questions.
- Necessary knowledge cutoffs are explicit, or incidental absence clauses are appropriately removed.
- Existing explicit historical cutoffs remain unchanged.
- Valid learned comparisons remain supported; scope edits do not manufacture new business cases.
- Deployment resolution remains limited to the evidenced release.
- QA uses the resulting model accurately, and replay remains call-free and write-idempotent.

Inspect State before scoring answers. Good QA is useful evidence but cannot substitute for a
coherent persisted model. Label this checkpoint continuation accurately: it is not a fresh full
company run entirely under the candidate runtime.

If a runtime interruption occurs, preserve the failure and resume the exact pending stage through
the supported recovery path. Do not import the main thread's repair changes or manually modify a
journal without checking their current contract and documenting the resulting proof boundary.

## 10. Lifecycle accounting and closeout

| Category | Proposed disposition |
|---|---|
| Added | Frozen scope cases, separate adjudication, before/after State audit and a qualification report |
| Modified | Shared prompt procedure and both supported policy compositions; further surfaces only if Arm C wins |
| Superseded | Redundant/conflicting instructions, or the selected KEEP/REVISE proposal path if replacement is justified |
| Retired/deleted | Unselected evaluation adapters after their receipts and results are preserved; obsolete active consumers of any replaced contract |
| Deliberately preserved | Historical prompts, migrations, receipts, failed packets, original databases/dumps and supported historical replay |
| Schema/migrations | None for Arm B; a versioned wire-contract change for Arm C; no storage migration assumed |
| Configuration/background work | No new runtime flags, scheduling, reviewer or embedding configuration |
| Tests | Actual packet, temporal contrast, authority, State readback and recovery controls |
| Documentation | Implementation report and meaningful journey/decision updates in the implementation checkout |

The implementing owner must name any temporary compatibility path, its consumers and its removal
gate. Default to no permanent dual runtime. Historical decoding may remain where retained receipts
require it; it must not become a silent fallback for new writes.

At closeout, search all producers/consumers of any superseded contract, report what was removed
and what remains, and update TODO records only for explicitly agreed deferrals. Do not edit another
active task's learning records merely to satisfy this proposed checklist.

## 11. Definition of success

The result is qualified only when persisted State—not an explanation—passes the original failures,
valid-history controls, fresh transfer cases and the checkpoint-6 story continuation. It must retain
supported measurements, incorporate new events and make material scope explicit without invented
facts or unnecessary churn.

Report separately: implementation completion, provider-free correctness, live packet quality,
checkpoint continuation, manual intervention, and remaining discovery/generalization limits.
Do not call this complete company-wide coherence or production reliability proof.

Recommended sequence: freeze failures → compare small candidates → select the measured winner →
integrate one path → verify persistence and authority → resume checkpoint 6 → audit stored State.

## Authorized implementation gate — 2026-09-07

The user approved implementation and testing after review. Worktree: fyralis-assimilation-persisted-scope,
branch codex/assimilation-persisted-scope, base7b74beda. Learning reference repair and transitive
selection/admission fixes are inherited. Original source worktrees/databases remain untouched.

Freeze packet comparison at no more than64 physical model calls across arms/repeats/transfer/recurrence.
Initial screen: two real packets x both supported policies x A/B =8 calls. Require every ambiguous
entry corrected, historical measurements/explicit cutoff/new assertions preserved, no invented scope
and no protocol failure. Repeat winning original cases twice more per policy. Freeze12 transfer
contrasts across six families, plus recurrence sequences; expected meaning stays outside model input.
Any transfer failure becomes a regression, never silently relabeled held-out after tuning. Report
per-case errors and output size/latency; no pooled percentage hides a historical-fact loss.

Arm B replaces the shared temporal instruction block with a literal saved-answer-first procedure;
it does not append another warning to the old block. Arm C remains evaluation-only unless B fails.
C decision table: unchanged verbatim statement -> KEEP with explicit adequacy reason; materially
changed statement -> normal REVISE with issued support and mode; case/whitespace-only change ->
reject cosmetic proposal using admission's normalization; metadata-only change -> unsupported
unless necessary meaning is expressed in a changed statement. SUPPORT/CLOSE/ADD remain explicit
existing operations, disjoint from per-entry final-answer proposals. One disposition per entry.
No separate intended-answer and final-operation fields; no inferred evidence or automatic rationale
copy. No extra reviewer call. Same statement cannot become REVISE merely through metadata.

Lifecycle: add versioned cases, packet runner and qualification report; modify shared prompt block
and versions only if B wins. If C wins, first prove its adapter, then inventory/version all provider,
protocol and runtime consumers before integration. Preserve old prompt bytes and both current-policy
compositions. No new State schema, graph, embedding system or scheduler. Post-selection tests must
include repaired State surviving another update and a delayed old report, with no duplicate Learning
cases. Resume checkpoint6 only after packet/persistence gates; retain all prefix and failure receipts.


### Gate outcome — 2026-09-07

A/B initial8 calls, C4 calls, D4 calls (claim-local replacement instruction), E4 calls (D plus C)
completed:20/64 physical calls. D/E were frozen adaptive diagnostics, not held-out results. No
candidate passed the original controls under both supported policies. Production integration,
live transfer, recurrence and checkpoint6 continuation remain uncompleted because that named core
gate failed. The 12 untouched transfer cases remain available for a future qualifying candidate.
See docs/reports/persisted-scope-candidate-gate-20260907.md. No new permanent runtime surface was
introduced. Evaluation adapters are retained for reproducibility until successful selection, then
unselected paths must be archived/removed before integration closeout by this branch's owner.
