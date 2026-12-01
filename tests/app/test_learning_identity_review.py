import asyncio
import copy
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.app import compose_runtime
from fyralis.connectors import normalize_document
from fyralis.evidence import DocumentBlock, DocumentBlockKind
from fyralis.foundation import SourceInstanceId
from fyralis.objects import (
    AddAliasRequest,
    BindEvidenceRequest,
    IdentityReviewReader,
    Mention,
    MergeObjectsRequest,
    ObjectKind,
    RegisterObjectRequest,
    SourceReferenceInput,
    normalize_alias,
)
from fyralis.objects.payload import object_id_for
from fyralis.providers import CodexCliConfig, CodexCliProvider, ScriptedProvider
from fyralis.providers.codex_search_mcp import CodexSearchMcpServer
from fyralis.semantic_loop import IdentityReviewSession
from scripts import run_current
from tests.support.objects_postgres_registry import _commit_evidence, _principal
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence


def _selection_fixture(app, connect, tenant, names, texts, *, filler_prefix="Other topic"):
    keys = sorted(
        (f"selection-{i}" for i in range(12)), key=lambda key: object_id_for(str(tenant), key)
    )
    anchor, _ = _add(app, connect, tenant, names[0], texts[0], keys[0])
    for i, key in enumerate(keys[1:-1]):
        _add(app, connect, tenant, f"{filler_prefix} {i}", "Background status.", key)
    target, evidence = _add(app, connect, tenant, names[1], texts[1], keys[-1])
    return anchor, target, evidence


def _selection_page(app, connect, tenant, anchor, *, compartments=()):
    return IdentityReviewReader(connect, app.evidence, app.objects).read(
        _principal(tenant, *compartments),
        changed_after_version=app.objects.object_registry_version(tenant),
        after_object_id=str(anchor.object_id)[:-1],
    )


def _add(app, connect, tenant, name, text, key, *, private=False, kind=ObjectKind.PROJECT):
    evidence = _commit_evidence(
        app.evidence,
        tenant,
        text,
        key,
        compartments=frozenset({"private"}) if private else frozenset(),
    )
    obj = app.objects.register(
        RegisterObjectRequest(tenant_id=tenant, kind=kind, canonical_name=name),
        key,
    ).object
    with connect() as c:
        c.execute(
            "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s)",
            (str(tenant), str(obj.object_id), [str(evidence.evidence_id)]),
        )
    return obj, evidence


def _app(connect, review=None):
    model = ScriptedProvider(())
    return compose_runtime(
        connect,
        model,
        scientific_learning_model=model,
        identity_review_model=review,
    )


def _draft(session, verdict="unresolved"):
    packet = session.packet()
    objects = {o["handle"]: o for o in packet["objects"]}
    sources = {s["handle"]: s for s in packet["sources"]}
    return {
        "decisions": [
            {
                "pair": p["handle"],
                "verdict": verdict,
                "reason": "Source-supported identity comparison, with explicit uncertainty.",
                "missing_evidence": "An explicit identity mapping or distinguishing facts."
                if verdict == "unresolved"
                else None,
                "support": [
                    {"source": h, "quote": sources[h]["text"]}
                    for h in dict.fromkeys(h for o in p["objects"] for h in objects[o]["sources"])
                ][:4]
                if verdict != "unresolved"
                else [],
            }
            for p in packet["pairs"]
        ]
    }


def _snapshot(connect):
    with connect() as c:
        tables = c.execute(
            "SELECT table_schema,table_name FROM information_schema.tables WHERE "
            "table_schema IN ('objects','evidence','semantic_runs','workflow_assimilation') "
            "AND table_type='BASE TABLE' ORDER BY table_schema,table_name"
        ).fetchall()
        return {
            f"{schema}.{table}": c.execute(
                f'SELECT to_jsonb(t)::text FROM "{schema}"."{table}" t ORDER BY to_jsonb(t)::text'
            ).fetchall()
            for schema, table in tables
        }


@pytest.mark.parametrize(
    "names,text,verdict",
    [
        (("Lantern", "Project L"), "Project L is the renamed Lantern project.", "same"),
        (
            ("Koshi", "Kochi"),
            "The transcript's Kochi spelling refers to Koshi, project K-17.",
            "same",
        ),
        (("Admin Console", "AC"), "AC abbreviates the Admin Console system.", "same"),
        (
            ("Alex Lee", "Alex Lee"),
            "Sales Alex Lee and engineering Alex Lee are different people.",
            "distinct",
        ),
        (
            ("Atlas", "Atlas Gateway"),
            "Atlas Gateway is a subsystem of the broader Atlas project.",
            "distinct",
        ),
        (
            ("Atlas v1", "Atlas v2"),
            "Atlas v2 replaces the separately maintained Atlas v1 system.",
            "distinct",
        ),
        (
            ("Orion", "Nova"),
            "Orion and Nova are mentioned without an identity explanation.",
            "unresolved",
        ),
    ],
)
def test_bounded_judgments_are_provisional_and_leave_canonical_tables_unchanged(
    connection_factory,
    tenant,
    names,
    text,
    verdict,
):
    class Reviewer:
        def review_identities(self, session):
            assert session.submit(_draft(session, verdict)) == {
                "acknowledged": True,
                "canonical_writes": False,
            }
            return session.completed_result()

    app = _app(connection_factory, Reviewer())
    for i, name in enumerate(names):
        _add(app, connection_factory, tenant, name, text, f"item-{i}")
    principal = _principal(tenant)
    before = _snapshot(connection_factory)
    assert app.learning_worker.run_once(principal)["status"] == "not_due"
    result = app.learning_worker.review_identities(principal)
    assert result["status"] == "reviewed"
    assert result["decisions"][0]["verdict"] == verdict
    assert result["canonical_writes"] is False
    assert _snapshot(connection_factory) == before
    assert not app.scientific_learning_loop._model.learning_discovery_requests


