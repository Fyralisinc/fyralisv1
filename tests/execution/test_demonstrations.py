import pytest

from fyralis.app import compose_runtime
from fyralis.app.demonstrations import (
    DemoArtifact,
    DemonstrationImport,
    DemonstrationService,
    DemoStep,
)
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.foundation import EvidenceId, ObjectId, TenantId
from fyralis.objects import ObjectKind
from tests.retrieval.conftest import commit_evidence, principal, register_object


class NoCalls:
    def deliberate(self, request):
        raise AssertionError("Demonstration custody must not contact a model")


def test_native_demonstration_custody_replay_attribution_and_correction(connection_factory):
    runtime = compose_runtime(connection_factory, NoCalls())
    tenant = TenantId("demo-alpen")
    viewer = principal(tenant)
    company = register_object(runtime.objects, tenant, "Alpen", "demo-company")
    actor = register_object(
        runtime.objects, tenant, "Preparer", "demo-person", kind=ObjectKind.PERSON
    )
    raw = commit_evidence(
        runtime.evidence,
        tenant,
        source="shared-demo",
        item="walkthrough",
        content="Shared walkthrough: use the test run from the exact fix revision.",
    )
    service = DemonstrationService(
        connection_factory,
        retrieval=runtime.retrieval,
        evidence=runtime.evidence,
        authorize=lambda p, o: GoalDeclarationGrant(actor_object_id=actor.object_id),
    )
    request = DemonstrationImport(
        command_id="first",
        provider_object_id=company.object_id,
        demonstrator_object_id=actor.object_id,
        scope="Bridge audit evidence preparation",
        raw_evidence_id=raw.evidence_id,
        raw_payload_digest=raw.stable_payload_digest,
        steps=(
            DemoStep(
                key="check",
                action="Compare the fix and executed test revision",
                artifacts=(DemoArtifact(evidence_id=raw.evidence_id, revision="r1"),),
                rationale="The auditor must review the tested fix",
                meaning="observed_practice",
            ),
        ),
    )
    evidence_id = service.submit(viewer, request)
    assert service.submit(viewer, request) == evidence_id
    saved = runtime.evidence.get(tenant, evidence_id, viewer)
    assert str(saved.candidate.source_instance_id) == "fyralis:human-company-demonstrations:v1"
    assert saved.candidate.author_locator == "person-object:" + str(actor.object_id)
    assert "observed_practice" in saved.candidate.content
    assert dict(saved.candidate.attributes)["raw_evidence_id"] == str(raw.evidence_id)
    corrected = request.model_copy(
        update={
            "command_id": "correction",
            "corrects_evidence_id": evidence_id,
            "correction": "The omitted reviewer was a one-off omission, not the reusable policy.",
            "steps": (
                request.steps[0].model_copy(
                    update={"omissions": ("Reviewer omitted in this case only",)}
                ),
            ),
        }
    )
    later = service.submit(viewer, corrected)
    assert later != evidence_id and runtime.evidence.get(tenant, evidence_id, viewer) == saved
    assert dict(runtime.evidence.get(tenant, later, viewer).candidate.attributes)[
        "correction_of"
    ] == str(evidence_id)
    with pytest.raises(PermissionError):
        service.submit(
            viewer,
            request.model_copy(
                update={"command_id": "spoofed", "demonstrator_object_id": ObjectId("someone-else")}
            ),
        )
    with pytest.raises(PermissionError):
        service.submit(
            viewer,
            request.model_copy(
                update={"command_id": "missing", "raw_evidence_id": EvidenceId("missing")}
            ),
        )
