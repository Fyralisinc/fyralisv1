"""Operational retirement blocks execution without erasing authorized saved custody."""

import json
import os
import subprocess
import sys

import pytest

from fyralis.app.demonstrations import DemonstrationService
from fyralis.execution import (
    CompletionCheckTemplate,
    LiteralValue,
    PreparationSlot,
    PreparationTemplate,
    ResourceSelector,
    WorkDecision,
)
from fyralis.foundation import RunId
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningHypothesisOutput,
    LearningSeedProposal,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from tests.capabilities.test_inquiry_loop import observed
from tests.execution.test_capability_execution import build_binding
from tests.execution.test_runner import Script, frame
from tests.goals.test_unified_goal_reasoning import (
    postgres_database_url as postgres_database_url,
)
from tests.tools.test_dispatch import REF, request


def _retire_capability(runtime, principal, binding):
    """Publish retirement through the normal claimed Learning writer, no inference."""
    owner_id = runtime.capabilities.current(
        principal, binding.capability.capability_id
    ).record.provider_object_id
    owner = runtime.objects.get(principal.tenant_id, owner_id, principal)
    _, context = observed(
        runtime,
        principal,
        owner,
        f"{owner.canonical_name} retired the described procedure for future work.",
        "retirement-current-report",
    )

    class Retire:
        def run_learning_pass_with_tools(self, request, select, prepare, **kwargs):
            source = next(
                e
                for e in request.frontier_entries
                if e.entry_version_id == "retirement-current-report:1"
            )
            selected = select(
                LearningDiscoveryOutput(
                    seeds=(
                        LearningSeedProposal(
                            ordinal=1,
                            hypothesis="Preserve the retired reported procedure as history.",
                            why_useful="Do not authorize future work from a retired procedure.",
                            focus_object_ids=(owner_id,),
                            source_entry_version_ids=(source.entry_version_id,),
                        ),
                    )
                )
            )
            question = prepare(selected[0])
            question.read_capabilities({"references": [binding.capability.model_dump()]})
            question.explain("The procedure is retired; its prior evidence remains historical.")
            result = question.publish_capabilities(
                {
                    "changes": [
                        {
                            "key": "retire-history",
                            "operation": "retire",
                            "target": binding.capability.model_dump(),
                        }
                    ]
                }
            )
            assert result["status"] == "published"
            final = question.submit(
                LearningHypothesisOutput(
                    decision="no_candidate",
                    reason="Preserve the exact retired capability receipt.",
                )
            )
            assert final["status"] == "accepted"

    runtime.scientific_learning_loop._model = Retire()
    result = runtime.scientific_learning_loop.run_pass_with_tools(
        ScientificLearningFrontierRequest(
            tenant_id=principal.tenant_id,
            principal=principal,
            learning_run_id=RunId("capability-retirement-history"),
            learning_scope="company",
        ),
        ScientificLearningSeedRequest(
            tenant_id=principal.tenant_id,
            principal=principal,
            learning_scope="company",
            snapshot=runtime.retrieval.freeze_snapshot(
                principal.tenant_id,
                principal,
                RunId("capability-retirement-snapshot"),
            ),
        ),
    )
    assert result.status == "completed"
    assert context.snapshot.evidence_cutoff_sequence