def test_population_rotates_filters_access_and_excludes_merged_objects(connection_factory, tenant):
    app = _app(connection_factory)
    public = []
    for i in range(7):
        public.append(
            _add(app, connection_factory, tenant, f"Item {i}", f"Item {i} exists.", str(i))[0]
        )
    hidden, _ = _add(
        app,
        connection_factory,
        tenant,
        "Secret Item",
        "Secret Item exists.",
        "hidden",
        private=True,
    )
    app.objects.merge(
        MergeObjectsRequest(
            tenant_id=tenant,
            source_object_id=public[0].object_id,
            target_object_id=public[1].object_id,
            expected_object_registry_version=app.objects.object_registry_version(tenant),
        ),
        "explicit-test-merge",
    )
    reader = IdentityReviewReader(connection_factory, app.evidence, app.objects)
    cursor, seen = "", set()
    version = app.objects.object_registry_version(tenant)
    for _ in range(10):
        page = reader.read(
            _principal(tenant), changed_after_version=version, after_object_id=cursor
        )
        assert len(page.candidates) <= 8
        keys = {c.object_id for c in page.candidates}
        assert hidden.object_id not in keys
        assert public[0].object_id not in keys
        seen.update(keys)
        if not page.has_more_objects:
            break
        assert page.next_after_object_id > cursor
        cursor = page.next_after_object_id
    else:
        pytest.fail("rotation failed to finish")
    assert seen == {o.object_id for o in public[1:]}
    private = reader.read(_principal(tenant, "private"))
    assert hidden.object_id in {c.object_id for c in private.candidates}


def test_native_sdk_rejection_source_expansion_and_correction_share_one_call(
    connection_factory,
    tenant,
):
    app = _app(connection_factory)
    tail = "Project L is the same persistent project as Lantern."
    for i, name in enumerate(("Lantern", "Project L")):
        _add(app, connection_factory, tenant, name, "Context. " * 160 + tail, f"long-{i}")
    population = IdentityReviewReader(connection_factory, app.evidence, app.objects).read(
        _principal(tenant)
    )
    session = IdentityReviewSession(
        _principal(tenant),
        population,
        app.evidence,
        app.objects,
        IdentityReviewReader(connection_factory, app.evidence, app.objects),
    )
    before = _snapshot(connection_factory)
    calls = []

    def runner(command, prompt, workspace, timeout, environment, abort):
        calls.append(prompt)
        config = {
            s.split("=", 1)[0]: s.split("=", 1)[1]
            for s in command
            if s.startswith("mcp_servers.") and "=" in s
        }
        prefix = "mcp_servers.fyralis_search"
        assert json.loads(config[prefix + ".enabled_tools"]) == [
            "search_identity_evidence",
            "read_identity_source",
            "submit_identity_review",
        ]
        token_key = json.loads(config[prefix + ".bearer_token_env_var"])

        async def exercise():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": "Bearer " + environment[token_key]}
                ) as client,
                streamable_http_client(
                    json.loads(config[prefix + ".url"]), http_client=client
                ) as streams,
                ClientSession(*streams) as sdk,
            ):
                await sdk.initialize()
                assert {t.name for t in (await sdk.list_tools()).tools} == {
                    "search_identity_evidence",
                    "read_identity_source",
                    "submit_identity_review",
                }
                output = _draft(session, "same")
                oversized = copy.deepcopy(output)
                oversized["decisions"][0]["support"] = (oversized["decisions"][0]["support"] * 3)[
                    :5
                ]
                limit_rejected = await sdk.call_tool(
                    "submit_identity_review", {"result": oversized}
                )
                assert limit_rejected.structured_content["acknowledged"] is False
                feedback = limit_rejected.structured_content
                assert feedback["error"] == "submit_identity_review_invalid_arguments"
                assert any(
                    issue["path"] == ["result", "decisions", 0, "support"]
                    for issue in feedback["issues"]
                )
                assert '"maxItems": 4' in json.dumps(feedback["input_schema"])
                assert session.result is None
                assert session.rejected == []  # Schema rejection never invoked the operation.
                for cite in output["decisions"][0]["support"]:
                    cite["quote"] = tail
                rejected = await sdk.call_tool("submit_identity_review", {"result": output})
                assert rejected.structured_content["acknowledged"] is False
                assert "read or correct it" in rejected.structured_content["message"]
                assert {
                    issue["path"] for issue in json.loads(rejected.structured_content["message"])
                } == {"/decisions/0/support/0/quote", "/decisions/0/support/1/quote"}
                for source in session.packet()["sources"]:
                    continuation = None
                    while True:
                        read = await sdk.call_tool(
                            "read_identity_source",
                            {
                                "source": source["handle"],
                                "continuation": continuation,
                            },
                        )
                        continuation = read.structured_content["continuation"]
                        if tail in read.structured_content["text"] or continuation is None:
                            break
                    assert tail in read.structured_content["text"]
                corrected = await sdk.call_tool("submit_identity_review", {"result": output})
                assert corrected.structured_content["acknowledged"] is True

        asyncio.run(exercise())
        Path(command[command.index("--output-last-message") + 1]).write_text('{"completed":true}')
        return subprocess.CompletedProcess(command, 0, "", "")

    provider = CodexCliProvider(CodexCliConfig(), tool_runner=runner)
    result = provider.review_identities(session)
    assert len(calls) == 1
    assert result["decisions"][0]["verdict"] == "same"
    assert len(session.rejected) == 1  # The unread quote reached domain validation.
    assert _snapshot(connection_factory) == before


