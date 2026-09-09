import json
from datetime import datetime

import pytest

from fyralis.evidence import EvidenceLedger, SemanticRoute
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId, TenantId
from fyralis.objects import ObjectRegistry
from scripts.prepare_rook_demo import STAGE, source_rows, validate
from scripts.rook_demo_inputs import append_fixed, candidate


def inputs():
    return (
        source_rows(),
        json.loads((STAGE / "identities.json").read_text()),
        json.loads((STAGE / "bindings.json").read_text()),
    )


def test_frozen_sources_and_identity_metadata():
    proof = validate()
    assert proof["records"] == 238
    assert proof["objects"] == 52
    rows, catalog, bindings = inputs()
    assert len({r["author_id"] for r in rows}) == 25
    questions = json.loads((STAGE / "questions.json").read_text())
    assert len(questions) == 66
    assert all(
        set(q) == {"question_id", "cutoff", "principal_compartments", "temporal_mode", "question"}
        for q in questions
    )
    assert all(
        set(o) == {"key", "name", "kind", "definition_record", "available_at", "surfaces"}
        for o in catalog
    )
    for item in json.loads((STAGE / "schedule.json").read_text()):
        assert item["record_ids"] == [
            r["record_id"] for r in rows if r["available_at"] <= item["cutoff"]
        ]
    for row in rows:
        normalized = candidate(row, TenantId("rook-check"))
        assert normalized.source_item_key == row["source_item_id"]
        assert normalized.revision_key == row["revision_id"]
        assert normalized.author_locator == row["author_id"]
        assert normalized.source_updated_at == datetime.fromisoformat(row["source_updated_at"])
        assert normalized.access.required_compartments == frozenset(row["required_compartments"])
    # This source intentionally cannot establish which Alex was intended.
    ambiguous = next(b for b in bindings if b["record_id"] == "S070")
    assert not any(b["key"] in {"U08", "U09"} for b in ambiguous["bindings"])


def test_all_records_ingest_without_text_resolution_and_replay(connection_factory, monkeypatch):
    import fyralis.objects.postgres as objects_pg

    def forbidden(*args, **kwargs):
        raise AssertionError("Automatic text/alias resolution must never be called")

    monkeypatch.setattr(objects_pg, "_resolve_text_ids", forbidden)
    rows, catalog, bindings = inputs()
    tenant = TenantId("rook-fixed-ingest")
    public = PrincipalContext(
        tenant_id=tenant, principal_id=PrincipalId("public"), policy_version=1
    )
    saved = []
    routes = []
    for row, fixed in zip(rows, bindings, strict=True):
        now = datetime.fromisoformat(row["available_at"])
        ledger = EvidenceLedger(connection_factory, clock=FrozenClock(now))
        registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(now))
        result, receipts = append_fixed(
            row, fixed, catalog, tenant=tenant, evidence=ledger, registry=registry, now=now
        )
        assert len(receipts) == len(fixed["bindings"])
        assert all(len(r.binding.object_ids) == 1 for r in receipts)
        assert ledger.get(tenant, result.evidence.evidence_id, public) is not None or bool(
            row["required_compartments"]
        )
        if row["required_compartments"]:
            assert ledger.get(tenant, result.evidence.evidence_id, public) is None
        saved.append(result.evidence.evidence_id)
        routes.append(result.semantic_route)
    assert SemanticRoute.RECONCILE in routes
    assert SemanticRoute.ASSIMILATE in routes
    with connection_factory() as connection:
        before = connection.execute(
            "SELECT (SELECT count(*) FROM objects.evidence_binding_decisions), "
            "(SELECT count(*) FROM evidence.route_outbox)"
        ).fetchone()
    for row, fixed, evidence_id, route in zip(rows, bindings, saved, routes, strict=True):
        now = datetime.fromisoformat(row["available_at"])
        ledger = EvidenceLedger(connection_factory, clock=FrozenClock(now))
        registry = ObjectRegistry(connection_factory, ledger, clock=FrozenClock(now))
        result, receipts = append_fixed(
            row, fixed, catalog, tenant=tenant, evidence=ledger, registry=registry, now=now
        )
        assert result.evidence.evidence_id == evidence_id
        assert result.semantic_route == route
    with connection_factory() as connection:
        after = connection.execute(
            "SELECT (SELECT count(*) FROM objects.evidence_binding_decisions), "
            "(SELECT count(*) FROM evidence.route_outbox)"
        ).fetchone()
    assert before == after


