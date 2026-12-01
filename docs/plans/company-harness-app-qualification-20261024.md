# Complete Alpen workflow through the actual app

User instruction: verify the complete Alpen workflow through the actual app without connecting
APIs, and fix remaining gaps. Baseline `e16eb8d7` on `codex/company-harness-20261023`; unrelated
founder/Ask edits remain preserved. Company APIs stay disconnected. This work does not reopen
historical ledgers, paid allowances, paused campaigns or unattended operation.

## Requirement and paths

An app user must be able to request the work, inspect its saved plan/current progress, distinguish
current verification from historical success, see waiting/correction/repair, and stop it. A real
unanswered company decision must remain unanswered. Use actual ProductGoalBrowserHttpApp,
authenticated cookie/CSRF routes, native WorkService/tool/action/event stores and source readers.
Controlled semantic/work decisions and external participants are test inputs, not real employees.

| Task | Paths and owner | Positive gate |
| --- | --- | --- |
| F-77 app host | Parent + Slack agent: new test-only support host, existing AlpenWorkflow and ordinary Product composition | Browser Ask -> grounded work -> saved plan -> real native tool receipts; no mocked product API |
| Truthful work panel | Grounding agent: WorkReceipt, its scoped tests, WorkFrame TS projection only | Saved plan/current or selected step, revision needed, native readiness/acceptance and invalidated historical results visible |
| Complete interaction | Parent browser: current app build, native worker and controlled provider/event boundary | R2 -> explicit R3 correction -> packet -> reviewer clarification/acceptance -> maintained ready -> R4 repair/acceptance -> stop/reload; inspect original sources where app supports them |
| Requests and Learning return | Coordinated Requests thread, isolated branch/host | Real archived STR-4392 retains human scope gates; controlled later stages reuse same Request/Work/Learning; observed retry failure gets a safe positive correction path |
| Fix and close | Exact owners after each observed failure | Small affected-path checks and browser retry, immutable receipts, cleanup, current/journey and material records |

## Lifecycle inventory before changes

- **Reuse:** one executor, action/work/admission/event journals, native Evidence/capabilities,
  existing Ask/Requests/session/CSRF boundaries and WorkReceipt. Prior scripted and live-model
  receipts remain separate; this gate uses no fresh provider calls.
- **Add:** a finite test-only app/controlled-provider host and compact browser/native proof.
  Host controls can advance simulated external replies, never fabricate a product success.
- **Modify:** only affected existing presentation/contracts and a demonstrated recovery/entry
  path if the browser exposes one. Current known consumer gap is missing plan/outcome/history
  display despite existing native fields. Record each later concrete change and its consumers.
- **Supersede/remove:** misleading current-success presentation for invalidated results; no
  native execution or knowledge store is replaced. Retire owned test hosts/registrations and
  databases when no current review consumer remains, preserving original journals/screenshots.
- **Preserve:** real company records/hosts/accounts, historical migrations, failures, grants,
  original finite limits, pauses, and all unrelated dirty founder/Ask work.
- **No planned change:** production schema/migrations/dependencies, connected account/default
  configuration, second executor/queue/planner, unattended scheduler or generic host-code runner.
  A new observed boundary must justify any departure before it is implemented.

The shared receipt needs optional TS projections of fields already present in native WorkFrame;
old records/fixtures remain readable. No dual backend architecture or compatibility flag is added.
The actual app bundle and runtime provenance must be recorded. A bounded worker installed only in
the test host does not authorize a scheduler on a serving company host.

## Proof and cleanup rules

Use CUA for actual browser interaction and screenshots; native HTTP/DB evidence corroborates the
observed app interaction. A fixture panel is not proof of Product API integration. Treat wrong
reports, reviewer correction, source changes and failed requests as explicit correction cases.
Do not equate one browser pass with fresh live generation, real company fulfillment or reliability.

Export original model/decision/action/work/event/source receipts before retiring an owned empty
DB. Recheck exact OID and active clients, never force clients off, verify absence and record free
space. If retained for a current review consumer, name its exact purpose. Do not modify the real
STR-4392 pilot or existing founder host. Update current/journey and material decision/lesson/TODO
records at closeout; no empty checklist edits.

## 2026-10-24 checkpoint

F-77 actual-app gate passes ordinary Ask, saved plans, exact wrong-report/reviewer corrections,
R3 readiness, R4 invalidation/repair/acceptance, Stop, refresh/native replay, navigation and
source-permission restoration without reexecution. Its two owned hosts/databases are retired
after original receipts. See the [exact proof and limits](../reports/company-harness-app-qualification-20261024.md).

Added only the finite test host/snapshot/static-reload controls and scoped tests. Modified the
shared WorkReceipt/optional native-field projection, opaque completed-work recovery and session
issuance guards. Superseded cached denied details, regressing progress frames, lost completed-work
identity and the terminal active-maintenance wording. The small existing working-copy same-actor
CSRF handler is a required reused dependency of the issuance fix; unrelated founder/Ask edits stay
preserved separately. No backend schema, account, scheduler or second executor was added.

The parallel Requests actual-app gate is also complete: attributed test answer, capability
update/reassessment, explicit deadline/commitment, shared execution, operator report, independent
acceptance and outcome Learning reach Request revision14/capability version9. Its interrupted-review
and canonical-readiness corrections are integrated in `35b50106`. The final combined UI reads the
saved result without reexecution; that readback is separate from the earlier mutating frontend.
The [Requests proof](../reports/alpen-request-browser-20261024.md) preserves both boundaries.

All 13 Requests-owned database copies and nine temporary dumps are retired after compact receipts;
the two F-77 copies are separately retired. The real STR-4392 Request remains exactly revision5,
needs information, with no commitment/report/acceptance. Its release owner must confirm current
scope/target; engineering must confirm compatibility/capacity; a planner must set terms and
reserve resources; actual delivery needs an operator report and separate acceptance. APIs remain
disconnected. Vitest startup remains unavailable; executed compiled-client/native/browser gates
and authored component cases are recorded separately. This finite provider-disabled app gate is
closed; real company fulfillment and production qualification remain open.
