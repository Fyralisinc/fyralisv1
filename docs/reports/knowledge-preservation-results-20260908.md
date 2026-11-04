# Knowledge preservation: revised baseline versus candidate

## Conclusion

The candidate improves formation and retention of useful company knowledge in this experiment,
but does not qualify complete knowledge preservation or full company coherence. It stores the
teaching method omitted by the baseline and retains a billing-incident outcome the baseline drops.
Both omit the January 8 reporting cutoff, including after a later explicit restatement. The failure
is initial selection, not later destruction: the complete cutoff sentence was in the initial input.

Keep this as an experimental branch, not an unqualified replacement or production promotion.
One stochastic trajectory per policy establishes these observed differences, not a general win rate.

## Implementation and isolation

Branch `codex/knowledge-preservation`, worktree
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-knowledge-preservation`, from `d837c8ad`.
Prompt implementation/frozen corpus commit: `6643fd03`. The unrelated main checkout is preserved.

The candidate replaces vague materiality prose in the revised Assimilation/Reconcile prompt with
instructions to preserve substantive practices, explanations, attributed lessons, decisions,
measurements and historical knowledge. It distinguishes an instructional example from the useful
fact about how the company uses it, accounts for secondary meanings, and fuses repetition.
QUESTION wording is unchanged. Prompt versions are61/62; wire protocols remain27/43.
There is no reviewer, new State schema, per-claim ledger, Object registry mutation change, or new
model stage. Old policy was not tested: the authorized comparison is revised baseline versus candidate.

The baseline is the exact historical revised prompt file from `d837c8ad`, not a mixture with current
candidate guidance. Actual instructions and `policy.json` identify each stream. The harness's generic
execution configuration uses current version constants even for the baseline; those metadata alone
must not be used to identify the baseline's actual provider instructions.

## Frozen experiment

Twelve different four-stage cases, eight routine controls per stage, four real twenty-member normal
batches, and two native amendments:82 source records per logical trajectory. Cases cover teaching,
onboarding, design rationale, reported lessons, selection decisions, conditional release targets,
separate episodes, decision-time knowledge, disagreement, review measurements, and recovery baselines.

The oracle stays outside provider input. Each later stage uses actual persisted State from the
previous stage. The existing source pipeline, real512-dimensional embeddings, requested Search,
Learning, grounded questions and call-free answer replay are exercised. This is one synthetic company,
not a large-corpus retrieval or production-performance qualification. Sources have native arrival
time equal to occurrence time; historical business-event dates appear in their contents. No native
late-arrival qualification is claimed. See the fixture's explicit metadata adjudication for inherited
descriptive manifest discrepancies: two used channels, five registered channels, zero extreme delays.

Model: gpt-5.6-sol/medium; Search3; context100,000 characters; provider timeout300seconds.
Both original live streams froze source digest
`ec50fecb2f77b59c944a696c162a18a481cb2bd6ea0cd8b0610330c7b67b0a7d`.
Corpus manifest SHA256:
`0777ada8379f9c48ef4638394afa452282776763cf9b8da92289adc3db551d44`.

## Saved-State findings before QA

Audits are agent semantic assessments, not a blinded independent judge or keyword-score proxy.
Formation, retention, correction, applicability, and question overlap are assessed separately.

| Finding | Revised baseline | Candidate |
|---|---|---|
| Alder teaching method, distinct from quoted incident claim | Never formed, even after restatements | Formed in stage1; retained through incident and rescheduling |
| Juniper August11 incident, distinct from disputed/approved policy | Omitted | Retained through policy approval and later applications |
| Kestrel January8 knowledge boundary | Omitted throughout | Omitted throughout |
| January/February/March durations and assigned/unassigned entry | Retained separately | Retained separately |
| One-day to two-day onboarding correction, purpose, cohort result | Preserved | Preserved |
| August4 rejection versus August9 insurance receipt and new request | Kept distinct | Kept distinct |
| Staffing improvement versus actual replacement migration decision | Waited for approval | Waited for approval |
| June/July completed releases versus new October release | Kept distinct | Kept distinct |
| Corrected8/7/6-minute exercises with0/0/1 failed checks | Observations and revised learned comparison correct | Observations and bounded final learned comparison correct |
| Routine acknowledgments/formatting controls | No control-only observed State | No control-only observed State |

Observed/learned active entry counts by stage:

| Stage | Baseline | Candidate |
|---|---:|---:|
| 1 | 13 / 1 | 14 / 0 |
| 2 | 22 / 3 | 24 / 0 |
| 3 | 26 / 3 | 29 / 0 |
| 4 | 33 / 3 | 35 / 1 |

Entry count is not the semantic score. Some overlap remains, particularly review measurements inside
lesson answers and completed-release dates inside the candidate's October-release answer. These have
distinct purposes but do not establish optimal compression or zero redundancy. Both policies preserve
source-reported lessons without upgrading them into general causal laws. The candidate's persisted
Linden comparison explicitly limits its ordering to three observations and rejects a uniform tradeoff.
Raw proposed conclusions that were not admitted are not counted as saved knowledge.

Both policies answer the teaching question correctly from Evidence. The baseline's correct answer
therefore conceals its State omission. QA cannot substitute for a State-coverage test.

## Execution, failures and recovery

Candidate: four batches and all four questions/replays completed without a process restart:
56 physical model calls and123 embedding calls. Model calls were4 Assimilate,2 Reconcile,
6 Learning discovery,39 Learning hypothesis turns, and5 QUESTION turns. Many hypothesis turns are
Search followed by assessment; the prompt did not add a new model stage.

Baseline original:28 physical calls/60 embedding calls before stopping after checkpoint3.
Learning returned `counterexample=true` with `falsification_test=false`, which its typed contract
rejects. Its proposed measurement correction was substantively right, but its output also contained
a malformed State reference. Parsing failed before the reference-repair path could process it.
The journal marked the seed terminally failed, so an ordinary resume failed without another model
call. The original database and receipts remain intact.

A clone of completed checkpoint3 redid only the final amendment and batch:11 model/28 embedding
calls. It corrected the timing comparison and then qualified the new failed-check outcome correctly.
Baseline execution cost including the failed suffix was39 model/88 embedding calls. This was assisted
completion, not uninterrupted execution.

A separate baseline question3 failure was caught during closeout: `one handle exposes conflicting
Object context`. The runner catches QA errors and can write `completed=true` for completed batch
execution despite a failed answer. The original baseline result therefore has3/4 successful QA,
not4/4; the failed question is not rewritten as a historical success.

Root cause: State target producers omitted registered aliases, while Search exposed them for the
same frozen Object handle. In the actual packet, Alder and Flint had empty alias tuples initially,
then `k01`/`k06` in Search. The first repair fixed the direct State loader, and a read-only packet
counterfactual passed; an actual checkpoint attempt still failed because embedding discovery had an
independent producer with the same omission. That unsuccessful check used0 model/3 embedding calls
and is preserved.

The final repair aligns direct loading and embedding discovery, applies the frozen alias cutoff in
the referenced-State path, and uses consistent ordering. Discovery result caching is versionedv2;
composition and the dependency experiment's identity were updated. It does not weaken the compactor's
identity conflict check, change registration, or silently fill identities from unissued data.

On another checkpoint3 clone, the exact original Search request was replayed, real Retrieval ran,
and one new live model call produced the correct answer. Replay made no extra calls and saved State
was unchanged. Cost:1 model/3 embedding calls. This proves a controlled Search-to-answer recovery,
not an entirely fresh unassisted QUESTION trajectory. Total live experiment plus all recovery attempts:
96 physical model calls and217 embedding calls. Provider-free preflights add neither.

## Validation and proof boundary

Before live:56 focused checks, matched four-stage provider-free preflights, exact baseline bytes,
unchanged QUESTION policy, fixture/oracle separation and batch geometry checks passed.
After version-default alignment:94 boundary checks passed. After the direct-loader repair,143 shared
boundary checks passed. After completing the discovery repair,89 checks covering discovery, Object
State, runtime and public contracts passed, including frozen alias visibility and cache reuse.
The intermediate future-alias test initially violated the loader's existing frozen Object-version
precondition; it was corrected, and the discovery test now checks post-snapshot alias exclusion on
both cached and uncached reads. Lint and diff checks pass.

Both final four-stage provider-free preflights pass under final source digest
`f49b6bfcf37a3c927e7d84ce9d36902ad9cd2e5055dc2f3aea1a493cbe198591`.
The checkpoint-only live QA recovery uses those final bytes. The original full trajectories use the
earlier frozen digest. No full trajectory rerun under the final identity repair is claimed.
The additional legacy retention regression was conditional on the preservation candidate passing;
that gate failed, so another legacy run was not launched. Full company coherence remains unqualified.

## Lifecycle and evidence

Added: frozen corpus/oracle, a baseline comparator in the existing runner, focused tests and reports.
Modified: revised selection wording, version defaults/public snapshot, State identity readers,
discovery cache identity, composition and the dependency runner's version declaration.
Superseded: vague materiality paragraphs and incomplete State target identity construction.
Retired from active use: discovery-v1 cache reads/writes; versioned historical results are preserved.
Deleted: no historical migrations, failed receipts, databases or source evidence.
No schema/migration, new configuration flag, dual read/write, reviewer, or extra model stage.
The frozen prompt file is an evaluation comparator, not a production compatibility route.

Evidence is local under `artifacts/evaluation/` in this worktree:
- `knowledge-preservation-v1/`: experiment, eight checkpoint audits, identity reproduction and recovery scripts.
- `practical-company-story-v1/live-revised-20260908T160010172633Z`: uninterrupted candidate.
- `practical-company-story-v1/live-revised-baseline-20260908T160010241608Z`: failed baseline and preserved original QA.
- `practical-company-story-v1/live-meaning-checkpoint3-20260908T162513Z`: baseline final-batch continuation.
- `practical-company-story-v1/live-meaning-checkpoint3-20260908T165333Z`: incomplete loader-only recovery.
- `practical-company-story-v1/live-meaning-checkpoint3-20260908T165854Z`: successful final identity repair/Q3 recovery.

Original run manifests and failed receipts remain authoritative. A completed continuation does not
replace earlier failure evidence. The remaining cutoff omission, Learning shape-repair gap and QA
completion-label limitation are documented follow-up findings; no coverage ledger was built.
