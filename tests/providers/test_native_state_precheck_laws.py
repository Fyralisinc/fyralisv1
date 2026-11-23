"""Pure actual precheck/parser/compiler laws; no persistence or identity writer."""

import copy
import json
from types import SimpleNamespace

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import HandleKind, ObjectId, RunHandle
from fyralis.providers.codex_cli import _parse_belief_reconciliation_response
from fyralis.retrieval import make_run_handle
from fyralis.semantic_loop import (
    ObjectLocalStateContext,
    ObjectLocalStateEntryContext,
    RunCapability,
    SemanticToolName,
    reconciliation_request,
    resolve_initial_state,
)
from fyralis.semantic_loop.admission import TrustedAdmission
from fyralis.semantic_loop.belief_reconciliation import (
    ReconciledObject,
    compile_reconciliation,
)
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateEntryHandle,
    ObjectLocalStateRevisionSupportMode,
)
from fyralis.semantic_loop.tools import (
    StateEntryClosure,
    StateEntryKeep,
    StateEntryRevision,
    StateEntrySupport,
    UpdateObjectStateCall,
)
from tests.support.providers_native_belief_search import native_turn
from tests.support.providers_shared_identity_core import final


def validated_turn(turn):
    # Runtime protocol metadata is intentionally excluded from saved model JSON.
    return type(turn).model_validate_json(
        json.dumps(
            {
                **turn.model_dump(mode="json"),
                "protocol_version": turn.protocol_version,
            }
        )
    )


def law_case(*, scope="direct", synthesized=False, required=True):
    turn = native_turn()
    owner = turn.object_state_target_handles[0]
    other = RunHandle(kind=HandleKind.OBJECT, token="h_other_owner")
    entry = ObjectLocalStateEntryContext(
        entry=ObjectLocalStateEntryHandle(token="olste_required"),
        dimension="Required fact?",
        statement="Old required answer.",
        **(
            {
                "formation_mode": "synthesized",
                "entry_version_id": "synth-v1",
                "learning_receipt_digest": "a" * 64,
            }
            if synthesized
            else {}
        ),
    )
    turn = turn.model_copy(
        update={
            "object_state_target_handles": (owner, other),
            "object_dossiers": (),
            "required_state_review_entry_handles": (entry.entry,) if required else (),
            "object_local_states": (
                ObjectLocalStateContext(
                    object_handle=owner,
                    entries=(entry,),
                    write_scope=scope,
                ),
            ),
            "context": turn.context.model_copy(
                update={
                    "resolved_objects": (
                        *turn.context.resolved_objects,
                        turn.context.resolved_objects[0].model_copy(
                            update={
                                "handle": other,
                                "canonical_name": "Other owner",
                            }
                        ),
                    )
                }
            ),
        }
    )
    # Valid current context; no invalid model_copy-only turn enters the precheck.
    turn = validated_turn(turn)
    payload = {"identity_batch": None, **final(owner.token)}
    payload["response"].pop("investigation_assessment")
    payload["response"].pop("no_change_evidence_handles")
    payload["response"]["objects"][0]["beliefs"][0].update(
        belief=entry.entry.token,
        stable_question=None,
        current_answer="New required answer.",
        admission_path="existing_consequence",
        consequence="Changes current behavior.",
        inherit_prior_support=True,
        contextual_objects=[],
    )
    return turn, payload, owner, other, entry


def precheck(turn, payload):
    # Empty identity is decoded by the real host; this fixture isolates State laws.
    session = SimpleNamespace(_delivered_turn=turn, _convert_wire=lambda _: None)
    runner = object.__new__(SharedIdentityBatchRunner)
    return runner._check_atomic_native(session, payload, cards=[])


def parsed_compiled(turn, payload):
    request = reconciliation_request(turn)
    parsed = _parse_belief_reconciliation_response(
        request,
        json.dumps({"response": payload["response"]}).encode(),
    )
    return parsed, compile_reconciliation(request, parsed)


def removal(payload, entry):
    payload["response"]["objects"][0]["beliefs"] = []
    payload["response"]["objects"][0]["remove"] = [
        {
            "belief": entry.entry.token,
            "disposition": "no_longer_current",
            "reason": "Source explicitly supersedes it.",
            "basis_evidence_handles": ["h_trigger"],
        }
    ]