@pytest.mark.parametrize("retire", ["tool", "binding", "capability", "prepared_tool"])
def test_completed_work_stays_readable_after_operational_retirement(
    connection_factory,
    tenant,
    instant,
    retire,
    record_property,
    tmp_path,
):
    runtime, principal, bindings, binding, work, state = build_binding(
        connection_factory,
        tenant,
        instant,
    )
    if retire == "prepared_tool":
        demos = DemonstrationService(
            connection_factory,
            retrieval=runtime.retrieval,
            evidence=runtime.evidence,
            authorize=lambda *_: None,
        )
        bindings.demonstration_basis = demos.basis
        bindings.authorize_demonstration_basis = demos.authorize_basis
        bindings.demonstration_basis_is_current = demos.basis_is_current
        binding = bindings.publish(
            principal,
            binding.model_copy(
                update={
                    "version": 2,
                    "format_version": 1,
                    "preparation": PreparationTemplate(
                        slots=(
                            PreparationSlot(
                                key="finding", type="reference", reference_kind="issue"
                            ),
                        ),
                        resources=(ResourceSelector(slot="finding"),),
                        checks=(
                            CompletionCheckTemplate(
                                key="finding",
                                description="Read the finding",
                                tool=REF,
                                pointer="/text",
                                expected=LiteralValue(value="F-1:2"),
                            ),
                        ),
                    ),
                }
            ),
        )
    invocation = request('{"resource_id":"F-1","count":2}', command="retirement-read")
    work.runner.model = Script([WorkDecision(kind="invoke", invocation=invocation)])
    req = frame(
        command_id="completed-before-" + retire,
        capability_id=binding.capability.capability_id,
        capability_version=binding.capability.version,
        execution_binding_version=binding.version,
    ).request
    bindings.submit(principal, binding.capability, binding.version, req)
    executed = work.tick(principal, req.command_id)
    assert executed.results[0].status == "completed"
    work.runner.model = Script(
        [
            WorkDecision(
                kind="complete",
                evidence_commands=(executed.results[0].command_id,),
            )
        ]
    )
    completed = work.tick(principal, req.command_id)
    assert completed.status == "completed"
    original_input = completed.inputs[0]
    assert bindings.authorize_input(principal, original_input)
    assert bindings.input_is_current(principal, original_input)
    waiting = req.model_copy(update={"command_id": "queued-before-" + retire})
    bindings.submit(principal, binding.capability, binding.version, waiting)
    if retire in {"tool", "prepared_tool"}:
        bindings.tools.withdraw(REF)
    elif retire == "capability":
        _retire_capability(runtime, principal, binding)
    else:
        bindings.retire(principal, binding)
    assert work.read_saved(principal, req.command_id) == completed
    assert work.read(principal, req.command_id) == completed
    assert bindings.authorize_input(principal, original_input)
    assert not bindings.input_is_current(principal, original_input)
    attempted_model = work.runner.model
    attempts = len(attempted_model.contexts)
    with pytest.raises(PermissionError, match="Refresh current"):
        work.tick(principal, waiting.command_id)
    assert len(attempted_model.contexts) == attempts
    with pytest.raises((PermissionError, ValueError)):
        bindings.read(principal, binding.capability, binding.version)
    assert bindings.read(principal, binding.capability, binding.version, current=False) == binding
    assert bindings.preparation_inputs(principal, binding, current=False) == completed.inputs
    if binding.preparation is not None:
        assert bindings.bound_steps(principal, binding, current=False)
    with pytest.raises((PermissionError, ValueError)):
        bindings.submit(
            principal,
            binding.capability,
            binding.version,
            req.model_copy(update={"command_id": "denied-after-" + retire}),
        )
    calls = list(state["calls"])
    # Native source/resource grants remain fresh for historical tool outputs.
    grant = state["grant"]
    state["grant"] = grant.model_copy(update={"revoked": True})
    with pytest.raises(PermissionError):
        work.read_saved(principal, req.command_id)
    state["grant"] = grant
    assert work.read_saved(principal, req.command_id) == completed
    # The host binding grant remains separate from operational retirement.
    authorize = bindings.authorize
    bindings.authorize = lambda *_: False
    with pytest.raises(PermissionError):
        work.read_saved(principal, req.command_id)
    bindings.authorize = authorize
    assert work.read_saved(principal, req.command_id) == completed
    # Historical demonstration authority is still required after retirement.
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] WHERE evidence_id=%s",
            (binding.demonstrations[0],),
        )
    with pytest.raises(PermissionError):
        work.read_saved(principal, req.command_id)
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY[]::text[] WHERE evidence_id=%s",
            (binding.demonstrations[0],),
        )
    assert work.read_saved(principal, req.command_id) == completed
    # Corrupting saved model-facing input never grants historical access.
    payload = json.loads(original_input.content_json)
    payload["binding"]["version"] += 1
    forged = original_input.model_copy(update={"content_json": json.dumps(payload)})
    assert not bindings.authorize_input(principal, forged)
    assert state["calls"] == calls
    with connection_factory() as connection:
        database = connection.info.dbname
        oid = connection.execute(
            "SELECT oid FROM pg_database WHERE datname=current_database()"
        ).fetchone()[0]
    inputs = tmp_path / "retired-work-cold.json"
    inputs.write_text(
        json.dumps(
            {
                "database": database,
                "oid": oid,
                "retire": retire,
                "principal": principal.model_dump(mode="json"),
                "work_id": req.command_id,
                "frame": completed.model_dump(mode="json"),
            }
        )
    )
    cold = subprocess.run(
        [sys.executable, "-m", "tests.support.retired_capability_work_cold", str(inputs)],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": "src:."},
    )
    assert cold.returncode == 0, cold.stdout + cold.stderr
    proof = json.loads(cold.stdout.splitlines()[-1])
    assert proof["passed"] and proof["provider_calls"] == proof["tool_calls"] == 0
    record_property("saved_retirement_cold", json.dumps(proof))
    record_property(
        "saved_retirement",
        json.dumps(
            {
                "kind": retire,
                "history_exact": True,
                "new_execution_denied": True,
                "native_grant_withdrawal_rejected": True,
                "host_grant_withdrawal_rejected": True,
                "tool_invocations": len(calls),
                "saved_result_status": completed.results[0].status,
            }
        ),
    )
