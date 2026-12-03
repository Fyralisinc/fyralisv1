"""Normal reconciliation must retain the same authority boundary as admission."""

import json

import jsonschema
import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers.codex_cli import (
    _belief_reconciliation_payload,
    _call_schema,
    _compact_object_local_state,
    _compact_repair_scope,
    _compact_semantic_call,
    _parse_transport_call,
    _parse_transport_response,
)
from fyralis.providers.identity_wire import ReconciliationDelta
from fyralis.semantic_loop import (
    ObjectLocalStateEntryHandle,
    ObjectLocalStateRevisionSupportMode,
    SemanticPhase,
    StateEntryAdd,
    StateEntryKeep,
    StateEntryRevision,
    StateEntrySupport,
    UpdateObjectStateCall,
)
from fyralis.semantic_loop.belief_reconciliation import _belief_context
from fyralis.semantic_loop.object_states import CapabilityAssessment, ObjectLocalStateLifecycle
from fyralis.semantic_loop.runtime import _recombine_repair, _repair_needed_for_issues
from fyralis.semantic_loop.types import (
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    SemanticToolName,
)
from tests.support.providers_belief_reconciliation import BELIEF, _request
from tests.support.providers_codex_cli import _request as _generic_request


@pytest.mark.parametrize("mode", ["observed", "synthesized"])
def test_formation_survives_adapter_primary_delta_and_repair(mode):
    lineage = (
        {}
        if mode == "observed"
        else {"entry_version_id": "version-1", "learning_receipt_digest": "a" * 64}
    )
    entry = ObjectLocalStateEntryContext(
        entry=BELIEF,
        dimension="What constrains delivery?",
        statement="Review gates delivery.",
        formation_mode=mode,
        capability=(
            CapabilityAssessment(strength="strong", confidence="medium")
            if mode == "synthesized"
            else None
        ),
        **lineage,
    )
    request = _request()
    owner = request.objects[0].model_copy(update={"beliefs": (_belief_context(entry),)})
    request = request.model_copy(update={"objects": (owner,)})
    packet = _belief_reconciliation_payload(request)
    assert packet["objects"][0]["current_beliefs"][0]["formation_mode"] == mode
    delta = ReconciliationDelta({"objects": []})
    changed = delta.update(packet)
    assert changed["objects"]["upsert"][0]["current_beliefs"][0]["formation_mode"] == mode
    repair = _compact_object_local_state(
        {
            "object_handle": owner.object.model_dump(mode="json"),
            "entries": [entry.model_dump(mode="json")],
        }
    )
    assert ("synthesized" in repair["entries"][0].get("status", "")) == (mode == "synthesized")
    if mode == "observed":
        assert "status" not in repair["entries"][0]

    for value in (
        packet["objects"][0]["current_beliefs"][0],
        changed["objects"]["upsert"][0]["current_beliefs"][0],
        repair["entries"][0],
    ):
        if mode == "synthesized":
            assert value["capability"] == {"strength": "strong", "confidence": "medium"}
        else:
            assert "capability" not in value
    catalog = _compact_object_local_state(
        {
            "object_handle": owner.object.model_dump(mode="json"),
            "entries": [
                entry.model_copy(update={"presentation": "catalog"}).model_dump(mode="json")
            ],
        },
        read_only=True,
    )
    assert catalog["entries"][0]["presentation"] == "catalog"
    detailed_read = _compact_object_local_state(
        {
            "object_handle": owner.object.model_dump(mode="json"),
            "entries": [entry.model_dump(mode="json")],
        },
        read_only=True,
    )
    assert detailed_read["entries"][0]["status"] == (
        "read_only_synthesized_governing_state"
        if mode == "synthesized"
        else "read_only_current_state"
    )
    assert catalog["entries"][0].get("capability") == repair["entries"][0].get("capability")