@pytest.mark.parametrize("decision", ["current", "unaffected", "remove"])
def test_valid_required_state_decisions_pass_actual_precheck_parser_and_compiler(decision):
    turn, payload, _, _, entry = law_case()
    if decision == "unaffected":
        payload["response"]["objects"][0]["beliefs"][0].update(
            decision="unaffected",
            current_answer=None,
            inherit_prior_support=False,
            admission_path=None,
            consequence=None,
            basis_evidence_handles=[],
        )
    elif decision == "remove":
        removal(payload, entry)
    original = copy.deepcopy(payload)
    assert precheck(turn, payload) is None
    _, compiled = parsed_compiled(turn, payload)
    call = compiled.calls[0]
    operations = {"current": call.revise, "unaffected": call.keep, "remove": call.close}
    assert operations[decision][0].entry == entry.entry
    assert payload == original


@pytest.mark.parametrize(
    "fault,message",
    [
        ("duplicate_current", "only once"),
        ("duplicate_remove", "only once"),
        ("current_and_remove", "only once"),
        ("moved_owner", "another Object"),
        ("changed_question", "stable_question differs"),
        ("referenced_current", "non-writable"),
        ("visible_current", "non-writable"),
        ("visible_remove", "visible-support-only"),
    ],
)
def test_existing_state_faults_rejected_before_acknowledgement_match_final_parser(fault, message):
    scope = (
        "referenced_close_only"
        if fault == "referenced_current"
        else ("visible_support_only" if fault.startswith("visible_") else "direct")
    )
    turn, payload, _, other, entry = law_case(
        scope=scope, required=not fault.startswith("visible_")
    )
    row = payload["response"]["objects"][0]
    if fault == "duplicate_current":
        row["beliefs"].append(copy.deepcopy(row["beliefs"][0]))
    elif fault in {"duplicate_remove", "visible_remove"}:
        removal(payload, entry)
        if fault == "duplicate_remove":
            row["remove"].append(copy.deepcopy(row["remove"][0]))
    elif fault == "current_and_remove":
        current = copy.deepcopy(row["beliefs"])
        removal(payload, entry)
        row["beliefs"] = current
    elif fault == "moved_owner":
        row["object"] = other.token
    elif fault == "changed_question":
        row["beliefs"][0]["stable_question"] = "Different fact?"
    rejected = precheck(turn, payload)
    assert rejected is not None
    with pytest.raises(ValueError, match=message):
        parsed_compiled(turn, payload)


@pytest.mark.parametrize("operation", ["current", "support", "remove", "keep"])
def test_compiler_rejects_ordinary_selection_of_learning_owned_state(operation):
    turn, payload, owner, _, entry = law_case(synthesized=True, required=False)
    if operation == "remove":
        removal(payload, entry)
    elif operation == "support":
        payload["response"]["objects"][0]["beliefs"][0]["current_answer"] = entry.statement
    if operation != "keep":
        rejected = precheck(turn, payload)
        assert rejected is not None and "Synthesized" in rejected["error"]
        with pytest.raises(ValueError, match="Synthesized State"):
            parsed_compiled(turn, payload)
    else:
        request = reconciliation_request(turn)
        parsed = _parse_belief_reconciliation_response(
            request,
            json.dumps({"response": payload["response"]}).encode(),
        ).model_copy(update={"objects": (ReconciledObject(object=owner, keep=(entry.entry,)),)})
        with pytest.raises(ValueError, match="Synthesized State"):
            compile_reconciliation(request, parsed)


@pytest.mark.parametrize("operation", ["revise", "close", "support", "keep"])
def test_fresh_trusted_admission_synthesized_fence_remains_independent(operation):
    _, _, owner, _, entry = law_case(synthesized=True, required=False)
    evidence = RunHandle(kind=HandleKind.EVIDENCE, token="h_trigger")
    values = {
        "revise": StateEntryRevision(
            entry=entry.entry,
            support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
            statement="Changed",
            basis_evidence_handles=(evidence,),
        ),
        "close": StateEntryClosure(
            entry=entry.entry,
            disposition=ObjectLocalStateCloseDisposition.NO_LONGER_CURRENT,
            reason="Closed",
            basis_evidence_handles=(evidence,),
        ),
        "support": StateEntrySupport(entry=entry.entry, evidence_handle=evidence, reason="Support"),
        "keep": StateEntryKeep(entry=entry.entry, reason="Keep"),
    }
    call = UpdateObjectStateCall(object=owner, **{operation: (values[operation],)})
    current_entry = SimpleNamespace(
        handle=entry.entry,
        formation_mode="synthesized",
        entry_version_id="synth-v1",
        statement=entry.statement,
        dimension=entry.dimension,
    )
    current = SimpleNamespace(
        active_entries=(current_entry,),
        active_entry_version_ids=("synth-v1",),
        active_entry_conflicts=(),
    )
    target = SimpleNamespace(object_id="object-one", write_scope="direct", current=current)
    snapshot = SimpleNamespace(targets=(target,), history_windows=())
    context = SimpleNamespace(
        evidence=(),
        objects=(SimpleNamespace(handle=owner, object_id="object-one"),),
        trigger_evidence_handles=(),
    )
    formation = SimpleNamespace(
        model_evidence_ids=(),
        trigger_evidence_ids=(),
        historical_state_inputs=(),
        governing_synthesized_entry_version_ids=("synth-v1",),
    )
    # Plain objects cannot read or ground anything. The actual binder must reject first.
    admission = TrustedAdmission(object(), object())
    with pytest.raises(ValueError, match="synthesized entry"):
        if operation == "support":
            admission.bind_object_state_supports((call,), context, snapshot)
        else:
            admission.bind_object_states((call,), context, snapshot, formation)


