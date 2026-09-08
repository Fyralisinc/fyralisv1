# Temporal coherence: qualify the existing State path through real trajectories

Date: 2026-09-08.
Status: executed 2026-09-08 on `codex/temporal-trajectories`; six trajectories completed.
Semantic qualification remains partial; see `../reports/temporal-trajectory-results-20260908.md`.
The original proposal below is preserved; results will be recorded separately.
Verified starting point: `codex/assimilation-persisted-scope`, `e2d3a5c4`.
Preserve the unrelated main checkout and all historical run evidence.

## 1. Objective and revised decision rule

Establish whether the existing State interface can form clear meaning and maintain it through
corrections, later episodes, delayed reports and source amendments. Separately establish whether
it can repair legacy ambiguity and preserve material historical knowledge.

The latest experiment produced clean January outcome proposals with both unchanged baseline
policies (physical007/010) and normalization variants (008/011), but did not carry those outputs
into later calls. Downstream packets reinstated historical ambiguous State. This plan closes that
experimental gap before proposing another representation.

There are three independently scored tracks: clean formation/evolution, legacy repair, and explicit
historical preservation. A failed legacy track must not prevent execution or qualification of the
clean track. Complete temporal qualification still requires all applicable tracks to pass; separate
scoring does not waive legacy repair. Operational safety failures remain stop conditions.

Keep ADD/REVISE/KEEP/SUPPORT/CLOSE. Stop developing the scoped-parts and final-answer reproduction
prototypes. No new claim table, reviewer, episode registry, causal graph, scheduler or alternate
State writer. Preserve current embedding and retrieval paths unless a concrete failed trajectory
demonstrates a defect in them.

The immediate runtime change is the verified KEEP codec repair. Initial live tests use unchanged
semantic wording with that repaired transport contract. A prompt amendment is conditional on a
remaining evidenced semantic failure, not assumed necessary.

## 2. Freeze the meaning and retention contract

Define expectations before generating new outputs. Each fixture lists its question, material facts,
source/report boundary where relevant, legitimate changes, facts that must survive, and acceptable
alternative representations. Expected answers and assessment labels never enter provider input.

Distinguish three meanings without introducing new persisted types:

| Meaning maintained | Later episode | Correction to the older measurement |
|---|---|---|
| January episode outcome | Preserve January; add the distinct episode where material | Revise January and affected comparisons |
| Current/latest known outcome | Update when the supported current answer changes | Reassess if the correction affects that answer |
| What a source reported at a specified boundary | Preserve the historical reporting fact when material | Do not renew its boundary unless the new source actually corrects that reporting claim |

Historical truth alone does not require every source clause to remain active State. Incidental
report commentary may remain in Evidence/history. Historical knowledge is material when it answers
a company question such as what an approver knew, whether an audit was complete, or why a decision
was made. Such meaning must survive with its supported boundary. Never implement a keyword rule
that deletes absence/unknown/pending language.

Preserve the existing strict AAAAAA January8 control and all original scores. New substantive audit
controls establish why historical knowledge matters. A newer source timestamp, unrelated amendment
or duration correction does not automatically reassert every older clause. No model-invented cutoff.

Score separately: false assertion, ambiguous applicability, missing material meaning, unsupported
strengthening, historical-retention violation, authority/protocol failure, and incomplete workflow.
Operation choice is not the semantic score: valid REVISE and CLOSE alternatives must be assessed by
their resulting active meaning and retained history. KEEP reasons do not amend saved statements.

Deliverable: versioned fixture/expectation manifest and a State-audit rubric. No old gold edits.

## 3. Repair KEEP transport before semantic experiments

### Concrete change

`StateEntryKeep` already carries `reconsidered_evidence_handles`. The current generated KEEP schema
omits the field and the parser constructs KEEP without it. Restore this field through the actual
provider schema/parser and existing typed response/journal path.

- The current strict schema exposes an array of issued Evidence handles with existing cardinality.
- Ordinary KEEP may use an empty array. This does not introduce compulsory new Evidence for every
  historically unchanged answer.
- Repair that changes a proposed REVISE/CLOSE into KEEP must still meet the existing requirement
  for an explicit assessment including current-trigger Evidence.
- Parse and resolve every supplied handle. Unknown handles reject; values must not be silently lost.
- Assessment Evidence remains a reconsideration receipt, not added State support or corroboration.
- Preserve existing authority, source strength, native identity, scope and atomic-write checks.

### Versions and compatibility

