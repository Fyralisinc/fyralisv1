# Why the consolidation omitted existing optimizations

2026-10-26. Read-only follow-up to the
[staging latency investigation](alpen-staging-latency-investigation-20261026.md).

Yes, the optimizations and their current-contract regression checks should have been preserved.
The omission came from an explicit agent source-selection command, followed by inadequate
preservation verification. Git did not independently decide to remove the optimizations. There
were two distinct mistakes: the October 23 integration selected whole runtime/test trees, and
this chat's October 24 consolidation accepted that inherited tree as the already combined baseline.

## The exact action that caused the loss

In “Shape the ultimate company harness,” the agent first preserved the dirty working source in
`b28a5203`, based on September 19 HEAD `78e10454`, and three qualification scripts in `9a4a2a04`.
Preserving that working source was appropriate; it contained substantial later Ask, Learning,
Goals and frontend work which an ordinary merge must not overwrite blindly.

The merge with `main` then produced extensive overlap. The public progress message at
`2026-10-23T08:35:24.857Z` says the consolidated checkout has newer Ask, Learning and retrieval
code and that overlaps will be resolved in favor of the preserved versions. The integration report
also compares prompt versions and labels incoming standalone helpers superseded. Those are actual
recorded source-selection reasons; this investigation does not infer the agent's private reasoning.

The ensuing tool command does more than resolve conflicted hunks. It explicitly restores entire
directories from the pre-merge HEAD:

```text
git restore --source=HEAD --staged --worktree -- src tests scripts migrations architecture pyproject.toml uv.lock web fyralis_evaluation
```

The command is preserved as an exact subprocess argument list in the transcript. Its first attempt
fails on unmerged `tests/providers/test_state_review_link_selection.py`. The next command removes
that path and repeats the broad restore, checks out remaining conflicts with `--ours`, then commits
`82b139f6`. The successful output at `08:35:45.831Z` includes that merge SHA. The failure did not
prompt a narrower per-change integration; the directory-wide source choice was retained.

This restore discards incoming changes across those paths, **including cleanly merged independent
changes**, rather than deciding separately whether prepared-context reuse, owner discovery and
their tests remain necessary. The exact commit tree confirms the result: compared with the
selected first parent, the merge changes 111 paths—81 documentation paths, 29 artifact paths and
the Makefile—and changes **zero `src`, `tests`, `scripts` or migration paths**.

The incoming second parent contains the prepared-context and owner-discovery implementations.
Their loss is therefore explained by a concrete command and its matching tree, not merely by
observing missing function names afterward. See
[selected original messages/tool records](../../artifacts/consolidation-loss-investigation-20261026/transcript-evidence.json)
and [exact Git/static checks](../../artifacts/consolidation-loss-investigation-20261026/merge-and-gates.json).

## Why calling the selected tree “newer” was insufficient

The preserved checkout had newer product features. That did not imply every overlapping backend
implementation subsumed every independent fix in `main`. A branch or dirty snapshot has no single
useful age for all its behavior. Prompt version numbers likewise do not order independent changes
to graph traversal, transaction preparation or SQL workload.

A source choice was necessary. The error was applying one choice across whole subsystems without
a feature/guarantee inventory and current evidence for each purported replacement. For example,
the source report explicitly records the manual port of main's greater-than-eight Object fix;
it does not account for why prepared-context reuse or owner-only discovery were obsolete or how
the selected path preserved their guarantees. The measured current path still rebuilds context
and hydrates partial State during traversal.

The earlier optimization did not need to be merged unchanged. Its transaction/request-bound
reuse, authority invalidation, scope completeness and rollback behavior needed to be preserved
or consciously replaced with equivalent proof. Retaining its Git history and reports fulfilled
historical custody, but did not integrate that behavior.

## Why later merges and checks did not recover it

The merge makes incoming `main` commit `18f3b0ec` an ancestor. Its merge-base with current HEAD is
still exactly `18f3b0ec`. Git therefore treats those incoming commits as already integrated; a
later ordinary merge of the same history will not independently replay the discarded changes.
An ancestry check can succeed while the implementation is absent. Later work has to inspect and
port the actual missing behavior. This is why preserving ancestry without behavior verification
makes the omission persist.

The tests were selected from the same retained snapshot. Eight named targeted checks from the
incoming parent did not survive, including one-preparation/publication, exact fresh-versus-reused
context, Goal/Search/document interleavings, transaction-failure cache safety and bounded graph
hydration. The previous investigation records exact source spans and current absence in
[optimization-proof-preservation.json](../../artifacts/alpen-staging-latency-investigation-20261026/optimization-proof-preservation.json).
Deleting a check also removes what ordinary test discovery would have tested. Passing the
remaining tests cannot establish preservation of the omitted requirement.