def test_zero_state_goal_only_is_not_lost_or_rejected_by_detached_state_compilation():
    turn, payload, owner, _, _ = law_case(required=False)
    turn = turn.model_copy(
        update={
            "capabilities": turn.capabilities | {RunCapability.GOAL},
            "allowed_tools": (*turn.allowed_tools, SemanticToolName.UPDATE_GOAL),
        }
    )
    turn = validated_turn(turn)
    payload["response"]["objects"] = []
    payload["response"]["goal_updates"] = [
        {
            "operation": "add",
            "goal": None,
            "owner": owner.token,
            "desired_state": "Deliver the Atlas access milestone.",
            "standing": "inferred",
            "grounded_objects": [],
            "contextual_objects": [],
            "basis_evidence": ["h_trigger"],
            "inherit_prior_support": False,
            "close_reason": None,
            "reason": "Source-backed intent.",
        }
    ]
    original = copy.deepcopy(payload)
    assert precheck(turn, payload) is None
    parsed, compiled = parsed_compiled(turn, payload)
    assert len(parsed.goal_updates) == 1
    assert [call.tool for call in compiled.calls] == [SemanticToolName.UPDATE_GOAL]
    assert payload == original


def test_joint_new_owner_and_local_context_link_survive_detached_precheck_and_real_binding():
    turn, payload, owner, _, _ = law_case()
    payload["identity_batch"] = {
        "sources": [
            {
                "source": "S1",
                "decisions": {
                    "proposals": [
                        {
                            "action": "create",
                            "mention": {"text": "New project", "passage": "S1/P1"},
                            "local_id": "N1",
                            "name": "New project",
                            "kind": "project",
                            "reason": "Named project.",
                        }
                    ]
                },
            }
        ],
        "finish": True,
    }
    payload["response"]["objects"][0]["beliefs"][0]["contextual_objects"] = ["S1/N1"]
    new_row = copy.deepcopy(final("S1/N1")["response"]["objects"][0])
    new_row["beliefs"][0].update(
        stable_question="What does the new project need?",
        current_answer="It needs an access milestone.",
        contextual_objects=[],
    )
    payload["response"]["objects"].append(new_row)
    original = copy.deepcopy(payload)
    assert precheck(turn, payload) is None
    assert payload == original
    identifier = ObjectId("00000000-0000-0000-0000-000000000007")
    created = make_run_handle(
        turn.context.tenant_id, turn.context.snapshot, HandleKind.OBJECT, identifier
    )
    bound_turn = turn.model_copy(
        update={
            "object_state_target_handles": (*turn.object_state_target_handles, created),
            "context": turn.context.model_copy(
                update={
                    "resolved_objects": (
                        *turn.context.resolved_objects,
                        turn.context.resolved_objects[0].model_copy(
                            update={
                                "handle": created,
                                "canonical_name": "New project",
                                "kind": "project",
                            }
                        ),
                    )
                }
            ),
        }
    )
    bound_turn = validated_turn(bound_turn)
    bound = json.loads(
        resolve_initial_state(
            copy.deepcopy(payload),
            {
                "local_to_object_ids": {"S1": {"N1": identifier}},
            },
            bound_turn,
        )
    )
    _, compiled = parsed_compiled(bound_turn, bound)
    revisions = next(call for call in compiled.calls if call.object == owner).revise
    additions = next(call for call in compiled.calls if call.object == created).add
    assert revisions[0].contextual_objects == (created,)
    assert additions[0].statement == "It needs an access milestone."
    assert payload == original


