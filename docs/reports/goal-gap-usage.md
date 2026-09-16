# Goal gap backend usage

Implementation candidate: `codex/goal-layer`. This is a backend surface; no UI, outbound messages,
production activation or existing company database migration is implied.

## Composition and authority

`compose_runtime` exposes `goal_gaps`, `goal_gap_worker`, `goal_clarifications`, and the existing
`goal_declarations`. The host supplies three independent policies:

- `goal_gap_authorizer(principal, goal) -> bool`: spend inference and admit supporting inquiries.
- `goal_gap_worker_authorizer(principal) -> bool`: operate the independent bounded worker.
- `goal_clarification_authorizer(principal, owner_object_id) -> GoalDeclarationGrant | None`:
  submit attributed factual replies. This does not grant Goal revision authority.

`goal_declaration_authorizer` continues to control explicit declared intent, including revision.
All are denied by default. Authenticate the principal server-side; never construct it from request
JSON. Only explicitly operated reader scopes receive automatic views. Readers with different
principals/access contexts never share a privileged cached paragraph.

`goal_gap_config` optionally sets the separate Question budget. By default composition preserves
provider/model settings and uses the current ordinary Question prompt/protocol, even when normal
assimilation uses the native State protocol. Gap synthesis enables only bounded optional metadata,
not State, Goal or Investigation mutation tools inside QA.

## API

Mount `GoalGapHttpApp(app.goal_gaps, authenticate=authenticate,
clarifications=app.goal_clarifications, declarations=app.goal_declarations)` in the host ASGI app.
Cookie-authenticated hosts must supply their normal origin/CSRF policy.

| Request | Behavior |
| --- | --- |
| `GET /goals/{goal_id}` | Goal plus current authorized gap view |
| `GET /goals/{goal_id}/gap` | Gap view alone; never starts inference |
| `GET /goals/{goal_id}/gap/history?limit=32&cursor=...` | Authorized immutable assessments |
| `POST /goals/{goal_id}/gap/refresh` | `{ "command_id": "client-unique-id" }`; queues/coalesces work |
| `GET /goals/{goal_id}/gap/refreshes/{refresh_id}` | Durable status |
| `POST /goals/{goal_id}/gap/refreshes/{refresh_id}/resume` | `{}`; explicit synchronous recovery of known failed work |
| `POST /goals/{goal_id}/gap/clarifications` | Attributed original Evidence, queued for normal ingestion |
| `POST /goals/{goal_id}/revise` | Explicit authorized expected-version intent change |

Clarification body: `command_id`, `assessment_id`, `goal_version_id`, `question_id`, `response_text`.
The question ID is the returned root ID or a returned supporting `investigation_id`. The URL must
match the assessment's Goal. Arbitrary replies remain source claims; they are not automatically
accepted truth or permission to rewrite intent.

Revision body: `command_id`, `goal_id`, `expected_version_id`, `desired_state`, and optional
`grounded_object_ids`. The owner is resolved from the current authorized Goal, not chosen by JSON.
Changing intent creates a new GoalVersion/root and preserves prior assessment history.

An unassessed view has no invented text. `freshness` and `refresh_state` are separate: a failed
refresh does not make an old answer current. Every cached answer is rechecked against its entire
input provenance, including uncited material. A now-inaccessible answer is withheld as unavailable.
Supporting inquiry proposal rejection is independently receipted; it does not discard a valid root.

## Worker and recovery

Call `app.goal_gap_worker.run_once(principal, max_refreshes=1)` from the host's independently
scheduled worker. It consumes exact durable changes, justified due times and bounded current-head
bootstrap; normal ingestion and five-batch Learning do not wait for it. No separate scheduler or
recursive question framework is required.

The operational command `scripts/run_current.py refresh-gaps` uses the existing physical-call
budget/receipts. It requires `--authorize-live`, `--receipts`, tenant/principal/database configuration
and explicit `--gap-owner-object-id` allowlisting. `--max-gap-refreshes` bounds work per invocation.
This command does not implicitly enable continuous operation.

A refresh freezes one Question run and exact GoalVersion. Completed command replay uses no new
model call. A crash after model completion can resume the saved answer before atomic publication.
A result superseded by intent, generation or lease changes cannot advance the current pointer.
Indeterminate provider execution is recorded and never blindly repeated by the automatic worker.

Stop the host worker to roll back activation. Canonical Goal creation, ordinary QA and preserved
history remain usable. Do not remove historical migrations or rewrite qualification receipts.

## Deliberate bounded limits

At most three supporting inquiries are proposed per answer. Inquiry wording can be influenced by
uncited inputs, so admission seeds the complete source closure and retains all visible Object scope.
The existing Investigation seed contract permits eight originals; larger closures reject the inquiry
group while preserving the root answer. No private input is dropped to squeeze under this limit.

Human replies use the existing Evidence access-label representation. A source scope relying on
named-document grants that cannot be represented by that label is rejected rather than widened.
A richer external authorization representation would require separate evidenced design.

An assessment's justified next review time is a scheduling hint, not a second Goal deadline.
Missing observations do not establish failure, and elapsed deadlines do not close Goals.
