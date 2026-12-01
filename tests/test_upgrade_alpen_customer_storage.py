"""Scope translation must never rewrite the company's opaque source metadata."""

from collections import Counter
from pathlib import Path

import pytest

from fyralis.foundation import AccessLabel, PrincipalContext
from fyralis.objects import Object
from scripts.upgrade_alpen_customer_storage import normalize, signatures

ROOT = Path(__file__).resolve().parents[1]


def test_native_envelopes_are_scoped_and_opaque_attributes_are_exact():
    attrs = {
        "principal_id": "paper-author",
        "policy_version": 1,
        "compartments": [],
        "access_scope_digest": "unrelated-source-value",
    }
    value = {
        "principal": {"principal_id": "worker", "policy_version": 1, "compartments": []},
        "access": {},
        "attributes": attrs,
        "object": {
            "object_id": "obj_a",
            "kind": "person",
            "canonical_name": "Engineer",
            "object_version": 1,
            "created_at": "2026-10-24T00:00:00Z",
        },
        "empty_metadata": {},
        "snapshot": {"access_scope_digest": "old"},
    }
    out = normalize(value, "tenant-alpen", {"old": "new"}, signatures(ROOT), Counter())
    assert (
        PrincipalContext.model_validate_json(__import__("json").dumps(out["principal"])).tenant_id
        == "tenant-alpen"
    )
    assert (
        AccessLabel.model_validate_json(__import__("json").dumps(out["access"])).tenant_id
        == "tenant-alpen"
    )
    assert (
        Object.model_validate_json(__import__("json").dumps(out["object"])).tenant_id
        == "tenant-alpen"
    )
    assert out["attributes"] == attrs
    assert out["empty_metadata"] == {}
    assert out["snapshot"] == {"access_scope_digest": "new"}
    assert "tenant_id" not in value["principal"]


def test_unknown_or_cross_tenant_scope_is_rejected():
    sigs = signatures(ROOT)
    with pytest.raises(AssertionError, match="unknown access scope"):
        normalize({"access_scope_digest": "unknown"}, "alpen", {}, sigs, Counter())
    with pytest.raises(AssertionError):
        normalize({"tenant_id": "other"}, "alpen", {}, sigs, Counter())


def test_entitlement_translation_preserves_restriction_and_principal():
    value = {
        "company_visible": False,
        "allowed_principal_ids": ["engineer"],
        "required_compartments": ["restricted"],
    }
    out = normalize(value, "alpen", {}, signatures(ROOT), Counter())
    assert out == {
        "tenant_visible": False,
        "allowed_principal_ids": ["engineer"],
        "required_compartments": ["restricted"],
    }


def test_vector_equality_is_bitwise_and_preserves_negative_zero():
    from scripts.upgrade_alpen_customer_storage import logical_digest

    table = "retrieval.state_text_embeddings"
    a = {"embedding": [0.0] * 512}
    b = {"embedding": [-0.0] + [0.0] * 511}
    assert logical_digest(table, a) != logical_digest(table, b)
    assert logical_digest(table, a) == logical_digest(table, {"embedding": [0] * 512})


def test_import_restores_identity_and_unowned_nextval_without_rewinding(connection_factory):
    from scripts.upgrade_alpen_customer_storage import restore_native_allocators

    with connection_factory() as c:
        c.execute("CREATE SCHEMA allocator_proof")
        c.execute("CREATE SEQUENCE allocator_proof.explicit_clock")
        c.execute(
            "CREATE TABLE allocator_proof.rows ("
            "id bigint GENERATED ALWAYS AS IDENTITY, "
            "publication bigint DEFAULT nextval('allocator_proof.explicit_clock'))"
        )
        c.execute(
            "INSERT INTO allocator_proof.rows(id,publication) "
            "OVERRIDING SYSTEM VALUE VALUES (100,200)"
        )
        proof = restore_native_allocators(c)
        assert any(p["sequence"] == "allocator_proof.explicit_clock" for p in proof)
        assert c.execute(
            "INSERT INTO allocator_proof.rows DEFAULT VALUES RETURNING id,publication"
        ).fetchone() == (101, 201)
        # A previously charged allocation, even without a row, cannot be rewound.
        c.execute("SELECT setval('allocator_proof.explicit_clock',300,true)")
        restore_native_allocators(c)
        assert c.execute("SELECT nextval('allocator_proof.explicit_clock')").fetchone() == (301,)


def test_bulk_json_packets_measure_utf8_and_keep_every_row_in_order():
    from scripts.upgrade_alpen_customer_storage import json_packets

    rows = [{"text": "é" * 16}, {"text": "x" * 70}, {"text": "last"}]
    packets = list(json_packets(rows, maximum_bytes=50))
    assert len(packets) == 3
    assert [row for packet in packets for row in packet] == rows
    assert list(json_packets([], maximum_bytes=50)) == []


