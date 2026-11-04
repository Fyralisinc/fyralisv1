from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from fyralis.connectors.acquisition_ownership import (
    AcquisitionCapabilityV1,
    AcquisitionOwnerV1,
    CapabilityOwnershipV1,
    CapabilityProfileBindingV1,
    CapabilityQualificationV1,
    NativePathStatusV1,
    QualificationLevelV1,
    SourceCapabilityOwnershipV1,
)

FIXTURE = Path(__file__).parent / "fixtures" / "mcp" / "source-capability-ownership-v1.json"


def _qualification(
    capability: AcquisitionCapabilityV1,
    *,
    level: QualificationLevelV1 = QualificationLevelV1.PROVIDER_FREE,
    parity_proven: bool = False,
) -> CapabilityQualificationV1:
    return CapabilityQualificationV1(
        qualification_id=f"qualification-{capability.value}",
        source="fireflies",
        capability=capability,
        owner=AcquisitionOwnerV1.MCP,
        level=level,
        profiles=(CapabilityProfileBindingV1(service="fireflies", profile_digest="a" * 64),),
        parity_proven=parity_proven,
        proof_reference=f"proof://fireflies/{capability.value}",
        proof_digest="b" * 64,
    )


def _entry(
    capability: AcquisitionCapabilityV1,
    *,
    active_owner: AcquisitionOwnerV1 = AcquisitionOwnerV1.NATIVE,
    shadow_owner: AcquisitionOwnerV1 | None = None,
    qualification: CapabilityQualificationV1 | None = None,
    native_path_status: NativePathStatusV1 = NativePathStatusV1.PRESERVED,
    native_retirement_approval: str | None = None,
) -> CapabilityOwnershipV1:
    return CapabilityOwnershipV1(
        capability=capability,
        active_owner=active_owner,
        shadow_owner=shadow_owner,
        qualifications=(() if qualification is None else (qualification,)),
        selected_mcp_qualification_id=(
            None if qualification is None else qualification.qualification_id
        ),
        native_path_status=native_path_status,
        native_retirement_approval=native_retirement_approval,
    )


def _complete_entries() -> tuple[CapabilityOwnershipV1, ...]:
    return tuple(
        _entry(
            capability,
            active_owner=(
                AcquisitionOwnerV1.SHARED_PIPELINE
                if capability is AcquisitionCapabilityV1.CANONICAL_WRITER
                else AcquisitionOwnerV1.NATIVE
            ),
            native_path_status=(
                NativePathStatusV1.NOT_APPLICABLE
                if capability is AcquisitionCapabilityV1.CANONICAL_WRITER
                else NativePathStatusV1.PRESERVED
            ),
        )
        for capability in AcquisitionCapabilityV1
    )


def _manifest(entries: tuple[CapabilityOwnershipV1, ...]) -> SourceCapabilityOwnershipV1:
    return SourceCapabilityOwnershipV1(source="fireflies", capabilities=entries)


def test_immutable_fixture_declares_every_capability_and_round_trips_canonically() -> None:
    fixture_bytes = FIXTURE.read_bytes()
    payload = json.loads(fixture_bytes)

    manifest = SourceCapabilityOwnershipV1.model_validate_json(fixture_bytes)

    assert tuple(item.capability for item in manifest.capabilities) == tuple(
        AcquisitionCapabilityV1
    )
    assert manifest.resolve(AcquisitionCapabilityV1.HISTORICAL_BACKFILL).shadow_owner is (
        AcquisitionOwnerV1.MCP
    )
    assert manifest.resolve(AcquisitionCapabilityV1.CANONICAL_WRITER).active_owner is (
        AcquisitionOwnerV1.SHARED_PIPELINE
    )
    assert json.loads(manifest.serialize()) == payload


def test_manifest_rejects_missing_and_duplicate_capabilities() -> None:
    entries = _complete_entries()

    with pytest.raises(ValidationError, match="exactly one ownership row"):
        _manifest(entries[:-1])
    with pytest.raises(ValidationError, match="exactly one ownership row"):
        _manifest((*entries, entries[0]))