@pytest.mark.parametrize("operation", ["current", "unaffected", "remove"])
def test_joint_local_owner_rejects_existing_entry_operations_then_accepts_explicit_initial_state(
    operation,
):
    turn, payload, _, _, entry = law_case(required=False)
    payload["identity_batch"] = {
        "sources": [
            {
                "source": "S1",
                "decisions": {
                    "proposals": [
                        {
                            "action": "create",
                            "mention": {"text": "New project", "passage": "S1/P1"},
                            "local_id": "N1",
                            "name": "New project",
                            "kind": "project",
                            "reason": "Named project.",
                        }
                    ]
                },
            }
        ],
        "finish": True,
    }
    payload["response"]["objects"][0]["object"] = "S1/N1"
    if operation == "remove":
        removal(payload, entry)
    elif operation == "unaffected":
        payload["response"]["objects"][0]["beliefs"][0].update(
            decision="unaffected",
            current_answer=None,
            inherit_prior_support=False,
            admission_path=None,
            consequence=None,
            basis_evidence_handles=[],
        )
    original = copy.deepcopy(payload)
    refused = precheck(turn, payload)
    assert refused is not None and "only establish initial State" in refused["error"]
    assert refused["targets"] == [{"path": "/response/objects/0", "kind": "object_row"}]
    corrected = copy.deepcopy(payload)
    corrected["response"]["objects"][0] = copy.deepcopy(final("S1/N1")["response"]["objects"][0])
    corrected["response"]["objects"][0]["beliefs"][0]["contextual_objects"] = []
    assert precheck(turn, corrected) is None
    assert payload == original


@pytest.mark.parametrize("known", [False, True])
def test_historical_source_candidates_use_normalized_entry_ownership_before_local_guard(known):
    from fyralis.semantic_loop import question_review

    turn, payload, owner, _, entry = law_case(required=False)
    payload["identity_batch"] = {
        "sources": [
            {
                "source": "S1",
                "decisions": {
                    "proposals": [
                        {
                            "action": "create",
                            "mention": {"text": "New project", "passage": "S1/P1"},
                            "local_id": "N1",
                            "name": "New project",
                            "kind": "project",
                            "reason": "Named project.",
                        }
                    ]
                },
            }
        ],
        "finish": True,
    }
    payload["response"]["objects"] = []
    payload["source_reviews"] = [
        {
            "evidence": "h_trigger",
            "existing_answer_comparison": "Compare the exact issued entry.",
            "candidates": [
                {
                    "belief": entry.entry.token if known else "olste_unknown",
                    "question": None,
                    "inherit_prior_support": False,
                    "disposition": "state",
                    "object": "S1/N1",
                    "current_answer": "Source-backed answer.",
                    "admission_path": "direct_durable",
                    "consequence": "Changes current behavior.",
                    "reason": None,
                    "basis_evidence_handles": ["h_trigger"],
                }
            ],
            "no_additional_changes_reason": None,
        }
    ]
    original = copy.deepcopy(payload)
    rejected = precheck(turn, payload)
    if known:
        assert rejected is None
        normalized = question_review.normalize(payload, reconciliation_request(turn))
        assert normalized["response"]["objects"][0]["object"] == owner.token
        assert normalized["response"]["objects"][0]["beliefs"][0]["belief"] == entry.entry.token
    else:
        assert rejected is not None and "only establish initial State" in rejected["error"]
        corrected = copy.deepcopy(payload)
        corrected["source_reviews"][0]["candidates"][0]["belief"] = None
        corrected["source_reviews"][0]["candidates"][0]["question"] = "New project fact?"
        assert precheck(turn, corrected) is None
    assert payload == original


@pytest.mark.parametrize("operation", ["unaffected", "independent_add"])
def test_synthesized_context_remains_readable_while_only_observed_state_changes(operation):
    turn, payload, _, _, entry = law_case(synthesized=True, required=False)
    row = payload["response"]["objects"][0]["beliefs"][0]
    if operation == "unaffected":
        row.update(
            decision="unaffected",
            current_answer=None,
            inherit_prior_support=False,
            admission_path=None,
            consequence=None,
            basis_evidence_handles=[],
        )
    else:
        row.update(
            belief=None,
            stable_question="Independent observed fact?",
            current_answer="An independently observed detail.",
            inherit_prior_support=False,
            admission_path="direct_durable",
        )
    original_turn = turn.model_dump_json()
    assert precheck(turn, payload) is None
    _, compiled = parsed_compiled(turn, payload)
    if operation == "unaffected":
        assert [call.tool for call in compiled.calls] == [SemanticToolName.NO_CHANGE]
    else:
        assert compiled.calls[0].add[0].statement == "An independently observed detail."
        assert not compiled.calls[0].revise and not compiled.calls[0].close
    assert turn.model_dump_json() == original_turn
    assert turn.object_local_states[0].entries[0].entry == entry.entry
