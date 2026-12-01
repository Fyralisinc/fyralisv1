"""Generic binding-data preparation, native journals and correction; no external calls."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta

import pytest

from fyralis.execution import PostgresWorkStore, WorkConflict, WorkDecision, WorkRunner, WorkService
from fyralis.execution.contracts import WorkPlan, WorkPlanStep
from fyralis.execution.grounding import (
    CompanyReferenceCandidate,
    GroundedReference,
    GroundedWorkAdmission,
)
from fyralis.execution.preparation import (
    NativeSlotResolver,
    ParameterizedWorkPreparer,
    PreparationAuthority,
    PreparationRecipe,
)
from fyralis.execution.preparation_contracts import (
    AskPreparationContext,
    BoundStep,
    CapabilityBindingRef,
    CompletionCheckTemplate,
    LiteralValue,
    MaintenanceTemplate,
    PreparationCommand,
    PreparationFeedback,
    PreparationSlot,
    PreparationTemplate,
    QualifiedStep,
    ResourceSelector,
    SlotArgument,
    SlotValue,
    bound_step_key,
    preparation_digest,
)
from fyralis.foundation import AccessLabel, Contract, FrozenClock
from fyralis.tools import PostgresActionExecutor
from tests.execution.test_grounding import admission_database as admission_database
from tests.execution.test_runner import Script
from tests.execution.test_work import work_database as work_database
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_actions import dispatcher
from tests.tools.test_dispatch import NOW, REF, P, request, setup

CAP = CapabilityBindingRef(
    capability_id="fixture-capability", capability_version=1, binding_version=1
)
STEP = QualifiedStep(capability_id=CAP.capability_id, capability_version=1, local_step_key="read")
KEY = bound_step_key(STEP)


class Row(Contract):
    resource_id: str
    count: int


def template():
    scope = ResourceSelector(slot="case")
    return PreparationTemplate(
        slots=(
            PreparationSlot(key="case", type="reference", reference_kind="case"),
            PreparationSlot(key="count", type="integer", minimum="1", maximum="3"),
            PreparationSlot(key="ends_at", type="datetime", required=True),
        ),
        resources=(scope,),
        checks=(
            CompletionCheckTemplate(
                key="finding",
                description="Read the exact grounded case",
                tool=REF,
                pointer="/resource_id",
                expected=SlotValue(slot="case", field="native_id"),
                resources=(scope,),
                dependencies=(scope,),
            ),
        ),
        slot_arguments=(
            SlotArgument(
                target_step=KEY,
                target_tool=REF,
                argument_pointer="/resource_id",
                source=SlotValue(slot="case", field="native_id"),
            ),
            SlotArgument(
                target_step=KEY,
                target_tool=REF,
                argument_pointer="/count",
                source=SlotValue(slot="count"),
            ),
        ),
        maintenance=MaintenanceTemplate(
            subjects=(scope,),
            ends_at_slot="ends_at",
            fresh_for_seconds=300,
            max_repairs=8,
        ),
    )


def command(identity="parameterized", case="F-1", **updates):
    values = dict(
        command_id=identity,
        instruction="Read the chosen case",
        outcome="Read current case",
        context=AskPreparationContext(question_run_id=identity),
        selection=CAP,
        values={"case": case, "count": 2, "ends_at": (NOW + timedelta(minutes=30)).isoformat()},
    )
    values.update(updates)
    return PreparationCommand(**values)


def installed(connect, decisions=()):
    _, state, binding = setup()
    state.update(source_allowed=True, source_current=True, directory_reads=0)
    state["grant"] = state["grant"].model_copy(update={"resource_ids": frozenset({"F-1", "F-2"})})

    def invoke(context, args):
        state["calls"].append(context.command_id)
        return Row(resource_id=args.resource_id, count=args.count)

    binding = replace(binding, invoke=invoke, output_type=Row)
    tools = dispatcher(state, binding, PostgresActionExecutor(connect))
    model = Script(decisions)
    work = WorkService(
        PostgresWorkStore(connect),
        WorkRunner(tools, model, clock=FrozenClock(NOW)),
        authorize=lambda p, r: False,
    )
    recipes = [
        PreparationRecipe(template(), CAP, (BoundStep(**STEP.model_dump(), key=KEY, tools=(REF,)),))
    ]

    def candidates(principal):
        state["directory_reads"] += 1
        return tuple(
            CompanyReferenceCandidate(
                reference=GroundedReference(
                    key="case",
                    connection_id="jira",
                    native_kind="case",
                    native_id=identity,
                    canonical_id="object:" + identity,
                    source_reference="source:" + identity,
                    source_version="v1",
                    access=AccessLabel(tenant_id=principal.tenant_id),
                ),
                aliases=(identity, "Finding"),
            )
            for identity in ("F-1", "F-2")
        )

    resolver = NativeSlotResolver(
        candidates=candidates, current=lambda p, r: state["source_current"]
    )
    admission = GroundedWorkAdmission(connect)
    builder = ParameterizedWorkPreparer(
        admission,
        recipe=lambda p, c: recipes[0],
        authority=lambda p, c: PreparationAuthority(
            "native-test", 1, (REF,), frozenset({"F-1", "F-2"}), 8, 4, NOW + timedelta(hours=1)
        ),
        resolve_reference=resolver,
        reference_authorized=lambda p, r: state["source_allowed"],
        reference_current=resolver.current,
        tools=tools.discover,
    )
    work.authorize, work.labels = admission.authorize, admission.labels
    work.authorize_input, work.input_is_current = builder.authorize_input, builder.input_is_current
    work.prepare_command_request = builder.prepare_command_request
    return work, builder, state, model, recipes


def plan():
    return WorkDecision(
        kind="plan",
        plan=WorkPlan(
            version=1,
            reason="Read and verify the grounded case",
            steps=(WorkPlanStep(key=KEY, action="Read current native case"),),
            completion_keys=("finding",),
        ),
    )


@pytest.mark.parametrize("case", ["F-1", "F-2"])
@pytest.mark.parametrize("native_selector", [False, True], ids=["name", "native-id"])
def test_same_template_two_cases_plans_corrects_arguments_and_completes(
    admission_database, case, native_selector
):
    work, _, state, model, _ = installed(
        admission_database,
        (
            plan(),
            WorkDecision(
                kind="invoke",
                step_key=KEY,
                invocation=request('{"resource_id":"F-1","count":1}', "wrong-count"),
            ),
            WorkDecision(
                kind="invoke",
                step_key=KEY,
                invocation=request('{"resource_id":"' + case + '","count":2}', "correct"),
            ),
            WorkDecision(kind="complete", evidence_commands=("correct",)),
        ),
    )
    current = command(
        f"same-template:{case}:{native_selector}",
        {"native_id": case} if native_selector else case,
    )
    accepted = work.prepare_command(P, current)
    assert accepted.request.instruction_digest == preparation_digest(current)
    assert accepted.request.resource_ids == frozenset({case})
    work.tick(P, current.command_id)
    rejected = work.tick(P, current.command_id)
    assert not state["calls"] and rejected.model_calls == 2
    work.tick(P, current.command_id)
    done = work.tick(P, current.command_id)
    assert done.status == "completed" and done.model_calls == 4 and done.tool_calls == 1
    assert len(model.contexts) == 4 and len(state["calls"]) == 1
    assert done.request == accepted.request


def test_explicit_native_selector_needs_exact_current_authorized_identity(admission_database):
    work, _, state, _, _ = installed(admission_database, ())
    for value in (
        {"native_id": "Finding"},
        {"native_id": "hidden"},
        {"native_id": "F-1", "canonical_id": "forged"},
        {"native_id": 1},
    ):
        assert isinstance(
            work.prepare_command(P, command("invalid-selector", value)), PreparationFeedback
        )
    exact = command("current-selector", {"native_id": "F-1"})
    state["source_current"] = False
    assert isinstance(work.prepare_command(P, exact), PreparationFeedback)
    state["source_current"] = True
    state["source_allowed"] = False
    assert isinstance(work.prepare_command(P, exact), PreparationFeedback)
    state["source_allowed"] = True
    accepted = work.prepare_command(P, exact)
    assert accepted.request.resource_ids == frozenset({"F-1"})
    assert work.prepare_command(P, exact) == accepted and not state["calls"]


def test_ambiguity_literal_type_and_stale_reference_correct_before_native_issue(admission_database):
    work, _, state, _, _ = installed(admission_database)
    ambiguous = command("ambiguous", case="Finding")
    feedback = work.prepare_command(P, ambiguous)
    assert isinstance(feedback, PreparationFeedback) and feedback.slot == "case"
    assert set(feedback.alternatives) == {"F-1", "F-2"}
    wrong = command("wrong-type", values={"case": "F-1", "count": True, "ends_at": "yesterday"})
    feedback = work.prepare_command(P, wrong)
    assert isinstance(feedback, PreparationFeedback) and feedback.slot == "count"
    state["source_current"] = False
    assert isinstance(work.prepare_command(P, command("stale")), PreparationFeedback)
    state["source_current"] = True
    accepted = work.prepare_command(P, command("explicit-correction"))
    assert accepted.request.resource_ids == frozenset({"F-1"})
    assert not state["calls"]


def test_reviewed_literal_argument_is_immutable_at_admission(admission_database):
    work, _, _, _, recipes = installed(admission_database)
    original = recipes[0]
    arguments = original.template.slot_arguments
    recipes[0] = replace(
        original,
        template=original.template.model_copy(
            update={
                "slot_arguments": (
                    arguments[0],
                    arguments[1].model_copy(update={"source": LiteralValue(value=2)}),
                ),
            }
        ),
    )
    accepted = work.prepare_command(P, command("literal-policy"))
    assert accepted.request.argument_constraints[-1].equals_json == "2"
    assert work.prepare_command(P, command("literal-policy")) == accepted


def test_race_lost_submission_full_command_replay_custody_and_forgery(admission_database):
    work, builder, state, _, _ = installed(admission_database)
    current = command("generic-race")
    with ThreadPoolExecutor(max_workers=4) as pool:
        issued = tuple(pool.map(lambda _: builder.prepare_command_request(P, current), range(4)))
    assert all(item.request == issued[0].request for item in issued)
    directory_reads = state["directory_reads"]
    accepted = work.prepare_command(P, current)
    assert accepted.request == issued[0].request
    assert state["directory_reads"] == directory_reads
    assert work.prepare_command(P, current) == accepted
    assert not work.authorize(P, accepted.request.model_copy(update={"max_model_calls": 999}))
    with pytest.raises(WorkConflict):
        work.prepare_command(P, command("generic-race", case="F-2"))
    with pytest.raises(WorkConflict):
        work.prepare_command(
            P,
            current.model_copy(update={"selection": CAP.model_copy(update={"binding_version": 2})}),
        )
    state["source_allowed"] = False
    with pytest.raises(PermissionError):
        work.read(P, current.command_id)
    state["source_allowed"] = True
    assert work.read(P, current.command_id) == accepted
    assert not state["calls"]


def test_neutral_maintenance_end_correction_subject_scope_and_exact_replay(admission_database):
    work, _, state, _, _ = installed(admission_database)
    bad = command(
        "bad-maintenance",
        kind="maintain_outcome",
        values={"case": "F-2", "count": 2, "ends_at": "2026-10-30"},
    )
    feedback = work.prepare_command(P, bad)
    assert isinstance(feedback, PreparationFeedback) and feedback.slot == "ends_at"
    current = command("corrected-maintenance", case="F-2", kind="maintain_outcome")
    accepted = work.prepare_command(P, current)
    mandate = accepted.request.maintenance
    assert mandate.format_version == 2 and mandate.subject_ids == ("F-2",)
    assert mandate.ends_at == NOW + timedelta(minutes=30) == accepted.request.deadline
    assert mandate.max_repairs == 8
    assert accepted.request.checks[0].depends_on_resource_ids == frozenset({"F-2"})
    assert work.prepare_command(P, current) == accepted
    assert not state["calls"]
