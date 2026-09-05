# Recorded-run visual demo — 2026-09-02

## Delivered scope

Local interactive playback of `live-20260902T212315Z`: 200 synthetic signals in ten true
width-20 batches. Branch `codex/recorded-run-demo`, based on runtime snapshot
`5d4d24c26bed374db4aa3ee89c90409ecf590e51`, in the separate worktree
`/Users/rachinkalakheti/Documents/ChatGPT/fyralis-recorded-run-demo`.

Run `python3 -m demo.server` there and open `http://127.0.0.1:8765/`.
The original artifact folder is resolved from `demo/recording.json`; `--run-dir` supports
relocation of the same pinned bundle. No provider calls, database connections, installations,
deployment, new ingestion or new 200-signal test occurred.

## What is interactive

- Play/pause, speed selection, reset, previous/next and direct batch selection.
- Searchable Objects and signals, State-only and selected-Object filters.
- Current-at-checkpoint State, exact before/after entry history and clickable source records.
- Explicit Evidence-only view of the documented Vendor coverage gap.
- Keyboard controls, native dialog, responsive desktop and stacked narrow-screen layout.
- Read-only recording metadata, source digests and a separately labelled full-run review.

Source Evidence is displayed verbatim through text nodes. No simulated reasoning, generated
summaries, fabricated State, inferred percentages, or pretend-live controls are used.

## Core proof

The reader verifies the logical receipt digest and manifest-pinned SHA-256s before projection.
It uses persisted `object_local_state_effects.active_entry_version_ids`, entry version rows,
and completed workflow membership. It does not use raw model proposals as write authority.

| Checkpoint | Signals | Active State entries | Cumulative original model calls |
| --- | ---: | ---: | ---: |
| Start | 0 | 0 | 0 |
| Batch 1 | 20 | 16 | 1 |
| Batch 2 | 40 | 24 | 2 |
| Batch 3 | 60 | 24 | 4 |
| Batch 10 | 200 | 24 | 11 |

All 32 historical entry statements equal their persisted rows. Later batches retain the active
set without manufacturing writes. The 267 Objects mentioned in the 200 signals are searchable;
the initial State-only filter shows the eight Objects with retained State. Original Evidence
remains accessible for Objects without State. This is not a recall-quality score.

## Validation

- 22 focused Python tests pass in approximately 4.4 seconds, with no skipped actual-recording
  tests on this machine. They cover checkpoint reconstruction, future-reference rejection,
  no-change carry-forward, closure-history handling, physical-call/batch separation, exact
  source text, original hashes/counts, bad-digest rejection, HTTP allowlisting, no-write API,
  and cross-origin/Host rejection. Synthetic closure tests do not imply the recorded run closed State.
- Five JavaScript view tests pass: rewind, active replacement, Evidence-only discovery,
  scoped case-insensitive signal filtering and recursive stored basis references.
- Scoped Ruff, format, mypy and JavaScript syntax checks pass. No full repository suite.
- Browser walkthrough: select DB260B status; next batch shows approval plus separate duration;
  open signal 25; rewind removes the future source and answer; inspect Vendor Evidence-only gap;
  filter the Vendor's eight records to DB260B; reset shows no State or future counts; playback
  advances then pauses; final batch retains 24 entries and disables Next; details modal opens/closes.
- Desktop visual inspection and a 390×844 responsive check; document width equals viewport
  width (390), with no horizontal overflow. Browser error/warning log was empty.

Early local implementation corrections: resolve a reused Python loop variable's type, avoid
nested interactive State-card controls, and reset the explorer footer at the empty checkpoint.
No semantic system repair or source artifact edit was made.

## Isolation and lifecycle

Added `demo/` source/tests/launch notes, this report and the scoped plan. Updated branch-local
journey, decision, TODO and reusable lesson records. No original repository source, tests,
public API snapshot, dependency lockfile, schema, migration, runtime setting or prompt changed.
No replacement or compatibility architecture was introduced; nothing was retired or deleted.

Original checkout remains on `codex/automatic-scientific-learning-live-run`. Before and after
implementation, its complete status-list SHA-256 was
`f98d7c1411374c7ae8640b94cd745e8a6a6b9e4df408430b66eb93d0344b2248`, and its tracked binary-diff
SHA-256 was `492ae43f878d043dd9f489d95a84a909adce841147e8d63b48eae8b55a2a47e7`.
Artifact pins are in `demo/recording.json`; unchanged bytes were verified by the actual-recording
test. The original databases and failed/successful receipts are preserved. No merge or push.

## Limitations intentionally preserved

This is a local synthetic recording, not a live company integration. Semantic State coverage
remains unqualified, including the eight omitted Vendor-operation relations. Questions, Learning,
public hosting, auth and fresh ingestion are outside this pass. No implication that an absent State
entry proves a fact false. All checkpoint data is delivered to the local browser; filtering is
for navigation, not a confidentiality boundary. Do not expose the local server publicly.
