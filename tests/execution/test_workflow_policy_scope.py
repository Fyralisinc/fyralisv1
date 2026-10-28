"""Teaching scope is narrower than general access, including actual native admission."""

from dataclasses import replace

import pytest

from fyralis.execution import CompanyReferenceCandidate, PreparationCommand, PreparationFeedback
from fyralis.execution.preparation_contracts import AskPreparationContext
from tests.execution.test_workflow_authoring_service import (
    AuthoredNativeProposal,
    command,
    counters,
    finish_trial,
    installed_authoring,
    preserve_and_retire_checkouts,
)


def test_broader_host_cannot_admit_out_of_policy_trial_then_explicit_case_correction_completes(
    connection_factory, tmp_path, tenant, instant, monkeypatch
):
    _, host, p, _, _, service, _ = installed_authoring(
        connection_factory, tmp_path, tenant, instant
    )

    class ScopeCorrection(AuthoredNativeProposal):
        def propose(self, request):
            result = super().propose(request)
            if request.employee_message:
                return result.model_copy(
                    update={"values": {**result.values, "workspace": "Company files"}}
                )
            return result

    model = ScopeCorrection()
    service.model = model
    parent = host.preparation.host_authority
    host.preparation.host_authority = lambda actor, item: replace(
        parent(actor, item), resource_ids=frozenset({"company-files", "outside-teaching"})
    )
    resolver = host.preparation.builder.resolve_reference
    candidates = resolver.candidates
    native = candidates(p)[0]
    outside = CompanyReferenceCandidate(
        reference=native.reference.model_copy(update={"native_id": "outside-teaching"}),
        aliases=("Outside",),
    )
    resolver.candidates = lambda actor: (*candidates(actor), outside)
    discover = host.dispatcher.discover
    monkeypatch.setattr(
        host.dispatcher,
        "discover",
        lambda actor, **options: tuple(
            item.model_copy(update={"resource_ids": (*item.resource_ids, "outside-teaching")})
            for item in discover(actor, **options)
        ),
    )
    try:
        initial = service.begin(
            p,
            PreparationCommand(
                command_id="narrow-policy-scope",
                instruction="Prepare a local source packet in Outside.",
                outcome="Checked source packet",
                context=AskPreparationContext(question_run_id="narrow-policy-scope"),
                values={
                    "branch": "fyralis/narrow",
                    "output": "narrow-packet.json",
                    "workspace": "Outside",
                },
            ),
        )
        reviewed = service.command(
            p, initial["authoring_id"], command(initial, "scope-proposal", "advance")
        )
        assert reviewed["phase"] == "review"
        assert all(item.resource_ids == ("company-files",) for item in model.requests[0].tools)
        with pytest.raises(ValueError, match="exceeds current host scope"):
            service.command(
                p,
                initial["authoring_id"],
                command(
                    reviewed, "scope-disallowed-run", "approve_trial", values=reviewed["values"]
                ),
            )
        assert counters(connection_factory)["work"] == 0
        denied = service.read(p, initial["authoring_id"])
        fixed = service.command(
            p,
            initial["authoring_id"],
            command(
                denied,
                "correct-workspace",
                "revise_case",
                message="Use Company files for this case.",
            ),
        )
        current = service.command(
            p, initial["authoring_id"], command(fixed, "scope-corrected-proposal", "advance")
        )
        completed, _, work = finish_trial(service, host, p, current, model)
        assert completed["phase"] == "save_review"
        assert work.request.resource_ids == frozenset({"company-files"})
    finally:
        preserve_and_retire_checkouts(connection_factory, tmp_path, p)


def test_policy_effect_filter_and_existing_unactivated_binding_authority_are_distinct(
    connection_factory, tmp_path, tenant, instant
):
    _, host, p, seed, _, service, _ = installed_authoring(
        connection_factory, tmp_path, tenant, instant
    )
    service.policy = service.policy.model_copy(update={"effects": frozenset({"read"})})
    tools = service._tools(p)
    assert tools and all(item.effect == "read" for item in tools)
    from fyralis.execution import CapabilityBindingRef

    ordinary = PreparationCommand(
        command_id="old-reviewed-binding",
        instruction="Run the existing reviewed method.",
        outcome="Existing behavior",
        context=AskPreparationContext(question_run_id="old-reviewed-binding"),
        selection=CapabilityBindingRef(
            capability_id=seed.records[0].capability_id, capability_version=1, binding_version=1
        ),
    )
    allowed = host.preparation.host_authority(p, ordinary)
    assert service.constrain_authority(p, ordinary, allowed) is allowed
    assert not isinstance(host.preparation.authority(p, ordinary), PreparationFeedback)