def test_mcp_shadow_requires_provider_free_qualification_for_exact_capability() -> None:
    capability = AcquisitionCapabilityV1.HISTORICAL_BACKFILL

    with pytest.raises(ValidationError, match="MCP ownership requires one selected qualification"):
        _entry(capability, shadow_owner=AcquisitionOwnerV1.MCP)

    entry = _entry(
        capability,
        shadow_owner=AcquisitionOwnerV1.MCP,
        qualification=_qualification(capability),
    )
    assert entry.active_owner is AcquisitionOwnerV1.NATIVE

    live_shadow = _entry(
        capability,
        shadow_owner=AcquisitionOwnerV1.MCP,
        qualification=_qualification(capability, level=QualificationLevelV1.LIVE),
    )
    assert live_shadow.shadow_owner is AcquisitionOwnerV1.MCP

    wrong = _qualification(AcquisitionCapabilityV1.FRESH_RETRIEVAL)
    with pytest.raises(ValidationError, match="qualification identity differs"):
        _entry(capability, shadow_owner=AcquisitionOwnerV1.MCP, qualification=wrong)

    wrong_source_values = _qualification(capability).model_dump(mode="python")
    wrong_source_values["source"] = "jira"
    wrong_source = CapabilityQualificationV1.model_validate(wrong_source_values)
    entries = list(_complete_entries())
    entries[list(AcquisitionCapabilityV1).index(capability)] = _entry(
        capability,
        shadow_owner=AcquisitionOwnerV1.MCP,
        qualification=wrong_source,
    )
    with pytest.raises(ValidationError, match="qualification source differs"):
        _manifest(tuple(entries))


def test_mcp_cannot_become_active_from_provider_free_proof() -> None:
    capability = AcquisitionCapabilityV1.ITEM_HYDRATION

    with pytest.raises(ValidationError, match="live qualification"):
        _entry(
            capability,
            active_owner=AcquisitionOwnerV1.MCP,
            qualification=_qualification(capability),
        )
    active = _entry(
        capability,
        active_owner=AcquisitionOwnerV1.MCP,
        qualification=_qualification(capability, level=QualificationLevelV1.LIVE),
    )
    assert active.active_owner is AcquisitionOwnerV1.MCP


def test_mcp_only_capability_requires_selected_live_proof_without_native_retirement() -> None:
    capability = AcquisitionCapabilityV1.RESOURCE_DISCOVERY

    active = _entry(
        capability,
        active_owner=AcquisitionOwnerV1.MCP,
        qualification=_qualification(capability, level=QualificationLevelV1.LIVE),
        native_path_status=NativePathStatusV1.NOT_APPLICABLE,
    )

    assert active.native_path_status is NativePathStatusV1.NOT_APPLICABLE
    assert active.native_retirement_approval is None


def test_mcp_ownership_selects_one_exact_qualification_from_multiple_receipts() -> None:
    capability = AcquisitionCapabilityV1.ITEM_HYDRATION
    first = _qualification(capability, level=QualificationLevelV1.LIVE)
    second_values = first.model_dump(mode="python")
    second_values["qualification_id"] = "qualification-item_hydration-v2"
    second_values["profiles"] = (
        CapabilityProfileBindingV1(service="fireflies", profile_digest="c" * 64),
    )
    second = CapabilityQualificationV1.model_validate(second_values)

    entry = CapabilityOwnershipV1(
        capability=capability,
        active_owner=AcquisitionOwnerV1.MCP,
        qualifications=(first, second),
        selected_mcp_qualification_id=second.qualification_id,
        native_path_status=NativePathStatusV1.PRESERVED,
    )
    assert entry.selected_mcp_qualification_id == second.qualification_id

    values = entry.model_dump(mode="python")
    values["selected_mcp_qualification_id"] = "qualification-unknown"
    with pytest.raises(ValidationError, match="selected qualification"):
        CapabilityOwnershipV1.model_validate(values)