@pytest.mark.parametrize("lifecycle", list(ObjectLocalStateLifecycle))
@pytest.mark.parametrize("contextual", [False, True], ids=["empty", "issued-context"])
def test_generic_repair_projection_round_trips_issued_schema_without_losing_meaning(
    lifecycle, contextual
):
    """A shown repair must be returnable through the real codec, preserving frozen meaning."""
    turn = _generic_request()
    owner = turn.context.resolved_objects[0]
    other = owner.model_copy(
        update={
            "handle": RunHandle(kind=HandleKind.OBJECT, token="platform"),
            "canonical_name": "Platform",
        }
    )
    call = UpdateObjectStateCall(
        object=owner.handle,
        add=(
            StateEntryAdd(
                lifecycle=lifecycle,
                dimension="What is Atlas approval status?",
                statement="Atlas is approved.",
                basis_evidence_handles=turn.context.trigger.evidence_handles,
                contextual_objects=(other.handle,) if contextual else (),
            ),
        ),
    )
    sibling = call.model_copy(update={"object": other.handle})
    pending = _repair_needed_for_issues(
        (call, sibling),
        [(1, "invalid_object_state_update")],
        (SemanticToolName.UPDATE_OBJECT_STATE, SemanticToolName.ABSTAIN),
    ).pending
    turn = turn.model_copy(
        update={
            "phase": SemanticPhase.SEMANTIC_REPAIR,
            "allowed_tools": pending.scope.allowed_replacement_tools,
            "repair_scope": pending.scope,
            "object_state_target_handles": (owner.handle, other.handle),
            "context": turn.context.model_copy(update={"resolved_objects": (owner, other)}),
        }
    )
    projection = _compact_repair_scope(pending.scope.model_dump(mode="json"))
    wire = projection["invalid_calls"][0]
    schema_errors = [
        error.message
        for error in jsonschema.Draft202012Validator(
            _call_schema(turn, SemanticToolName.UPDATE_OBJECT_STATE)
        ).iter_errors(wire)
    ]
    decoded = None
    decode_error = None
    try:
        decoded = _parse_transport_response(turn, json.dumps({"calls": [wire]}).encode())
    except (ValueError, TypeError, KeyError) as error:
        decode_error = str(error)
    assert not schema_errors and decode_error is None, {
        "schema": schema_errors,
        "decoder": decode_error,
    }
    assert decoded is not None
    combined = _recombine_repair(pending, decoded.calls)
    assert combined == (call, sibling)
    assert combined[0].add[0].lifecycle == lifecycle
    assert combined[0].add[0].contextual_objects == call.add[0].contextual_objects


def _revision_turn():
    turn = _generic_request()
    owner = turn.context.resolved_objects[0]
    other = owner.model_copy(update={"handle": RunHandle(kind=HandleKind.OBJECT, token="platform")})
    entry = ObjectLocalStateEntryContext(
        entry=ObjectLocalStateEntryHandle(token="atlas-approval"),
        dimension="approval",
        statement="Atlas is awaiting approval.",
    )
    return (
        turn.model_copy(
            update={
                "object_state_target_handles": (owner.handle,),
                "object_local_states": (
                    ObjectLocalStateContext(object_handle=owner.handle, entries=(entry,)),
                ),
                "context": turn.context.model_copy(update={"resolved_objects": (owner, other)}),
            }
        ),
        owner,
        other,
        entry,
    )


def test_generic_revision_context_and_legacy_defaults_use_the_same_codec():
    turn, owner, other, entry = _revision_turn()
    call = UpdateObjectStateCall(
        object=owner.handle,
        revise=(
            StateEntryRevision(
                entry=entry.entry,
                support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                statement="Atlas approval awaits the Platform review.",
                basis_evidence_handles=turn.context.trigger.evidence_handles,
                contextual_objects=(other.handle,),
            ),
        ),
    )
    wire = _compact_semantic_call(call.model_dump(mode="json"))
    jsonschema.validate(wire, _call_schema(turn, SemanticToolName.UPDATE_OBJECT_STATE))
    assert wire["revise"][0]["contextual_objects"] == [other.handle.token]
    assert _parse_transport_call(turn, "update_object_state", wire) == call
    # Old saved inputs predate optional metadata, not the authority check for new references.
    wire["revise"][0].pop("contextual_objects")
    wire["revise"][0].pop("epistemic_form")
    assert _parse_transport_call(turn, "update_object_state", wire).revise[0] == (
        call.revise[0].model_copy(update={"contextual_objects": ()})
    )
    addition = StateEntryAdd(
        dimension="approval",
        statement="Atlas is approved.",
        basis_evidence_handles=turn.context.trigger.evidence_handles,
    )
    wire = _compact_semantic_call(
        UpdateObjectStateCall(object=owner.handle, add=(addition,)).model_dump(mode="json")
    )
    wire["add"][0].pop("lifecycle")
    wire["add"][0].pop("contextual_objects")
    assert _parse_transport_call(turn, "update_object_state", wire).add == (addition,)