def test_total_accounting_pair_citations_and_budget_have_actionable_correction(
    connection_factory, tenant
):
    app = _app(connection_factory)
    for i in range(3):
        _add(app, connection_factory, tenant, f"Project {i}", f"Project {i} exists.", f"gate-{i}")
    page = IdentityReviewReader(connection_factory, app.evidence, app.objects).read(
        _principal(tenant)
    )
    session = IdentityReviewSession(
        _principal(tenant),
        page,
        app.evidence,
        app.objects,
        IdentityReviewReader(connection_factory, app.evidence, app.objects),
    )
    output = _draft(session)
    missing = copy.deepcopy(output)
    missing["decisions"].pop()
    assert "every issued pair" in session.submit(missing)["message"]
    unknown = copy.deepcopy(output)
    unknown["decisions"][0]["support"] = [{"source": "invented", "quote": "fake"}]
    assert "issued source" in session.submit(unknown)["message"]
    assert session.submit(output)["acknowledged"] is True
    exhausted = IdentityReviewSession(
        _principal(tenant),
        page,
        app.evidence,
        app.objects,
        IdentityReviewReader(connection_factory, app.evidence, app.objects),
    )
    for _ in range(16):
        assert exhausted.submit(missing)["acknowledged"] is False
    assert "budget exhausted" in exhausted.submit(output)["message"]
    assert exhausted.result is None


def test_identity_source_limit_reserves_correction_and_preserves_exact_quote_case(
    connection_factory, tenant
):
    app = _app(connection_factory)
    for i in range(2):
        _add(app, connection_factory, tenant, f"Project {i}", f"Project {i} exists.", f"case-{i}")
    reader = IdentityReviewReader(connection_factory, app.evidence, app.objects)
    population = reader.read(_principal(tenant))
    session = IdentityReviewSession(
        _principal(tenant), population, app.evidence, app.objects, reader
    )
    value = _draft(session, "distinct")
    source = session.packet()["sources"][0]["handle"]
    for _ in range(14):
        assert "text" in session.read_source(source, 0)
    assert session.read_source(source, 0)["budget"]["total_calls_remaining"] == 2
    bad = copy.deepcopy(value)
    bad["decisions"][0]["support"][0]["quote"] = "Invented identity proof."
    assert not session.submit(bad)["acknowledged"]
    for row in value["decisions"]:
        for citation in row["support"]:
            citation["quote"] = citation["quote"][:1].lower() + citation["quote"][1:]
    assert session.submit(value)["acknowledged"]
    result = session.completed_result()
    assert all(
        cite["quote"].startswith("Project")
        for row in result["decisions"]
        for cite in row["support"]
    )
    assert result["canonical_writes"] is False


def test_stale_registry_and_revoked_evidence_cannot_return_accepted_review(
    connection_factory, tenant
):
    app = _app(connection_factory)
    for n in ("A", "B"):
        _add(app, connection_factory, tenant, n, f"{n} exists.", n)
    reader = IdentityReviewReader(connection_factory, app.evidence, app.objects)
    page = reader.read(_principal(tenant))
    session = IdentityReviewSession(
        _principal(tenant),
        page,
        app.evidence,
        app.objects,
        IdentityReviewReader(connection_factory, app.evidence, app.objects),
    )
    output = _draft(session)
    _add(app, connection_factory, tenant, "C", "C exists.", "C")
    assert "Registry changed" in session.submit(output)["message"]
    fresh = IdentityReviewSession(
        _principal(tenant),
        reader.read(_principal(tenant)),
        app.evidence,
        app.objects,
        IdentityReviewReader(connection_factory, app.evidence, app.objects),
    )
    fresh_output = _draft(fresh)
    assert fresh.submit(fresh_output)["acknowledged"]
    issued_id = fresh.population.candidates[0].evidence[0].evidence_id
    with connection_factory() as c:
        c.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] "
            "WHERE tenant_id=%s AND evidence_id=%s",
            (str(tenant), str(issued_id)),
        )
    with pytest.raises(ValueError, match="access"):
        fresh.completed_result()


def test_review_gateway_rejects_authority_overrides_and_never_exposes_writers(
    connection_factory, tenant
):
    app = _app(connection_factory)
    for name in ("A", "B"):
        _add(app, connection_factory, tenant, name, f"{name} exists.", name)
    page = IdentityReviewReader(connection_factory, app.evidence, app.objects).read(
        _principal(tenant)
    )
    session = IdentityReviewSession(
        _principal(tenant),
        page,
        app.evidence,
        app.objects,
        IdentityReviewReader(connection_factory, app.evidence, app.objects),
    )

    async def exercise(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
            streamable_http_client(server.url, http_client=client) as streams,
            ClientSession(*streams) as sdk,
        ):
            await sdk.initialize()
            assert {t.name for t in (await sdk.list_tools()).tools} == {
                "search_identity_evidence",
                "read_identity_source",
                "submit_identity_review",
            }
            refused = await sdk.call_tool(
                "submit_identity_review", {"result": _draft(session), "tenant": "other"}
            )
            assert refused.is_error
            assert session.result is None
            accepted = await sdk.call_tool("submit_identity_review", {"result": _draft(session)})
            assert accepted.structured_content["acknowledged"]

    with CodexSearchMcpServer(None, identity_review=session) as server:
        asyncio.run(exercise(server))


