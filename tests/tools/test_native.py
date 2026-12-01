from datetime import timedelta

from fyralis.app.tool_bindings import EvidenceReadOutput, evidence_tool
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import AccessLabel, FrozenClock
from fyralis.tools import ToolConnection, ToolDispatcher, ToolGrant, ToolInvocation
from tests.evidence.conftest import candidate, source_descriptor
from tests.tools.test_dispatch import NOW, P


def test_original_source_is_read_through_native_authorization_and_corrected_scope(
    connection_factory,
):
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(NOW))
    ledger.register_source(source_descriptor(P.tenant_id, "controlled-source"))
    original = candidate(P.tenant_id, "controlled-source", "finding", "r1", order=1)
    original = original.model_copy(
        update={
            "access": AccessLabel(
                tenant_id=P.tenant_id, required_compartments=frozenset({"security"})
            )
        }
    )
    stored = ledger.append(original, "native-tool-source").evidence
    binding = evidence_tool(
        ledger, connection_id="native", issued_ids=frozenset({stored.evidence_id})
    )
    connection = ToolConnection(
        connection_id="native",
        tenant_id=P.tenant_id,
        provider="fyralis",
        actor_id=str(P.principal_id),
        generation=1,
    )
    grant = ToolGrant(
        grant_id="native-grant",
        issuer_id="sponsor",
        tenant_id=P.tenant_id,
        principal_id=P.principal_id,
        tool=binding.ref,
        connection_id="native",
        connection_generation=1,
        effect="read",
        resource_ids=frozenset({str(stored.evidence_id)}),
        valid_until=NOW + timedelta(hours=1),
    )
    d = ToolDispatcher(
        connections=lambda _: connection, grants=lambda p, t: grant, clock=FrozenClock(NOW)
    )
    d.register(binding)
    request = ToolInvocation(
        command_id="native-read",
        tool=binding.ref,
        arguments_json='{"resource_id":"' + str(stored.evidence_id) + '"}',
    )
    denied = d.invoke(P.model_copy(update={"compartments": frozenset()}), request)
    assert denied.status == "rejected" and stored.candidate.content not in denied.model_dump_json()
    allowed = d.invoke(P, request)
    assert allowed.status == "completed"
    result = EvidenceReadOutput.model_validate_json(allowed.data_json)
    assert result.evidence == stored
    assert allowed.access == stored.candidate.access
