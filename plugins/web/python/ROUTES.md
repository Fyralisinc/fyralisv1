# Web route classification

The native dispatch body is `ProductGoalApiHttpApp._native_dispatch`, formerly
`__call__`; its body is preserved. New `__call__` routes every HTTP exchange through
one registered web ChannelPort. Outer `ProductBrowserSessionApp` is unchanged.
The classification applies to enabled and denied native operations alike: a listed
route does not confer any owner, role, source or mutation permission.

| Native route family | Gateway handoff | Native authority/recovery owner |
| --- | --- | --- |
| `/ask`, request status/cancel/report/citations, threads/history/drafts/scope | Finite typed request/response | ProductAskApplication, ProductQuestionCoordinator, PostgresProductRequests |
| Work list/prepare/submit/read/control/tools/context/improvements/assignments/replies/management-delegations | Finite typed request/response | WorkService, native dispatcher/assignment/reply readers |
| `/workflows/authoring/{id}` and `/commands` | Finite typed request/response | WorkflowAuthoringService |
| `/work/staff-cases` subscriptions/cases/questions/preview/confirm/setup/reviews/monitor/workspace/metric/Evidence | Finite typed request/response | StaffCaseService, ActivationReviews, WorkflowWorkspace |
| `/workspace/follow-ups` including shared source reads | Finite typed request/response | WorkspaceFollowUps, RecordFollowUps |
| `/workspace/attention` and read marks | Finite typed request/response | WorkspaceAttention |
| `/work/staff-questions`, `/work/web-staff-questions`, replies | Finite typed request/response | Configured staff mailbox |
| `/ask/feedback`, `/understanding`, `/human-questions`, `/human-reports` | Finite typed request/response | Existing feedback, understanding, inquiry/report services |
| `/analytics/{domain}` query/preferences/promise-preview, `/ask/management`, commitments | Finite typed request/response when configured | AnalyticsService, AnalyticsPreferences, ManagementAsk, commitment services |
| Company/Goal/Evidence/notification/personal-goal reads and any native mutation routes | Finite typed request/response; native denial remains decisive | Existing ProductGoal/legacy native services; selected six-routine profile has no broad Goal mutation grants |
| `/runtime-settings` | Finite typed request/response | Existing RuntimeSettingsService; configuration/admin authority remains native |
| Unknown/unavailable paths | Finite typed request/response | Exact native error/denial owner |

These are the explicit transport exceptions in `WebChannel.streams`; each still
enters the same gateway binding once:

| Predicate | Reason |
| --- | --- |
| GET `/events` or `/ask/.../events` | Existing SSE native streaming and disconnect/recovery |
| POST `/artifacts`; GET `/artifacts/...` | Existing binary upload/download custody |
| POST/PUT `/media/...`; `/media/uploads/.../original` | Existing media upload/perception/original boundaries |
| `/analytics/.../import` or `/original` | Native binary export/import and original release |

Static assets and `/api` stripping remain in preview/static serving outside this
application. Session bootstrap/status/logout, origin/CSRF/session-context checks
remain in the exact outer browser wrapper and reject before gateway invocation.
Non-HTTP lifespan retains native lifecycle handling. Dedicated source onboarding,
webhooks, WhatsApp encrypted-session/operator-repair services and admin composition
are separate hosts, not generic web business messages or SourcePort commands.

The selected six routines are collections, orders, lost sales, dispatch, daily and
management. Optional analytics-enabled legacy follow-up Ask can confirm a completed
same-thread parent preview without render evidence (`ask.py`, preceding_preview
branch). The six-routine profile without analytics owners cannot enter that branch;
this plugin does not qualify implicit browser approval for an analytics-enabled
profile. Explicit native review tokens remain decisive. A 202, SSE frame or body
write is never classified as presentation.
