# Company harness runtime, learning and operational proof

2026-10-23. Branch `codex/company-harness-20261023`, built on integrated `9cd07bf0`.
The human requested all remaining implementation and authorized fresh live calls and necessary
resources. This record covers the new work lane; historical Ask/Learning ledgers and campaign
pauses are preserved. Overall company-harness delivery is still incomplete.

## Requirement, affected paths, proof and gaps

| Requirement | Active paths | Executed proof | Remaining gap |
| --- | --- | --- | --- |
| Permitted tool discovery and effects | tools/contracts, dispatch, actions, authority; operations/company, workspace, mcp | Current grants, exact versions/resources, private-to-public denial then corrected success; actual loopback HTTP and MCP SDK; native action restart/read-only reconciliation after credential rotation | Actual Alpen accounts and remaining operation inventory |
| Finish and recover bounded work | execution/contracts, runner, store, service, worker | Native PostgreSQL wait/reply/restart, lost reservation, concurrency, cancellation fencing, uncertain write reconciliation and exact completion | Production load/host activation; one success does not establish broad reliability |
| Correct expected mistakes | dispatcher feedback and runner decision admission | Invalid tool input then corrected dispatch; native invalid WorkDecision then corrected invocation/completion within original allowance | Repeated live incidence/quality is not established |
| Learn from explicitly shared demonstrations | app/demonstrations and shared human Evidence append; signal catalog v14 | Raw custody/digest, authenticated actor, exact artifact versions, immutable correction lineage and current native source authorization | Real human Alpen demonstration and autonomous live discovery/transfer |
| Reuse one canonical ability | existing PostgresCapabilityStore plus app/capability_execution | Actual native Learning publication → authorized exact execution binding → work → tool dispatch; retirement blocks reuse/read | Real semantic quality and applicability qualification |
| Use the same work path from Ask and Goal Next | product/work, ask, conversation, goal_work; app/goal_next; native/wire Next contracts | Native authenticated routes and pinned current Next digest/Goal/capability/tool binding; ordinary advice remains advice | Normal activated host and full matched browser journey |
| Maintain current outcomes | execution/outcomes and service.observe; exact dependencies on completion checks | R2 acceptance does not cover R3; duplicate/out-of-order/unrelated events, missing/stale observations, bounded repairs and expiry; ready→ready revision changes invalidate and wake stale artifacts | Connected source observation adapter and sustained real operation |
| Build tools without granting code authority | tools/building, tools/wasm and common dispatcher | Declarative and executable generated candidates, independent fixtures, exact digest installation, invocation and withdrawal; real live WAT generation; no-import/memory/fuel/start gates | General generated Python/shell and provider wrapper qualification |
| Improve actual business outcomes | execution/improvement | Matched independent cases, excluded demo/qualification cases, adoption/result distinctions | Real adopted change, source-reviewed measurements and actual business effect |

## Lifecycle inventory

Added: the execution package, native work/control/Goal launch routes, demonstration intake,
capability execution bindings, host-owned tool authority, constrained checker construction,
workspace/repository tools, an approved MCP bridge, a dedicated structured work model lane,
shared work UI and explicit opt-in live qualification script.

Modified: current composition, unified Ask interpretation/receipt recovery, Goal Next issuance and
launch, tool/action authority and reconciliation, source signal catalog, public contract snapshot,
architecture dependency declarations, scoped tests and implementation specification. Tool discovery
now supplies the currently granted resource IDs; the model must not guess workspace scope.

