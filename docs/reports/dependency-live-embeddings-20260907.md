# Live dependency coherence with embeddings — 2026-09-07

**Investigation correction, 2026-09-07:** the failure localization below confused internal runtime
context with physical model input. Assimilation did not receive the original policy: a scope-based
Evidence allowlist filtered it out. QA did receive both sources. The 5/6 score and receipts stand;
the causal analysis is superseded by `dependency-root-cause-investigation-20260907.md`. The original
account below is retained as investigation history.

The user's prior approval included this live test. Stopping after provider-free work was an incorrect
interpretation; the clarification was acted on without asking for another approval.

**Result: 5/6 cases pass saved-State and answer semantics.** All six completed operationally:
12 live Assimilation steps committed, six questions answered, and exact outcome replays made no
additional semantic or embedding calls. Runtime `2c8d2611` was unchanged during the experiment.
Revised State-only prompt56/protocol38; `gpt-5.6-sol` medium; actual OpenAI
`text-embedding-3-small`, 512 dimensions. **19 semantic calls and 25 embedding calls** consumed,
below frozen caps48/60. No semantic repair was invoked; this is a test of initial live dependency
reasoning, not fresh evidence about repair effectiveness. No retries or hidden reruns occurred.

| Case | Saved State | Answer | Observed consequence |
|---|---|---|---|
| Relative deadline | Pass | Pass | Launch Oct20; Review Oct18; seven-year archive retention unchanged |
| Conditional blocker | Pass | Pass | Completing Security clears the blocker; eligibility does not become a claim that shipping occurred |
| Partial unblocking | Pass | Pass | Completing Access leaves Backup pending and Migration blocked |
| Delegated responsibility | **Fail** | **Fail** | Old owner removed, but new checklist responsibility incorrectly unresolved |
| Dependency substitution | Pass | Pass | Harbor moves to ready Vega; Billing stays blocked on Lyra; Lyra itself stays blocked |
| Fixed date control | Pass | Pass | Launch Oct20 and Support Oct19; fixed regulatory deadline remains Oct8 |

The original model inputs contain only the source records/questions and runtime context, not the
frozen expected results. State was formed by live Assimilation rather than directly scripted into
storage. Source Object bindings were pre-resolved; these are six small isolated lifecycle cases,
not connector ingestion, automatic identity discovery, 20-signal batching, Learning, a whole-company
story, a prompt comparison, or evidence that embeddings caused the improvement. One QA used Search;
all Assimilation steps completed without explicit Search. State embedding discovery ran normally.
Questions exercised raw SemanticLoop QA, not the QuestionAnsweringService release wrapper.

## Failure localization

Original policy: whichever team owns Birch Service is responsible for Release Checklist. Team North
initially owns the service. The new authoritative signal transfers service ownership to Team South.
Expected consequence: Team South also becomes responsible for the checklist.

1. Formation stored the current result under Team North: it owns the service and is responsible for
   the checklist because it owns the service. It did not preserve the general owner-to-responsibility
   rule as its own explicit State statement. This is a representation weakness, not proof that the
   source became inaccessible.
2. On the change, the model **received the complete original policy and the new transfer signal**.
   It revised ownership correctly but wrote that the ownership decision did not establish whether
   Team South had checklist responsibility. The checklist revision used EXTEND, retaining the old
   supporting policy. Thus neither missing retrieval, discarded predecessor support, nor repair
   explains this failure: the first semantic proposal failed to apply the visible general rule.
3. Ordinary admission accepted the proposal. There was no repair call to improve or degrade it.
4. QA repeated the saved uncertainty. It did not independently recover the entailed responsibility.

Evidence: model calls11 (formation),12 (change),13 (question). The change request contains both
sources; its first accepted response and persisted State agree on the incorrect uncertainty. This
localizes the defect to semantic interpretation/representation. It does not establish which prompt
instruction or model tendency caused that interpretation; that requires a separate controlled probe.

## Receipts and lifecycle

Frozen run: `artifacts/evaluation/dependency-live-embeddings-v1/live-20260907T045938Z/`.
All physical prompts/schemas/responses, State/answer results, embedding inputs/vectors, per-State-step
database dumps and final dump are preserved. Its manifest verifies and runtime digest remained
`d3c7c7c04161781a114543ce387223a7308bc62b8b2af2373311979686d72715` throughout.
Separate semantic adjudication:
`artifacts/evaluation/dependency-live-embeddings-v1/adjudication-20260907T045938Z.json`.
The operational receipt's `preflight_passed: false` denotes live mode; it is not the semantic score.
The earlier preflight receipt separately passed all18 request/schema paths with zero calls.

Preflight caught a runner configuration outside the existing repair bound and an invalid fixture
binding to a team absent from that source. Both were corrected before live calls. Failed preflight
artifacts remain preserved. The live experiment had no runtime or harness blocker.

Added evaluation runner and frozen six-case fixture; changed only evaluation/learning records.
No runtime, prompt, migration, schema, registry or production configuration changed in this turn.
The newly created database `fyralis_dependency_live_c80696240920` was removed after saving its dump;
original databases and earlier receipts remain intact. No new temporary runtime path was introduced.
The next evidenced issue is applying a retained conditional responsibility rule after its antecedent
changes—not retrieving more evidence for this particular failure.
