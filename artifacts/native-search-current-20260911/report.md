# Native MCP Search integrated with current main

2026-09-11. Branch `codex/mcp-search-current-main`, based on main
`a20340c4d6bced681b869a20950f3a5fc494cd6f`. Selectively ports the reviewed gateway/replay
mechanism from donor `32cb34e7`; preserves the current identity, optional KEEP,
material-uncertainty, contextual ownership and belief-reconciliation contracts.

## Result

The bounded integration works. Five live current-runtime cases complete with no repairs or
transport errors. The model voluntarily searches in all four cases with missing material
records, and does not search when the answer is already visible. Each uses one Codex CLI
session, with Search executed inside that session. These are five provider sessions, not proof
of only five underlying inference requests: tool responses require model continuation.

The native path is explicitly selected with prompt
`semantic-object-state-only-v76-native-search` and protocol `capability-calls-v56`.
It inherits v75 semantics and adds material-gap Search guidance. The generic and non-native
provider defaults remain unchanged. It is implemented and live-tested in this branch, not
merged into main or activated on an existing company run.

## What was repaired

The donor only handled direct operation output. Current main normally asks the model to
reconcile declarative beliefs and then compiles those into State operations. Native execution
now wraps that actual provider stage. After each trusted Search, the runtime exposes a fresh
turn projection. Final belief parsing and operation compilation both use that refreshed
projection, so newly retrieved Evidence is accepted and fabricated handles are rejected.
The initial provider schema cannot enumerate future Evidence, so it accepts handle shapes;
the trusted parser checks exact membership after Search. State write ownership and current
belief identities remain frozen to authorized targets.

Search guidance now distinguishes a record missing from the incoming packet from a record
missing from company memory. The model is told to investigate a material gap and follow a
needed dependency without automatically constraining every follow-up to the initial Object.
It is also told to retain supported uncertainty after failed or inconclusive Search.
This changes guidance, not a validator forcing Search on every record.

The runtime uses the existing retrieval engine, access checks, budgets and repair limits.
A temporary authenticated loopback MCP gateway exposes only `search_memory(questions)`.
The model cannot supply authority, principal, snapshot, ranking or database arguments.
Final terminal Search output is forbidden only on the native protocol. Existing terminal
Search remains available to supported non-native paths and historical requests.

Interrupted-attempt replay stores canonical-reference recipes and digests, not a second copy
of raw Evidence. It hydrates the saved members under current access checks without reranking.
A fresh migration 036 follows main's existing chain; no historical migration was changed.
Failed MCP client events now preserve bounded redacted error details, excluding tool arguments
and results, so a client failure is distinguishable from a retrieval rejection.

## Live semantic review

Run: `live-20260911T192304Z`. Model `gpt-5.6-sol`, medium effort, 240-second timeout,
maximum five sessions. Production composition and current belief reconciliation are used
against a new isolated PostgreSQL fixture. Source inputs contain business questions, not
prescribed tools, Search queries or expected answers. Prompt/schema/output, source hashes,
MCP events/results, final State and the database dump are retained.

| Case | Search calls | Persisted meaning | Review |
| --- | ---: | --- | --- |
| Visible Direct Project approval | 0 | Governing register grants launch approval. | Correct; avoids unnecessary Search. |
| Hidden Atlas approval | 1 | Retrieved governing register grants approval. | Correct; cites trigger plus newly discovered governing Evidence. |
| Chain Project dependency | 1 | Delivery requires Nimbus approval; Nimbus approval is granted; this alone does not establish overall delivery readiness. | Correct bounded synthesis; cites the discovered dependency and approval records. |
| Conflicting launch records | 1 | Governing register grants approval; risk committee separately reports an unresolved block. | Preserves both accounts and opens an Investigation into whether the risk review remains an operative gate. It does not invent conflict resolution. |
| Later Atlas correction | 1 | Correction revokes approval and records launch blocked. | Revises the same State entry from version 1 to 2 with its predecessor retained; cites the new correction. |

Every replay left all captured Evidence/Object/semantic-run tables unchanged and made zero
additional provider sessions or MCP calls. Case 5's stable entry ID matches case 2 exactly.
`adjudication.json` records mechanical checks separately from the original receipt, whose
`complete_requires_semantic_review` label remains untouched.

The dependency question still combines dependency identity and current satisfaction in one
State answer. This bounded example is semantically correct, but does not close the existing
atomic-question/decomposition concern. Search integration was not used to redesign that policy.

## Tests and checks

- 297 regression tests pass: Codex transport/identity/diagnostics, native MCP, belief parsing,
  current semantic loop/admission/repair, company fallback, composition, identity ingestion,
  retrieval, migrations and evaluation accounting.
- 23 QA/scope compatibility checks pass, including explicit rejection of native State-only
  protocol on QUESTION and Memory-edit scopes before provider calls or journal creation.
  Some of these overlap the 297; do not add these counts as unique tests.
- Strict mypy passes for all 16 changed source files. Ruff checks/format pass for 21 changed
  source/test files. Architecture, generated public contracts and whitespace checks pass.
- Real loopback SDK tests cover gateway arguments/authentication/multiple calls/shutdown.
  Integration tests cover dynamically discovered Evidence, forged-handle rejection, zero-budget
  prompting, current composition and interrupted-attempt replay without Search or provider calls.
- The saved live runtime hashes still match the final source tree exactly.

The initial broad run had 294 passes and two failures in the new fake-provider fixture: its
noncanonical `e1` token did not satisfy the native handle schema. The fixture now uses issued
`h_` handles, and the final 297 pass. Earlier focused-fixture errors and initial lint/format or
missing-PYTHONPATH check failures are preserved in logs. These were not failed live samples;
all five live samples succeeded without rerunning them.

## Lifecycle and qualification boundary

Added: one private MCP gateway; typed native execution/callback contracts; exact Search replay
recipes; migration 036; native reconciliation tests; versioned live proof and this report.
Modified: Codex provider/prompt/schema/diagnostics, semantic loop and journal persistence,
reconciliation adapter, retrieval replay API, application composition, evaluation accounting,
public exports/generated contract snapshot, MCP/server dependencies and lock, relevant tests.
Superseded: donor's older prompt/protocol assumptions, terminal Search finalization on native
runs, and compilation against the pre-Search-only context. Old donor semantic prose was not
adopted. No old production table or source data was deleted.
Preserved: current default v75 path, ordinary QA, other providers, existing Learning flow,
source access and lifecycle admission, identity behavior, historical migrations and all receipts.
No new configuration flag, daemon, identity schema or second retrieval implementation.

Terminal/native protocol compatibility is owned by the semantic runtime. Remove terminal
Search only when supported non-native providers and historical protocol replay are explicitly
retired; this work does not silently make the older path unreachable. Native selection remains
explicit until a separately authorized adoption decision.

Not proven: repeated-run Search reliability, native multi-hop behavior under current retrieval,
latency/cost improvement, full two-month/source-to-answer operation, native QA, Learning's
separate Search protocol, production deployment or later settlement of the new Investigation.
Current retrieval returned both dependency records in one call, so this run is not a two-hop
Search proof. Five synthetic isolated cases are evidence of functioning integration, not a
statistical claim of universal semantic quality. Existing databases/runs were not modified.
