# Learning deadline and accounting handoff — paused repair

## Requirement and cause

A saved Learning result, a completed provider turn, and settled call accounting are distinct
states. The existing native journal owns research progress; the CLI transport owns process
termination and reported usage; `ConversationBudget` alone owns allowance admission.

Retained grant030/call0002 started submission at about222.77s of240s and received native
acceptance at227.2s. The receipt carried no immediate closing instruction or remaining-question
checkpoint. No terminal usage arrived before the physical deadline. Native progress survived,
but the invocation correctly became unknown/held. The earlier one-question repair moved
checkpointing to a later tool/final response and still allowed ordinary deadline checkpoints to
abort the transport immediately. It did not close the complete handoff.

## Affected paths and exact change

The only production method changed is
`CodexCliProvider.run_learning_pass_with_tools` in `src/fyralis/providers/codex_cli.py`.

1. Standalone native work uses90% of the existing contact deadline; the remaining10% is for
   the empty terminal response and provider usage. At240s this is216s plus24s. The aggregate
   clock starts before setup, callbacks consume it, and the hard deadline stays240s.
2. A callback admitted before216s may finish atomically. A later operation checkpoints through
   the existing native callback instead of starting more research/publication.
3. A submitted canonical native outcome immediately checkpoints remaining questions before its
   receipt is delivered. The receipt instructs the model to return `{}` immediately. An ordinary
   checkpoint now permits the remaining terminal interval instead of immediately killing the CLI.
4. An authorized duplicate submission retains the original native acknowledgment and stable
   checkpoint; only its outer elapsed-time metadata changes. Native validation and reauthorization
   still run. A publication alone, working explanation, or rejected correction is not a completed
   research outcome.
5. A provider that fails to finish still stops at the original hard limit. Host defects, permission
   failures, ambiguous effects and missing usage remain held. No inferred charge, refund, automatic
   refill or retrospective settlement of grant030 is introduced.

Shared Goal phase timing, native worker/journal APIs, transport, accounting implementation,
model effort, call/token/byte ceilings, source coverage and frozen snapshots are preserved.
No schema, migration, setting, scheduler, second queue or compatibility path was added.
The superseded behavior is removed from the active method; historical runtimes/failures remain.

```mermaid
sequenceDiagram
    participant P as Provider deadline owner
    participant N as Native Learning journal
    participant C as CLI transport
    participant B as Call accounting
    P->>N: Finish admitted operation or checkpoint exact pending work
    N-->>P: Durable outcome and pending-question custody
    P-->>C: Explicit finish instruction within original hard deadline
    C->>B: Actual terminal usage tied to invocation
    B-->>B: Settle known usage; otherwise retain unknown hold
```

## Executed proof

Evidence: `artifacts/learning-deadline-accounting-handoff-20261105/`.

- `baseline-regression.json`: the exact222.77s regression fails against frozen runtime25 through
  the actual MCP SDK/server without editing the working checkout or invoking a model.
- `native-gate.json` and `native-gate.log`: the existing deadline/recovery gate, extended with
  actual Python-process terminal/usage tests, binds execution to exact current source/test bytes.
  All147 checks pass. It covers late checkpoint, admitted atomic completion, normal process exit, cold allowance
  reopening, known charges, call exhaustion, bounded correction, fresh authority, withdrawal,
  worker continuation, native durable journals, duplicate receipt replay and hard-stop holds.
- `preservation-review.json`: all existing guarantee IDs and substantive assertions survive.
  One obsolete `final_status` checkpoint assertion is explicitly replaced by the stronger
  before-reply `submit_learning_result` checkpoint assertion. The rest of the provider AST is
  identical to frozen25. The Makefile only adds the new regression file to the existing gate.
- The retained proof runner verifies that source-bound gate before composition. It uses only
  pilot OID608569204, restores/fresh-authorizes the actual after2304 issued context, and sends
  the exact saved030 submission through actual MCP at the retained timing. Mutation is forbidden;
  a checkpoint recorder proves the closing control. Separately it cold-replays all four committed
  after2240 outcomes through the native worker's post-commit deadline recovery boundary.
  Private receipt: `learning-accounting-handoff-paused-20261105-03/proof.json`.
- Retained SQL writes, provider inference, new grants and company copies: zero. The current job,
  operator stop, all30 historical allowances/usage ledgers and frozen25 manifest stay exact.

A first test-runner setup attempt used system Python without pytest; its failed gate/receipt is
preserved as `native-gate-setup-failure.*`. The successful runner pins the existing virtualenv.
The initial native duplicate-ack regression was repaired without deleting its existing assertion.
Two retained harness setup failures (strict JSON decoding and missing resume preparation) are
preserved in private versioned failure receipts; neither required a production change or made
retained writes. The corrected proof follows the actual native JSON/preparation contracts.

## Remaining gaps and operating state

Learning remains human-paused at2304 of10393; Alpen1255+ remains paused. Current source is
repaired, not promoted into frozen25 or an active controller. No live model has demonstrated
that it closes within24s; this allocation covers the observed6.58s prior closing interval but
cannot guarantee arbitrary provider/network behavior. This is bounded scripted/native evidence,
not proof that deadlines or unrelated model errors can never occur.

On explicit resumption, promotion needs a fresh source-bound runtime gate and a new exclusive
allowance; no old held ledger may be reused. Live closure/usage settlement, backlog completion,
fresh111-version consumption through10504 and the actual Goal/Ask semantic proof remain open.

## Subsequent authorized promotion and live continuation — 2026-11-05

The user explicitly resumed. Full frozen runtime26 promotes the repaired consolidated backend;
only one production method differs from25. Five fresh frozen native cases and exact-source147
prior cases qualify the affected paths;100preservation mappings pass. The source-bound gate
runs before grant/provider creation. Exact former stop bytes are archived, not erased.

Fresh read-only native inspection authorizes after2304Q1 and its publication, confirms ONLY
Q2/Q3/Q4 queued/unissued without effects, original profile/snapshot/principal/prefix, all30ledgers
and no blockers. NEW03164call/50Mtoken/200MB uses the existing worker. First actual live call
accepted Q2 at186.7s, checkpointed the remaining questions before the receipt, emitted normal
terminal usage and started contact2 automatically. Old030unknown and every old ledger stay held/
exact. Receipt: private `resume-promote-20261105-03/live-usage-settlement.json`.

One live closing handoff is proved. The old10393backlog, fresh111-version10504Learning and actual
Goal/Ask/source/cold proof remain open. Prepared fresh26/app26 cannot claim or spend before their
native completion gates. Alpen1255+ stays paused; no reviewer, Work or company copy. A restored
continuation heartbeat follows actual native state. This does not establish universal deadline
prevention, end-to-end semantic success or sustained production readiness.