def test_canonical_writer_has_one_shared_owner_and_never_a_transport_shadow() -> None:
    capability = AcquisitionCapabilityV1.CANONICAL_WRITER

    with pytest.raises(ValidationError, match="canonical writer"):
        _entry(capability, active_owner=AcquisitionOwnerV1.NATIVE)
    with pytest.raises(ValidationError, match="canonical writer"):
        _entry(
            capability,
            active_owner=AcquisitionOwnerV1.SHARED_PIPELINE,
            shadow_owner=AcquisitionOwnerV1.MCP,
            qualification=_qualification(capability),
            native_path_status=NativePathStatusV1.NOT_APPLICABLE,
        )


def test_native_path_retirement_requires_live_parity_and_named_approval() -> None:
    capability = AcquisitionCapabilityV1.RECONCILIATION
    live_parity = _qualification(
        capability,
        level=QualificationLevelV1.LIVE,
        parity_proven=True,
    )

    with pytest.raises(ValidationError, match="retirement approval"):
        _entry(
            capability,
            active_owner=AcquisitionOwnerV1.MCP,
            qualification=live_parity,
            native_path_status=NativePathStatusV1.RETIRED,
        )
    retired = _entry(
        capability,
        active_owner=AcquisitionOwnerV1.MCP,
        qualification=live_parity,
        native_path_status=NativePathStatusV1.RETIRED,
        native_retirement_approval="approval://change-owner/2026-11-04/fireflies-reconciliation",
    )
    assert retired.native_path_status is NativePathStatusV1.RETIRED


def test_duplicate_qualification_and_provider_free_parity_claim_fail_closed() -> None:
    capability = AcquisitionCapabilityV1.HISTORICAL_BACKFILL
    qualification = _qualification(capability)
    values = _entry(
        capability,
        shadow_owner=AcquisitionOwnerV1.MCP,
        qualification=qualification,
    ).model_dump(mode="python")
    values["qualifications"] = (qualification, qualification)
    with pytest.raises(ValidationError, match="qualifications must be unique"):
        CapabilityOwnershipV1.model_validate(values)

    qualification_values = qualification.model_dump(mode="python")
    qualification_values["parity_proven"] = True
    with pytest.raises(ValidationError, match="provider-free qualification"):
        CapabilityQualificationV1.model_validate(qualification_values)


def test_one_capability_cutover_does_not_change_other_rows() -> None:
    capability = AcquisitionCapabilityV1.ITEM_HYDRATION
    before = _manifest(_complete_entries())
    entries = list(before.capabilities)
    entries[list(AcquisitionCapabilityV1).index(capability)] = _entry(
        capability,
        active_owner=AcquisitionOwnerV1.MCP,
        qualification=_qualification(capability, level=QualificationLevelV1.LIVE),
    )

    after = _manifest(tuple(entries))

    assert after.resolve(capability).active_owner is AcquisitionOwnerV1.MCP
    assert [
        value.model_dump(mode="json")
        for value in before.capabilities
        if value.capability is not capability
    ] == [
        value.model_dump(mode="json")
        for value in after.capabilities
        if value.capability is not capability
    ]


def test_unknown_fields_and_unsupported_owner_combinations_fail_closed() -> None:
    values = _entry(AcquisitionCapabilityV1.ATTACHMENTS).model_dump(mode="json")
    values["future_mode"] = "unsafe"
    with pytest.raises(ValidationError, match="Extra inputs are not permitted"):
        CapabilityOwnershipV1.model_validate(values)

    unsupported = _entry(
        AcquisitionCapabilityV1.ATTACHMENTS,
        active_owner=AcquisitionOwnerV1.UNSUPPORTED,
        native_path_status=NativePathStatusV1.NOT_APPLICABLE,
    )
    assert unsupported.active_owner is AcquisitionOwnerV1.UNSUPPORTED

    with pytest.raises(ValidationError, match=r"only MCP may shadow|unsupported capability"):
        _entry(
            AcquisitionCapabilityV1.ATTACHMENTS,
            active_owner=AcquisitionOwnerV1.UNSUPPORTED,
            shadow_owner=AcquisitionOwnerV1.MCP,
            qualification=_qualification(AcquisitionCapabilityV1.ATTACHMENTS),
            native_path_status=NativePathStatusV1.NOT_APPLICABLE,
        )
