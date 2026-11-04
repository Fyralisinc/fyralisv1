"""State words cannot authorize or reject Object links by themselves."""

from types import SimpleNamespace

import pytest

from fyralis.foundation import EvidenceId, HandleKind, ObjectId, RunHandle, TenantId
from fyralis.objects import ResolutionKind
from fyralis.semantic_loop.admission import IssuedEvidence, TrustedAdmission
from fyralis.semantic_loop.errors import HandleAdmissionError


class AmbiguousNameGrounder:
    def object_registry_version(self, _tenant_id):
        return 1

    def ground(self, _tenant_id, _language, candidate_handles, **_kwargs):
        return SimpleNamespace(
            object_registry_version=1,
            resolutions=(
                SimpleNamespace(
                    kind=(
                        ResolutionKind.RESOLVED
                        if len(candidate_handles) == 1
                        else ResolutionKind.AMBIGUOUS
                    ),
                    object_handles=candidate_handles,
                ),
            ),
        )


def _admit(statement, bound=()):
    source = RunHandle(kind=HandleKind.EVIDENCE, token="h_source")
    issued = IssuedEvidence(
        handle=source,
        evidence_id=EvidenceId("e_source"),
        bound_object_ids=tuple(ObjectId(item) for item in bound),
    )
    return TrustedAdmission(None, AmbiguousNameGrounder())._admit_state_language(
        SimpleNamespace(tenant_id=TenantId("tenant"), principal=None, object_registry_version=1),
        (
            RunHandle(kind=HandleKind.OBJECT, token="document_infrastructure"),
            RunHandle(kind=HandleKind.OBJECT, token="channel_infrastructure"),
        ),
        statement,
        (source,),
        issued_evidence_by_handle={source: issued},
    )


@pytest.mark.parametrize(
    "statement",
    (
        "The product involves wallet infrastructure.",
        "Attributed report: The bridge remains under development.",
        "The handbook calls it Infrastructure.",
        "David described a mystery integration partner (identity unresolved).",
    ),
)
def test_unbound_name_collision_preserves_state_without_object_links(statement):
    assert _admit(statement)[0] == statement
    assert _admit(statement)[2] == set()


def test_only_a_unique_source_bound_candidate_can_add_a_link():
    assert _admit("The product involves wallet infrastructure.", ("document_infrastructure",))[
        2
    ] == {ObjectId("document_infrastructure")}
    assert (
        _admit(
            "The product involves wallet infrastructure.",
            ("document_infrastructure", "channel_infrastructure"),
        )[2]
        == set()
    )


def test_state_prose_still_requires_an_issued_basis_handle():
    source = RunHandle(kind=HandleKind.EVIDENCE, token="h_unissued")
    with pytest.raises(HandleAdmissionError, match="not issued"):
        TrustedAdmission(None, AmbiguousNameGrounder())._admit_state_language(
            SimpleNamespace(
                tenant_id=TenantId("tenant"), principal=None, object_registry_version=1
            ),
            (),
            "The product involves wallet infrastructure.",
            (source,),
            issued_evidence_by_handle={},
        )