There is an additional concrete inconsistency: the merge keeps the incoming Makefile's
`test-assimilation-gate`, but its two selected suites refer to **50 distinct test paths, 23 of which
are absent** in the merge, current HEAD and current working tree. All 50 exist in the incoming
main parent. Examples of omitted paths include
`test_incremental_tool_context.py`, `test_shared_goal_preparation.py` and
`test_alpen_recovery_timing.py`. This is a static path check, not an attempted test run. The gate
cannot execute as declared against those missing paths. The incoming verification recipe survived
while much of its executable coverage did not.

The root `test-current` target discovers the tests present in the current tree. That does not
reconstruct omitted upstream checks. The documented first integration gates focus on the new
tools, capability and Ask boundaries. Those results remain evidence for their actual scope;
they do not establish that independently developed baseline guarantees were retained.

## This chat's October 24 miss

The user then explicitly asked this chat to consolidate everything on
`codex/alpen-harness-live-loop-20261024`, including current inquiries, while preserving work,
data and pauses. The request is recorded at `2026-10-24T22:19:11.915Z`.

This chat compared the target with the shared checkout, inspected recent feature/checkpoint
reports and ancestry, and concluded that most work was already together. Its progress message
at `22:20:05.234Z` identifies current inquiries as the remaining gap and says the harness,
capability and Ask work is already present. The ensuing plan points to matching 494 backend and
63 frontend source files. It ports the inquiry view and later carries over six missing recent
Ask/UX test files and their documents.

These checks compare **two snapshots which already share the regression**. Equality between them
cannot detect an earlier optimization missing from both. The later verification proves the
inquiry/Request/Work loop, access boundaries, saved readback and preservation of the selected
source/data. It does not compare the main parent's independent guarantees with the selected
baseline or account for omitted performance tests. The report explicitly leaves performance
unqualified. That limit was truthful, but it does not excuse assuming all earlier implemented
optimizations had been consolidated.

The October 24 source-selection failure is therefore distinct from introducing another directory
overwrite: this chat **accepted the inherited baseline without checking its preservation claim**.
The broad “consolidated” completion statement was stronger than the demonstrated inventory.

## What was actually missing from the engineering process

1. **An acceptance inventory for incoming independent changes.** Each relevant feature/fix needs
   a retained implementation, a proven current replacement, or an explicit retirement reason.
   “Newer checkout” cannot resolve the whole inventory.
2. **A check for lost coverage and broken verification entrypoints.** Compare important prior
   assertions and required test paths with the combined tree. Test counts, compilation and contract
   snapshots do not establish this. Renaming a test is legitimate only when its required assertion
   survives in an identified replacement.
3. **Verification against the right reference.** Compare with the actual upstream behavior that
   could be lost, rather than only matching the newly selected shared and isolated snapshots.
4. **An integrated computational guarantee.** The native stage now performs multiple preparations
   and rehearsal inside the author deadline. Preserved context-equivalence/count assertions and
   accumulated-data whole-stage timing are necessary in addition to small successful app flows.

These are specific omissions in the consolidation and its closeout, not a demand to run every
unrelated suite. The changed source-selection boundary determines which preservation checks are
needed. Historical checkout and ledger safety must remain, but are separate from behavior retention.

## Scope, evidence and remaining work

Executed: read original user-visible messages and tool inputs/outputs, compare exact merge parents
and current trees, verify the current merge-base, check all declared assimilation-gate paths and
review original integration/consolidation plans/reports. No model reasoning records are used.
The observations also find 31 source/test paths from the incoming parent absent after the merge;
that is an inventory for review, **not 31 independently proven lost features**. Two helper modules
were explicitly classified superseded, and other behaviors may have different current equivalents.
The confirmed performance losses have additional active-source and current-data profile evidence.

The smallest corresponding repair would port the existing guarded preparation and owner-discovery
behavior through today's authority/recovery contracts, restore their substantive assertions,
repair the affected gate's current test mapping and prove exact fresh/reused outcomes plus complete
stage/publication/replay at Alpen scale. A preservation inventory should precede any claim that all
other incoming behavior has an equivalent current implementation. Blindly reversing the merge or
restoring all old files would endanger newer work and is not justified by this diagnosis.

Added: this report/plan, compact transcript evidence and a read-only Git/static inspection script.
Modified: current/journey/learning records. No runtime code, application test, schema, migration,
configuration, frontend, index/ref, data, budget or pause change. No old receipt/report is rewritten,
no database is contacted or copied, no model/company API is called and Alpen remains stopped.
Decisions/TODO need no update: no runtime design is adopted and no new postponement is agreed.

Requirement → affected paths → proof → remaining gaps: consolidate independent existing behavior
without losing its protections → directory-level merge selection, inherited baseline assessment,
ancestry/snapshot comparisons, test discovery and declared gate paths → actual original command
and outcome, exact parent/merge comparisons, later public claims/checks and missing-path census →
no runtime fix, no whole incoming-feature equivalence audit, no repaired full-stage or live
qualification is claimed by this analysis.