def test_current_command_uses_learning_review_and_saves_rotation_receipt(
    connection_factory,
    postgres_database_url,
    tenant,
    tmp_path,
    monkeypatch,
):
    app = _app(connection_factory)
    for name in ("A", "B"):
        _add(app, connection_factory, tenant, name, f"{name} exists.", name)
    calls = []

    class Provider(CodexCliProvider):
        def review_identities(self, session):
            calls.append(session.packet())
            assert session.submit(_draft(session))["acknowledged"]
            return session.completed_result()

    monkeypatch.setattr(run_current, "CodexCliProvider", Provider)
    monkeypatch.setenv("FYRALIS_DATABASE_URL", postgres_database_url)
    output = tmp_path / "review"
    before = _snapshot(connection_factory)
    assert (
        run_current.main(
            [
                "review-identities",
                "--authorize-live",
                "--tenant",
                str(tenant),
                "--principal",
                str(_principal(tenant).principal_id),
                "--receipts",
                str(output),
                "--max-calls",
                "1",
            ]
        )
        == 0
    )
    assert len(calls) == 1
    result = json.loads((output / "result.json").read_text())
    assert result["status"] == "reviewed"
    assert result["canonical_writes"] is False
    assert json.loads((output / "usage.json").read_text())["physical_calls"] == 0
    assert _snapshot(connection_factory) == before


def test_current_bindings_native_references_and_private_alias_selection(connection_factory, tenant):
    app = _app(connection_factory)
    public = []
    for i, name in enumerate(("Saffron", "Cobalt", "Pecan", "Juniper", "Cadmium", "Velvet")):
        public.append(
            _add(app, connection_factory, tenant, name, f"{name} exists.", f"labels-{i}")[0]
        )
    ordered = sorted(public, key=lambda o: o.object_id)
    anchor, target = ordered[0], ordered[-1]
    hidden = _commit_evidence(
        app.evidence,
        tenant,
        f"Private alias {anchor.canonical_name}.",
        "private-alias",
        compartments=frozenset({"private"}),
    )
    app.objects.add_alias(
        AddAliasRequest(
            tenant_id=tenant,
            object_id=target.object_id,
            alias=anchor.canonical_name,
        ),
        "private-alias",
    )
    with connection_factory() as c:
        c.execute(
            "INSERT INTO objects.identity_alias_support VALUES (%s,%s,%s,%s)",
            (
                str(tenant),
                str(target.object_id),
                normalize_alias(anchor.canonical_name),
                [str(hidden.evidence_id)],
            ),
        )
    reader = IdentityReviewReader(connection_factory, app.evidence, app.objects)
    page = reader.read(
        _principal(tenant), changed_after_version=app.objects.object_registry_version(tenant)
    )
    assert target.object_id not in {o.object_id for o in page.candidates}
    private = reader.read(
        _principal(tenant, "private"),
        changed_after_version=app.objects.object_registry_version(tenant),
    )
    assert target.object_id in {o.object_id for o in private.candidates}

    evidence = _commit_evidence(app.evidence, tenant, "Native Person owns user-42.", "native")
    reference = SourceReferenceInput(
        source_instance_id=SourceInstanceId("object-test-source"), namespace="user", value="user-42"
    )
    native = app.objects.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Native Person",
            source_reference=reference,
        ),
        "native",
    ).object
    with connection_factory() as c:
        c.execute(
            "INSERT INTO objects.identity_reference_support "
            "SELECT tenant_id,source_reference_id,%s FROM objects.object_source_refs "
            "WHERE tenant_id=%s AND object_id=%s",
            ([str(evidence.evidence_id)], str(tenant), str(native.object_id)),
        )
    binding_evidence = _commit_evidence(app.evidence, tenant, "Saffron remains active.", "binding")
    app.objects.bind(
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=binding_evidence.evidence_id,
            mention=Mention(text="Saffron", start=0, end=7),
            resolver_version="test",
            principal=_principal(tenant),
        ),
        "binding",
    )
    page = reader.read(_principal(tenant))
    native_view = next(o for o in page.candidates if o.object_id == native.object_id)
    assert evidence.evidence_id in {e.evidence_id for e in native_view.evidence}
    assert reference in dict(page.source_references)[native.object_id]
    # Rotate to the exact public Object and prove current binding support is available.
    saffron = next(o for o in public if o.canonical_name == "Saffron")
    page = reader.read(_principal(tenant), after_object_id=str(saffron.object_id)[:-1])
    view = next(o for o in page.candidates if o.object_id == saffron.object_id)
    assert binding_evidence.evidence_id in {e.evidence_id for e in view.evidence}


