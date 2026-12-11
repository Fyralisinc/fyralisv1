# API Handoff: Fyralis frontend proposal

Date: 10 December 2026. Scope: read-only code investigation and design proposal. No application changes or live backend calls.

## Business context

Fyralis helps founders and executives understand company work, identify what needs their involvement, and take supported actions with evidence and explicit review. Staff receive addressed questions and record-specific follow-ups. The general product organizes Goals, assessments, private conversations and native Work; the Shaurya profile adds six installed operational workflows. These are configured surfaces of the same product, not interchangeable permissions.

## Source identity and evidence limits

Two existing implementations were investigated; their capabilities must not be silently combined into one release claim.

| Alias | Checkout | Revision | Use |
| --- | --- | --- | --- |
| C | `/home/prajwal-adhikari/Desktop/saurya fyralis/fyralis-consolidated-merge-20261209` | `b1dfa01f889def44dd2b4821247a13d900bf052b` | Current consolidated product, shared gateway, native Work, session, workflow and SAP boundaries |
| R | Fetched `origin/codex/fyralisv1-consolidated` | `edc79a3ea51bf6d2bdde822f35c3b3977b37e815` | Product/backend and browser directories have no diff against C at investigation time |
| S | `/home/prajwal-adhikari/.codex/worktrees/latest-fyralis-ui/fyralis` | `3cd7973c54e5623d8ab09a949c246c18d333315e` | Independent Shaurya follow-up and linked dealer-order enhancements |

Compared C and R in `src/fyralis/product` and `plugins/web/client`. S contains a separate 408-line dealer-order projection and changes to record follow-ups and workflow workspace that are absent from C. It is not a complete replacement for the newer consolidated runtime. Promotion/consolidation is a later implementation decision.

Evidence labels: **observed** = source or contract inspected; **reported** = existing project records; **proposed** = design choice; **unverified** = not exercised in this investigation. Existing test names below identify witnesses, not fresh passing test results. Sample companies, people, balances and dates in the visual proposal are fictional fixtures.

## Authentication and browser boundary — observed, C

- `POST /session`: exchange existing operator bearer for an HttpOnly, SameSite session. Returns CSRF token, session context and metadata. Exact Origin is checked.
- `GET /session`: retrieve authenticated session metadata. Direct local bootstrap exists only for the explicitly configured loopback profile.
- `DELETE /session`: guarded logout. Mutations require the exact Origin, `X-Fyralis-CSRF`, and the applicable session-context binding.
- Browser transport convention is `/api` plus the application paths below; `/api` is a proxy/host prefix, not a second API.
- `BrowserSessionView`: `identity`, `actor_object_id`, `operations`, `company_name`, `reporting_timezone`, `release_id`, `goal_owner_options`, `capability_provider_options`, `context_required`.
- Show features from the configured operations and actual authorized reads. A CEO label does not grant record access. Identity/policy/session changes must fence cached reads and writes.

Owner: [session.py](/home/prajwal-adhikari/Desktop/saurya%20fyralis/fyralis-consolidated-merge-20261209/src/fyralis/product/session.py:28). Browser validation: [session.ts](/home/prajwal-adhikari/Desktop/saurya%20fyralis/fyralis-consolidated-merge-20261209/plugins/web/client/src/api/session.ts:4). Host composition: [goals.py](/home/prajwal-adhikari/Desktop/saurya%20fyralis/fyralis-consolidated-merge-20261209/src/fyralis/product/goals.py:3785).

## Endpoint inventory

### Goals and saved company understanding — observed, C