@pytest.mark.parametrize("operation", ["add", "revise"])
@pytest.mark.parametrize(
    "invalid", [None, ["not-issued"], [{"kind": "object", "token": "platform"}]]
)
def test_generic_context_metadata_rejects_invalid_or_unissued_input(operation, invalid):
    turn, owner, _, entry = _revision_turn()
    item = {
        "epistemic_form": "governing_fact",
        "statement": "Atlas is approved.",
        "basis_evidence_handles": [h.token for h in turn.context.trigger.evidence_handles],
        "contextual_objects": invalid,
    }
    if operation == "add":
        item.update(dimension="approval", lifecycle="continuous")
    else:
        item.update(entry=entry.entry.token, support_mode="replace")
    wire = {
        "tool": "update_object_state",
        "object": owner.handle.token,
        "add": [],
        "revise": [],
        "close": [],
        "support": [],
        "keep": [],
    }
    wire[operation] = [item]
    assert list(
        jsonschema.Draft202012Validator(
            _call_schema(turn, SemanticToolName.UPDATE_OBJECT_STATE)
        ).iter_errors(wire)
    )
    with pytest.raises((TypeError, ValueError)):
        _parse_transport_call(turn, "update_object_state", wire)


@pytest.mark.parametrize("lifecycle", [None, "one_off"])
def test_generic_add_rejects_invalid_lifecycle(lifecycle):
    turn, owner, _, _ = _revision_turn()
    wire = _compact_semantic_call(
        UpdateObjectStateCall(
            object=owner.handle,
            add=(
                StateEntryAdd(
                    dimension="approval",
                    statement="Approved.",
                    basis_evidence_handles=turn.context.trigger.evidence_handles,
                ),
            ),
        ).model_dump(mode="json")
    )
    wire["add"][0]["lifecycle"] = lifecycle
    assert list(
        jsonschema.Draft202012Validator(
            _call_schema(turn, SemanticToolName.UPDATE_OBJECT_STATE)
        ).iter_errors(wire)
    )
    with pytest.raises((TypeError, ValueError)):
        _parse_transport_call(turn, "update_object_state", wire)


def test_generic_repair_compacts_support_and_keep_without_erasing_assessment():
    turn, owner, _, entry = _revision_turn()
    kept = entry.model_copy(update={"entry": ObjectLocalStateEntryHandle(token="atlas-kept")})
    turn = turn.model_copy(
        update={
            "object_local_states": (
                turn.object_local_states[0].model_copy(update={"entries": (entry, kept)}),
            ),
            "required_state_review_entry_handles": (kept.entry,),
        }
    )
    call = UpdateObjectStateCall(
        object=owner.handle,
        support=(
            StateEntrySupport(
                entry=entry.entry,
                evidence_handle=turn.context.trigger.evidence_handles[0],
                reason="The independent source supports the same approval scope.",
            ),
        ),
        keep=(
            StateEntryKeep(
                entry=kept.entry,
                reason="The visible update does not change this answer.",
                reconsidered_evidence_handles=turn.context.trigger.evidence_handles,
            ),
        ),
    )
    wire = _compact_semantic_call(call.model_dump(mode="json"))
    jsonschema.validate(wire, _call_schema(turn, SemanticToolName.UPDATE_OBJECT_STATE))
    assert _parse_transport_call(turn, "update_object_state", wire) == call