def test_late_source_rejected_before_writes():
    rows, catalog, bindings = inputs()
    with pytest.raises(ValueError, match="not available"):
        append_fixed(
            rows[-1],
            bindings[-1],
            catalog,
            tenant=TenantId("rook-check"),
            evidence=None,
            registry=None,
            now=datetime.fromisoformat(rows[0]["available_at"]),
        )


def test_project_associations_are_independent_of_document_titles_and_body_mentions():
    rows, _catalog, bindings = inputs()
    by_id = {b["record_id"]: b for b in bindings}
    # Independent source-based expectations, not a recount of the builder's own matches.
    for record, project in [("N002", "harbor"), ("N009", "harbor"), ("N014", "cedar")]:
        assert project in {b["key"] for b in by_id[record]["bindings"]}
        assert any(b["key"].startswith("page:") for b in by_id[record]["bindings"])
    relay = next(b for b in by_id["S006"]["bindings"] if b["key"] == "relay")
    assert relay["context_surface"] == "#proj-relay"
    row = next(r for r in rows if r["record_id"] == "S006")
    assert relay["text"] == row["content"]
    assert "Relay" not in row["content"]
    # A customer channel is not automatic authority for any one project.
    assert "harbor" not in {b["key"] for b in by_id["S004"]["bindings"]}


def test_forged_channel_reference_rejected_before_writes():
    rows, catalog, bindings = inputs()
    row = next(r for r in rows if r["record_id"] == "S006")
    fixed = next(b for b in bindings if b["record_id"] == "S006")
    fixed = {
        **fixed,
        "bindings": [
            {**b, "context_surface": "#proj-harbor"} if b.get("context_surface") else b
            for b in fixed["bindings"]
        ],
    }
    with pytest.raises(ValueError, match="Invalid native project association"):
        append_fixed(
            row,
            fixed,
            catalog,
            tenant=TenantId("bad-context"),
            evidence=None,
            registry=None,
            now=datetime.fromisoformat(row["available_at"]),
        )


def test_v4_changes_only_explicit_notion_project_associations():
    old = {
        r["record_id"]: r
        for r in json.loads((STAGE.parent / "rook_known_identity_v3/bindings.json").read_text())
    }
    rows, _catalog, current = inputs()
    by_id = {r["record_id"]: r for r in rows}
    changes = []
    for row in current:
        prior = old[row["record_id"]]["bindings"]
        assert all(b in row["bindings"] for b in prior)
        for binding in row["bindings"]:
            if binding not in prior:
                source = by_id[row["record_id"]]
                assert source["source"] == "notion"
                assert source["surface"].split(" / ")[0].lower() == binding["key"]
                changes.append((row["record_id"], binding["key"]))
    assert ("N019", "loom") in changes
    assert len(changes) == 7


@pytest.mark.parametrize("source", ["notion", "slack"])
def test_forged_notion_project_prefix_is_not_identity_authority(source):
    rows, catalog, bindings = inputs()
    row = next(r for r in rows if r["record_id"] == "N019")
    fixed = next(r for r in bindings if r["record_id"] == "N019")
    # Wrong project or a non-page surface cannot borrow a Notion project's authority.
    row = {**row, "source": source}
    if source == "notion":
        fixed = {
            **fixed,
            "bindings": [
                {**b, "key": "harbor"} if b.get("context_surface") else b for b in fixed["bindings"]
            ],
        }
    with pytest.raises(ValueError, match="Invalid native project association"):
        append_fixed(
            row,
            fixed,
            catalog,
            tenant=TenantId("forged-page"),
            evidence=None,
            registry=None,
            now=datetime.fromisoformat(row["available_at"]),
        )