| Method and path | Purpose / browser contract |
| --- | --- |
| `GET /goals` | Authorized, paged Goal discovery; preserve filters and cursor |
| `GET /company/personal-goals` | Saved personal relevance; unavailable coverage must not become invented priorities |
| `GET /company/cards`, `/company/projection` | Existing company projections; preserve their separate payloads and coverage |
| `GET /goals/{id}/focus?context=brief` | Focused Goal, saved situation, completion checks, linked Work, provenance |
| `GET /company/assessment-coverage` | Qualification of available assessments |
| `GET /company/context`, `/goals/{id}/context` | Paged authorized company/Goal updates |
| `GET /waiting-on-you`, `/decisions/{id}` | Decisions actually addressed to this actor |
| `POST /decisions/{id}/commit` | Explicit versioned decision; use the native payload and review basis |
| `GET /evidence/{id}` | Open an authorized original; do not substitute a conversation as company evidence |
| `GET /events` | Invalidation stream; refresh affected projections under current authorization |

Core contracts: `ProductGoalFocus` contains `goal`, `gap`, `history`, `workstreams`, `execution_coverage`, `latest_next`, `trajectory`, `related_goals`, `completion`. `ProductPersonalGoal` includes `recorded_reason` and relevance. Only exact native condition/workstream links establish association. Completed checks, accepted recommendations, saved replies and closed Goals remain distinct events.

Owners: [Goal contracts](/home/prajwal-adhikari/Desktop/saurya%20fyralis/fyralis-consolidated-merge-20261209/src/fyralis/product/goals.py:217), [frontend API consumers](/home/prajwal-adhikari/Desktop/saurya%20fyralis/fyralis-consolidated-merge-20261209/plugins/web/client/src/api/client.ts:590). Full decision request schema remains with the existing client; this proposal introduces no replacement command.

### Ask and private conversations — observed, C

| Method and path | Purpose |
| --- | --- |
| `POST /ask` | Submit an explicit bounded request; can invoke configured model/operation paths |
| `GET /ask/{request_id}` | Recover/read the existing request result |
| `GET /ask/{request_id}/events` | Existing request progress stream |
| `POST /ask/{request_id}/cancel` | Explicit native cancellation |
| `GET /ask/threads`, `/ask/threads/{id}`, `/ask/history` | Saved private conversation history, with native pagination |
| `POST /ask/threads/draft` | Existing private thread/draft persistence contract |
| `GET /ask/threads/{id}/scope` | Recover the exact current native conversation scope |

`ProductAskRequest`: required `question` (1–4,000 characters); optional `request_id`, `thread_id`, `parent_request_id`, `message_text`, `goal_id`, `workspace_scope`, `work_id`, `invoice_context`, `analytics_context`, `understanding_context`. `message_context` is bounded to 2,200 characters. Thread-scoped workspace requests have additional coherence guards; reuse the native client instead of constructing a simplified chat schema.

Minimal company-level request example (illustrative, not executed):

```json
{"question":"Which records need my attention?","request_id":"proposal-example-ask-1","mode":"quick_answer"}
```

Keep scope visible; a related Goal in an answer cannot silently change it. Opening history or an original must not resend or start fresh inference. Preserve submitted and unsent writing generations independently. Show the entire literal user message, exact source citations and clear recovery for interrupted requests.

Owner: [Ask request contract](/home/prajwal-adhikari/Desktop/saurya%20fyralis/fyralis-consolidated-merge-20261209/src/fyralis/product/ask.py:256). Existing submission logic: [client.ts](/home/prajwal-adhikari/Desktop/saurya%20fyralis/fyralis-consolidated-merge-20261209/plugins/web/client/src/api/client.ts:742).

### Native Work — observed, C

| Method and path | Purpose |
| --- | --- |
| `GET /work?status=…&cursor=…&goal_id=…` | Authorized paged executions |
| `GET /work/{id}` | Exact Work plus last committed reply |
| `GET /work/assignments`, `/work/assignments/{id}` | Goal-linked assignments |
| `GET /work/context` | Available native company Work context |
| `POST /work/prepare` | Prepare existing native request; may return clarification/denial |
| `POST /work` | Submit exact native Work request; acceptance is not completion |
| `POST /work/{id}/control` | Guarded `cancel`, `resume`, `reply`, `steer`, `reconcile` |
| `GET /workflows/authoring/{id}` | Read a workflow draft/review without advancing it |
| `POST /workflows/authoring/{id}/commands` | Native authoring command with its current revision/review |

