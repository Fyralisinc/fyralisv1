# Dependency lifecycle follow-through — 2026-09-07

The earlier status understated completed work: the original six varied cases had passed State and
QA, and the company story showed cross-owner propagation. It also left a concrete gap: downstream
chains beyond the directly referenced owner had not been exercised. The user's earlier authority
included this validation; requesting it again was unnecessary.

## Expanded frozen experiment

Fixture: `benchmarks/dependency_lifecycle_v2/cases.json`. Six new three-stage lifecycles, with frozen
expectations separate from provider inputs. Actual live Assimilation, PostgreSQL State writes,
OpenAI State embeddings and QA; Search allowance3. Known Objects are registered/bound by the assay.
This is dependency-component integration, not width20 ingestion, connector discovery or Learning.

Run: `artifacts/evaluation/dependency-lifecycle-v2/live-20260907T191549Z`.
All18 State stages completed operationally and all6 answers were correct. Semantic inspection of
persisted State passes5/6 whole lifecycles (16/18 intermediate stages). Separate adjudication:
`artifacts/evaluation/dependency-lifecycle-v2/adjudication-v1.json`. This is agent inspection against
frozen expected semantics, not a blinded independent judge or changed mechanical outcome.

| Lifecycle | Saved State result |
| --- | --- |
| Three-hop schedule, then reversal | Failed both changes: first hop updates, second/third remain stale |
| Shared upstream schedule, then independent exception | Both downstream dates update; fixed filing preserved; retired offset removed |
| Approval granted, then revoked | Release unblocks, then re-blocks; completed training and other approval preserved |
| Threshold raised, then measurement corrected | Eligibility withdrawn then restored; historical trial outcome preserved |
| Dependency substituted, then old provider recovers | Selected provider stays substituted; remaining old-provider consumer unblocks |
| Scoped exception, then global rule increases | Default consumer blocks; explicit exception survives; unrelated audit preserved |

26 semantic calls,38 actual embedding calls; all stage/answer replays call-free. Runtime remained
unchanged during the experiment; all214 manifest hashes verified. Database dump and all intermediate
checkpoints retained; disposable database removed by the runner.

## Concrete root cause and repair

The source chain is Launch -> Review -> Freeze -> Export. Launch moves October20 ->30 ->25.
Expected downstream final dates: Review23, Freeze20, Export19. Original persisted State updates
Review but leaves Freeze15 and Export14. The model's final QA correctly calculates20 and19 from
the rules. Thus answer correctness conceals stale saved company knowledge.

Requests2/3 contain both stale entries. Embeddings found them, but their write_scope is
visible_support_only. runtime.py calls load_referenced_active only once with directly touched
Objects; only Review becomes affected_existing. The model is prohibited from repairing the rest.

Runtime now iterates the same access-checked loader through reached owners until no new owner
remains. Later entries on visited owners are merged; owner expansion occurs once, terminating cycles.
Only direct roots retain ADD authority. Indirect candidates remain existing-entry operations subject
to trigger, Evidence, language, snapshot and atomic State admission. Grounded relationships
select potentially affected entries; they do not prove causation or require blindly revising them.

The first checkpoint rerun proposed the correct four dates but admission independently still
required one-hop trigger overlap. It rejected Freeze/Export, and the repair correctly abstained
instead of preserving stale KEEP results. That failed two-call/two-embedding run is retained under
`checkpoint-repair/live-20260907T193259Z`. No State was written.

Admission now re-derives reachability from the frozen issued observed entries. Indirect operations
need an actual path from a trigger Object; the target owner's self-reference does not authorize
unrelated siblings. Ordinary current-trigger citation and exact basis bindings remain mandatory.
The negative test injects a downstream writable candidate while removing its intermediate State:
admission rejects it and the entire attempted write remains absent. Candidate scope alone is
insufficient authority. State SUPPORT still requires its original direct corroborating basis.

A regression exposed a second omission: relevance routing can drop reached entries without an
embedding match. Affected/close-only entries are now hard-required detailed context. No new reviewer,
graph table, similarity permission cutoff, State schema, migration, prompt or provider retry.

## Validation and limitations

The initial102 focused tests passed before admission was extended. The final gate passes132
existing runtime/admission tests plus3 new database-backed path/write controls: real PostgreSQL three-hop/cycle/late-entry reachability, unrelated entry
sharing the same source excluded, runtime loop/admission/replay, dependent repair, physical Evidence
packet and State routing. Ruff and mypy pass on the changed runtime. Initial failing regression
outputs are retained locally. A broader Object-State file additionally contains two pre-existing
obsolete assertions that max_objects=13 must be rejected; the current limit is128. This task leaves
that unrelated file unchanged and does not claim the full repository suite is green.

The checkpoint-only live repair result is recorded below after completion. Original failed State
and receipts remain immutable. The previously reported January absence-clause ambiguity is a
separate unresolved semantic issue; candidate propagation alone does not establish its resolution.

## Lifecycle

Added: frozen v2 fixture, cycle/multi-hop database regressions, adjudication and this report.
Modified: runtime selection/routing, admission's grounded-path check and the evaluation runner's
explicit fixture/checkpoint
options. Superseded: one-hop candidate issuance and soft relevance routing of affected entries.
Removed: old one-shot runtime block and one-hop-only revision/closure admission; no historical artifacts deleted. Preserved: loader API, access
and write admission, defaults for original fixtures, old48/60 experiment caps, all prompts, State
contracts, migrations and failed receipts. No temporary dual path/feature flag or cleanup deferral.
Journey, DEC297, learnings and a dated TODO progress entry record the outcome. The broader
coherence item is not falsely closed.

## Checkpoint repair result

Passed final runtime checkpoint continuation:
`artifacts/evaluation/dependency-lifecycle-v2/checkpoint-repair2/live-20260907T194251Z`.
It restores the exact original initial dump (SHA-256
`d8f921817b05dd717a76e45ca90aba9948cbd7eac22303a217a088f8b792fb8e`) into a fresh disposable database.
The initial formation is inherited, not regenerated. Both new changes now save all four correct
current dates, preserve the operative offset rules and pass QA:

- October30 launch -> Review28, Freeze25, Export24.
- October25 launch -> Review23, Freeze20, Export19.

Three physical semantic calls, six actual embedding calls, zero repairs, and call-free stage/answer
replay. Final runtime digest: `ffc018d9cf0fddcc37437c55d22ac78df5dbd0c4ab342180edaf083eefe514da`.
Across the original expanded suite, failed checkpoint probe and final checkpoint repair:31 semantic
and46 embedding calls. Preflights make no provider calls; resumed preflight uses exact retained
vectors, not fabricated embeddings. All failed artifacts and original expectations remain intact.
The first resumed preflight lacked vectors and failed before a model call; its separate receipt is
preserved, then the harness was equipped with exact retained-vector replay.

The final result combines five successful original lifecycles and one successfully repaired
checkpoint lifecycle. It is not mislabeled as a fresh six-case pass on the final runtime. The
three-hop propagation defect now has actual saved-State proof in both change directions; arbitrary
large-company reachability and the distinct historical absence-clause issue are not established
by this test. No source-policy, access or identity guard was bypassed to obtain the result.