@pytest.mark.parametrize("restart", [False, True])
def test_generic_codec_corrects_then_publishes_metadata_and_cold_replays(
    connection_factory, instant, tenant, restart
):
    from fyralis.evidence import EvidenceLedger
    from fyralis.foundation import FrozenClock, RunId
    from fyralis.memory import MemoryLedger
    from fyralis.objects import ObjectRegistry
    from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval
    from fyralis.semantic_loop import (
        PostgresObjectLocalStateStore,
        PostgresRunJournal,
        SemanticDisposition,
        SemanticLoop,
        SemanticTurnResponse,
        StateAddWithdrawal,
        TrustedAdmission,
    )
    from tests.retrieval.conftest import (
        bind_objects,
        commit_evidence,
        principal,
        register_object,
    )
    from tests.support.semantic_loop_runtime_repair_projection import _request as run_request

    clock = FrozenClock(instant)
    evidence_ledger = EvidenceLedger(connection_factory, clock=clock)
    object_registry = ObjectRegistry(connection_factory, evidence_ledger, clock=clock)
    memory_ledger = MemoryLedger(connection_factory, clock=clock)
    viewer = principal(tenant)
    owner = register_object(object_registry, tenant, "Atlas", "codec-atlas")
    platform = register_object(object_registry, tenant, "Platform", "codec-platform")
    source = commit_evidence(
        evidence_ledger,
        tenant,
        source="codec",
        item="approval",
        attributes=(("native_signal_type", "architecture_decisions.adr.decision"),),
        content="Atlas approval for this release depends on Platform review.",
    )
    bind_objects(object_registry, source, (owner, platform), viewer)
    retrieval = PostgresRetrieval(connection_factory)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("codec-full-flow"),
            trigger_evidence_id=source.evidence_id,
        ),
    )
    handles = {o.canonical_name: o.handle for o in context.resolved_objects}
    neighbor = StateEntryAdd(
        lifecycle=ObjectLocalStateLifecycle.EPISODIC,
        dimension="release approval",
        statement="Atlas release approval awaits Platform review.",
        basis_evidence_handles=context.trigger.evidence_handles,
        contextual_objects=(handles["Platform"],),
    )
    unsupported = StateEntryAdd(
        dimension="retention",
        statement="Atlas retention is unresolved.",
        basis_evidence_handles=(RunHandle(kind=HandleKind.EVIDENCE, token="not-issued"),),
    )
    original = UpdateObjectStateCall(object=handles["Atlas"], add=(neighbor, unsupported))
    withdrawal = StateAddWithdrawal(
        dimension=unsupported.dimension, reason="The proposed retention source was never issued."
    )

    class PausedBeforeCorrection(RuntimeError):
        pass

    class Model:
        def __init__(self, pause=False):
            self.pause = pause
            self.calls = 0

        def preflight(self, turn):
            if self.pause and turn.phase == SemanticPhase.SEMANTIC_REPAIR:
                raise PausedBeforeCorrection("Retain the rejected proposal for restart")

        def deliberate(self, turn):
            self.calls += 1
            if turn.phase != SemanticPhase.SEMANTIC_REPAIR:
                # The ordinary model boundary admits typed proposals; this deliberately
                # unissued basis exercises real admission, not an injected retired error.
                return SemanticTurnResponse(calls=(original,))
            assert turn.repair_scope.invalid_calls == (original,)
            assert turn.repair_scope.issues
            wire = _compact_repair_scope(turn.repair_scope.model_dump(mode="json"))[
                "invalid_calls"
            ][0]
            wire["add"] = wire["add"][:1]
            wire["withdraw_add"] = [withdrawal.model_dump(mode="json")]
            jsonschema.validate(wire, _call_schema(turn, SemanticToolName.UPDATE_OBJECT_STATE))
            decoded = _parse_transport_response(turn, json.dumps({"calls": [wire]}).encode())
            assert decoded.calls[0].add == (neighbor,)
            return decoded

    def loop(model):
        return SemanticLoop(
            model,
            retrieval,
            retrieval,
            TrustedAdmission(evidence_ledger, object_registry),
            memory_ledger,
            PostgresRunJournal(connection_factory, clock=FrozenClock(instant)),
            object_state_store=PostgresObjectLocalStateStore(
                connection_factory, clock=FrozenClock(instant)
            ),
        )

    request = run_request(tenant, viewer, context)
    if restart:
        paused = Model(pause=True)
        with pytest.raises(PausedBeforeCorrection):
            loop(paused).run(request)
        assert paused.calls == 1
    model = Model()
    outcome = loop(model).run(request)
    assert outcome.disposition == SemanticDisposition.COMPLETED_WITH_WRITES, outcome
    assert outcome.semantic_repairs == 1 and model.calls == (1 if restart else 2)
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    state = store.load_version(tenant, viewer, owner.object_id, 1)
    assert len(state.active_entries) == 1
    entry = state.active_entries[0]
    assert entry.lifecycle == ObjectLocalStateLifecycle.EPISODIC
    assert entry.contextual_object_ids == (platform.object_id,)
    assert (entry.dimension, entry.statement) == (neighbor.dimension, neighbor.statement)

    class ForbiddenProvider:
        def deliberate(self, _turn):
            raise AssertionError("Cold replay cannot dispatch a provider")

    assert loop(ForbiddenProvider()).run(request).replayed
    assert store.load_version(tenant, viewer, owner.object_id, 1) == state
