# Focused Learning: real worker, publication and QA qualification

September 9, 2026 local / September 10 UTC. Runtime: `codex/evidence-first-learning`,
base `96ffd957`, with preserved uncommitted changes frozen in `working-tree.patch`.

## Outcome

The real five-batch worker completed four investigations and published three synthesized State
entries. Normal QA retrieved and explicitly used a learned entry. Frontier, seed and QA replay
made no additional provider calls and changed no journals or effects. The original demo database
and all 198 observed State versions remain unchanged.

**The full merge gate was not met.** No investigation or QA invoked Search, so dependence on
Search-discovered material remains untested. One investigation wrongly rejected a supported
comparison for lack of an owner despite receiving the Rook Systems owner. Main remains
`96ffd957`; no merge, deployment, assimilation or automatic identity run occurred.

## What actually ran

- Restored the immutable final demo dump into `fyralis_focus_e2e_20260909a`.
- Exported the last Learning pass's scheduling, batch, seed, inquiry and checkpoint rows before
  removing that pass in the clone. Earlier Learning and complete observed State remain. No
  previously synthesized State existed. Historical semantic attempt receipts were retained.
- Rewound the clone's Learning cursor from sequence 196 to 166 and its last scheduled count to 20.
  The normal worker then claimed through observed sequence 198 and qualifying batch count 26.
  **Correction to the preparation note:** 29 attempted ingestion batches do not mean 29 qualifying
  completed batches. The worker counts 26 here, so this interval covers six newly due completed
  batches, not nine. It does not flush a short tail or override the five-batch cadence.
- Used unmodified `compose_runtime` / `BackgroundLearningWorker.run_once`, actual discovery,
  history loading, assessment, admission and State writing. The normal worker composition uses
  lexical State Search; no embedding provider was added. The model chose not to Search.
- Discovery saw 46 entries: 30 fresh visible versions and 16 carryover, with 27 registered mixed
  person/project/organization candidates. No target person, selected seed or expected conclusion
  was injected into the model request.
- A separate untouched-dump clone, `fyralis_focus_e2e_control_20260909a`, supplied the same QA
  question without the new learned entries. Both QA arms used the ordinary service and identical
  question/configuration, but separate fresh snapshots and model calls. This is one adaptive
  downstream probe, not a blind benchmark or causal ablation isolating one learned entry.

Five Learning calls took 409 seconds. Two additional QA calls brought the total to **seven physical
model calls**, all `gpt-5.6-sol` / medium, with no timeout, transport error or repair. See
`summary.json` for call durations and gate accounting.

## Semantic findings

| Investigation | Actual result | Assessment |
| --- | --- | --- |
| Harbor / Juniper Fleet acceptance transition | Published on Harbor | Acceptance followed acknowledgment while JF-9 and deletion uncertainty remained unresolved. Preserves the pilot-only scope. Useful temporal explanation, substantially recoverable from existing observed State; not a deep causal discovery. |
| Relay and Harbor customer confirmation | No candidate | The model found the comparison supported and useful but incorrectly said no company/cross-project owner was issued. Rook Systems was explicitly present. This is a model interpretation failure, not missing wiring or validator rejection. |
| Harbor and Quarry responsibility transitions | Published on Rook Systems | Distinguishes implementation/temporary coverage from enduring ownership, with explicit Harbor handback and bounded Mei/QRY-32 scope. Limits the conclusion to two transitions and rejects a company-wide rule. |
| Anchor, Cedar, Quarry and Harbor milestone limits | Published on Rook Systems | Combines four scoped completion examples and preserves adjacent exclusions. Useful descriptive synthesis, but modest novelty; no independent proof of a company policy, frequency or causal mechanism. |

The second investigation's exact request includes Rook Systems as
`obj_e3e51b6cf53051167b936aaeaaf83005`; its assessment nevertheless says:

> No issued company-wide or cross-project process owner is available.

The later two investigations use that same company owner successfully. Existing guidance says to
use a company owner only for company-scoped conclusions. A plausible ambiguity is that the model
confuses *where a bounded cross-project comparison belongs* with *whether it establishes a universal
company rule*. This is an interpretation, not proven internal model reasoning. A small next test
would clarify that distinction and repeat the exact failed packet; forcing every comparison onto
the company or adding a semantic validator is not justified by this result.

## Downstream answer and replay

Question in both arms:

> What can we conclude about project ownership from the August changes in Harbor and Quarry, and
> what remains uncertain?

The candidate QA context contained all three new entries. Its answer explicitly declared
`olstev_10844af6b7ccc8229cea75bd24a12019` in `state_entry_version_ids` and used the learned ownership
comparison, including its two-case limitation. This is receipt-backed use, not an inference from
merely similar answer text. Source Evidence citations were released successfully.

The control also answered correctly from observed State. It retained the August 26 handback date,
Noah's product ownership and more Quarry responsibility detail. The candidate was more synthetic
but omitted those details. **One pair does not establish an answer-quality improvement.**

The candidate rendered **41 Evidence citations** versus nine in the control. The learned ownership
entry's persisted support closure contains 41 Evidence IDs, and the current QA prompt requires
every supporting handle for a declared State entry. This is a citation-cost/presentation limitation
of the existing support contract, not proof that 41 independent observations establish the claim.
No citation policy was changed during this test.

All four seeds and their frontier were replayed through the actual public Learning methods;
the next worker check correctly returned `not_due`. Full relevant journal/effect digests remained
unchanged. Both QA answers replayed identically with no calls or journal changes.

## Remaining proof boundary and lifecycle

Publication, mixed-subject discovery, answer use and replay pass this bounded live test.
Search contributed zero calls/results, and all conclusions came from automatically preloaded
history. This therefore does **not** qualify full source-to-recovery operation or prove that
Learning discovers missing comparisons outside its initial context. The company-owner error also
prevents a clean semantic success claim. No forced Search, patched model answer or rerun tuned to
these outputs was used to turn an untested/failed gate green.

Added: isolated evaluation harnesses, two database clones, immutable request/response receipts,
source fingerprints, replay evidence and this report. Modified: only clone Learning checkpoint and
last-pass rows during preparation, then normal runtime publication/journaling in the clones.
Runtime paths, contracts, schemas, migrations, configuration and existing tests: no changes this
turn. Superseded/retired/deleted runtime: none. No compatibility flag or dual path was introduced.
All earlier dirty code, original demo records, dumps and failed receipts remain preserved.

Journey and learnings were updated for the result and reusable ownership distinction. Decisions
needed no new architectural decision; TODO needed no new agreed deferral. The existing merge
condition remains unmet rather than silently waived. No fresh component tests were necessary for
an evaluation-only change; executable live and replay assertions are recorded above.

Key receipts: `worker-result.json`, `published-state.json`, `learning-replay.json`,
`call-003-test_learning_hypothesis-{request,result}.json`, `call-006-deliberate-result.json`,
`qa-answer.json`, `qa-replay.json`, `baseline/qa-answer.json`, and `summary.json`.