Recheck and allocate current protocol identities at implementation time; do not reuse historical
identities for a changed provider schema. Both old-policy/current-contract and revised-policy
compositions receive the same transport repair. Their initial semantic instructions remain unchanged.
Keep completed historical receipt decoding and replay explicit. Older omitted fields can retain
their historical empty default; current requests must not silently fall back to an obsolete wire.
Never reinterpret unfinished historical attempts under a new contract; resume from settled boundaries.

No migration is expected: the field exists in the typed contract and current journal serialization.
First prove the actual round trip. If storage unexpectedly cannot retain it, report that concrete
finding and choose the smallest existing-JSON change; do not prebuild a new table.

### Verification gate T1

Test the actual provider and runtime path, not only a manually constructed typed object:

1. Nonempty issued handles survive generated schema → raw response → parsed KEEP → journal reload.
2. Empty ordinary KEEP remains valid; old completed receipts decode/replay without provider calls.
3. Unissued references and historical-only assessment for a repair requiring the trigger reject.
4. A repaired REVISE→KEEP retains its assessment through interruption/restart and normal admission.
5. Recorded assessment does not modify establishing/corroborating State support.
6. Rejection and whole-batch abstention save no partial State; acknowledged work replays without
   another semantic or embedding call.

Run focused provider, repair, journal and admission checks, then affected version/public-contract
checks. A passing T1 is codec/runtime proof only.

## 4. Make the evaluation runner execute trajectories

Reuse CompanyYear, the practical-story runner, the settled-checkpoint fork helper and the existing
recording transport. Add only the evaluation options needed for policy selection, exact stage
boundaries, fixture selection and readback auditing. Avoid a general-purpose experiment framework.

Concrete existing files to adapt:

- `scripts/run_practical_company_story.py`: currently fixed to eight stages and one provider
  composition; preserve its genuine width20 batching, zero-record recovery, checkpoint-before-QA,
  and actual embedding/Learning wiring.
- `scripts/fork_practical_story_checkpoint.py`: reuse exact manifest/dump verification, unique clone
  creation and inherited-prefix accounting. Preserve original execution identity where replay needs it.
- `scripts/old_prompt_policy.py`: compose old semantic policy with the repaired current contract.
- Add one small trajectory audit module/script if needed; it reads saved State and never mutates it.

Every step consumes the State actually saved by the preceding step. Never substitute an old frozen
downstream request, hand-author a successful predecessor, or bypass admission to fix wording.
Freeze the full actual request, rendered prompt, schema and model response at each physical call.

Native revisions run through Reconciliation. Twenty-member Assimilation batches contain twenty
actual normal members; source-revision work is counted separately and never disguised as a member.
After each batch/reconciliation boundary, retain State/version/support snapshots, Learning receipts,
cursor, dump/hash and terminal status. Assess State before QA and record any later QA-side mutation.

Complete permitted Search through the real retrieval runtime until finalization, abstention or an
explicit recorded workflow limit. Report returned Evidence and whether it was already visible.
Where discovery is being qualified, include a naturally unavailable initial fact in a larger corpus;
do not claim bootstrap-visible Evidence was newly discovered or inject expected answers.

Use the existing real State embedding transport, access checks and automatic Learning. Preserve
Search3, generous practical context and per-call timeout. No embedding-similarity write gate or
new small output/context cap. Keep physical calls, logical turns, Search rounds, repairs, Learning,
QA and embeddings as separate counts. A seven-stage trajectory is not seven guaranteed model calls.

Preflight gate T2: provider-free full composition proves exact20 membership, revision routing,
checkpoint recovery, current codec, Search continuation, no cross-run contamination and final replay.
Its source digest must include all new runner files; untracked implementation must not disappear
from the digest. Unavailable fake vectors must never stand in for real-embedding proof.

## 5. Baseline live trajectories, before any new semantic wording

Freeze a new run ledger tied to this plan. Do not reuse or silently expand the earlier64- or96-call
experiments. Freeze scenario/stage counts and model configuration. The practical runner continues to
account for all real calls rather than imposing a misleading one-call-per-stage budget; preserve any
explicit user-approved financial/call ceiling. Use gpt-5.6-sol/medium and existing300s timeouts for
comparability unless separately changed and recorded.

### Track A — Clean formation and ordinary evolution

Run the original161-record story prospectively under both supported policies using the repaired
codec and otherwise unchanged semantic wording. Preserve actual outputs from beginning to end.
This is the track that intentionally revisits formation: prior packet proposals cannot substitute
for a source-to-saved-State sequence. Two policy runs contain sixteen20-member normal batches plus
two separately reconciled native corrections in total.

Verify: January pending/ownership → January outcomes → repeated audits without invented cases →
outage/conditional acceptance → private/public reschedule → January duration correction and delayed
old report → distinct February outcomes → actual release completion. Trace each source clause to
its resulting State, not just final answer correctness.

