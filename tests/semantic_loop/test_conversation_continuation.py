"""An external conversation uses the real journal, admission, writer and retry loop."""

import pytest

from fyralis.app import compose_runtime
from fyralis.providers import ScriptedProvider
from fyralis.semantic_loop import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    RunCapability,
    SemanticDisposition,
    SemanticModelProtocolError,
    SemanticRunConflict,
    SemanticTurnResponse,
    StateEntryAdd,
    UpdateObjectStateCall,
)
from tests.support.semantic_loop_runtime_loop import _run_request, _seed_assimilation


@pytest.fixture
def continuation(connection_factory, tenant):
    provider = ScriptedProvider(())
    app = compose_runtime(connection_factory, provider)
    context, viewer, trigger = _seed_assimilation(
        app.retrieval, app.evidence, app.objects, tenant, run_id="external-conversation"
    )
    request = _run_request(tenant, viewer, context).model_copy(
        update={
            "capabilities": frozenset({RunCapability.SEARCH, RunCapability.OBJECT_STATE}),
            "config": _run_request(tenant, viewer, context).config.model_copy(
                update={
                    "prompt_version": STATE_ONLY_PROMPT_VERSION,
                    "protocol_version": STATE_ONLY_PROTOCOL_VERSION,
                }
            ),
        }
    )
    return app, provider, request, trigger


def test_continuation_commits_state_and_terminal_replay_is_call_free(continuation):
    app, provider, request, trigger = continuation
    with app.semantic_loop.conversation(request) as conversation:
        assert conversation.turn is not None
        turn = conversation.turn.current_turn()
        assert turn.object_state_target_handles
        conversation.accept(
            SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=turn.object_state_target_handles[0],
                        add=(
                            StateEntryAdd(
                                dimension="approval",
                                statement="Atlas is approved.",
                                basis_evidence_handles=(trigger,),
                            ),
                        ),
                    ),
                )
            )
        )
        assert conversation.outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
        receipt = conversation.outcome.object_state_receipt
        assert app.semantic_loop.run(request).replayed  # Completed receipts need no new lease.
        with pytest.raises(SemanticRunConflict, match="already completed"):
            conversation.accept(SemanticTurnResponse(calls=()))
    with app.semantic_loop.conversation(request) as replay:
        assert replay.turn is None
        assert replay.outcome.replayed
        assert replay.outcome.object_state_receipt == receipt
    assert not provider.requests


def test_abandonment_releases_lease_and_preserves_indeterminate_attempt(continuation):
    app, provider, request, _ = continuation
    with app.semantic_loop.conversation(request) as conversation:
        assert conversation.turn is not None
    with app.semantic_loop.conversation(request) as replay:
        assert replay.turn is None
        assert replay.outcome.disposition == SemanticDisposition.FAILED_RETRYABLE
        assert replay.outcome.error_code == "provider_call_indeterminate"
    assert not provider.requests


def test_protocol_failure_uses_existing_correction_budget(continuation):
    app, provider, request, _ = continuation
    with app.semantic_loop.conversation(request) as conversation:
        conversation.fail(SemanticModelProtocolError(("bad_json",)))
        # Budget may yield a correction or exhaust; either is the ordinary journal behavior.
        assert conversation.turn is not None
        assert conversation.turn.request.protocol_issues[0].code == "bad_json"
        conversation.fail(RuntimeError("provider disconnected"))
        assert conversation.outcome.disposition == SemanticDisposition.FAILED_RETRYABLE
    assert not provider.requests


def test_new_identity_flows_into_real_state_writer_without_provider_launch(
    connection_factory, tenant
):
    from fyralis.foundation import RunId
    from fyralis.objects import IdentityService
    from fyralis.retrieval import BootstrapMode, BootstrapRequest
    from tests.retrieval.conftest import commit_evidence
    from tests.support.objects_identity_service import NewProject
    from tests.support.objects_postgres_registry import _principal

    provider = ScriptedProvider(())
    app = compose_runtime(connection_factory, provider)
    trigger = commit_evidence(
        app.evidence,
        tenant,
        content="Start Lantern.",
        item="lantern",
        source="decisions",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
    )
    viewer = _principal(tenant)
    bootstrap = BootstrapRequest(
        mode=BootstrapMode.ASSIMILATION,
        scope_id=RunId("identity-continuation"),
        trigger_evidence_id=trigger.evidence_id,
    )
    before = app.retrieval.bootstrap(tenant, viewer, bootstrap)
    identity_model = NewProject()
    service = IdentityService(connection_factory, app.evidence, app.objects, identity_model)
    prepared = service.prepare(tenant, viewer, trigger.evidence_id, "joint")
    output = NewProject().identify(prepared.context)
    accepted = service.apply_prepared(tenant, viewer, trigger.evidence_id, "joint", output)
    checkpoint = service.checkpoint(tenant, viewer, "joint")
    assert checkpoint.object_before == before.snapshot.object_cutoff_version
    assert checkpoint.binding_before == before.snapshot.binding_cutoff_sequence
    after_snapshot = before.snapshot.model_copy(
        update={
            "object_cutoff_version": checkpoint.object_after,
            "binding_cutoff_sequence": checkpoint.binding_after,
        }
    )
    context = app.retrieval.bootstrap(
        tenant, viewer, bootstrap.model_copy(update={"snapshot": after_snapshot})
    )
    assert context.snapshot.evidence_cutoff_sequence == before.snapshot.evidence_cutoff_sequence
    assert context.snapshot.semantic_cutoff_version == before.snapshot.semantic_cutoff_version
    from fyralis.semantic_loop import SemanticExecutionConfig
    from fyralis.semantic_loop.prompts import STATE_ONLY_PROMPT_VERSION, STATE_ONLY_PROTOCOL_VERSION

    request = _run_request(tenant, viewer, context).model_copy(
        update={
            "capabilities": frozenset({RunCapability.OBJECT_STATE}),
            "config": SemanticExecutionConfig(
                prompt_version=STATE_ONLY_PROMPT_VERSION,
                protocol_version=STATE_ONLY_PROTOCOL_VERSION,
                max_search_rounds=0,
            ),
        }
    )
    with app.semantic_loop.conversation(request) as conversation:
        turn = conversation.turn.current_turn()
        assert len(turn.object_state_target_handles) == 1
        conversation.accept(
            SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=turn.object_state_target_handles[0],
                        add=(
                            StateEntryAdd(
                                dimension="project initiation",
                                statement="Lantern has started.",
                                basis_evidence_handles=context.trigger.evidence_handles,
                            ),
                        ),
                    ),
                )
            )
        )
        outcome = conversation.outcome
        assert outcome is not None, conversation.turn.request.repair_scope
        assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES
    assert service.apply_prepared(tenant, viewer, trigger.evidence_id, "joint", output) == accepted
    assert app.semantic_loop.run(request).object_state_receipt == outcome.object_state_receipt
    assert identity_model.calls == 0 and not provider.requests
