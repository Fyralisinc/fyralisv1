# Goal layer operational usage

The Goal layer is a supported explicit capability of the existing runtime. It shares Identity,
Search, Assimilation, admission and journal recovery with Object State. Default composition and
`run_current.py assimilate` retain their existing capabilities; `--goals` enables declared Goal
proposals for that invocation. This selection is not a second service or alternate storage path.
See the [implementation plan](../plans/fyralis-v1-goal-layer.md) for the gates and proof boundary.

## Inspect the resolved selection

From the repository, with its normal Python dependencies installed:

```sh
uv run python scripts/run_current.py inspect --goals
```

Inspection performs no database or provider calls. Its JSON includes
`normal_write_capabilities: ["goal", "object_state", "search"]`, `goal_contract_version: "goal-v1"`,
the selected prompt/protocol, provider configuration and conversation allowances.
Without `--goals`, the Goal capability is absent. The option is accepted only for `inspect` and
`assimilate`; Learning and question answering do not receive Goal write authority.

## Assimilate held source Evidence

The selected database must already have the repository's complete migration bundle, including
`semantic_runs/043_goals.sql`, `044_goal_rejection_scope.sql` and `045_goal_lookup_receipts.sql`. Use the existing authorized migration process for that database;
the command does not silently apply schema changes. Existing company databases were not migrated
by the implementation work.

Use one to eight distinct fresh Evidence IDs already held by `append_for_identity`, the actual
principal and compartments, and a new receipt directory:

```sh
uv run python scripts/run_current.py assimilate --goals \
  --tenant TENANT_ID --principal PRINCIPAL_ID \
  --source HELD_EVIDENCE_ID \
  --authorize-live --receipts artifacts/goal-assimilation-unique-run
```

Set `FYRALIS_DATABASE_URL` through the normal environment. Repeat `--source` and `--compartment`
when needed. Existing model, reasoning, timeout and conversation-budget options still apply.
`--authorize-live` explicitly authorizes this invocation's provider work; `--goals` alone does not.
Changing capability selection does not retroactively process already acknowledged sources.

`configuration.json` records the resolved capabilities and Goal contract. `invocation.json`
records the selection, principal and sources. Existing request/schema, response, event and usage
receipts retain provider provenance. `result.json` contains the shared batch result; successful Goal
versions are at `batch.terminal_outcome.goal_receipt.versions`. Each includes its stable `goal_id`,
version, publication sequence, complete Evidence support and operation provenance. A Goal rejection
appears in `batch.terminal_outcome.goal_rejection`; valid State can still commit independently.
Inspect both the batch outcome and its Goal disposition rather than interpreting a State write as
proof that a Goal revision succeeded.

Direct application callers use the same composition option:

```python
from fyralis.app import compose_runtime
from fyralis.semantic_loop import RunCapability

app = compose_runtime(
    connect,
    provider,
    identity_model=provider,
    belief_reconciliation_model=provider,
    normal_write_capabilities=frozenset({
        RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL,
    }),
)
```

Supply the applicable current semantic/provider configuration as with other application callers.
There is no direct free-text Goal write endpoint: declarations remain provenance-bearing Evidence
and pass through issued Object/Evidence grounding and trusted admission.

## Ask about a persisted Goal

The composed `app.answering` service accepts a selected Goal through the existing question API.
It checks authorization, supplies Goal orientation, executes ordinary Evidence-backed answering,
and rechecks the selected Goal before release. Question runs receive Search and Answer capabilities.

```python
from fyralis.answering import QuestionRequest
from fyralis.foundation import RunId
from fyralis.semantic_loop import SemanticExecutionConfig

request = QuestionRequest(
    tenant_id=principal.tenant_id,
    principal=principal,
    question_run_id=RunId("unique-goal-question-run"),
    question="What changed that affects this pursuit, and what remains unresolved?",
    goal_id=goal_id,  # Stable ID from an authorized Goal receipt or scoped store read.
    config=SemanticExecutionConfig(
        provider_id=app.config.provider_id, model_version=app.config.model_version,
    ),
)
answer = app.answering.ask(request)
print(answer.rendered_text)
```

The result includes `goal_id`, `goal_version_id`, `goal_publication_sequence`, the Retrieval
`snapshot`, citations, Search coverage and `goal_processing_warnings`. Authorized rejected updates
in the pursuit's Object scope produce a conservative warning that the stored target may be stale,
even if valid State committed in the same run. Private source support does not leak through this
warning; final release rechecks its visibility and stability. It is a scope warning, not proof of
an exact Goal match, and later unrelated writes do not silently clear it. Preserve both snapshot and Goal publication pin when
replaying the same question run:

```python
replayed = app.answering.ask(request.model_copy(update={
    "snapshot": answer.snapshot,
    "goal_publication_sequence": answer.goal_publication_sequence,
}))
```

Use a new question run ID for a fresh current view. Replay still requires current authorization.
A closed Goal is described as an ended pursuit. Goals are derived intent, not independent Evidence
or permission to execute business actions; factual answer claims continue to require original
Evidence citations.

## Current bounds

Only declared Goals are admitted. Goal catalogs are bounded; truncation or hidden support makes
coverage incomplete, and incomplete coverage cannot justify ADD. Search can expand Object scope
and retrieve relevant Goals at the original publication watermark. This does not claim unlimited
catalog pagination or automatic duplicate resolution.

Revisions preserve identity and history. Deadline changes do not change independent customer
promises or forecasts. Replacement support and inherited support are explicit. Current document
revision/access and current Object grounding are rechecked; an inaccessible or invalidated
predecessor fails closed. No privileged repair of hidden history, inferred strategy publication,
automatic action execution, persistent contribution graph or automatic State backfill is included.
The qualification reports state what was mechanically tested and what was exercised by live models;
explicit capability availability does not establish broad semantic quality or production deployment.

## Adopt a Goal without retaining an exact duplicate State target

Adoption is an explicit reviewed API, not a migration or background synchronization. First admit
the Goal normally. An authorized human then identifies each exact current State entry that says
only the same desired target. Do not select independent commitments, forecasts, progress facts,
constraints, or historical observations merely because they mention the pursuit.

Read the authorized Goal and State records, save a normal `SemanticRunRequest` with a new run ID
and frozen Retrieval context containing the original supporting Evidence, and save this selection:

```python
from fyralis.semantic_loop import (
    GoalAdoptionSelection, ReviewedGoalDuplicate, adopt_reviewed_goal_duplicates,
)

selection = GoalAdoptionSelection(
    goal_id=goal.goal_id,
    expected_goal_version_id=goal.version_id,
    duplicates=(ReviewedGoalDuplicate(
        object_id=state.object_id,
        state_version=state.state_version,
        entry_version_id=redundant_entry.entry_version_id,
        redundant_current_target_only=True,
        reason="Reviewed as the same target; the separate forecast and commitments remain.",
    ),),
)
outcome = adopt_reviewed_goal_duplicates(
    runtime=app.semantic_loop, goals=app.goals, states=app.object_states,
    evidence=app.retrieval, request=review_request, selection=selection,
)
```

The request must use the current State-capable composition/configuration and the same principal
who reviewed the source-backed records. Preserve its exact serialized bytes and the selection for
retry. The API checks the active Goal's expected version, the frozen Object State version, each
selected entry's expected version and original support access. After State context construction,
it rechecks the exact current Goal and its full support immediately before accepting the closures.
It submits ordinary
`no_longer_current` State closures through the existing journal, admission and version-fenced
State writer. The closure reason records the retained Goal and the review reason; the original
Evidence remains the basis. Other issued entries are kept, and old State versions remain readable
under their normal authorization rules.

The bound is 16 explicitly selected entries on four grounded Objects. Synthesized State requires
its existing Learning governance and is rejected by this cleanup API. There is no lexical duplicate
matching, bulk backfill, automatic cleanup, provider call, or Goal mutation. Changed or unissued
versions fail closed. Retry rechecks original support authorization before returning a saved receipt;
a different selection cannot reuse the same run ID. Inspect the returned disposition and State
receipt, since ordinary admission can reject a reviewed closure. No existing company data was
cleaned up during implementation.


Selected-Goal answers now include `goal_history_version_ids` and `goal_history_complete`.
They show bounded authorized target history (eight versions / 8,000 characters); partial history
is disclosed in coverage. Exact replay pins the returned Goal publication and Retrieval snapshot.
The ordinary/native/shared Goal capability also supplies `lookup_goals` for scoped catalog pages
and issued-Goal history. Its cursors are run-local and must be returned unchanged for the same query.
A fully paged owner scope can establish absence for that owner; incomplete/hidden scopes cannot.


## Create a Goal from an external application

Use `app.goal_declarations.create(authenticated_principal, CreateGoalRequest(...))` or mount
`GoalDeclarationHttpApp` for `POST /goals`. Configure the host's trusted owner-specific authorizer;
creation is denied by default. No model call is required. See the [request schema, authentication,
retry behavior and proof](goal-declarations-20260916.md).