`WorkControl`: `command_id` (1–200 chars), `expected_version` (>=1), `kind`, optional `message` (<=4,000), `wait_key`, `decision`. Responses for submit/prepare can be HTTP 202: show queued/accepted using the actual Work status.

`WorkFrame.status`: `queued`, `running`, `waiting`, `needs_attention`, `completed`, `failed`, `cancelled`. A completed report Work does not mean an invoice was paid. Reconciliation of an uncertain effect is not a generic retry. Resume must never reactivate a human-paused operation without its explicit native control.

Owners: [work.py](/home/prajwal-adhikari/Desktop/saurya%20fyralis/fyralis-consolidated-merge-20261209/src/fyralis/product/work.py:29), [Work frame](/home/prajwal-adhikari/Desktop/saurya%20fyralis/fyralis-consolidated-merge-20261209/src/fyralis/execution/contracts.py:479), [authoring adapter](/home/prajwal-adhikari/Desktop/saurya%20fyralis/fyralis-consolidated-merge-20261209/src/fyralis/product/workflow_authoring.py:20).

### Six operating workflows — observed, C

Kinds: `collections`, `orders`, `lost_sales`, `dispatch`, `management`, `daily`.

| Method and path | Purpose / required selection |
| --- | --- |
| `GET /work/staff-cases/workspace` | Authorized installed workflows; `available`, `setup_required`, `unavailable` |
| `GET /work/staff-cases/workspace/{kind}` | Subscription-scoped overview; optional `subscription_id`, `case_id`, `offset` |
| `GET /work/staff-cases/workspace/{kind}/cases/{case}/evidence/{evidence}` | Original using exact `subscription_id` and `snapshot_id` |
| `GET /work/staff-cases/workspace/{kind}/metrics/{metric}/records` | Metric's contributing records, bounded paging and exact subscription/snapshot |
| `GET /work/staff-cases/workspace/{kind}/metrics/{metric}/records/{record}/original` | Selected original |
| `GET …/records/{record}/understanding` | Saved record-specific understanding when available |
| `GET /work/staff-cases/workspace/{kind}/setup` | Existing source/recipient setup |
| `POST /work/staff-cases/setup/{kind}/review` | Review exact setup without activating it |
| `POST /work/staff-cases/preview` | Request native subscription review |
| `POST /work/staff-cases/confirm` | Explicit confirmation with native token; response includes actual `subscription_id` |
| `GET` / `POST /work/staff-cases/workspace/monitor/{subscription}` | Read or explicitly change native monitor |

`WorkflowWorkspaceDetail`: subscription/snapshot identity; `as_of`, optional Finance reporting cutoff, `reporting_timezone`, `source_revision`, `read_only`, `stale`, `coverage`, `next_offset`, `domain`, `selected_case`, `selected_record`, `monitor`. Per-case `status` is `open`, `verified`, or `unknown`; it is a different enum from Work status.

`DomainRecord` includes exact key/label, string-valued cells/units, source references and row numbers, linked Work and attributed reports. Metrics include numerator/denominator membership, `known|partial|unknown|not_applicable`, snapshot/forecast basis and date. Do not infer global cash, revenue, margin, health scores, or percentages from unrelated or overlapping installations. Decimal amounts remain strings at the contract boundary.

Preview confirmation example (placeholder token, not executable): `{"token":"<exact 64-character server-issued token>"}`. Render current scope, sources, recipients, review terms, expiry and limits from that preview. A changed/expired basis requires a fresh review. Monitor commands use `action`, `expected_revision`, `command_id`; render only `available_actions`. Native settings explicitly expose `run_now_available: false` and no next-check ETA: do not offer Run now or invent a countdown.

