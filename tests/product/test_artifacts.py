import asyncio
import base64
import json
from datetime import timedelta

import pytest
from pydantic import SecretStr

from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.foundation import AccessLabel
from fyralis.product.artifacts import ProductArtifactHttpApp
from tests.tools.test_dispatch import P


def test_authenticated_http_native_uploader_preview_download_restart_denial_restoration(tmp_path):
    allowed = {"local"}
    s = WorkArtifactService(
        {"local": (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda p, r: p == P and r in allowed,
    )
    uploads = []

    def upload(p, args, raw):
        uploads.append(args.command_id)
        return s.put(
            p,
            args.command_id,
            args.resource_id,
            args.artifact_id,
            raw,
            args.media_type,
            expected_revision=args.expected_revision,
        )

    def host(uploader=upload):
        return ProductArtifactHttpApp(
            s, authenticate=lambda h: P if h.get("authorization") else None, upload=uploader
        )

    async def request(
        app, path="/artifacts/local/facts", *, method="GET", body=None, query=b"", auth=True
    ):
        sent = []

        async def receive():
            return {"type": "http.request", "body": json.dumps(body).encode() if body else b""}

        async def send(message):
            sent.append(message)

        await app(
            {
                "type": "http",
                "path": path,
                "method": method,
                "query_string": query,
                "headers": [(b"authorization", b"fixture")] if auth else [],
            },
            receive,
            send,
        )
        return sent[0]["status"], sent[1]["body"]

    async def workflow():
        payload = {
            "command_id": "upload",
            "resource_id": "local",
            "artifact_id": "facts",
            "media_type": "text/csv",
            "data_base64": base64.b64encode(b"id,n\nx,1\n").decode(),
        }
        assert (await request(host(), auth=False))[0] == 401
        assert (await request(host(None), "/artifacts", method="POST", body=payload))[0] == 403
        assert not uploads
        status, body = await request(host(), "/artifacts", method="POST", body=payload)
        assert status == 201 and json.loads(body)["artifact"]["logical_revision"] == 1
        assert (await request(host(), "/artifacts", method="POST", body=payload))[1] == body
        status, preview = await request(host())
        assert status == 200 and json.loads(preview)["preview"]["text"] == "id,n\nx,1\n"
        assert await request(host(), query=b"revision=1&download=1") == (200, b"id,n\nx,1\n")
        allowed.clear()
        assert (await request(host(), query=b"revision=1&download=1"))[0] == 403
        allowed.add("local")
        assert (await request(host(), query=b"revision=1&download=1"))[1] == b"id,n\nx,1\n"

    asyncio.run(workflow())


def test_native_original_occurrence_custody_survives_stripped_refs_and_http(
    connection_factory, tmp_path, instant, monkeypatch
):
    from fyralis.app import GoalHostPolicy, compose_runtime
    from fyralis.app.company_work_installation import CompanyWorkInstallation
    from fyralis.execution.preparation import NativeSlotResolver
    from fyralis.foundation import FrozenClock, PrincipalId
    from fyralis.product import ProductGoalApiHttpApp
    from fyralis.product.artifacts import ArtifactUpload
    from tests.execution.test_company_work_installation import NoModel

    host = CompanyWorkInstallation(
        connection_factory,
        tenant_id=P.tenant_id,
        model=NoModel(),
        workspaces={"local": (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authority=lambda p, c: None,
        references=NativeSlotResolver(candidates=lambda p: (), current=lambda p, r: False),
        reference_authorized=lambda p, r: False,
        authorize_binding=lambda p, b: False,
        can_manage=lambda p, t: p == P and t == P.tenant_id,
        clock=FrozenClock(instant),
    )
    runtime = compose_runtime(
        connection_factory, NoModel(), clock=host.clock, company_work_installation=host
    )
    viewer = P.model_copy(update={"principal_id": PrincipalId("original-viewer")})
    host.grant_local_tools(P, (P, viewer), valid_until=instant + timedelta(hours=1))

    def upload(command, raw, prior=None):
        return host.upload(
            P,
            ArtifactUpload(
                command_id=command,
                resource_id="local",
                artifact_id="original.txt",
                media_type="text/plain",
                data_base64=base64.b64encode(raw).decode(),
                expected_revision=prior,
            ),
            raw,
        )

    original_raw = b"original private source\n"
    original = upload("original-v1", original_raw)
    assert original.evidence_id is not None
    bare_original = original.model_copy(update={"evidence_id": None, "payload_digest": None})
    derived_raw = b"derived private report\n"
    derived = host.capture(
        P,
        host.artifacts.put(
            P,
            "derived-v1",
            "local",
            "derived.txt",
            derived_raw,
            "text/plain",
            sources=(bare_original,),
        ),
    )
    bare_derived = derived.model_copy(update={"evidence_id": None, "payload_digest": None})
    latest_raw = b"new original revision\n"
    latest = upload("original-v2", latest_raw, prior=1)
    draft_raw = b"uncaptured draft\n"
    draft = host.artifacts.put(P, "draft-v1", "local", "draft.txt", draft_raw, "text/plain")
    # Existing immutable manifests contain base refs, including the original dependency.
    assert host.artifacts.manifest(viewer, bare_derived).sources == (bare_original,)
    assert host.artifacts.read(viewer, bare_original) == original_raw
    assert host.artifacts.read(viewer, bare_derived) == derived_raw
    managed = tmp_path / ".fyralis-managed"
    frozen = {
        str(p.relative_to(managed)): p.read_bytes() for p in managed.rglob("*") if p.is_file()
    }

    def native_counts():
        with connection_factory() as conn:
            return (
                conn.execute("SELECT count(*) FROM evidence.items").fetchone()[0],
                conn.execute("SELECT count(*) FROM tool_execution.actions").fetchone()[0],
            )

    before = native_counts()
    ledger_get = host.evidence.get
    denied = set()

    def current_viewer_get(tenant, evidence_id, principal):
        if principal == viewer and str(evidence_id) in denied:
            return None
        return ledger_get(tenant, evidence_id, principal)

    monkeypatch.setattr(host.evidence, "get", current_viewer_get)
    token = "original-occurrence-custody-token"
    app = ProductGoalApiHttpApp(
        runtime, bearer_secret=SecretStr(token), policy=GoalHostPolicy(principal=viewer)
    )

    async def download(identifier, revision=1):
        sent = []

        async def receive():
            return {"type": "http.request", "body": b""}

        async def send(message):
            sent.append(message)

        await app(
            {
                "type": "http",
                "method": "GET",
                "path": "/artifacts/local/" + identifier,
                "query_string": f"revision={revision}&download=1".encode(),
                "headers": [(b"authorization", ("Bearer " + token).encode())],
            },
            receive,
            send,
        )
        return sent[0]["status"], sent[1]["body"]

    async def workflow():
        assert await download("original.txt") == (200, original_raw)
        assert await download("derived.txt") == (200, derived_raw)
        denied.add(str(original.evidence_id))
        for ref in (original, bare_original, derived, bare_derived):
            with pytest.raises(PermissionError, match="original source"):
                host.artifacts.read(viewer, ref)
        assert host.artifacts.read(P, bare_original) == original_raw
        assert host.artifacts.read(viewer, draft) == draft_raw
        assert host.artifacts.read(viewer, latest) == latest_raw
        assert (await download("original.txt"))[0] == 403
        assert (await download("derived.txt"))[0] == 403
        assert await download("draft.txt") == (200, draft_raw)
        assert await download("original.txt", 2) == (200, latest_raw)
        denied.clear()
        assert host.artifacts.read(viewer, bare_original) == original_raw
        assert host.artifacts.read(viewer, bare_derived) == derived_raw
        assert await download("original.txt") == (200, original_raw)
        assert await download("derived.txt") == (200, derived_raw)

    asyncio.run(workflow())
    assert host.artifacts.head(viewer, "local", "original.txt").logical_revision == 2
    assert host.artifacts.reference(viewer, "local", "original.txt", 1) == bare_original
    assert native_counts() == before
    assert {
        str(p.relative_to(managed)): p.read_bytes() for p in managed.rglob("*") if p.is_file()
    } == frozen


def test_normal_http_artifact_reads_require_exact_native_tool_grants(
    connection_factory, tmp_path, instant
):
    from fyralis.app import GoalHostPolicy, compose_runtime
    from fyralis.app.company_work_installation import CompanyWorkInstallation
    from fyralis.connectors import repository_bindings
    from fyralis.execution.preparation import NativeSlotResolver
    from fyralis.foundation import FrozenClock, PrincipalId
    from fyralis.product import ProductGoalApiHttpApp
    from fyralis.product.artifacts import ArtifactUpload
    from fyralis.tools import ToolRef
    from tests.execution.test_company_work_installation import NoModel

    repository = tmp_path / "repository"
    repository.mkdir()
    host = CompanyWorkInstallation(
        connection_factory,
        tenant_id=P.tenant_id,
        model=NoModel(),
        workspaces={"local": (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authority=lambda p, c: None,
        references=NativeSlotResolver(candidates=lambda p: (), current=lambda p, r: False),
        reference_authorized=lambda p, r: False,
        authorize_binding=lambda p, b: False,
        can_manage=lambda p, t: p == P and t == P.tenant_id,
        modules=(
            lambda cid, store: repository_bindings(
                cid, store, {"local": repository}, tmp_path.parent / (tmp_path.name + "-owned")
            ),
        ),
        clock=FrozenClock(instant),
    )
    runtime = compose_runtime(
        connection_factory, NoModel(), clock=host.clock, company_work_installation=host
    )
    host.grant_local_tools(P, (P,), valid_until=instant + timedelta(hours=1))
    raw = b"company private bytes\n"
    ref = host.upload(
        P,
        ArtifactUpload(
            command_id="http-native-upload",
            resource_id="local",
            artifact_id="private.txt",
            media_type="text/plain",
            data_base64=base64.b64encode(raw).decode(),
        ),
        raw,
    )
    viewer = P.model_copy(update={"principal_id": PrincipalId("repository-only")})

    def grant(tool):
        original = host.authority.grant(P, ToolRef(tool_id=tool, version=1))
        selected = original.model_copy(
            update={
                "grant_id": "viewer:" + tool,
                "principal_id": viewer.principal_id,
            }
        )
        host.authority.put_grant(P, selected, expected=None)
        return selected

    grant("repository.status")
    assert host.artifacts.read(viewer, ref) == raw  # Broad internal workspace policy alone.
    token = "artifact-native-grant-qualification-token"
    app = ProductGoalApiHttpApp(
        runtime, bearer_secret=SecretStr(token), policy=GoalHostPolicy(principal=viewer)
    )

    async def request(path="/artifacts/local/private.txt", query=b""):
        sent = []

        async def receive():
            return {"type": "http.request", "body": b""}

        async def send(message):
            sent.append(message)

        await app(
            {
                "type": "http",
                "method": "GET",
                "path": path,
                "query_string": query,
                "headers": [(b"authorization", ("Bearer " + token).encode())],
            },
            receive,
            send,
        )
        return sent[0]["status"], sent[1]["body"]

    async def workflow():
        assert (await request())[0] == 403
        assert (await request(query=b"download=1"))[0] == 403
        assert (await request("/artifacts", b"resource_id=local"))[0] == 403
        preview = grant("artifact.preview")
        assert json.loads((await request())[1])["preview"]["text"] == raw.decode()
        assert await request(query=b"revision=1&download=1") == (200, raw)
        assert (await request("/artifacts", b"resource_id=local"))[0] == 403
        grant("artifact.index")
        assert (await request("/artifacts", b"resource_id=local"))[0] == 200
        revoked = preview.model_copy(update={"revoked": True})
        host.authority.put_grant(P, revoked, expected=preview)
        assert (await request())[0] == 403
        assert (await request(query=b"download=1"))[0] == 403
        host.authority.put_grant(P, preview, expected=revoked)
        assert await request(query=b"revision=1&download=1") == (200, raw)

    asyncio.run(workflow())
