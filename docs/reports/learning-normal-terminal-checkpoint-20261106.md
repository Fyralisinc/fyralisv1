# Learning normal-terminal custody repair

The host could validate a normal standalone model return after authorized reads, yet leave
issued questions inflight without a result or checkpoint. Accepted-question and deadline paths
already checkpointed; an early `{}` return reached the unacknowledged-question error. The model's
reason for ending early remains unknown. This repair closes the host handoff gap without
fabricating research completion or suppressing an actual callback failure.

## Requirement, affected paths and change

`CodexCliProvider.run_learning_pass_with_tools` now checkpoints an otherwise clean normal
standalone terminal when an unfinished selected question has an issued context. It uses the
existing native checkpoint callback with `contact_ended`. The existing scientific-loop reason
classifier maps that custody to ordinary `question_yield`; the native journal, worker, current
authorization, profile, correction and publication fences remain the owners of continuation.

A local callback-failure latch rethrows the original exception and excludes this fallback.
Malformed terminals, no-context discovery, unified Goal work, permission denials and ambiguous
effects retain their existing controls. There are two production-file changes, with no schema,
migration, new service, permission cache, policy, model, effort, deadline or allowance change.
No old contract or recovery service is left active alongside a replacement. Existing valid
accepted-question and deadline branches remain. Frozen runtimes and original failures are kept.

## Executed proof

- Frozen30 reproduces the two early-terminal failures at the original unacknowledged guard.
- Final `make test-learning-audit` passes 374 checks, including actual PostgreSQL/MCP worker
  continuation, restart, withdrawn-evidence denial before dispatch, restoration, mistaken
  reference feedback and correction, completion and provider-forbidden replay. The unchanged
  consolidation inventory retains all 100 prior guarantees and substantive assertions.
- The first full audit exposed a genuine `before_ack` callback-interruption regression in the
  initial candidate. Its original test remains intact. The failure latch fixes that regression;
  the final full audit and fresh frozen checks include the original interruption witness.
- Final immutable `runtime-31-r1` passes 16 fresh native checks. Its manifest SHA256 is
  `5714b7d9482287988af320026b1023e2d383a367f10e123c622b34dbb95d350d`:
  2,091 files, 357 production Python pins, exactly two production differences from30.
  `verify_gate31.py` checks the original gates, final closure and source-bound evidence before
  grant/provider creation. Initial cache/metadata packaging failures remain in versioned receipts;
  the final closure excludes test cache files and was not mutated by qualification.
- Exact035 read-only inspection freshly authorizes completed and pending contexts and verifies
  the normal exit, all callback results, absent process group, settled usage and lack of pending
  accepted effects. The repaired native checkpoint/finish writers then record `contact_ended`
  and pause only Q3/Q4. Job, history, batch, seeds, contexts, attempts, runs and publications stay
  exact during reconciliation; no model or direct status/cursor SQL is used.
- Actual configured-entry smoke passes with server-enforced read-only connections, zero models
  and zero grants. Fresh036 then archives the exact original035 failure once and replays the
  pause with zero calls. The original 130-entry history prefix, completed Q1/Q2, committed
  publication `748b4d52e3aa37a3c0a3c4da`, profile/snapshot and all 105 old ledger files stay exact.
  The single controller starts pending research with a new exclusive allowance.

Local source evidence: [audit and regressions](../../artifacts/learning-normal-terminal-checkpoint-20261106/).
Private operational evidence is under qualification root
`alpen-assimilation-learning-flow-20261102-01/promotion-31`: `normal035-dry.json`,
`normal035-applied.json`, `entry-smoke.json`, `native-recovery-proof.json` and frozen native logs.
The source-bound gate and runner retain their exact hashes; startup admission is historical once
dispatch begins. Actual PID, usage and native outcomes determine current state.

## Current scope and remaining proof

Runtime31-r1 is promoted and single fresh036 continues the original job through frozen10393.
Its 64-call/50M-input-token/200MB ceiling and original sol/high/240s/frontier64/passcap1 profile
remain unchanged. Old035 stays retired with 31 known calls; old033 unknown usage remains held.
Later Alpen1255+ stays paused, Work and global automation stay off, and no reviewer or new
company copy was used. No speedup claim is made.

Same-data checkpoint custody and initial native recovery are proven. Live completion of the
pending pass, independent completed-pass replay, the full old10393 backlog, actual fresh ten-unit
claim/111-version Learning through10504, and relevant Goal/Next/product Ask/source/cold proof
remain open at this report's initial issuance. Those gates must be completed from current native
state; neither test counts nor a successful handoff establish sustained production reliability.

## Verified retained live recovery update

All four after3264 questions and the native pass are now complete; worker ACK3328. Four resumed
contacts settled known usage with zero unknown/inflight at that boundary, then the same worker
started new after3328 research. The original Q1/Q2 outcomes, publication row MD5, profile/snapshot,
130-entry history prefix and all 105 old ledger files are exact; the original035 failure appears
once. Independent cold replay passes 433 SQL statements with one native journal lock and no
writes or model calls; completed pass/seed/context/publication shapes stay unchanged. Private
`promotion-31/live-forward3328.json` and `completed3264-cold.json` bind this executed proof.

This closes the exact retained failed-pass recovery and replay gate. The full old10393 backlog,
fresh ten-unit/111-version10504 Learning and Goal/Ask proof continue under the existing heartbeat.
Fresh-cohort-v31 and pilot-app-v31 check-only preparation passes without composition, claims,
grants or models. Their actual durable completion/launch gates remain open. A repeat live early
normal termination has not been required or claimed; the branch is covered by native tests and
the original ended035 contact's verified reconciliation. Sustained lower failure incidence and
the model's reason for its original early return remain unproved.