Owners: [workspace contracts](/home/prajwal-adhikari/Desktop/saurya%20fyralis/fyralis-consolidated-merge-20261209/src/fyralis/product/workflow_workspace.py:89), [routes](/home/prajwal-adhikari/Desktop/saurya%20fyralis/fyralis-consolidated-merge-20261209/src/fyralis/product/staff_cases.py:161), [monitor contracts](/home/prajwal-adhikari/Desktop/saurya%20fyralis/fyralis-consolidated-merge-20261209/src/fyralis/app/staff_case_monitor.py:25).

### Personal attention and addressed staff questions — observed, C; enhanced, S

- `GET /workspace/attention` gives typed targets: decision, staff question, Work, case, record follow-up. `POST /workspace/attention/{item_id}/read` changes read status only.
- `GET /work/web-staff-questions` and `GET /work/web-staff-questions/{id}` read the addressed employee's inbox/question.
- `POST /work/web-staff-questions/{id}` submits the native `ReplyCommand` with a stable `message_id` and `text`. Only the addressed employee can reply; a closed question returns 409.
- The separate general `/human-questions` and `/human-reports` adapters have their own contracts. Do not mix them with the web-staff route merely because both contain text replies.
- Attention distinguishes `reply_received` and `decision_recorded` while native Work is still pending. Reading an item never implies acceptance, processing or completion.

Owners: [typed attention](/home/prajwal-adhikari/.codex/worktrees/latest-fyralis-ui/fyralis/src/fyralis/product/workspace_attention.py:57), [signed staff inbox](/home/prajwal-adhikari/Desktop/saurya%20fyralis/fyralis-consolidated-merge-20261209/src/fyralis/product/staff_questions.py:11), [general human inquiry boundary](/home/prajwal-adhikari/Desktop/saurya%20fyralis/fyralis-consolidated-merge-20261209/src/fyralis/product/human_inquiries.py:26).

### Record follow-ups — basic lifecycle C, richer views S

| Method and path | Purpose |
| --- | --- |
| `GET /workspace/follow-ups/record?workflow=…&subscription_id=…&case_id=…` | Fresh eligibility, eligible owners, exact snapshot and existing follow-up |
| `POST /workspace/follow-ups/record` | Issue one source-bound follow-up |
| `GET /workspace/follow-ups/{id}` | Request, original deadline, owner, acceptance and updates |
| `POST /workspace/follow-ups/{id}/accept` | Addressed owner explicitly accepts; empty JSON object |
| `POST /workspace/follow-ups/{id}/updates` | Accepted owner posts attributed update |
| `POST` / `DELETE /workspace/follow-ups/{id}/share` | Collections-only named reviewer share/revoke; independent source authorization |
| `GET /workspace/follow-ups/shared` | Status shared with current actor |
| `GET /workspace/follow-ups/shared/{id}/source` or `/bank-source` | Reopen permitted exact originals |

Issue payload: `workflow`, `subscription_id`, `case_id`, `snapshot_id`, `owner_id`, `due_date` (ISO date), `instruction` (null or <=500 chars), `command_id`. Owner must be returned by the fresh context. Update payload: `command_id`, `text` (1–1,000 nonblank chars). Deadlines use company-local dates; late acceptance preserves the original due date.

Stored follow-up status is only `requested|accepted`. Updates are separately attributed events. There is no universal manual Complete follow-up command here. Business resolution must come from the relevant current record. A staff promise cannot post Finance cash or close a ledger balance. Current amounts are withheld when source authorization/current custody is missing.

S additionally exposes revised remaining-promise values, unsigned-dispatch reconciliation and a linked dealer-order lifecycle. Its `DealerOrderJourney` is derived from current native originals and carries exact record links: `on_hold`, `ready_for_finance`, `evidence_requested`, `released`, `delivery_signed`, `invoiced`, `collected`, `cancelled`. No draggable stage change endpoint was observed. Proposed order journey display is read-only and conditional on this branch being integrated and qualified.

