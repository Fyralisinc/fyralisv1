# CEO WhatsApp workspace

Use one configured product application for the signed web operator and the trusted
WhatsApp identity. This is an application adapter over existing Ask, Work, authoring,
staff subscription, record followup and source services. It does not install an
independent workflow executor or grant the CEO access to additional company sources.

## Composition

A configured `ProductGoalApiHttpApp` exposes `ask_application` and `workspace_actions`.
Pass those exact instances to `scripts.run_whatsapp_gateway_core.run_questions`:

```python
run_questions(application=product.ask_application,
              workspace_actions=product.workspace_actions)
```

The injected branch reuses that application's answering/coordinator and skips creating
another provider/runtime. The default launcher composes its existing answering runtime
and only the action owners actually installed there. It does not install the six
company routines from an answering-only configuration. The environment composition
helper rejects a mismatched answering instance. Intake-only installations reject Ask.

Keep the existing FYRALIS_WHATSAPP_ASK_* principal, compartments and policy settings.
For bot chats set `FYRALIS_WHATSAPP_WORKSPACE_SENDER_DIGEST` to the trusted sender identity
digest bound by the operator to that exact principal. A text argument cannot choose a
principal. Self-chat requires the authenticated paired account and `from_me` custody.
Company, chat, principal digest, pairing, installation and generation scope conversation
context. Installation changes start a separate conversation rather than inherit approval.

Apply the normal forward migration bundle, including connector065/066, before starting
the candidate runtime and edge. Historical SQL remains unchanged. The reviewed database
inventory includes the outcome table, with forced tenant RLS and unchanged managed role
grants. No production WhatsApp write-role installation is qualified by this change.

## Conversation and approvals

Ordinary text uses the same configured Ask interpreter and native journal as web Ask.
It can answer, explain a selected record, clarify a missing input, prepare supported
Work and teach/reuse workflows when those native services are installed and authorized.
A new question can change subject without inheriting authority over the previous one.

“Start collections” and the other installed preset names present a native review. The
review names the sources and revisions, staff recipients, checks, limits and expiry.
After the existing edge custody has confirmed the exact review was sent to this chat, “confirm”, “yes” or “do it”
confirms its native token. A pending, ambiguous, suppressed, changed or oversized review does
not supply approval authority. The exact edge sent receipt must match the reply ID, canonical wire digest, payload and scope, and predate the original incoming confirmation. A sent receipt proves provider acknowledgement, not a human read. Duplicate ingress reuses its receipt; a second new yes
without a delivered pending review asks for another preview rather than repeating an effect.
Native source/method changes require a fresh review. Admission freezes the earlier of the original WhatsApp received time and the durable server clock. A review or notification published later cannot authorize an already queued message; ambiguous same-second timestamps require a fresh explicit confirmation. Each Work human-decision wait keeps
its own exact version, wait key and decision contract.

For direct native controls that have no existing natural-language interpreter, stay in
this chat with `/workspace <operation> <JSON object>`. Ask `/workspace capabilities {}`
for the installed families and names. Use the exact current IDs/revisions/tokens from
the preceding read. Examples:

```text
/workspace monitor.read {"subscription_id":"REVIEWED_SUBSCRIPTION"}
/workspace monitor.control {"subscription_id":"REVIEWED_SUBSCRIPTION","expected_revision":0,"action":"pause"}
/workspace work.read {"work_id":"NATIVE_WORK_ID"}
/workspace work.control {"work_id":"NATIVE_WORK_ID","expected_version":4,"kind":"cancel"}
```

A control's command ID is bound to the admitted message. Work submission retains the
original prepared request ID and input closure; it does not rename prepared work after
another message. A cancelled terminal job cannot resume. Preparation feedback with no
native receipt returns fixed correction guidance without caching protected alternatives.
Read the available methods/tool inputs and submit the corrected instruction explicitly.

A native `/workspace workspace.detail` read can select an exact dealer or case using its subscription, snapshot and selection IDs. After that bounded record reply is confirmed sent, follow-up questions such as “why this?” pass the same typed workspace scope to native Ask. Native scope authorization runs again; a changed source revision requires an explicit fresh detail read before asking again. Arbitrary result dictionaries and unsent records never create selection authority. `/ask new` clears this selection.

Bare “status”, “cancel” and “why” use the previously selected authorized Work. Cancellation uses only the last displayed native version; a stale version needs a fresh status before a new cancellation. A native notification can update that displayed version only when its exact edge sent receipt predates the incoming command. Unrelated questions keep their own routing.

`/ask status <full product-ask:whatsapp-ask:EVENT_ID>` and `/ask cancel <same ID>` can
inspect/cancel a pending Ask without waiting behind it. These references must already
belong to this exact admitted chat/principal/installation/generation. Confirmation turns
still wait for their reviewed predecessor. Broader arbitrary host endpoints and tool
invocation are not accepted through this command syntax.

The native conversation limit remains 64 turns. Send `/ask new` to explicitly select a
new thread, then ask again after its reset acknowledgement is confirmed sent. This clears
implicit selection and pending review authority and preserves prior threads and native Work.
Queued messages cannot inherit a reset sent after their original receipt. No automatic
rollover silently discards an approval. If an unsent or ambiguous earlier native turn cannot
be inherited, the same reset control starts an independent conversation; it does not retry
the ambiguous send or act on the earlier review.