def test_document_entitlement_revocation_is_rechecked_after_acknowledgment(
    connection_factory, tenant
):
    app = _app(connection_factory)
    ledger = _ledger(connection_factory, tenant)
    occurrence = _occurrence(
        tenant,
        _entitlement("object-test"),
        blocks=(
            DocumentBlock(
                kind=DocumentBlockKind.PARAGRAPH,
                text="Lantern is the renamed Project L.",
                native_block_id="identity",
            ),
        ),
    )
    ledger.append_document_revision(normalize_document(occurrence), "review-doc")
    principal = _principal(tenant)
    manifest = ledger.document_manifest(
        tenant, occurrence.source_instance_id, occurrence.document_key, principal
    )
    source_id = manifest.sections[0].evidence_id
    for name in ("Lantern", "Project L"):
        obj = app.objects.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                kind=ObjectKind.PROJECT,
                canonical_name=name,
            ),
            name,
        ).object
        with connection_factory() as c:
            c.execute(
                "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s)",
                (str(tenant), str(obj.object_id), [str(source_id)]),
            )
    page = IdentityReviewReader(connection_factory, ledger, app.objects).read(principal)
    session = IdentityReviewSession(
        principal,
        page,
        ledger,
        app.objects,
        IdentityReviewReader(connection_factory, ledger, app.objects),
    )
    assert session.submit(_draft(session, "same"))["acknowledged"]
    ledger.append_document_entitlement(
        tenant,
        occurrence.source_instance_id,
        occurrence.document_key,
        _entitlement("other-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "revoke-review",
    )
    with pytest.raises(ValueError, match="access"):
        session.completed_result()
    with pytest.raises(ValueError, match="access"):
        session.packet()
    assert (
        IdentityReviewReader(connection_factory, ledger, app.objects).read(principal).candidates
        == ()
    )


def test_kind_disagreement_is_visible_and_preserved_without_consolidation(
    connection_factory, tenant
):
    app = _app(connection_factory)
    one, _ = _add(
        app,
        connection_factory,
        tenant,
        "Atlas",
        "Atlas is discussed.",
        "kind-one",
        kind=ObjectKind.SYSTEM,
    )
    two, _ = _add(
        app,
        connection_factory,
        tenant,
        "Atlas",
        "Atlas is discussed.",
        "kind-two",
        kind=ObjectKind.PERSON,
    )
    principal = _principal(tenant)
    page = IdentityReviewReader(connection_factory, app.evidence, app.objects).read(principal)
    session = IdentityReviewSession(
        principal,
        page,
        app.evidence,
        app.objects,
        IdentityReviewReader(connection_factory, app.evidence, app.objects),
    )
    assert session.submit(_draft(session))["acknowledged"]
    decision = session.completed_result()["decisions"][0]
    assert decision["verdict"] == "unresolved"
    assert decision["kind_mismatch"] is True
    assert app.objects.get(tenant, one.object_id, principal).kind == ObjectKind.SYSTEM
    assert app.objects.get(tenant, two.object_id, principal).kind == ObjectKind.PERSON


@pytest.mark.parametrize(
    "acknowledge,reply", [(False, '{"completed":true}'), (True, '{"completed":1}')]
)
def test_provider_finish_requires_a_literal_marker_and_acknowledged_review(
    connection_factory,
    tenant,
    acknowledge,
    reply,
):
    app = _app(connection_factory)
    for name in ("A", "B"):
        _add(app, connection_factory, tenant, name, f"{name} exists.", name)
    principal = _principal(tenant)
    page = IdentityReviewReader(connection_factory, app.evidence, app.objects).read(principal)
    session = IdentityReviewSession(
        principal,
        page,
        app.evidence,
        app.objects,
        IdentityReviewReader(connection_factory, app.evidence, app.objects),
    )

    def runner(command, prompt, workspace, timeout, environment, abort):
        if acknowledge:
            assert session.submit(_draft(session))["acknowledged"]
        Path(command[command.index("--output-last-message") + 1]).write_text(reply)
        return subprocess.CompletedProcess(command, 0, "", "")

    from fyralis.providers import CodexCliProtocolError

    with pytest.raises(CodexCliProtocolError):
        CodexCliProvider(CodexCliConfig(), tool_runner=runner).review_identities(session)


def test_native_author_without_support_rows_can_complete_review_with_current_access(
    connection_factory,
    tenant,
):
    app = _app(connection_factory)
    public = _commit_evidence(
        app.evidence, tenant, "The native user wrote this record.", "authored"
    )
    _commit_evidence(
        app.evidence,
        tenant,
        "Private latest authored record.",
        "authored-private",
        compartments=frozenset({"private"}),
    )
    native = app.objects.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Synthetic user",
            source_reference=SourceReferenceInput(
                source_instance_id=SourceInstanceId("object-test-source"),
                namespace="author",
                value="synthetic:user",
            ),
        ),
        "native-author",
    ).object
    copy = app.objects.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Synthetic user",
        ),
        "source-derived-author",
    ).object
    with connection_factory() as c:
        c.execute(
            "INSERT INTO objects.identity_definition_support VALUES (%s,%s,%s)",
            (str(tenant), str(copy.object_id), [str(public.evidence_id)]),
        )
        assert (
            c.execute("SELECT count(*) FROM objects.identity_reference_support").fetchone()[0] == 0
        )
    principal = _principal(tenant)
    before = _snapshot(connection_factory)
    page = IdentityReviewReader(connection_factory, app.evidence, app.objects).read(principal)
    native_view = next(o for o in page.candidates if o.object_id == native.object_id)
    assert {e.evidence_id for e in native_view.evidence} == {public.evidence_id}
    session = IdentityReviewSession(
        principal,
        page,
        app.evidence,
        app.objects,
        IdentityReviewReader(connection_factory, app.evidence, app.objects),
    )
    assert {s["author_locator"] for s in session.packet()["sources"]} == {"synthetic:user"}
    assert session.submit(_draft(session, "same"))["acknowledged"]
    assert session.completed_result()["decisions"][0]["verdict"] == "same"
    assert _snapshot(connection_factory) == before


