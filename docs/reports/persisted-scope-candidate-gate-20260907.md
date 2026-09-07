# Persisted temporal-scope candidate gate — 2026-09-07

No candidate qualifies for production. Implementation of the evaluation core is complete; the
requested temporal repair and checkpoint-6 continuation are not complete. The isolated branch is
`codex/assimilation-persisted-scope`, based on `7b74beda` in
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-assimilation-persisted-scope`.

## What was implemented and tested

Frozen original physical packets18/24 from the completed checkpoint6 recovery story, with exact
source hashes and both supported old/revised policy compositions. A uses current guidance; B
replaces the shared temporal block. C changes the evaluation-only external wire to complete final
statements, deterministically deriving normal KEEP/REVISE without another model call. D replaces
the temporal block with claim-local scope guidance; E combines D with C. D/E were frozen adaptive
follow-ups after the first screen; they are not independent held-out proof.

20 physical gpt-5.6-sol medium calls completed successfully (64 maximum reserved, 44 unused).
All were proposal-only; no production State writes, new reviewer, runtime schema, migration,
embedding changes or production prompt/protocol changes were made. Four adapter tests pass and
Ruff passes. Original source log and all290 source-manifest files remain byte-identical.

## Results

These are temporal subgates, not overall semantic/persistence qualification. Each pass requires
both correcting all targeted ambiguous January claims and preserving the valid explicit January8
historical cutoff. Historical durations and distinct February outcomes remain part of the gate.

| Candidate | Packet18 old | Packet18 revised | Packet24 old | Packet24 revised |
|---|---|---|---|---|
| A — Current guidance | stale clause kept | stale clause kept | pass | stale clause kept |
| B — Saved-answer procedure | pass | cutoff lost | pass | stale clause kept |
| C — Final-statement wire | cutoff lost | stale clause kept | pass | stale clause kept |
| D — Claim-local scope guidance | pass | cutoff lost | stale clause kept | pass |
| E — D plus final-statement wire | pass | stale clause kept | cutoff lost | pass |

No row passes all four columns. B/old passes both original packets once, but has no repeated,
transfer or persisted-State proof. It is insufficient to call old B a reliable fix or to promote
it as a shared repair. Four refined candidates all fail at least one preservation/reconciliation
control. This is a recurring semantic gate failure, not a minor transport issue.

## What the failures reveal

The model sometimes treats the unchanged measurement for a historical episode as sufficient reason
to retain the entire paragraph, including its separately changing absence/knowledge clause. Source
attribution and an episode-specific label are being used as substitutes for explicit clause scope.
C proves that simply asking for the final statement first does not prevent this interpretation:
its revised-policy responses copied the ambiguous statements into the new final-answer field.

Conversely, stronger repair instructions sometimes remove AAAAAA's valid explicit January8 cutoff
along with the ambiguous clauses. That removes supported history. The deterministic C adapter cannot
distinguish a necessary semantic change from a harmful one; its ordinary Evidence validation does
not supply that missing judgment. Neither more retrieval nor an automatic text transformation is
supported as the fix by these packets, which already contain the relevant entries and Evidence.

This is evidence against promoting the tested wording/wire candidates, not a theorem that prompts
can never fix the problem. The remaining design question is how to enforce preservation and changed
scope for each material claim without inventing time boundaries or adding another reviewer.

## Proof boundaries and stop decision

12 transfer contrasts across six families were frozen before live transfer evaluation, covering
knowledge limits, explicit cutoffs, distinct incidents, corrections, delayed reports, visibility
and historical/current blockers. They were built with real Retrieval/context serialization but
fixture State. They have NOT been run live. Recurrence, persistence/replay of a selected candidate,
and checkpoint6 continuation were NOT run, because no shared candidate passed the original gate.
No candidate was selected; there is no production fix to qualify. Continuing the large story now
would knowingly bypass the authorized preservation gate. Source databases/dumps were not changed.

## Lifecycle and reproducibility

Added: original fixtures/manifests, frozen transfer cases/packets, evaluation runner/builder,
prototype adapter and four unit tests, this report and implementation records.
Modified production runtime/contracts/schema/migrations/configuration: none.
Superseded/removed production paths: none; no temporary dual runtime was introduced.
Preserved: original failed receipts, original source worktree/database/dump, all new raw model
requests/schemas/outputs and per-run hash manifests. Old and revised prompts were tested; neither
active production prompt was changed.

The unselected adapters remain evaluation-only reproducibility material, owned by this branch.
They are not imported by src/. On a future successful candidate selection, archive their exact
source with receipts and remove unselected active evaluation paths before integration closeout.
This is unfinished selection work, not a permanent compatibility policy.

Local raw receipts and detailed adjudication:
`artifacts/evaluation/persisted-scope-v1/adjudication-v2.json` and its listed run directories.
V1 is retained; v2 corrects a lexical false negative where D explicitly qualified, rather than
removed, the absence clause. No failed model receipt or frozen expectation was rewritten.

Provider-free adapter check:
`PYTHONPATH=src:. .venv/bin/pytest -q tests/scripts/test_persisted_scope_answer_adapter.py`
(using the main checkout virtualenv). Reproduction of packet calls requires explicit
`--authorize-live`; the runner enforces the remaining experiment budget from retained receipts.
Do not treat a repeated call as an immutable replay.
