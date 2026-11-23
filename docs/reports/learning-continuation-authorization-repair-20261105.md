# Learning continuation and source authorization repair — 2026-11-05

## Requirement → affected paths → exact change

Healthy continuation must retain native progress without copying historical failure payloads.
Every material delivery must still freshly authorize its complete required input, including
uncited/unread source members, with original principal and snapshot binding.

- `app/learning_worker.py`: claim and internal resume reads explicitly select control fields,
  excluding `recovery_history`. Automatic ordinary checkpoints reuse the existing native journal
  and common resume implementation without appending full results to failure history. Explicit
  `resume_failed` still appends the original result; public inspection still returns all history.
  Worker locking, scoped ownership, recovery blockers, original-profile checks and admission
  before mutation remain. No historical record is deleted or rewritten by a cleanup.
- `retrieval/postgres.py`: source-page authorization resolves every distinct locator inside one
  fresh transaction after one exact snapshot validation. Historical pages check the union of
  **all original members** for current access before returning pages. Each separate material
  delivery invokes this fresh operation again. Ordinary acquisition keeps its existing owned
  transaction. No permission result is cached across requests, waits or publication.

Lifecycle: add one shared worker resume helper, explicit control-field projection and focused
work regressions; modify the existing resolver/batch, Make target and preservation mappings.
Retire worker control `SELECT *` and automatic full-result failure-history appends. Preserve
explicit failure recovery, all old journals/ledgers, published records, frozen runtimes and
historical proof. No schema, migration, configuration, model contract, limit, effort, deadline,
frontend or scheduling change. The only production files changed are the two named above.

## Executed proof

Both regression families were reproduced: automatic continuation appended an extra full result;
two distinct source pages validated the same snapshot twice. Native regressions now preserve a
preexisting large failure history exactly, exclude it from actual worker control SELECTs and
bound snapshot/current-membership checks to one per page batch.

45 selected native/SDK cases pass, covering committed continuation/restart, bounded recovery,
genuine failure retention, held-budget refusal, original sibling preservation, recursive source
membership, fault cleanup, uncited/unread withdrawal → restoration → cold replay, Notion current
entitlements, source-instance/snapshot separation and actual MCP overflow/correction. The initial
larger selection stopped at an unrelated missing historical corpus manifest in
`test_real_ingestion_five_batches_then_learning_and_pending_tail`; that failure is preserved and
was not repaired or counted as passing. Earlier completed cases were not rerun for reassurance.
Consolidation/active-path checks, scoped Ruff checks and whitespace checks pass.

Provider-forbidden retained Alpen checks use pilot OID608569204, with zero canonical writes:

| Actual affected operation | Baseline | Candidate | Control |
| --- | ---: | ---: | ---: |
| Worker claim + scoped control read, identical repeatable-read row | 3.758 s | 0.051 s | 3.081 s |
| Three material pages, repeat serial comparison | 20.449 s | 16.936 s | 19.235 s (candidate) |

Worker control fields have identical digests. The saved question is exactly
`after-2624:seed:4:0613f3ab972c`, issued digest
`571a80b4e1c28dfddc204c156d69daec6311ad83b37f87571cef4217e4fd0fad`.
All 97 distinct dependency contexts remain covered. Three-page SQL statements fall from1094 to
680–682; connections fall from452 to176–178. Actual SDK reconstruction preserves every native
producer field; only independently validated host-issued navigation fields are excluded from
that equality comparison. The parity harness initially compared before/after that augmentation;
its consumer expectation was corrected without changing product code.

Timing varies: the first serial comparison measured19.135s baseline,30.574s candidate and25.160s
old-path control, overlapping static qualification work. That failed timing receipt remains.
The repeat is bounded evidence, not proof of reliable latency under contention or all workloads.
Lower SQL counts alone are not accepted as a full-operation performance result.

Evidence: `artifacts/learning-continuation-authorization-repair-20261105/` contains before-source
custody, candidate pins, native JUnit/logs, static gate output, `worker-control-aba.json`, both
`matched-pages*.json` runs and `retained-sdk-parity.json`. No reviewer or investigation model
call was used.

## Authorized committed proof and result

The human authorized one temporary proof copy, with no model calls. Pilot OID608569204 was read
through a consistent dump into owned OID623632309. The old, repaired and old-control builds each
ran the exact retained after1280 fee/genesis workload through the production composition, actual
MCP interfaces, committed publication, save, worker handoff and independent readback. Each run
used13saved calls/9semantic actions and24writes. No provider process or outbound request occurred.

| Complete committed operation | Baseline27 | Candidate28-proof | Control27 |
| --- | ---: | ---: | ---: |
| Full measured host wall | 41.426 s | 40.557 s | 39.778 s |
| SQL statements | 2,055 | 1,658 | 2,055 |
| Transaction commits | 736 | 471 | 736 |

All runs preserve the original publication, completed first sibling, held later sibling, exact
publication basis, full Inquiry record (excluding its new operational creation time), complete
capability version/episodes/support and all51authorized primary-source bodies/metadata. Independent
provider/write-forbidden cold processes pass. Candidate cited and uncited withdrawal rejects fresh
authorization; exact restoration reauthorizes and candidate cold replay then succeeds. One fresh
frozen native SDK case also proves mistaken source handle → actionable rejection/no write → explicit
correction → publication → result completion → independent cold replay. Together with the45prior
exact-source cases, all six required source/workload-bound functional checks pass.

`make qualify-learning-host` executes the unchanged gate and **fails** only with
`candidate: complete operation is not faster than control`. Candidate meets the45s ceiling and
zero-unattributed-time rule, but is0.779s slower than control and0.869s faster than baseline.
The reduced repeated work is proved; consistent complete-operation latency improvement is not.
No benchmark was repeated to obtain a passing timing and the candidate remains unpromoted.
The original immutable implementation receipt is `proof.json`; `proof-final.json` records this
superseding result. `committed-proof/host-gate/` and `host-gate.log` preserve rerunnable evidence.

The historical fixture required restoring later derived capability/Inquiry tails **inside the
owned copy only**; the initial mismatched-fixture failures remain in its private `failures/`
directory. A cheap native lookup preflight then proved both exact old memberships. Current wire
semantics require explicit `view='restore'` at the two original `prepare_learning_question` page0
rereads (calls4/11); every other saved argument and all13calls remain pinned. No production code,
fixed workload/outcome hash, basis comparison or acceptance threshold was changed to fit the proof.

The sole proof database was retired after exact OID/owner and zero-client checks, without forcing
clients off. The final catalog proves absence, its dump is removed, and compact custody/failure/
model/tool/parity receipts remain private. Free space after retirement is28.71GB. Source/pilot,
all99ledger files and seven old apps are intact. No second company copy was created.

## Remaining gates and current run

The source fixes and functional proof are complete; performance qualification failed as above.
Full-model latency, broad semantic quality and sustained production remain unproved. The retained
replay does not complete the original Learning backlog or Assimilation→Learning→Goal/Ask proof.

Original frozen27 grant033 remains capacity-held at ACK2880:8physical/7reported/1unknown/0inflight.
Native inspection refuses its unfinished provider/publication boundary. No recovery, retry, model
switch, new grant or runtime promotion occurred. Later Alpen1255+ stays paused; original database
OID603662453 remains untouched. Copy authorization does not settle unknown usage or reopen this hold.

Current/Journey/TODO record the outcome. Existing Decisions remains applicable; no architecture,
schema, migration, runtime configuration or policy was changed during committed qualification.
Learnings records the copied-derived-namespace fixture lesson. No new deferral was agreed.
