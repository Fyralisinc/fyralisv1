import pytest

from fyralis.connectors.erp_synthetic.normalization import (
    normalize_erp_synthetic_raw_page_v1,
    synthetic_compartments,
)
from fyralis.connectors.runtime import deserialize_raw_capture_message
from fyralis.evidence import RevisionCapability, SourceDescriptor
from fyralis.ingestion import deserialize_normalized_envelope
from fyralis.ingestion.erp_synthetic import (
    TrustedErpSyntheticAuthorityV1,
    adapt_erp_synthetic_snapshot_v1,
)
from fyralis.ingestion.types import AdaptedEvidenceCommandV1, TrustedSourceAuthorityV1
from tests.support.erp_synthetic import captured_inputs, installation


def snapshot():
    objects, inputs = captured_inputs()
    entry, delivery = next(
        (e, d) for e, d in inputs if e["resource_kind"] == "parties" and e["sequence"] == 0
    )
    message = deserialize_raw_capture_message(delivery.message)
    envelope = deserialize_normalized_envelope(
        normalize_erp_synthetic_raw_page_v1(message, objects.read(message.object_key), delivery)[
            0
        ].payload
    )
    current = installation(entry["company_id"])
    trusted = TrustedErpSyntheticAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            **current.model_dump(
                include={
                    "tenant_id",
                    "source_instance_id",
                    "connector_installation_id",
                    "installation_generation",
                    "source_type",
                }
            ),
            active=True,
        ),
        authority_digest=current.authority_digest,
        required_compartments=synthetic_compartments(entry["company_id"]),
        allowed_resources=("parties",),
    )
    descriptor = SourceDescriptor(
        tenant_id=current.tenant_id,
        source_instance_id=current.source_instance_id,
        source_type="erp_synthetic",
        descriptor_version=1,
        semantic_role="fabricated resource record",
        authority_notes="fabricated approved scope",
        freshness_notes="bounded fixture",
        revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
    )
    return envelope, trusted, descriptor


def test_snapshot_adapter_derives_shared_append_and_preserves_fabricated_fields():
    envelope, trusted, descriptor = snapshot()
    result = adapt_erp_synthetic_snapshot_v1(
        envelope, authority=trusted, active_descriptor=descriptor
    )
    assert isinstance(result, AdaptedEvidenceCommandV1)
    assert result.command_id == envelope.command_id_assertion
    assert result.candidate.content == envelope.payload.content
    assert result.candidate.access.required_compartments == trusted.required_compartments


@pytest.mark.parametrize(
    "mutation", ["tenant", "generation", "scope", "access", "command", "descriptor"]
)
def test_adapter_rejects_then_explicit_correction_completes(mutation):
    envelope, trusted, descriptor = snapshot()
    original = (envelope, trusted, descriptor)
    if mutation == "tenant":
        envelope = type(envelope)(
            envelope.root.model_copy(
                update={
                    "authority_assertion": envelope.authority_assertion.model_copy(
                        update={"source_instance_id": "foreign"}
                    )
                }
            )
        )
    elif mutation == "generation":
        trusted = trusted.model_copy(
            update={
                "installation": trusted.installation.model_copy(
                    update={"installation_generation": 2}
                )
            }
        )
    elif mutation == "scope":
        trusted = trusted.model_copy(update={"allowed_resources": ("invoices",)})
    elif mutation == "access":
        trusted = trusted.model_copy(update={"required_compartments": frozenset({"different"})})
    elif mutation == "command":
        envelope = type(envelope)(
            envelope.root.model_copy(update={"command_id_assertion": "forged"})
        )
    elif mutation == "descriptor":
        descriptor = descriptor.model_copy(update={"source_type": "jira"})
    assert (
        adapt_erp_synthetic_snapshot_v1(
            envelope, authority=trusted, active_descriptor=descriptor
        ).outcome
        == "rejected"
    )
    assert isinstance(
        adapt_erp_synthetic_snapshot_v1(
            original[0], authority=original[1], active_descriptor=original[2]
        ),
        AdaptedEvidenceCommandV1,
    )
