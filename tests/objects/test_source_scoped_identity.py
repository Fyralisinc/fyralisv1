"""Identity decisions can be grounded in issued Evidence without text locators."""

import json
from types import SimpleNamespace

import psycopg
import pytest

from fyralis.app.shared_identity_batch import _BatchSession
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import EvidenceId
from fyralis.objects import (
    ContextualBindEvidenceRequest,
    IdentityContext,
    IdentityOutput,
    IdentityProposal,
    IdentitySource,
    IdentitySupport,
    IdentityValidationError,
    ObjectKind,
    ObjectRegistry,
    ResolutionKind,
    validate_identity_output,
)
from fyralis.providers.identity_batch import IdentityWireBatchDecisions
from fyralis.retrieval import ContextReference
from tests.support.objects_postgres_registry import _commit_evidence, _principal, _register


def _context() -> IdentityContext:
    return IdentityContext(
        trigger=IdentitySource(evidence_id=EvidenceId("E1"), text="We launched it.")
    )


def test_source_scoped_creation_needs_no_quoted_mention() -> None:
    output = IdentityOutput(
        proposals=(
            IdentityProposal(
                decision_key="I1",
                subject="Alpen Bridge",
                action="create",
                local_id="N1",
                name="Alpen Bridge",
                kind=ObjectKind.PROJECT,
                support=(IdentitySupport(evidence_id=EvidenceId("E1")),),
                reason="The source establishes a continuing project.",
            ),
        )
    )
    assert validate_identity_output(_context(), output) == output


def test_source_scoped_decisions_reject_duplicate_keys_and_unissued_support() -> None:
    proposal = IdentityProposal(
        decision_key="I1", subject="Bridge", action="unresolved", reason="Unclear referent"
    )
    with pytest.raises(IdentityValidationError, match="duplicate source decision key"):
        validate_identity_output(_context(), IdentityOutput(proposals=(proposal, proposal)))
    with pytest.raises(IdentityValidationError, match="support Evidence was not issued"):
        validate_identity_output(
            _context(),
            IdentityOutput(
                proposals=(
                    proposal.model_copy(
                        update={"support": (IdentitySupport(evidence_id=EvidenceId("E2")),)}
                    ),
                )
            ),
        )


def test_active_wire_has_no_mention_locator() -> None:
    schema = IdentityWireBatchDecisions.model_json_schema()
    proposal = schema["$defs"]["IdentityWireProposal"]["properties"]
    assert "mention" not in proposal
    assert {"decision_key", "subject"} <= proposal.keys()


def test_active_wire_converts_without_reading_source_text() -> None:
    session = object.__new__(_BatchSession)
    session.refs = {"S1": EvidenceId("E1")}
    session.tenant = "tenant-a"
    session.principal = object()
    session.candidate_selectors = {"S1": {}}
    session.app = SimpleNamespace(evidence=SimpleNamespace(get=lambda *_: SimpleNamespace()))
    wire = IdentityWireBatchDecisions.model_validate_json(
        json.dumps({
            "sources": [
                {
                    "source": "S1",
                    "decisions": {
                        "proposals": [
                            {
                                "action": "create",
                                "decision_key": "I1",
                                "subject": "Alpen Bridge",
                                "targets": [],
                                "local_id": "N1",
                                "name": "Alpen Bridge",
                                "kind": "project",
                                "support": [],
                                "reason": "Continuing project",
                            }
                        ]
                    },
                }
            ]
        })
    )
    converted = session._convert_wire(wire)
    proposal = converted.sources[0].decisions.proposals[0]
    assert proposal.mention is None
    assert proposal.decision_key == "I1"


def test_retrieved_source_decision_has_no_fake_text_span() -> None:
    reference = ContextReference(
        text="Alpen Bridge", decision_key="I1", resolution_kind=ResolutionKind.UNRESOLVED
    )
    assert reference.start is None and reference.end is None


def test_source_key_binding_is_durable_and_correctable(
    object_registry: ObjectRegistry,
    evidence_ledger: EvidenceLedger,
    tenant,
    postgres_database_url: str,
) -> None:
    first = _register(object_registry, tenant, "Bridge One", "source-key-first")
    second = _register(object_registry, tenant, "Bridge Two", "source-key-second")
    evidence = _commit_evidence(evidence_ledger, tenant, "A connector was discussed.", "source-key")
    request = ContextualBindEvidenceRequest(
        tenant_id=tenant,
        evidence_id=evidence.evidence_id,
        decision_key="I1",
        subject="Bridge",
        resolver_version="source-key-v1",
        principal=_principal(tenant),
        selected_object_ids=(first.object.object_id,),
        support_evidence_ids=(evidence.evidence_id,),
        expected_registry_version=object_registry.object_registry_version(tenant),
    )
    original = object_registry.bind(request, "source-key-bind")
    assert original.binding.mention is None
    assert original.binding.decision_key == "I1"
    corrected = object_registry.bind(
        request.model_copy(
            update={
                "selected_object_ids": (second.object.object_id,),
                "expected_current_binding_id": original.binding.binding_id,
            }
        ),
        "source-key-correct",
    )
    assert corrected.binding.supersedes_binding_id == original.binding.binding_id
    assert corrected.binding.object_ids == (second.object.object_id,)
    assert object_registry.current_binding(request) == corrected.binding
    with psycopg.connect(postgres_database_url) as connection:
        rows = connection.execute(
            "SELECT decision_key, mention_start FROM objects.current_evidence_bindings "
            "WHERE evidence_id=%s",
            (str(evidence.evidence_id),),
        ).fetchall()
    assert rows == [("I1", None)]
