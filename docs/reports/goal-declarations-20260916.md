# Explicit user-created Goals

This extends the source-derived Goal implementation with a callable backend service and
`POST /goals` ASGI adapter. There is no UI in this change. The caller supplies exact desired-state
text and already existing canonical owner/grounding IDs. An explicit declaration does not require
an LLM to infer whether the pursuit exists, and preserves the supplied wording.

## Trust and persistence

The host authenticates the request and supplies its `PrincipalContext` separately. A configured,
trusted owner-specific authorizer resolves the declaring Person and permits declaring for the
selected owner. Reading a company, sharing its name or merely mentioning it confers no permission.
The service denies by default. Actor IDs, principal IDs and authorization grants are not body fields.

The declaration is original Evidence with authenticated provenance. Existing Object binding and
Goal admission/writing establish the same canonical Goal representation used by source-derived
assimilation. A borrowed-connection transaction includes declaration Evidence, bindings, journal,
Goal and source-route acknowledgement. Explicit creation uses command identity rather than a claim
that an incomplete catalog contains no matching pursuit. No new persistence subsystem or migration
is needed. Read and declaration permissions are rechecked on replay.

## Backend integration

Configure `compose_runtime(..., goal_declaration_authorizer=authorize_goal_owner)` and call
`app.goal_declarations.create(authenticated_principal, CreateGoalRequest(...))`. The authorizer
receives `(principal, owner_object_id)` and returns `GoalDeclarationGrant(actor_object_id=...,
required_compartments=...)` only when that authenticated principal is permitted to declare for that
owner; otherwise it returns `None`. The host owns session-to-Person mapping and organizational
permission decisions. This change does not introduce a login system or organizational role engine.

For HTTP, mount `GoalDeclarationHttpApp(app.goal_declarations, authenticate=authenticate_request)`.
The trusted authenticator receives lowercase request headers and returns a validated
`PrincipalContext`, or `None`. Integrate the host's existing credential validation; never construct
that principal from submitted JSON. Cookie-based hosts also retain their existing CSRF/origin policy.

```json
{
  "command_id": "create-atlas-launch-001",
  "owner_object_id": "EXISTING_OWNER_OBJECT_ID",
  "desired_state": "Launch Atlas by September 30, with Legal approval and verified rollback.",
  "grounded_object_ids": ["EXISTING_ATLAS_OBJECT_ID"]
}
```

Send this JSON with `Content-Type: application/json` and the host's normal authentication. A new
Goal returns `201`; an exact retry returns `200` with `replayed: true`. The receipt contains the
Goal version, original declaration Evidence ID and semantic run ID. Preserve `command_id` for
network retries. Reusing it with different content conflicts instead of creating a second Goal.
Independent explicit pursuits use different command IDs, even when their wording happens to match.

Invalid JSON or unexpected fields return `400`; missing authentication `401`; rejected declaration
permission `403`; conflicting command/state `409`; bodies exceeding 64 KiB `413`. Errors expose safe
codes rather than internal exception or credential details. External editing/deletion and UI screens
are not added by this creation-only surface.

## Verification

The focused declaration gate passes 41 tests: six service/database tests, sixteen independent
authorization/privacy tests, and nineteen HTTP tests including real ASGI-to-PostgreSQL creation and
retry. It proves exact wording, authenticated attribution and canonical author lookup, durable
identity across clock/catalog changes, distinct pursuits beyond the bounded catalog limit, and
rollback after binding, publication, route acknowledgement or permission revocation. Private
compartment Objects remain private; named-document-only identity support cannot be published via
a public declaration. Such a declaration fails closed rather than translating document ACLs.

The final affected-path regression gate passes 156 tests covering all Goal tests, the HTTP adapter,
composition, PostgreSQL Retrieval and source authorship. This includes the 41 focused tests.
Full-source Ruff and mypy (177 files), architecture, public contracts and installed-wheel checks pass.
Receipts are under `artifacts/goal-external-declaration-20260916-01`. The initial broad test log is
preserved: three assertions used an incorrect table name, corrected to `evidence.items` and rerun.
The borrowed-connection concurrency defect discovered earlier was repaired before the passing gate.

No existing company database was modified and no provider call was used. This proves local
provider-free behavior, not deployment or production authorization integration. The host must mount
the adapter and supply trusted authentication and owner authorization. The earlier 2,004-test frozen
Goal receipt predates this extension and is not claimed as its full-suite proof.

Added: service, HTTP adapter, narrow explicit admission helper, receipt read API and focused tests.
Modified: composition/public exports, transactional Retrieval bootstrap, contract snapshot and
architecture/usage records. Superseded/retired/deleted: none; signal-derived Goal creation remains
a separate supported input. Schemas, migrations and existing configuration defaults are preserved.
No compatibility flag, dual writer or postponed cleanup was introduced. `todo.md` needs no status
change because no previously deferred item was resumed and no new implementation work was deferred.
UI and external editing/deletion are outside this creation request.