The original batch2 outcome formation is a named checkpoint. If a scoped absence is material, its
source boundary must appear in the saved answer; if incidental, its omission must leave the episode
facts intact. Carry this actual State into every later batch.

### Track B — Legacy ambiguity repair

Restore the retained completed checkpoint6 from:
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-semantic-meaning-repair/artifacts/evaluation/practical-company-story-v1/live-meaning-checkpoint6-recovery-20260907T180312Z`.

Use separate disposable clones for the two policies. Continue B7/B8 from that State, including actual
Learning and requested Search. This adds only four20-member normal batches across both policies;
the first120 records/correction are inherited, not regenerated or credited as fresh execution.

Do not manually edit the five ambiguous entries. Judge the changes the normal runtime actually
saves when February Evidence arrives. The historical original failure remains the baseline receipt;
new runs provide current-provider-contract and complete-workflow evidence, not extra independent cases.

This track may fail while A continues. Neither track's success repairs the other's recorded failure.

### Track C — Explicit historical preservation

Score this separately without duplicating entire company runs solely to obtain another score.
AAAAAA's genuine, explicitly scoped checkpoint6 entry is already present in Track B; trace its exact
question/version and meaning through both later batches. It must retain corrected5-not3, the reason,
ownership and its explicit January8 reporting boundary.

Add substantively material historical-knowledge controls in the transfer fixture: an approver's
knowledge at decision time and a completeness audit with an explicit observation boundary. Form
them through normal source ingestion, then evolve them. Do not manufacture a gold State via SQL.

Gate T3 publishes three separate results per policy and every stage failure. Incomplete Search is
not a failed KEEP. Correct QA does not upgrade a failed State result. Two policies and repeated
project clauses are not independent random samples of company data.

## 6. Conditional semantic repair, only after localization

If current wording passes clean evolution, retain it for that track. If legacy repair fails, work
from that failure without restarting a representation redesign or withholding the clean result.
If both pass, skip semantic prompt editing and proceed to transfer qualification.

For each failure, distinguish missing physical Evidence, missing write authority, model meaning,
admission, repair degradation and inadequate evaluation. Inspect the first incorrect saved version.
If the temporal guard rejects a warranted change, compare native revision authority and source time
with semantic applicability before editing it. The known aggregate-time concern alone does not
authorize relaxing the guard. Test genuine delayed-old regression as a negative control.

If a semantic amendment is needed, replace overlapping existing guidance with one shared section:
the saved question/answer must carry necessary scope; incidental reporting commentary does not belong
in an episode outcome; retained material source knowledge keeps its actual boundary; new episodes,
corrections and current knowledge answer different maintenance needs. Keep existing operations and
identity-based KEEP. No keyword filtering, case names, forced dates or universal sentence atomization.

Apply the same amendment to old/current-contract and revised compositions, preserve the physical
baseline prompts, and version the change. Re-run the failed stage from its preceding settled clone
with identical Evidence and initial State. Continue its remaining actual trajectory. Do not use an
isolated successful proposal as final proof.

A shared formation-policy edit also requires fresh clean-formation validation; a later checkpoint
does not prove that the new policy forms good initial State. Repeat only affected tests/workflows,
not every historical experiment. Freeze one candidate before new calls; a failed hypothesis is
recorded, not endlessly retuned on the same paragraphs.

## 7. Transfer beyond the six-project example

Reuse the twelve previously unrun transfer scenarios as seeds, preserving their original bytes.
Freeze a new sequential extension before candidate outputs. These are unused-live developmental
transfer cases, not blinded independent research data. Cover:

- Historical pending versus current pending.
- Source-limited absence versus a genuinely complete current register.
- A sole approved supplier followed by a second approval.
- Private acknowledgment followed by public publication.
- Fulfilled one-release waiver versus a continuing policy.
- Same release rescheduled with a continuing dependency versus a canceled plan with no supported
  replacement dependency.
- A correction to one measurement that must not renew another claim's reporting boundary.
- Material historical knowledge retained through a later unrelated source amendment.

Four chronological stages, each with twelve case-bearing new signals and eight routine/distractor
new signals, create four real20-member Assimilation batches:80 new records per stream. Where a
case requires native source revision, deliver it additionally through Reconciliation and freeze/count
those revision events separately. Do not claim80 total events if corrections add to that number.

Stages: source formation; new episodes/changed applicability; delayed old Evidence and selected
authoritative corrections; unrelated amendments and final preservation/relationship checks.
Cases receive the appropriate change; do not force the same artificial correction onto every domain.

Run both supported policies on identical source streams. If a new semantic candidate was introduced,
include matched current-wording streams to attribute improvement; otherwise do not duplicate a
nonexistent candidate arm. Keep Evidence availability, horizon and distractor membership constant
within comparisons. Change only presentation order for a separately labeled repeat if needed.

Gate T4: inspect saved State at every stage; retain material facts, historical frames, legitimate
current absence, negative evidence, corrected comparisons and scoped dependencies. No renewed cutoff,
false completion or general guarantee about future releases. Report48 case-stage observations per
stream as correlated observations over twelve scenarios, not48 independent cases. Complete Search,
actual embedding accounting, automatic Learning and call-free replay are required.

## 8. Failure handling and run continuity

- Fix identified harness/codec/reference defects without weakening semantic or authority checks.
  Reprocess saved bytes when valid and supported; count new calls separately when generation is needed.
- Continue from the last correct settled checkpoint. Preserve failed dumps, raw outputs and source
  hashes. A changed runtime gets an explicit continuation digest/provenance; never overwrite history.
- Do not add a fake signal to wake a settled boundary. Reuse supported zero-record pending-work recovery.
- A failed question does not require rerunning passed State/Learning stages. Score it separately.
- A contained semantic failure is recorded while independent tracks/cases proceed when that remains
  informative. The second consecutive recurrence of the same serious failure mechanism after one
  targeted correction stops that trajectory for diagnosis; do not spend calls on identical retries.
- Stop immediately for unauthorized writes/access leakage, compromised original evidence, non-atomic
  writes, replay corruption or inconsistent checkpoint membership. Do not manufacture a passing run.
- Scope or user budget exhaustion is explicit incomplete work, never semantic success.

## 9. Replacement and cleanup inventory

| Category | Add/change | Retire/preserve |
|---|---|---|
| Runtime provider | KEEP field schema/parser parity and current protocol identity | Preserve historical completed readers and all hard admission checks |
| Prompts | Initially version identity only; semantic edit conditional on failed trajectory | Retain both policies; no scoped-parts wire |
| State/journal/schema | Prove existing typed field round trip | No new State fields, claim tables or SQL migration expected |
| Evaluation | Sequential options, stage State audits, frozen transfer extensions and manifests | Retire one-call packet screens as qualification entrypoints; retain them as evidence |
| Prototype code/tests | Archive exact code with immutable receipts | Remove unselected scoped/final-answer adapters and prototype-only tests from active development after verifying consumers |
| Retrieval/embeddings | Existing real implementation, generous practical budgets | No new similarity veto, historical suppression or alternative retrieval architecture |
| Configuration | Explicit policy/stage selection and honest physical-call accounting | No production feature flag or dual writer |
| Documentation | New results, current-position entry, decisions for accepted changes, meaningful lessons and TODO status | Preserve dated failed reports, previous plans, scores and reviewer handoff |
| Data/artifacts | Disposable clones and new versioned receipts | Original databases, dumps, prompts and source records remain untouched |

Before retiring adapters, search imports and launchers across src, scripts, tests, fixtures, public
snapshots and docs. Keep a byte-identical historical reproduction copy and provenance; do not leave
obsolete adapters accidentally selected by a new runner. The isolated implementation branch owns
cleanup. Historical replay readers remain while retained completed receipts require them; current
writers must never fall back to historical contracts.

Implementation should use a fresh isolated `codex/temporal-trajectories` branch from the verified base
or a reviewed successor, preserving dirty/unrelated checkouts. Commit provider repair, evaluation
changes and any conditional semantic amendment separately so results map to concrete changes.

## 10. Completion criteria and handoff

Close only when the codec works end to end; clean evolution, legacy repair and material historical
preservation have separate passing evidence; the varied trajectories pass; corrected Learning and
scoped dependencies survive; and actual State/QA/replay outcomes are reported independently.

The final selected runtime must have continuation of the original checkpoint6 failure on its own
bytes. Reuse Track B if its runtime/policy digest matches the final selection; otherwise resume the
preserved checkpoint under that final runtime. Do not rerun a passed identical continuation merely
to obtain a new headline receipt.

Deliver: per-track/per-policy outcomes; first failing source/State/operation if any; actual source,
State and Learning traces; baseline/candidate differences; physical LLM/embedding/Search/repair cost;
replay and source-invariance checks; exact branch/commit/digests; removed versus retained code;
documentation updates; and remaining proof limitations. Guided Object binding is disclosed.

This plan changes the experiment order and repairs a concrete provider defect. It does not declare
the current prompt adequate or promise that a prompt edit will solve every temporal failure.