Owners: [follow-up views](/home/prajwal-adhikari/.codex/worktrees/latest-fyralis-ui/fyralis/src/fyralis/product/record_followups.py:64), [issue guard](/home/prajwal-adhikari/.codex/worktrees/latest-fyralis-ui/fyralis/src/fyralis/product/record_followups.py:458), [HTTP adapter](/home/prajwal-adhikari/.codex/worktrees/latest-fyralis-ui/fyralis/src/fyralis/product/record_followups.py:678), [dealer-order projection](/home/prajwal-adhikari/.codex/worktrees/latest-fyralis-ui/fyralis/src/fyralis/product/dealer_order_journeys.py:28).

## Errors and frontend response

| Status | Common meaning | Required UI |
| --- | --- | --- |
| 401 | Authentication/session changed | Fence writes and protected caches; show sign-in/recovery |
| 403 | Permission, source or operation denied | Withdraw denied cached content; explain current access |
| 404 | Missing/unconfigured/unavailable record | Show unavailable, preserve safe return path |
| 409 | Snapshot/review/version changed; closed question | Preserve draft, reopen exact current basis and request deliberate correction |
| 413 | Request exceeds native limit | Keep writing and explain what must be shortened |
| 422 | Invalid request or required clarification | Field-level actionable feedback; preserve corrected command custody |
| 503 | Owner not configured/available | Explain availability and allow explicit safe retry |

Do not optimistically claim that acceptance, posting, sending, activation or completion succeeded. Reading/list selection and private presentation changes can update immediately; consequential actions wait for native receipts. Reconcile uncertain effects through their native owner. GET reads, including authoring review and page refresh, must not advance Work.

## Integration and proposed screen mapping

- **Today:** compose existing personal relevance, typed attention and configured workflow projections. Executive meeting agenda is an existing client composition, not a universal backend ranking API. Preserve one installation's scope and the existing qualified ranking policy; any change to ranking needs separate acceptance evidence.
- **Company:** authorized Goals and operating workflows, each with their native data shape; present only the installed surfaces. Keep financial cash, signed acceptance, staff reporting and missing coverage distinct.
- **Focused case:** current position → named responsibility/next step → report/receipt → exact evidence. Keep full literal record/assessment content available; no extra generated summary is necessary to render this view.
- **Work:** separate Needs me, Sent follow-ups and Executions using their typed identities. Reusable Methods belongs under Work only when configured. No new common status enum or task store.
- **Ask:** one contextual conversation owner, visible scope and recent history; retain current private drafting and source-return behavior.

## Configuration and unverified gaps

The interactive SAP launcher explicitly configures `shaurya_workspace=True`, `shaurya_workflow_home=False` and does not enable `shaurya_morning_brief`. The morning brief already exists, but making it that profile's default requires a deliberate host/UI configuration decision. The generic Rook previews on 5187/5188 do not demonstrate the signed Shaurya role experience.

Automatic canonical SAP-to-preset projection, real customer data completeness, production deployment, unaided staff/CEO usability, hosted performance, and arbitrary ERP write-back are not established by this investigation. Expanded source connectors do not automatically establish new product views. No model allowance, paused operation, worker, database, SAP connection or WhatsApp sender was activated.

## Relevant existing witnesses — inspected, not rerun

- `tests/product/test_browser_session.py`: bearer exchange, Origin/CSRF, isolation, process restart.
- `tests/product/test_workflow_workspace_projection.py`: same case after source revision; selected current rows under partial coverage.
- `tests/product/test_record_followups_http.py`: signed lifecycle, eligible status by workflow, reconciled dispatch overage (S).
- `tests/product/test_shaurya_linked_dealer_order.py`: signed invoice → order → collection (S).
- `tests/product/test_web_staff_questions.py`: recipient identity and native send/reply behavior.
- `tests/product/test_staff_workflow_presets.py`: signed review and current evidence.

Implementation acceptance should reuse the affected witnesses and add only changed UI journeys: CEO brief → case → original → return; named handoff → employee acceptance/update → CEO readback; version conflict correction; access withdrawal; existing Ask draft/thread recovery; desktop and phone reading. No fresh backend or production reliability claim is made by this proposal.