@pytest.mark.parametrize(
    "namespace,prefix",
    [("notion.page.id", "notion"), ("fireflies.transcript.id", "fireflies"), ("web.url", "web")],
)
def test_native_document_without_support_rows_uses_its_authorized_sections(
    connection_factory,
    tenant,
    namespace,
    prefix,
):
    app = _app(connection_factory)
    ledger = _ledger(connection_factory, tenant)
    principal = _principal(tenant)
    native = []
    for key in ("one", "two"):
        occurrence = _occurrence(
            tenant,
            _entitlement("object-test"),
            document_key=f"{prefix}:{key}:r1",
            title="Recurring sync",
        )
        ledger.append_document_revision(normalize_document(occurrence), "native-doc-" + key)
        native.append(
            app.objects.register(
                RegisterObjectRequest(
                    tenant_id=tenant,
                    kind=ObjectKind.DOCUMENT,
                    canonical_name="Recurring sync",
                    source_reference=SourceReferenceInput(
                        source_instance_id=occurrence.source_instance_id,
                        namespace=namespace,
                        value=occurrence.source_locator if namespace == "web.url" else key,
                    ),
                ),
                "native-doc-" + key,
            ).object
        )
    page = IdentityReviewReader(connection_factory, ledger, app.objects).read(principal)
    assert all(c.evidence for c in page.candidates)
    session = IdentityReviewSession(
        principal,
        page,
        ledger,
        app.objects,
        IdentityReviewReader(connection_factory, ledger, app.objects),
    )
    assert session.submit(_draft(session, "distinct"))["acknowledged"]
    assert session.completed_result()["decisions"][0]["verdict"] == "distinct"
    ledger.append_document_entitlement(
        tenant,
        occurrence.source_instance_id,
        occurrence.document_key,
        _entitlement("other-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
        "revoke-native-doc",
    )
    with pytest.raises(ValueError, match="access"):
        session.packet()


def test_native_primary_metadata_and_reference_visibility_are_both_required(
    connection_factory, tenant
):
    from tests.evidence.conftest import candidate, source_descriptor

    app = _app(connection_factory)
    source_id = SourceInstanceId("primary-source")
    app.evidence.register_source(source_descriptor(tenant, str(source_id)))
    record = candidate(tenant, str(source_id), "project", "r1").model_copy(
        update={
            "attributes": (
                ("source_primary_reference_namespace", "jira.project.id"),
                ("source_primary_reference_value", "STR"),
            )
        }
    )
    evidence = app.evidence.append(record, "primary").evidence
    obj = app.objects.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="Native project",
            source_reference=SourceReferenceInput(
                source_instance_id=source_id, namespace="jira.project.id", value="STR"
            ),
        ),
        "primary",
    ).object
    principal = _principal(tenant)
    reader = IdentityReviewReader(connection_factory, app.evidence, app.objects)
    page = reader.read(principal)
    assert page.candidates[0].evidence[0].evidence_id == evidence.evidence_id
    hidden = _commit_evidence(
        app.evidence,
        tenant,
        "Private reference mapping.",
        "private-mapping",
        compartments=frozenset({"private"}),
    )
    with connection_factory() as c:
        c.execute(
            "INSERT INTO objects.identity_reference_support "
            "SELECT tenant_id,source_reference_id,%s FROM objects.object_source_refs "
            "WHERE tenant_id=%s AND object_id=%s",
            ([str(hidden.evidence_id)], str(tenant), str(obj.object_id)),
        )
    page = reader.read(principal)
    assert page.candidates[0].evidence == ()
    assert dict(page.source_references)[obj.object_id] == ()


def test_review_tool_schema_exposes_decisions_and_citations_without_dangling_refs(
    connection_factory, tenant
):
    import jsonschema

    app = _app(connection_factory)
    for name in ("A", "B"):
        _add(app, connection_factory, tenant, name, f"{name} exists.", name)
    principal = _principal(tenant)
    page = IdentityReviewReader(connection_factory, app.evidence, app.objects).read(principal)
    session = IdentityReviewSession(
        principal,
        page,
        app.evidence,
        app.objects,
        IdentityReviewReader(connection_factory, app.evidence, app.objects),
    )

    async def inspect(server):
        async with (
            httpx2.AsyncClient(headers={"Authorization": f"Bearer {server.token}"}) as client,
            streamable_http_client(server.url, http_client=client) as streams,
            ClientSession(*streams) as sdk,
        ):
            await sdk.initialize()
            schema = next(
                t.input_schema
                for t in (await sdk.list_tools()).tools
                if t.name == "submit_identity_review"
            )
            assert '"$ref"' not in json.dumps(schema)
            jsonschema.validate({"result": _draft(session)}, schema)
            fields = schema["properties"]["result"]["properties"]["decisions"]["items"][
                "properties"
            ]
            assert set(fields) == {"pair", "verdict", "reason", "support", "missing_evidence"}
            assert fields["verdict"]["enum"] == ["same", "distinct", "unresolved"]

    with CodexSearchMcpServer(None, identity_review=session) as server:
        asyncio.run(inspect(server))


@pytest.mark.parametrize(
    "names,filler",
    (
        (("Koshi", "Kochi"), "Other topic"),
        (("Administrative Portal", "AP"), "Other topic"),
        (("Aurora Engine Billing Extension", "Aurora Engine Billing Rollout"), "Aurora component"),
    ),
)
def test_name_variants_and_distinctive_tokens_beat_generic_neighbor_order(
    connection_factory, tenant, names, filler
):
    app = _app(connection_factory)
    anchor, target, _ = _selection_fixture(
        app,
        connection_factory,
        tenant,
        names,
        ("Projection transform.", "Taxation legal."),
        filler_prefix=filler,
    )
    before = _snapshot(connection_factory)
    page = _selection_page(app, connection_factory, tenant, anchor)
    assert target.object_id in {c.object_id for c in page.candidates}
    assert len(page.candidates) <= 8
    assert page.next_after_object_id < target.object_id
    assert _snapshot(connection_factory) == before


def test_context_only_candidate_carries_the_matched_current_binding_source(
    connection_factory, tenant
):
    app = _app(connection_factory)
    anchor, target, _ = _selection_fixture(
        app,
        connection_factory,
        tenant,
        ("Cedar", "Velvet"),
        ("Quartz radar routes encrypted sensor packets.", "Taxation legal."),
    )
    matched = _commit_evidence(
        app.evidence,
        tenant,
        "Velvet routes encrypted sensor packets through quartz radar.",
        "context-binding",
    )
    app.objects.bind(
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=matched.evidence_id,
            mention=Mention(text="Velvet", start=0, end=6),
            resolver_version="test",
            principal=_principal(tenant),
        ),
        "context-binding",
    )
    later = [
        _commit_evidence(app.evidence, tenant, "Unrelated taxation legal.", f"later-{i}")
        for i in range(2)
    ]
    with connection_factory() as c:
        c.execute(
            "UPDATE objects.identity_definition_support SET evidence_ids=%s "
            "WHERE tenant_id=%s AND object_id=%s",
            ([str(e.evidence_id) for e in later], str(tenant), str(target.object_id)),
        )
    before = _snapshot(connection_factory)
    page = _selection_page(app, connection_factory, tenant, anchor)
    offered = next(c for c in page.candidates if c.object_id == target.object_id)
    assert matched.evidence_id in {e.evidence_id for e in offered.evidence}
    assert len(offered.evidence) == 2
    session = IdentityReviewSession(
        _principal(tenant),
        page,
        app.evidence,
        app.objects,
        IdentityReviewReader(connection_factory, app.evidence, app.objects),
    )
    assert session.submit(_draft(session))["acknowledged"]
    assert session.completed_result()["canonical_writes"] is False
    assert _snapshot(connection_factory) == before


