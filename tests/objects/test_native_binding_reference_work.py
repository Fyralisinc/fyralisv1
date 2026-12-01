"""Legacy provenance recovery scans principals only for possible native candidates."""

from datetime import UTC, datetime

import pytest

from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext, TenantId
from fyralis.objects import BindEvidenceRequest, Mention, ResolutionKind, SourceReferenceInput
from fyralis.objects.payload import object_command_digest
from fyralis.objects.postgres import _native_binding_reference
from fyralis.objects.types import EvidenceObjectBinding


def _world(*, references=True, saved=False, matching=True, other_principal=False):
    tenant = TenantId("legacy-work")
    principal = PrincipalContext(tenant_id=tenant, principal_id="reader", policy_version=1)
    original = principal.model_copy(update={"principal_id": "original"})
    reference = SourceReferenceInput(source_instance_id="source", namespace="author", value="u1")
    binding = EvidenceObjectBinding(
        binding_id="binding",
        tenant_id=tenant,
        evidence_id=EvidenceId("evidence"),
        mention=Mention(text="Cedar", start=0, end=5),
        resolution_kind=ResolutionKind.RESOLVED,
        object_ids=(ObjectId("object"),),
        resolver_version="resolver",
        binding_sequence=1,
        object_registry_version=7,
        created_at=datetime(2026, 10, 30, tzinfo=UTC),
    )
    request = BindEvidenceRequest(
        tenant_id=tenant,
        evidence_id=binding.evidence_id,
        mention=binding.mention,
        principal=original if other_principal else principal,
        source_reference=reference,
        resolver_version=binding.resolver_version,
    )

    class Cursor:
        calls = None
        rows = None

        def __init__(self):
            self.calls = []

        def execute(self, sql, params):
            self.calls.append((sql, params))
            if "SELECT native_source_reference" in sql:
                self.rows = [{"native_source_reference": reference.model_dump() if saved else None}]
            elif "SELECT request_digest" in sql:
                self.rows = [
                    {
                        "request_digest": object_command_digest(request) if matching else "x",
                    }
                ]
            elif "FROM objects.object_source_refs" in sql:
                assert params == (str(tenant), ["object"], 7)
                self.rows = (
                    [
                        dict(
                            source_instance_id="source",
                            reference_namespace="author",
                            reference_value="u1",
                        )
                    ]
                    if references
                    else []
                )
            elif "FROM objects.identity_runs" in sql:
                self.rows = [dict(principal=original.model_dump(mode="json"))]
            else:
                raise AssertionError(sql)

        def fetchone(self):
            assert len(self.rows) == 1
            return self.rows[0]

        def fetchall(self):
            return self.rows

    return Cursor(), binding, principal, reference


def test_no_possible_native_key_skips_unrelated_identity_run_history():
    cursor, binding, principal, _ = _world(references=False)
    assert _native_binding_reference(cursor, binding, principal) is None
    assert len(cursor.calls) == 3
    assert not any("identity_runs" in sql for sql, _ in cursor.calls)


@pytest.mark.parametrize(
    "saved,matching,other_principal,expected_queries",
    [
        (True, True, False, 1),
        (False, True, False, 4),
        (False, True, True, 4),
        (False, False, True, 4),
    ],
)
def test_saved_and_digest_proven_native_references_preserve_exact_results(
    saved,
    matching,
    other_principal,
    expected_queries,
):
    cursor, binding, principal, reference = _world(
        saved=saved,
        matching=matching,
        other_principal=other_principal,
    )
    assert _native_binding_reference(cursor, binding, principal) == (
        reference if saved or matching else None
    )
    assert len(cursor.calls) == expected_queries
    if not saved:
        assert "object_source_refs" in cursor.calls[2][0]
        assert "identity_runs" in cursor.calls[3][0]