## Native capabilities

| Existing owner | WhatsApp path | Availability and proof |
| --- | --- | --- |
| Grounded questions, why, clarification, source/record context | Shared ordinary Ask; native saved reads | Installed answering and source grants; native cold/correction/HTTP parity tests |
| All six staff routines: collections, orders, lost_sales, dispatch, management electricity, daily reconciliation | Shared preset preview; delivered same-chat confirm; preset.* fallback | Actual installed choices/role; existing six native preset witnesses; connected Collections chat proof |
| Source mapping review and activation | preset.setup, preset.review_setup, preset.read, preset.confirm | Original accepted sources/method/token; current source replacement invalidates review |
| Staff reply/promise review | preset.reply_review, preset.promise_review | Existing staff case models and role/source checks; adapter does not turn a report into posted payment |
| Monitoring | monitor.read, monitor.control | Native pause/resume only; run_now_available remains false and next_check_at null |
| Record handoffs | follow_up.context/issue/read/share/revoke/accept/update/shared/shared_record | Native named owner, instruction/due date/source snapshot and reviewer visibility; owner-only acceptance/update |
| Work admission and controls | Shared Ask plus work.prepare/submit/read/list/control | Native preparation/Work owner, exact current version/wait; cancel/resume/reply/steer/reconcile validated natively |
| Workflow authoring | Shared teach/reuse/invoice Ask plus workflow.read/command | Native advance/answer/revise_case/revise_method/approve_trial/qualify_case/save_method/cancel; exact review digest/revision |
| Registered table/document/artifact operations | Controlled native Work, work.tools discovery | Existing registered tools, grants, approvals, effect custody; no arbitrary tool execution endpoint |
| Workflow original rows, metrics, attention and brief inputs | workspace.index/detail/setup/case_evidence/metric, attention.read; shared discovery | Current native readers and exact source membership; bounded text delivery, no binary artifact push |
| Attributed own report/correction | Shared Ask, feedback.submit | Native feedback owner, authorized owner scopes, current original Evidence read before delivery |
| Broader Goal/Next/outcome/decision/delegation/scenario/capability management | Only existing configured Ask routes; unsupported direct operations fail before mutation | Not universal host API parity. The selected six-workflow fixture has no Goal/decision/delegation write grants. Capability catalog metadata is enabled but its capability mutation roles are empty; native mutation requests are denied. A broader host must explicitly install corresponding adapters before advertising those actions. |

## Voice, uploads and outcomes

A native microphone transcript is request input, never company Evidence supporting
itself. Its durable media job forwards the same admitted original/transcript to the
shared conversation. Uploaded audio/image/bounded PDF keeps its existing approved
Evidence path; the caption passes those exact admitted IDs into the shared question.
An upload with no caption retains the existing source-summary request and treats its
content as data. Intake-only, unsupported formats and existing finite media allowances
retain their original behavior. No transcription or visual contact is retried merely
because the shared action worker restarts.

The question worker owns the shared reply. The media job consumes its exact confirmed
publication receipt without a second publication. A denied/stale reply is durably
suppressed, with original bytes retained for audit; its media handoff also stops polling.
A fresh status/review turn is the explicit correction path.

A linked native Work remains owned and progressed by the existing installed Work worker.
The WhatsApp outcome worker only polls it; it never executes or resumes Work. A queued
receipt is not completion. When a later native version waits, needs attention or settles,
a deterministic work/version outcome is journaled before publication to the originating
chat. Notifications show native status, assessment/feedback, confirmed operations and
verification, with an exact wait/control reference where applicable. The existing worker
must be running for that host; this adapter does not activate one implicitly.

Outcome messages reuse the edge's exact custody, same-chat/generation guard and durable
send receipt. Kafka acceptance alone does not establish displayed approval or version authority. A committed send with missing acknowledgement is ambiguous: external
exactly-once delivery is not claimed and an uncertain send is not blindly retried.
Kafka acknowledgement loss replays retained identical bytes. Fresh permission/version
checks run before publishing staged replies; stale/protected bytes are terminal-suppressed
and a fresh status/review corrects an interactive reply. A later authorized native Work version can notify automatically, including when its earlier interactive acceptance was suppressed. The initial V1 event uniqueness remains for
legacy replies; additive outcomes use exact native work/version identities.

Independent routine/subscription lifecycle alerts with no native Work reference are
read through their native monitor/workspace status; this change does not create a new
alert scheduler or external staff sender. No WhatsApp binary attachment delivery is added.
No live handset, provider model, actual SAP, production deployment or performance/capacity
qualification was performed for this implementation.

## Provider-free gate

`make test-whatsapp-workspace` checks consolidation first, builds/tests the changed edge
consumer, then runs the shared application, actual native effects, question bridge, media,
outcome/edge custody and role acceptance tests. Configure FYRALIS_TEST_ADMIN_DSN and
FYRALIS_PR1C_ADMIN_URL privately for an owned disposable PostgreSQL lab. The latter is
required for the claimed managed-role acceptance; a skipped role fixture is not that proof.
The outcome integration supplies its own disposable FYRALIS_DATABASE_URL to the exact edge
PostgreSQL test. Never point these destructive fixture helpers at a company database.
