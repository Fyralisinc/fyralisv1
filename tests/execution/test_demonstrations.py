import hashlib
import json

import pytest

from fyralis.app import compose_runtime
from fyralis.app.demonstrations import (
    DemoArtifact,
    DemonstrationImport,
    DemonstrationService,
    DemoStep,
    TeachingCapture,
    TeachingStep,
)
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.foundation import EvidenceId, ObjectId, TenantId
from fyralis.objects import ObjectKind
from fyralis.tools.artifacts import ArtifactRef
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
    initial_basis = service.basis(viewer, evidence_id)
    assert service.basis_is_current(viewer, initial_basis)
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
    assert service.submit(viewer, corrected) == later
    assert service.authorize_basis(viewer, initial_basis)
    assert not service.basis_is_current(viewer, initial_basis)
    reviewed_basis = service.basis(viewer, later)
    assert reviewed_basis.root_evidence_id == evidence_id
    assert reviewed_basis.correction_evidence_ids == (later,)
    assert service.basis_is_current(viewer, reviewed_basis)
    fork = service.submit(
        viewer,
        corrected.model_copy(update={"command_id": "fork", "correction": "Conflicting claim"}),
    )
    forked_basis = service.basis(viewer, evidence_id)
    assert set(forked_basis.correction_evidence_ids) == {later, fork}
    assert not service.basis_is_current(viewer, reviewed_basis)
    assert service.authorize_basis(viewer, reviewed_basis)
    assert service.basis(viewer, fork) == forked_basis
    raw_bytes = raw.candidate.content.encode()
    artifact = ArtifactRef(
        resource_id="teaching-workspace",
        artifact_id="walkthrough",
        logical_revision=1,
        sha256=hashlib.sha256(raw_bytes).hexdigest(),
        media_type="text/plain",
        byte_count=len(raw_bytes),
        evidence_id=str(raw.evidence_id),
        payload_digest=raw.stable_payload_digest,
    )
    service.read_artifact = lambda p, ref: raw_bytes
    capture = TeachingCapture(
        command_id="explicit-stop",
        provider_object_id=company.object_id,
        demonstrator_object_id=actor.object_id,
        scope="Current app actions only",
        narration="First compare current revisions, then request separate reviewer acceptance.",
        artifacts=(artifact,),
        steps=(
            TeachingStep(
                key="check",
                action="Compare exact revisions",
                artifact_indexes=(0,),
                rationale="Historical tests do not prove this fix",
                meaning="observed_practice",
            ),
        ),
    )
    with pytest.raises(PermissionError, match="bytes"):
        service.capture(
            viewer,
            capture.model_copy(
                update={"artifacts": (artifact.model_copy(update={"sha256": "b" * 64}),)}
            ),
        )
    captured = service.capture(viewer, capture)
    assert service.capture(viewer, capture) == captured
    captured_trace = service.read(viewer, captured)
    capture_raw = runtime.evidence.get(tenant, captured_trace.raw_evidence_id, viewer)
    assert (
        capture_raw.candidate.source_instance_id
        == "fyralis:human-company-demonstration-captures:v1"
    )
    assert capture_raw.candidate.author_locator == "person-object:" + str(actor.object_id)
    assert json.loads(capture_raw.candidate.content)["capture"]["narration"] == capture.narration
    assert captured_trace.steps[0].artifacts[0].evidence_id == raw.evidence_id
    with pytest.raises(PermissionError, match="completed native"):
        service.capture(
            viewer,
            capture.model_copy(
                update={
                    "command_id": "spoofed-action",
                    "action_command_ids": ("not-a-real-command",),
                }
            ),
        )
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


