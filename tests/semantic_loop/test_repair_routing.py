"""Retained live mixed response, real admission/persistence and explicit repair routing."""

import json
from pathlib import Path

import pytest

from fyralis.app.compose import compose_runtime
from fyralis.foundation import HandleKind, RunId
from fyralis.objects import AddAliasRequest, ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest, ContextObject, make_run_handle
from fyralis.semantic_loop import (
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticPhase,
    SemanticRunRequest,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.belief_reconciliation import (
    BeliefReconciliationOutput,
    ReconciliationSemanticModel,
)
from fyralis.semantic_loop.prompts import STATE_ONLY_PROMPT_VERSION, STATE_ONLY_PROTOCOL_VERSION
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object

FIXTURE = Path(__file__).parent / "fixtures/vector_repair_first_response.json"


def retained_response(request):
    fixture = json.loads(FIXTURE.read_text())
    by_name = {o.canonical_name: o.object.token for o in request.object_catalog}
    tokens = {
        old: by_name[name] for old, name in fixture["object_names"].items() if name in by_name
    }
    tokens.update(
        {old: request.trigger_evidence_handles[0].token for old in fixture["evidence_tokens"]}
    )

    def rebind(value):
        if isinstance(value, list):
            return [rebind(v) for v in value]
        if isinstance(value, dict):
            return {k: tokens.get(v, v) if k == "token" else rebind(v) for k, v in value.items()}
        return value

    return BeliefReconciliationOutput.model_validate_json(json.dumps(rebind(fixture["response"])))


def exercise(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    repair_model,
    *,
    invalid_citation=False,
):
    viewer = principal(tenant)
    company = register_object(
        object_registry, tenant, "Northstar Systems", "company", kind=ObjectKind.ORGANIZATION
    )
    books = [
        register_object(object_registry, tenant, name, "book:" + name, kind=ObjectKind.DOCUMENT)
        for name in ("Kestrel recovery handbook", "Vector operations handbook")
    ]
    for book in books:
        object_registry.add_alias(
            AddAliasRequest(tenant_id=tenant, object_id=book.object_id, alias="handbook"),
            "alias:" + book.canonical_name,
        )
    evidence = commit_evidence(
        evidence_ledger,
        tenant,
        source="team-notes",
        item="clear",
        content=json.loads(FIXTURE.read_text())["source"],
        attributes=(("native_signal_type", "team_chat.events_api.message.event.text"),),
    )
    bind_objects(object_registry, evidence, (books[1],), viewer)
    config = SemanticExecutionConfig(
        company_state_owner_object_id=company.object_id,
        prompt_version=STATE_ONLY_PROMPT_VERSION,
        protocol_version=STATE_ONLY_PROTOCOL_VERSION,
    )

    class FirstResponse:
        calls = 0

        def reconcile_beliefs(self, request):
            self.calls += 1
            assert self.calls == 1, "repair re-entered full-belief projection"
            result = retained_response(request)
            if invalid_citation:
                investigation = result.open_investigations[0].model_copy(
                    update={"materiality": "Reserved citation marker ⟦invalid⟧"}
                )
                result = result.model_copy(update={"open_investigations": (investigation,)})
            return result

    first = FirstResponse()
    app = compose_runtime(
        connection_factory, repair_model, belief_reconciliation_model=first, semantic_config=config
    )
    context = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("vector-repair"),
            trigger_evidence_id=evidence.evidence_id,
        ),
    )
    # The retained failing request exposed both handbooks, even though only Vector was bound.
    # Reproduce that catalog without granting Kestrel any referent binding or State authority.
    context = context.model_copy(
        update={
            "resolved_objects": (
                *context.resolved_objects,
                ContextObject(
                    handle=make_run_handle(
                        tenant, context.snapshot, HandleKind.OBJECT, str(books[0].object_id)
                    ),
                    canonical_name=books[0].canonical_name,
                    kind="document",
                    aliases=("handbook",),
                ),
            )
        }
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        semantic_run_id=context.snapshot.scope_id,
        principal=viewer,
        mode=RunMode.ASSIMILATE,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
        context=context,
        config=config,
    )
    outcome = app.semantic_loop.run(request)
    assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, outcome
    assert outcome.semantic_calls == (2 if invalid_citation else 1)
    state = app.object_states.load_version(tenant, viewer, books[1].object_id, 1)
    assert state is not None and len(state.active_entries) == 1
    # Preserve the accepted proposal's actual content, not a regenerated equivalent.
    assert state.active_entries[0].statement.endswith(
        json.loads(FIXTURE.read_text())["response"]["objects"][0]["beliefs"][0]["statement"]
    )
    assert app.object_states.load_version(tenant, viewer, books[1].object_id, 2) is None
    assert app.object_states.load_version(tenant, viewer, company.object_id, 1) is None
    assert app.semantic_loop.run(request) == outcome.model_copy(update={"replayed": True})
    return app, request, outcome


@pytest.mark.parametrize("invalid_citation", [False, True])
def test_retained_vector_state_survives_investigation_repair(
    connection_factory,
    evidence_ledger,
    object_registry,
    tenant,
    invalid_citation,
):
    class Repair:
        calls = 0

        def deliberate(self, request):
            self.calls += 1
            assert request.phase == SemanticPhase.SEMANTIC_REPAIR
            scope = request.repair_scope
            assert scope.original_ordinals == (2,)
            assert scope.invalid_calls[0].tool == "open_investigation"
            assert len(scope.frozen_siblings) == 1
            assert scope.frozen_siblings[0].ordinal == 1
            assert scope.frozen_siblings[0].tool == "update_object_state"
            provider = CodexCliProvider(CodexCliConfig())

            class NoBeliefs:
                def reconcile_beliefs(self, value):
                    raise AssertionError("belief path called")

            model = ReconciliationSemanticModel(NoBeliefs(), provider)
            payload = model.render_payload(request)
            assert payload == provider.render_payload(request)
            assert model.render_prompt(request) == provider.render_prompt(request)
            assert payload["repair_scope"]["frozen_siblings"][0]["ordinal"] == 1
            assert payload["repair_scope"]["invalid_calls"][0]["tool"] == "open_investigation"
            return SemanticTurnResponse(calls=())  # Drop only the rejected investigation.

    repair = Repair()
    exercise(
        connection_factory,
        evidence_ledger,
        object_registry,
        tenant,
        repair,
        invalid_citation=invalid_citation,
    )
    assert repair.calls == int(invalid_citation)