@pytest.mark.parametrize(
    "association", ("definition", "reference", "author", "primary", "document")
)
def test_context_discovery_uses_all_existing_evidence_association_producers(
    connection_factory, tenant, association
):
    from fyralis.objects import AddSourceReferenceRequest
    from tests.evidence.conftest import candidate

    app = _app(connection_factory)
    context = "Quartz radar routes encrypted sensor packets."
    anchor, target, source = _selection_fixture(
        app,
        connection_factory,
        tenant,
        ("Cedar", "Velvet"),
        (context, context),
    )
    if association != "definition":
        with connection_factory() as c:
            c.execute(
                "DELETE FROM objects.identity_definition_support "
                "WHERE tenant_id=%s AND object_id=%s",
                (str(tenant), str(target.object_id)),
            )
        if association == "document":
            ledger = _ledger(connection_factory, tenant)
            occurrence = _occurrence(
                tenant,
                _entitlement("object-test"),
                document_key="notion:page-z:r1",
                blocks=(
                    DocumentBlock(
                        kind=DocumentBlockKind.PARAGRAPH, text=context, native_block_id="context"
                    ),
                ),
            )
            ledger.append_document_revision(normalize_document(occurrence), "context-document")
            source = ledger.document_manifest(
                tenant, occurrence.source_instance_id, occurrence.document_key, _principal(tenant)
            ).sections[0]
            ref = SourceReferenceInput(
                source_instance_id=occurrence.source_instance_id,
                namespace="notion.page.id",
                value="page-z",
            )
        else:
            ref = SourceReferenceInput(
                source_instance_id=SourceInstanceId("object-test-source"),
                namespace="author" if association == "author" else "fixture.record.id",
                value="synthetic:user" if association == "author" else "record-z",
            )
        app.objects.add_source_reference(
            AddSourceReferenceRequest(
                tenant_id=tenant, object_id=target.object_id, source_reference=ref
            ),
            "context-reference",
        )
        if association == "reference":
            with connection_factory() as c:
                c.execute(
                    "INSERT INTO objects.identity_reference_support "
                    "SELECT tenant_id,source_reference_id,%s FROM objects.object_source_refs "
                    "WHERE tenant_id=%s AND object_id=%s",
                    ([str(source.evidence_id)], str(tenant), str(target.object_id)),
                )
        elif association == "primary":
            record = candidate(
                tenant, str(ref.source_instance_id), "primary-context", "r1", content=context
            ).model_copy(
                update={
                    "attributes": (
                        ("source_primary_reference_namespace", ref.namespace),
                        ("source_primary_reference_value", ref.value),
                    )
                }
            )
            source = app.evidence.append(record, "primary-context").evidence
    before = _snapshot(connection_factory)
    page = _selection_page(app, connection_factory, tenant, anchor)
    offered = next(c for c in page.candidates if c.object_id == target.object_id)
    assert source.evidence_id in {e.evidence_id for e in offered.evidence}
    assert _snapshot(connection_factory) == before
    if association == "document":
        session = IdentityReviewSession(
            _principal(tenant),
            page,
            app.evidence,
            app.objects,
            IdentityReviewReader(connection_factory, app.evidence, app.objects),
        )
        ledger.append_document_entitlement(
            tenant,
            occurrence.source_instance_id,
            occurrence.document_key,
            _entitlement("other-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
            "revoke-context-document",
        )
        with pytest.raises(ValueError, match="access"):
            session.packet()
        assert target.object_id not in {
            c.object_id for c in _selection_page(app, connection_factory, tenant, anchor).candidates
        }


def test_context_discovery_does_not_use_hidden_evidence_or_participant_headers(
    connection_factory, tenant
):
    app = _app(connection_factory)
    context = "Quartz radar routes encrypted sensor packets."
    anchor, target, _ = _selection_fixture(
        app,
        connection_factory,
        tenant,
        ("Cedar", "Velvet"),
        (context, "Taxation legal."),
    )
    hidden = _commit_evidence(
        app.evidence,
        tenant,
        "Velvet routes encrypted sensor packets through quartz radar.",
        "hidden-context",
        compartments=frozenset({"private"}),
    )
    app.objects.bind(
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=hidden.evidence_id,
            mention=Mention(text="Velvet", start=0, end=6),
            resolver_version="test",
            principal=_principal(tenant, "private"),
        ),
        "private-context-binding",
    )
    # Keep the target independently public while its contextual support is private.
    assert app.objects.get(tenant, target.object_id, _principal(tenant)) is not None
    assert target.object_id not in {
        c.object_id for c in _selection_page(app, connection_factory, tenant, anchor).candidates
    }
    assert target.object_id in {
        c.object_id
        for c in _selection_page(
            app, connection_factory, tenant, anchor, compartments=("private",)
        ).candidates
    }