def test_demonstration_reads_batch_duplicate_sources_and_recheck_native_entitlements(
    connection_factory, instant, monkeypatch
):
    from datetime import timedelta

    from fyralis.connectors import normalize_document
    from fyralis.evidence import EntitlementCapability
    from tests.evidence.test_document_store import (
        _entitlement,
        _first_blocks,
        _ledger,
        _occurrence,
    )

    tenant = TenantId("demo-batched-custody")
    viewer = principal(tenant)
    runtime = compose_runtime(connection_factory, NoCalls())
    ledger = _ledger(connection_factory, instant, tenant)
    company = register_object(runtime.objects, tenant, "Alpen", "batch-demo-company")
    actor = register_object(
        runtime.objects, tenant, "Preparer", "batch-demo-person", kind=ObjectKind.PERSON
    )
    doc = ledger.append_document_revision(
        normalize_document(
            _occurrence(
                tenant,
                _first_blocks(),
                revision="r1",
                entitlement=_entitlement(
                    capability=EntitlementCapability.COARSE_ORGANIZATION, observed_at=instant
                ),
            )
        ),
        "batch-demo-document",
    ).inserted_evidence[0]
    originals = [
        commit_evidence(
            ledger,
            tenant,
            source="batch-demo-originals",
            item=str(index),
            content=f"Original method source {index}",
        )
        for index in range(11)
    ]
    all_refs = (doc, *originals)
    raw = originals[0]
    request = DemonstrationImport(
        command_id="batch-demo",
        provider_object_id=company.object_id,
        demonstrator_object_id=actor.object_id,
        scope="Read exact reviewed method originals",
        raw_evidence_id=raw.evidence_id,
        raw_payload_digest=raw.stable_payload_digest,
        steps=tuple(
            DemoStep(
                key=f"step-{index}",
                action=f"Review step {index}",
                artifacts=tuple(
                    DemoArtifact(evidence_id=item.evidence_id, revision=item.candidate.revision_key)
                    for item in all_refs
                ),
                rationale="Every original remains an independent visibility requirement",
                meaning="observed_practice",
            )
            for index in range(4)
        ),
    )
    service = DemonstrationService(
        connection_factory,
        retrieval=runtime.retrieval,
        evidence=ledger,
        authorize=lambda p, o: GoalDeclarationGrant(actor_object_id=actor.object_id),
    )
    identifier = service.submit(viewer, request)
    saved = ledger.get(tenant, identifier, viewer)
    assert saved is not None
    expected_refs = frozenset(item.evidence_id for item in all_refs)
    calls = []
    connection_count = [0]
    native_visible, native_connect = ledger.visible_ids, ledger._connect

    def tracked_visible(tenant_id, identifiers, current_principal):
        calls.append((tenant_id, identifiers, current_principal))
        return native_visible(tenant_id, identifiers, current_principal)

    def tracked_connect():
        connection_count[0] += 1
        return native_connect()

    monkeypatch.setattr(ledger, "visible_ids", tracked_visible)
    monkeypatch.setattr(ledger, "_connect", tracked_connect)

    def read_exact():
        calls.clear()
        connection_count[0] = 0
        assert service.read(viewer, identifier) == request
        assert calls == [(tenant, tuple(sorted(expected_refs, key=str)), viewer)]
        # One trace read, one current source-visibility statement, one raw-source read.
        # Forty-nine source occurrences (12 distinct IDs) do not create 49 queries.
        assert connection_count[0] == 3

    read_exact()
    ledger.append_document_entitlement(
        tenant,
        doc.candidate.source_instance_id,
        "operating-plan",
        _entitlement(
            capability=EntitlementCapability.UNAVAILABLE,
            observed_at=instant + timedelta(minutes=1),
        ),
        "batch-demo-revoke",
    )
    # The public demonstration remains readable; its required native source is revoked.
    assert ledger.get(tenant, identifier, viewer) == saved
    with pytest.raises(PermissionError, match="source access"):
        service.read(viewer, identifier)
    ledger.append_document_entitlement(
        tenant,
        doc.candidate.source_instance_id,
        "operating-plan",
        _entitlement(
            capability=EntitlementCapability.COARSE_ORGANIZATION,
            observed_at=instant + timedelta(minutes=2),
        ),
        "batch-demo-restore",
    )
    read_exact()
    assert ledger.get(tenant, identifier, viewer) == saved

    # A controlled stored-custody fault must not turn an absent reference into visibility.
    broken_step = request.steps[0].model_copy(
        update={
            "artifacts": (
                DemoArtifact(evidence_id=EvidenceId("missing-native-original"), revision="r1"),
                *request.steps[0].artifacts[1:],
            )
        }
    )
    broken = request.model_copy(update={"steps": (broken_step, *request.steps[1:])})
    bad = ledger.append(
        saved.candidate.model_copy(
            update={
                "source_item_key": "batch-demo-missing-source",
                "content": saved.candidate.content.split("\n", 1)[0]
                + "\n"
                + broken.model_dump_json(),
            }
        ),
        "batch-demo-missing-source",
    ).evidence
    with pytest.raises(PermissionError, match="source access"):
        service.read(viewer, bad.evidence_id)
    read_exact()