Dependencies: Wasmtime49 is added to pyproject/uv.lock for the qualified integer execution core.
It has no linked WASI/host imports, no guest memory/tables and finite fuel for start/run. The
[Wasmtime security model](https://docs.wasmtime.dev/security.html) and
[Python API](https://bytecodealliance.github.io/wasmtime-py/) describe the isolation and limits
used here. This remains a trusted engine dependency, not a claim of zero engine vulnerabilities.

Schemas/migrations: append-only forward `tool_execution/002_work.sql`, `003_bindings.sql` and
`004_authority.sql` added to the manifest. Historical `001_actions.sql` and semantic migrations
remain intact. Existing migrations are not rewritten. No company database migration was applied.

Configuration: optional explicit RuntimeApplication/compose_runtime injection; no default account,
model, grant, feature flag, browser-owned issuer or automatically started worker/subscription.
Composition rejects a capability executor using a different work service/dispatcher.

Superseded/removed now: active `append_goal_report` helper name becomes the shared
`append_human_report`, retaining Goal-only authority in its Goal callers. There is no duplicate
ability-definition library, direct unjournaled production write path, in-memory production work
store, automatic replay of uncertain writes or relaxed generated-code sandbox fallback.

Preserved: native source/Evidence readers, canonical Learning capability lineage, existing Goal
outcome semantics, recommendation-only historical Next records, original company data, failed
proof bundles, historical migrations, private source labels, ledgers and pauses. Work completion
does not manufacture a Goal outcome, auditor acceptance, security adequacy or launch approval.

No temporary compatibility flag or dual writer was added. Optional fields omit empty/default
values where older stored bytes require it. Current explicit commands are the intentional native
API and share one executor; they are not a second architecture awaiting removal. Unfinished
connected/provider/sandbox/semantic/adoption work remains open, not a human-approved deferral.

## Implemented tool surface

| Family | Exact operations |
| --- | --- |
| Native knowledge | original Evidence read through its current authorized reader |
| Jira | issue read; comment create with acknowledgment/readback; comments page; history page; transitions metadata |
| Slack | history page; message post with independent readback; thread page; channel info; user info |
| Workspace | text artifact read; revision-checked atomic write/readback; repository commit inspection; working diff |
| Generated checker | qualified finding/fix/executed-test revision consistency |
| MCP | host-approved exact tool name, effect, resources and pinned schema; native acknowledgment and confirmation for writes |

The MCP bridge is extensibility, not proof that document, email, calendar, repository PR, browser
or computation providers have been installed/qualified. Additional Jira/Slack operations in the
original plan remain open too. Capture clients remain read-only and operational credentials stay
outside model/browser payloads. The current connected tool inventory has GitHub access, but no
verified current Alpen Jira/Slack/mail/calendar account; historical source copies are not accounts.

## Evidence and qualification

Artifacts: `docs/reports/artifacts/company-harness-runtime-20261023/`.
`native-gates.log`: 105 affected checks passed across execution, tools, signal types, unified Ask
and Goal Next. Subsequent changed-boundary checks are recorded separately; counts are not a claim
of lower error incidence. TypeScript passed. Scoped Ruff, mypy, architecture and contract checks
are recorded at the final source revision below.

The normal mounted Vitest run failed to start a worker in both its initial configuration and one
bounded alternate worker configuration. Those tests remain unverified; no unrelated test
infrastructure repair is included. Browser/component proof is identified separately.

Live pilot 01: a newly generated declarative checker passed host-owned fixtures. The live model
read the controlled F-77 finding, rejected the old R2 test in favor of its actual R3 execution,
retained R2 auditor acceptance as historical, wrote/read back a review packet and completed through
the durable native service. Independent packet inspection passed. Eight work contacts plus one
builder contact; no real company recipient or business outcome.

Live pilots 02/03: preserved failures. The work stopped with charges and prior receipts retained;
pilot02 did not capture a specific failure category. Pilot03's diagnostic proves a model invoke incorrectly carried nonempty
completion evidence. That is expected model correction, not transport failure. The runner now
persists bounded actionable contract feedback and allows a newly charged correction within the
same allowance; invalid output never dispatches. No raw response is echoed in product feedback.

Maintenance repair: a dependency may advance from R3/test-R3 to R4/test-R4 while the derived
condition stays ready. Saved R3 packet/check receipts must still be invalidated and regenerated.
The service now queues that repair and charges its finite repair allowance. The executable gate
covers both mismatched and already-matching new revision states.

## Database and cleanup boundary

All new PostgreSQL qualification uses owned empty synthetic databases, never a full company copy.
Before retirement, scripts preserve model/tool/work/event/quality receipts, verify the exact local
OID and zero clients, drop without FORCE, then confirm absence and record free bytes. All pilot
databases are retired in finally blocks; failed bundles remain. No original run evidence, ledger,
company account, human pause, serving release or company DB is removed or restarted.

Final source checks, later live outcome and exact owned-database inventory are appended below.

## Final controlled gates

- `final-native-gates.log`: 108 affected checks passed. After the generated-code core was added,
  `generated-tool-gates.log` passes28 relevant sandbox/dispatcher/runner/provider checks, including
  an unseen input that traps, a corrected input that succeeds and fresh per-call guest state.
- `live-pilot-04`: known no-effect write rejection → linked new command → independently inspected
  R3 packet → exact dependency event → invalidated R3 receipts → independently inspected R4 packet.
  A malformed model decision receives persisted correction feedback and succeeds on a later charged
  step.16 work contacts,13 tool reservations,1 bounded repair; mandate explicitly stopped afterward.
- `generated-wasm-live-01`: one model contact generated real WAT; nine independent cases qualify
  it; all nine invoke through the ordinary dispatcher; withdrawal denies later invocation. Exact
  source and artifact/fixture digests are preserved. Scope is integer computation, not host code.
- Fresh live contacts across these pilots:37 work +4 declarative building +1 executable building
  =42. Failed contacts remain charged. This is model-call accounting, not a monetary-cost estimate.
  No prior ledger is reopened and no live calls are scheduled after qualification.
- Browser fixture: confirmed artifact disclosure, exact wait reply→completed, cancel retaining
  pending effects, and reconcile leaving work cancelled with pending cleared. This uses the real
  WorkReceipt component and a controlled client adapter. It is separate from native API proof and
  does not qualify a connected full product journey. Owned server/tab closed.
- Final TypeScript and scoped Ruff pass. `mypy-scoped.log`:18 new core modules pass with imported
  diagnostics suppressed; generated Wasm separately passes strict mypy. Ordinary mypy also reports
  22 diagnostics in10 imported files (`mypy.log`); no whole-repository typecheck pass is claimed.
  `architecture.json` compares48 changed/new source files against HEAD: no introduced violation
  signatures;21 existing signatures remain. Contract snapshot and scoped whitespace checks pass.
- `final-database-inventory.json`: all four exact owned pilot DB names/OIDs are absent, zero live
  pilot clients remain, zero retained owned pilot copies. Final observed free space34,632,011,776
  bytes. No company full copy was made. Failed model/tool/work receipts remain on disk.

Records changed: current position and dated journey entry, architectural decisions, reusable
lessons, resumed-work TODO status, formal implementation specification and this proof report.
The TODO records active requirements and superseded planning holds; no new postponement agreement
is inferred. Current account integration, remaining provider operation coverage, real demonstration
learning/transfer, general Python/shell isolation, sustained operation, actual reviewer handoff and
adopted measurable improvement remain open.