def test_participant_header_overlap_alone_does_not_nominate_unrelated_names(
    connection_factory, tenant
):
    app = _app(connection_factory)
    anchor, target, _ = _selection_fixture(
        app,
        connection_factory,
        tenant,
        ("Cedar", "Velvet"),
        (
            "# Fortnightly Sync\nParticipants: quartz radar encrypted sensor\nTaxation legal.",
            "Quartz radar routes encrypted sensor packets.",
        ),
    )
    assert target.object_id not in {
        c.object_id for c in _selection_page(app, connection_factory, tenant, anchor).candidates
    }


def test_newly_discovered_context_pair_completes_through_worker_and_native_sdk(
    connection_factory, tenant
):
    seen = []

    def runner(command, prompt, workspace, timeout, environment, abort):
        config = dict(arg.split("=", 1) for arg in command if arg.startswith("mcp_servers."))
        prefix = "mcp_servers.fyralis_search"
        token = environment[json.loads(config[prefix + ".bearer_token_env_var"])]

        async def exercise():
            async with (
                httpx2.AsyncClient(headers={"Authorization": "Bearer " + token}) as client,
                streamable_http_client(
                    json.loads(config[prefix + ".url"]), http_client=client
                ) as streams,
                ClientSession(*streams) as sdk,
            ):
                await sdk.initialize()
                rejected = await sdk.call_tool(
                    "submit_identity_review", {"result": {"decisions": []}}
                )
                assert rejected.structured_content["acknowledged"] is False
                # This gate qualifies selection/transport; all judgments remain provisional.
                packet = json.loads(prompt.rsplit("\n", 1)[-1])
                seen.extend(o["name"] for o in packet["objects"])
                output = {
                    "decisions": [
                        {
                            "pair": p["handle"],
                            "verdict": "unresolved",
                            "reason": "Contextual candidate needs identity evidence.",
                            "missing_evidence": "An explicit mapping between these two entities.",
                            "support": [],
                        }
                        for p in packet["pairs"]
                    ]
                }
                accepted = await sdk.call_tool("submit_identity_review", {"result": output})
                assert accepted.structured_content["acknowledged"] is True

        asyncio.run(exercise())
        Path(command[command.index("--output-last-message") + 1]).write_text('{"completed":true}')
        return subprocess.CompletedProcess(command, 0, "", "")

    app = _app(connection_factory, CodexCliProvider(CodexCliConfig(), tool_runner=runner))
    anchor, target, _ = _selection_fixture(
        app,
        connection_factory,
        tenant,
        ("Cedar", "Velvet"),
        (
            "Quartz radar routes encrypted sensor packets.",
            "Encrypted sensor packets use quartz radar.",
        ),
    )
    before = _snapshot(connection_factory)
    result = app.learning_worker.review_identities(
        _principal(tenant),
        changed_after_version=app.objects.object_registry_version(tenant),
        after_object_id=str(anchor.object_id)[:-1],
    )
    assert target.canonical_name in seen
    assert result["contract"] == "learning-identity-review-v5-source-quotes"
    assert result["canonical_writes"] is False
    assert any(
        set(d["object_ids"]) == {str(anchor.object_id), str(target.object_id)}
        for d in result["decisions"]
    )
    assert _snapshot(connection_factory) == before


def test_context_nomination_requires_visible_reference_even_when_object_and_text_are_public(
    connection_factory, tenant
):
    from fyralis.objects import AddSourceReferenceRequest

    app = _app(connection_factory)
    context = "Quartz radar routes encrypted sensor packets."
    anchor, target, _ = _selection_fixture(
        app,
        connection_factory,
        tenant,
        ("Cedar", "Velvet"),
        (context, "Taxation legal."),
    )
    matched = _commit_evidence(app.evidence, tenant, context, "public-reference-context")
    private = _commit_evidence(
        app.evidence,
        tenant,
        "Private mapping.",
        "reference-private",
        compartments=frozenset({"private"}),
    )
    ref = SourceReferenceInput(
        source_instance_id=SourceInstanceId("object-test-source"),
        namespace="fixture.record.id",
        value="private-reference",
    )
    app.objects.add_source_reference(
        AddSourceReferenceRequest(
            tenant_id=tenant, object_id=target.object_id, source_reference=ref
        ),
        "private-reference",
    )
    with connection_factory() as c:
        c.execute(
            "INSERT INTO objects.identity_reference_support "
            "SELECT tenant_id,source_reference_id,%s FROM objects.object_source_refs "
            "WHERE tenant_id=%s AND object_id=%s",
            (
                [str(matched.evidence_id), str(private.evidence_id)],
                str(tenant),
                str(target.object_id),
            ),
        )
    assert app.objects.get(tenant, target.object_id, _principal(tenant)) is not None
    assert app.evidence.get(tenant, matched.evidence_id, _principal(tenant)) is not None
    assert target.object_id not in {
        c.object_id for c in _selection_page(app, connection_factory, tenant, anchor).candidates
    }
    assert target.object_id in {
        c.object_id
        for c in _selection_page(
            app, connection_factory, tenant, anchor, compartments=("private",)
        ).candidates
    }


def test_context_candidate_cannot_cross_tenant_even_with_identical_source_instance(
    connection_factory, tenant
):
    from fyralis.foundation import TenantId

    app = _app(connection_factory)
    anchor, _, _ = _selection_fixture(
        app,
        connection_factory,
        tenant,
        ("Cedar", "Velvet"),
        ("Quartz radar routes encrypted sensor packets.", "Taxation legal."),
    )
    foreign, _ = _add(
        app,
        connection_factory,
        TenantId("tenant-selector-other"),
        "Cedar",
        "Quartz radar routes encrypted sensor packets.",
        "foreign",
    )
    before = _snapshot(connection_factory)
    assert foreign.object_id not in {
        c.object_id for c in _selection_page(app, connection_factory, tenant, anchor).candidates
    }
    assert _snapshot(connection_factory) == before