def test_historical_annotations_have_exact_inverse_and_business_json_is_untouched():
    from pydantic import TypeAdapter

    from fyralis.foundation import Contract, TenantId
    from scripts.upgrade_alpen_customer_storage import native_json_contract

    class Saved(Contract):
        tenant_id: TenantId
        statement: str
        attributes: dict

    original = {
        "statement": "The release requires engineer confirmation.",
        "attributes": {"subject": "business text", "tenant_id": "paper value"},
        "discovery_queries": [{"query_digest": "old", "hits": [1, 2]}],
    }
    translated, patches = native_json_contract(TypeAdapter(Saved), original, "tenant-alpen")
    assert translated["statement"] == original["statement"]
    assert translated["attributes"] == original["attributes"]
    assert translated["tenant_id"] == "tenant-alpen"
    assert {tuple(p["path"]) for p in patches} == {("tenant_id",), ("discovery_queries",)}
    assert "tenant_id" not in original and "discovery_queries" in original
    assert (
        next(p for p in patches if p["operation"] == "remove")["value"]
        == original["discovery_queries"]
    )


def test_historical_translation_rejects_unknown_fields_or_missing_business_values():
    from pydantic import TypeAdapter

    from fyralis.foundation import Contract, TenantId
    from scripts.upgrade_alpen_customer_storage import native_json_contract

    class Saved(Contract):
        tenant_id: TenantId
        statement: str

    for value in (
        {"tenant_id": "alpen", "statement": "Known", "invented_fact": "bad"},
        {"tenant_id": "alpen", "discovery_queries": []},
    ):
        with pytest.raises(ValueError, match="untranslated native contract"):
            native_json_contract(TypeAdapter(Saved), value, "alpen")


def test_old_identity_output_requires_exact_completed_original_protocol_proof():
    from scripts.upgrade_alpen_customer_storage import digest, verify_historical_identity_output

    output = {"proposals": [{"subject": "Company", "mention": None}]}
    row = {
        "tenant_id": "alpen",
        "command_id": "old-command",
        "status": "completed",
        "output_json": output,
    }
    proof = {
        "status": "original_identity_protocol_verified",
        "target": "copy",
        "target_oid": 42,
        "tenant": "alpen",
        "outputs_sha256": {"old-command": digest(output)},
    }
    verify_historical_identity_output(proof, row, "copy", 42, "alpen")
    assert row["output_json"] == output
    for changed in (
        {**row, "status": "prepared"},
        {**row, "command_id": "new-command"},
        {**row, "tenant_id": "other"},
        {**row, "output_json": {"proposals": []}},
    ):
        with pytest.raises(ValueError, match="exact original-protocol proof"):
            verify_historical_identity_output(proof, changed, "copy", 42, "alpen")
    with pytest.raises(ValueError, match="exact original-protocol proof"):
        verify_historical_identity_output(proof, row, "copy", 43, "alpen")


def test_historical_translation_resolves_actual_union_tag_without_changing_type():
    from typing import Annotated, Literal

    from pydantic import Field, TypeAdapter

    from fyralis.foundation import Contract, TenantId
    from scripts.upgrade_alpen_customer_storage import native_json_contract

    class A(Contract):
        result: Literal["a"]
        tenant_id: TenantId
        statement: str

    class B(Contract):
        result: Literal["b"]
        tenant_id: TenantId
        quantity: int

    adapter = TypeAdapter(Annotated[A | B, Field(discriminator="result")])
    out, patches = native_json_contract(
        adapter, {"result": "a", "statement": "Known", "subject": True}, "alpen"
    )
    assert out == {"result": "a", "statement": "Known", "tenant_id": "alpen"}
    assert len(patches) == 2


def test_native_normalization_starts_snapshot_before_identity_queries(
    connection_factory, postgres_database_url, tenant, tmp_path
):
    import json
    from types import SimpleNamespace

    from psycopg.conninfo import conninfo_to_dict

    from scripts.upgrade_alpen_customer_storage import normalize_native_storage

    with connection_factory() as c:
        oid = c.execute("SELECT oid FROM pg_database WHERE datname=current_database()").fetchone()[
            0
        ]
    receipt = tmp_path / "native.json"
    normalize_native_storage(
        SimpleNamespace(
            target=conninfo_to_dict(postgres_database_url)["dbname"],
            target_oid=oid,
            tenant=str(tenant),
            receipt=str(receipt),
        )
    )
    result = json.loads(receipt.read_text())
    assert result["status"] == "native_historical_contracts_normalized"
    assert result["every_patch_inverse_verified"]
    assert result["model_calls"] == 0
