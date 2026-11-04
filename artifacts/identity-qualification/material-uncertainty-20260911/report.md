# Partial ambiguity repair — 2026-09-11

The S005-only retry now preserves the supported meaning in company State and opens a concrete Investigation. This qualifies the previously dropped case once; it is not a fresh eleven-record pilot or full end-to-end qualification.

## Failure and change

The prior integrated v74 pilot searched and then chose no change: it treated the missing referent and policy as grounds to discard both supported claims and the unanswered question. No validator rejected a proposed State write in that case. The company owner was already issued.

The v75 State prompt (v73 general prompt) tells the model to separate supported meaning from unknown identity/scope, preserve attributed responsibilities and limits, and open an existing Investigation for material uncertainty that future Evidence can settle. Incidental ambiguity stays in Evidence. No new Object, queue, validation relaxation, persistence contract or migration is introduced by this repair.

Actual rendering tests exposed two separate prompt paths. Editing the State core alone did not reach belief reconciliation. A single exported guidance constant is now inserted in both the ordinary State core and the provider's belief-reconciliation prompt. Initial failed rendering proof is retained in initial-render-failure.log. This replaces old prompt defaults, not historical receipts or protocol versions. There is no temporary compatibility path to remove.

## Live result

Clone: fyralis_uncertainty_dbfb6e3bda89, from preserved fyralis_rook_integrated_9aab137dcbfc. Fresh semantic run material-uncertainty:S005 reuses the existing source Evidence against the eleven-record checkpoint. The previous S005 run wrote nothing. No identity model or identity mutations were involved. The rubric was saved outside the model input.

- One gpt-5.6-sol medium model call, 50.42 seconds.
- completed_with_writes; zero Search, repairs, protocol corrections or dropped operations.
- One new State entry owned by Rook Systems; existing State entries unchanged.
- One new open Investigation; backlog becomes four.
- All captured tables identical after replay, with zero extra model calls.
- Only six semantic_runs tables changed during the run; all captured Evidence and Object tables stayed identical.

Persisted State:

> Attributed report: At Rook Systems, Mei Tan reported that she can prevent future replay jobs from selecting an unresolved item, but that its backup lifecycle is not her responsibility and the actual policy must be obtained rather than inferred from the worker TTL.

Investigation:

> What unresolved item did Mei Tan mean, and what actual policy governs its backup lifecycle and selection by future replay jobs?

Resolution need:

> Company evidence must identify the item referenced as “it” and provide the authoritative policy applicable to its backup lifecycle and replay-job selection.

## Semantic assessment

The saved State preserves all three intended distinctions: Mei's stated capability, her disclaimed backup responsibility, and the need for an actual policy rather than a worker-TTL inference. It explicitly leaves the item unresolved. Neither the State nor the Investigation invents a duration, identifies the item, assigns Zoe responsibility, or claims an answer to the policy question. The company Object supplies ownership without pretending to resolve identity. Opening the Investigation persists the missing clarification rather than requiring its answer in advance.

Limitations: the generated State still combines independently changing facts under one question. The Investigation also extends wording to policy governing replay selection, whereas the source's explicit missing policy concerns backup lifecycle. This is an unanswered inquiry, not an asserted policy, but future clarification should avoid implying that Mei's stated capability is itself unproven. No later Evidence was injected to test resumption or settlement in this live retry. No Search ran, so this does not prove retrieval can discover the antecedent or policy. The comparison is a single failed baseline versus a single fresh candidate at the same retained checkpoint, not repeated paired quality measurement.

## Verification and lifecycle

143 provider-free tests passed across prompt rendering, company State/Investigation behavior, repair routing, admission, reconciliation and provider transport. Contract snapshot, architecture, Ruff, targeted mypy and diff checks also pass. No superseded v74 State/v72 general prompt references remain in current src/tests/scripts Python files. Replay also passed live. See tests.log and attempt-1 for raw requests, output, timing, outcome, before/after snapshots, provenance and database dump.

Added: shared ambiguity guidance, rendered-path assertions, scoped plan and immutable proof artifacts. Modified: both renderers, prompt defaults, public export/snapshot and matching version assertions. Superseded: v74 State/v72 general prompt defaults in this isolated checkout. Preserved: original pilot/database/receipts, schemas, migrations, validators, identity/runtime protocols and all pre-existing integration work. Removed now: no runtime subsystem; the unsuccessful core-only wiring was completed with the missing renderer inclusion. Remaining: broad semantic coverage, question decomposition under later updates, clarification discovery/settlement and broader identity/source-to-answer qualification. No broad rerun, commit, main merge or push.
