import json
import os
import shutil
import subprocess
import uuid
from dataclasses import replace
from pathlib import Path

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.migrations import apply_migrations as apply_migration_bundle
from fyralis.app.migrations import load_migration_bundle
from fyralis.foundation import TenantId
from fyralis.objects import ObjectKind
from fyralis.product import ProductAskHttpApp, ProductBrowserSessionApp, ProductGoalBrowserHttpApp
from fyralis.providers.conversation_usage import ConversationAllowanceExceeded
from scripts.serve_company_preview import AskCalls, assert_preview_schema, preview_host
from tests.answering.test_question_service import ContextAnswerProvider, _canonical_write_counts
from tests.goals.test_goal_clarifications import clarifications as clarifications
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.product.test_browser_product_e2e import invoke
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object

SECRET = "preview-ask-test-secret-0123456789"
ORIGIN = "http://127.0.0.1:5176"


@pytest.mark.parametrize(
    "authorize_ask,authorize_company", [(False, False), (True, False), (True, True)]
)
def test_actual_preview_startup_records_product_and_native_goal_roles(
    maintained, tmp_path, monkeypatch, authorize_ask, authorize_company
):
    import sys

    import uvicorn

    from scripts import serve_company_preview as preview

    fixture, _, reader, goal = maintained
    actor = register_object(
        fixture.objects,
        reader.tenant_id,
        "Preview operator",
        "preview-actor",
        kind=ObjectKind.PERSON,
    )
    with fixture.connect() as connection:
        database = connection.info.dbname
    token = tmp_path / "operator.token"
    token.write_text(SECRET)
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<html>native role fixture</html>")
    arguments = [
        "preview",
        "--database",
        database,
        "--tenant",
        str(reader.tenant_id),
        "--principal",
        str(reader.principal_id),
        "--company",
        "Atlas",
        "--static-root",
        str(static),
        "--token-file",
        str(token),
        "--model",
        "gpt-6-luna",
        "--reasoning-effort",
        "medium",
    ]
    receipts = tmp_path / "calls"
    if authorize_ask:
        arguments += ["--authorize-ask", "--max-calls", "2", "--receipts", str(receipts)]
    if authorize_company:
        arguments += [
            "--authorize-company",
            "--actor-object-id",
            str(actor.object_id),
            "--write-owner-object-id",
            str(goal.owner_object_id),
        ]
    captured = {}
    original = preview.compose_runtime

    def compose(connect, model, **kwargs):
        runtime = original(connect, model, **kwargs)
        captured.update(runtime=runtime, model=model, settings=kwargs)
        return runtime

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.setattr(sys, "argv", arguments)
    monkeypatch.setattr(preview, "compose_runtime", compose)

    def serve(*args, **kwargs):
        if authorize_ask and authorize_company:
            from fyralis.app.goal_feedback_maintenance import GoalFeedbackMaintenance
            from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner

            runtime = captured["runtime"]
            runner = SharedIdentityBatchRunner(runtime, captured["model"], runtime.config)
            feedback = GoalFeedbackMaintenance(
                runtime,
                runner,
                owner_object_ids=frozenset({goal.owner_object_id}),
                authorizer=lambda p, g: p == reader and g.owner_object_id == goal.owner_object_id,
            )
            captured["feedback"] = feedback.run_once(reader, goal_ids=(goal.goal_id,), limit=1)

    monkeypatch.setattr(uvicorn, "run", serve)
    preview.main()
    product = captured["settings"]["semantic_config"]
    assert product.provider_id == ("codex-cli" if authorize_ask else "disabled")
    assert product.model_version == "gpt-6-luna:medium"
    for service in (
        captured["runtime"].goal_gaps,
        captured["runtime"].goal_next,
        captured["runtime"].goal_outcomes,
    ):
        assert service._config.provider_id == ("codex-cli" if authorize_ask else "disabled")
        assert service._config.model_version == "gpt-6-luna:medium"
    if authorize_ask:
        assert captured["model"].config.reasoning_effort == "medium"
        assert captured["model"].__class__.__name__ == "ProductAskCliProvider"
        assert json.loads((receipts / "usage.json").read_text())["physical_calls"] == 0
    runtime = captured["runtime"]
    if authorize_ask and authorize_company:
        from fyralis.semantic_loop import (
            INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
            INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
            STATE_ONLY_PROTOCOL_VERSION,
        )

        assert runtime.identities is not None
        assert runtime.identities._model is captured["model"]
        assert runtime.config.prompt_version == INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION
        assert runtime.config.protocol_version == INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION
        assert runtime.answering.product_config.protocol_version == STATE_ONLY_PROTOCOL_VERSION
        assert (
            runtime.goal_gaps._config.protocol_version
            == captured["settings"]["goal_gap_config"].protocol_version
        )
        assert captured["feedback"].status == "idle", captured["feedback"]
        assert json.loads((receipts / "usage.json").read_text())["physical_calls"] == 0
    else:
        assert runtime.identities is None


def test_preview_rejects_older_semantic_prefix_then_accepts_forward_upgrade(
    request, monkeypatch, tmp_path
):
    from scripts import migrate

    current_root = migrate.MIGRATIONS
    # Newer RLS migrations reference the later Ask/Work tables. Begin with an actual
    # release prefix across all components, then select its earlier semantic prefix.
    prior = json.loads(Path("tests/tools/fixtures/baseline-migrations-20261023.json").read_text())
    for component in prior["components"]:
        if component["name"] == "semantic_runs":
            component["migrations"] = [
                path
                for path in component["migrations"]
                if int(Path(path).name.split("_", 1)[0]) < 91
            ]
        for relative in component["migrations"]:
            target = tmp_path / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes((current_root / relative).read_bytes())
    (tmp_path / "manifest.json").write_text(json.dumps(prior))
    # Create a genuine earlier prefix, not a current schema with holes in its
    # migration ledger. The latter must continue to fail integrity validation.
    monkeypatch.setattr(migrate, "MIGRATIONS", tmp_path)
    connection_factory = request.getfixturevalue("connection_factory")
    with connection_factory() as connection:
        before = connection.execute(
            "SELECT component,migration_id,checksum FROM fyralis_migrations.applied_migrations"
        ).fetchall()
    with (
        connection_factory() as connection,
        pytest.raises(RuntimeError, match="Apply its existing migration bundle"),
    ):
        assert_preview_schema(connection)
    monkeypatch.setattr(migrate, "MIGRATIONS", current_root)
    with connection_factory() as connection:
        migrate.apply_migrations(connection)
        migrate.apply_migrations(connection)
    with connection_factory() as connection:
        assert_preview_schema(connection)
        connection.execute("SELECT message_receipt FROM semantic_runs.product_ask_requests LIMIT 0")
        after = connection.execute(
            "SELECT component,migration_id,checksum FROM fyralis_migrations.applied_migrations"
        ).fetchall()
        assert set(before) < set(after)


@pytest.mark.postgres
def test_preview_rejects_old_schema_then_accepts_the_actual_forward_upgrade(
    tmp_path, record_property
):
    from scripts.migrate import MIGRATIONS, apply_migrations

    # Build the actual pre-091 schema. Deleting four middle history rows from a
    # current database leaves later migrations applied and is not an old release.
    manifest = json.loads(
        Path("tests/tools/fixtures/baseline-migrations-20261023.json").read_text()
    )
    semantic = next(c for c in manifest["components"] if c["name"] == "semantic_runs")
    semantic["migrations"] = semantic["migrations"][
        : semantic["migrations"].index("semantic_runs/091_investigation_input_provenance.sql")
    ]
    old = tmp_path / "old"
    old.mkdir()
    (old / "manifest.json").write_text(json.dumps(manifest))
    current = load_migration_bundle(MIGRATIONS)
    for component in manifest["components"]:
        expected = next(c for c in current.components if c.name == component["name"])
        assert tuple(component["migrations"]) == expected.migrations[: len(component["migrations"])]
        for relative in component["migrations"]:
            target = old / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(MIGRATIONS / relative, target)
    baseline = load_migration_bundle(old)
    admin_dsn = os.environ.get("FYRALIS_TEST_ADMIN_DSN", "postgresql:///postgres")
    name = "fyralis_preview_upgrade_" + uuid.uuid4().hex[:12]
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        oid = admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (name,)).fetchone()[0]
    record_property("owned_database", name)
    record_property("owned_oid", oid)
    record_property("baseline_migration_set_digest", baseline.migration_set_digest)
    record_property("current_migration_set_digest", current.migration_set_digest)
    record_property("baseline_migration_count", baseline.migration_count)
    record_property("current_migration_count", current.migration_count)
    try:
        with psycopg.connect(make_conninfo(admin_dsn, dbname=name)) as connection:
            apply_migration_bundle(connection, baseline)
            assert connection.execute(
                "SELECT to_regclass('semantic_runs.product_ask_requests')"
            ).fetchone() == (None,)
            assert (
                connection.execute(
                    "SELECT column_name FROM information_schema.columns "
                    "WHERE table_schema='semantic_runs' AND table_name='investigations' "
                    "AND column_name IN ('input_evidence_ids','input_object_ids')"
                ).fetchall()
                == []
            )
            with pytest.raises(RuntimeError, match="Apply its existing migration bundle"):
                assert_preview_schema(connection)
            connection.commit()
            apply_migrations(connection)
            assert_preview_schema(connection)
            connection.execute(
                "SELECT message_receipt FROM semantic_runs.product_ask_requests LIMIT 0"
            )
            connection.execute(
                "SELECT input_evidence_ids,input_object_ids "
                "FROM semantic_runs.investigations LIMIT 0"
            )
            history_sql = (
                "SELECT component,migration_id,checksum,applied_at "
                "FROM fyralis_migrations.applied_migrations ORDER BY 1,2"
            )
            history = connection.execute(history_sql).fetchall()
            apply_migrations(connection)
            assert connection.execute(history_sql).fetchall() == history
            # Keep the strict-prefix rejection: a middle hole is corruption, not
            # a supported upgrade. Roll it back instead of inventing applied rows.
            with connection.transaction(force_rollback=True):
                connection.execute(
                    "DELETE FROM fyralis_migrations.applied_migrations WHERE migration_id=%s",
                    ("semantic_runs/091_investigation_input_provenance.sql",),
                )
                with pytest.raises(RuntimeError, match="not an artifact-order prefix"):
                    apply_migrations(connection)
            assert connection.execute(history_sql).fetchall() == history
            assert_preview_schema(connection)
        with psycopg.connect(make_conninfo(admin_dsn, dbname=name)) as readback:
            assert_preview_schema(readback)
            readback.execute(
                "SELECT message_receipt FROM semantic_runs.product_ask_requests LIMIT 0"
            )
    finally:
        with psycopg.connect(admin_dsn, autocommit=True) as admin:
            assert admin.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (name,)
            ).fetchone() == (oid,)
            assert admin.execute(
                "SELECT count(*) FROM pg_stat_activity WHERE datid=%s", (oid,)
            ).fetchone() == (0,)
            admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(name)))
            assert (
                admin.execute("SELECT 1 FROM pg_database WHERE datname=%s", (name,)).fetchone()
                is None
            )
        record_property("owned_database_retired", True)


def test_preview_serves_the_production_build_assets(tmp_path):
    async def unused_api(scope, receive, send):
        raise AssertionError("Static assets must not enter the API")

    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "index-a1.js").write_text("export const product = true;")
    (assets / "index-b2.css").write_text("body { color: black; }")
    (assets / "instrument-c3.woff2").write_bytes(b"wOF2-qualified-font")
    (tmp_path / "private.json").write_text('{"private":true}')
    app = preview_host(unused_api, tmp_path)
    for path, expected in (
        ("/assets/index-a1.js", b"export const product = true;"),
        ("/assets/index-b2.css", b"body { color: black; }"),
        ("/assets/instrument-c3.woff2", b"wOF2-qualified-font"),
    ):
        status, headers, body = invoke(app, method="GET", path=path)
        assert status == 200 and body == expected
        assert headers["cache-control"] == "no-store"
        if path.endswith(".woff2"):
            assert headers["content-type"] == "font/woff2"
    assert invoke(app, method="GET", path="/private.json")[0] == 404
    assert invoke(app, method="GET", path="/assets/../private.json")[0] == 404


def test_preview_keeps_serving_static_and_api_after_release_files_are_unavailable(
    tmp_path, monkeypatch
):
    async def api(scope, receive, send):
        assert scope["path"] == "/session"
        await send({"type": "http.response.start", "status": 401, "headers": []})
        await send({"type": "http.response.body", "body": b"authentication_required"})

    (tmp_path / "index.html").write_bytes(b"<html>qualified release</html>")
    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "index-a1.js").write_bytes(b"export const product = true;")
    (assets / "instrument-c3.woff2").write_bytes(b"wOF2-qualified-font")
    app = preview_host(api, tmp_path)

    def unavailable_read(path):
        raise TimeoutError("Cloud-backed release file is no longer available")

    monkeypatch.setattr(Path, "read_bytes", unavailable_read)
    for path, expected in (
        ("/", b"<html>qualified release</html>"),
        ("/assets/index-a1.js", b"export const product = true;"),
        ("/assets/instrument-c3.woff2", b"wOF2-qualified-font"),
    ):
        assert invoke(app, method="GET", path=path)[::2] == (200, expected)
        assert invoke(app, method="HEAD", path=path)[::2] == (200, b"")
    assert invoke(app, method="GET", path="/api/session")[::2] == (
        401,
        b"authentication_required",
    )


def test_preview_failed_static_preparation_can_be_corrected_before_startup(tmp_path, monkeypatch):
    async def unused_api(scope, receive, send):
        raise AssertionError("Static assets must not enter the API")

    (tmp_path / "index.html").write_bytes(b"<html>ready</html>")
    read_bytes = Path.read_bytes

    def unavailable_read(path):
        raise TimeoutError("Release file needs materialization")

    monkeypatch.setattr(Path, "read_bytes", unavailable_read)
    with pytest.raises(TimeoutError, match="needs materialization"):
        preview_host(unused_api, tmp_path)
    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    app = preview_host(unused_api, tmp_path)
    assert invoke(app, method="GET", path="/")[::2] == (200, b"<html>ready</html>")


def session(app):
    status, headers, body = invoke(
        app,
        method="POST",
        path="/api/session",
        headers=((b"origin", ORIGIN.encode()), (b"authorization", ("Bearer " + SECRET).encode())),
    )
    assert status == 201
    cookie = headers["set-cookie"].split(";", 1)[0].encode()
    return (
        (b"cookie", cookie),
        (b"origin", ORIGIN.encode()),
        (b"x-fyralis-csrf", json.loads(body)["csrf_token"].encode()),
    )


def test_preview_ask_corrects_csrf_and_keeps_company_commands_blocked(tmp_path):
    class NoAnswer:
        def ask_with_receipt(self, request):
            raise AssertionError("navigation must not call the model")

    reads = []
    ask = ProductAskHttpApp(
        NoAnswer(),
        authenticate=lambda _: principal(TenantId("preview-ask")),
        goal_reader=lambda viewer, goal: reads.append(goal),
    )
    app = preview_host(
        ProductBrowserSessionApp(
            ask,
            bearer_secret=SecretStr(SECRET),
            origin=ORIGIN,
            secure_cookie=False,
        ),
        tmp_path,
    )
    request = {"question": "Focus this goal", "goal_id": "atlas"}
    assert invoke(app, method="POST", path="/api/ask", body=request)[0] == 401
    headers = session(app)
    assert invoke(app, method="POST", path="/api/ask", headers=headers[:2], body=request)[0] == 403
    status, _, body = invoke(app, method="POST", path="/api/ask", headers=headers, body=request)
    assert status == 200
    assert json.loads(body)["visual_result"] == {"type": "goal_focus", "goal_id": "atlas"}
    assert reads == ["atlas"]
    for method, path in (
        ("PUT", "/goals/atlas/home-preference"),
        ("POST", "/goals"),
        ("POST", "/decisions/approval/commit"),
        ("PUT", "/ask"),
    ):
        status, _, body = invoke(app, method=method, path="/api" + path, headers=headers)
        assert status == 403
        assert json.loads(body) == {"error": "read_only_preview"}


def test_work_preview_routes_only_exact_work_decisions(tmp_path):
    handled = []

    async def downstream(scope, receive, send):
        handled.append(scope["path"])
        await ProductBrowserSessionApp._json(send, 200, {"path": scope["path"]})

    browser = ProductBrowserSessionApp(
        downstream,
        bearer_secret=SecretStr(SECRET),
        origin=ORIGIN,
        secure_cookie=False,
        operation_availability={"work": True, "decision_commit": True, "goal_create": True},
    )
    app = preview_host(browser, tmp_path, work_writes=True)
    headers = session(app)
    status, _, body = invoke(app, method="GET", path="/api/session", headers=headers)
    assert status == 200
    assert json.loads(body)["operations"] == {
        "work": True,
        "decision_commit": True,
        "goal_create": False,
        "company_write": False,
    }
    decision = "/decisions/work-decision:" + "a" * 64 + "/commit"
    assert invoke(app, method="POST", path="/api" + decision, headers=headers, body={})[0] == 200
    assert (
        invoke(app, method="POST", path="/api" + decision, headers=headers[:2], body={})[0] == 403
    )
    assert (
        invoke(app, method="POST", path="/api/decisions/ordinary/commit", headers=headers, body={})[
            0
        ]
        == 403
    )
    assert handled == [decision]
    read_only = preview_host(browser, tmp_path)
    assert (
        invoke(read_only, method="POST", path="/api" + decision, headers=headers, body={})[0] == 403
    )


def test_work_preview_admits_only_signed_goal_pursuit_commands(tmp_path):
    handled = []

    async def downstream(scope, receive, send):
        handled.append(scope["path"])
        await ProductBrowserSessionApp._json(send, 200, {"path": scope["path"]})

    browser = ProductBrowserSessionApp(
        downstream,
        bearer_secret=SecretStr(SECRET),
        origin=ORIGIN,
        secure_cookie=False,
        operation_availability={"work": True, "goal_create": True},
    )
    app = preview_host(browser, tmp_path, work_writes=True)
    headers = session(app)
    pursuit = f"/goals/goal:{'a' * 32}/pursuits/goal-pursuit:{'b' * 64}"
    path = pursuit + "/commands"
    payload = {"command_id": "pause-work", "expected_version": 1, "kind": "pause"}
    for credentials, expected in ((headers, 200), ((), 401), (headers[:2], 403)):
        status, _, body = invoke(
            app, method="POST", path="/api" + path, headers=credentials, body=payload
        )
        assert status == expected, (status, body)
    assert handled == [path]
    read_only = preview_host(browser, tmp_path)
    for target, method, route in (
        (read_only, "POST", path),
        (app, "PUT", path),
        (app, "POST", pursuit),
        (app, "POST", path + "/extra"),
        (app, "POST", path.replace("goal-pursuit:", "ordinary:")),
        (app, "POST", "/goals"),
    ):
        status, _, body = invoke(target, method=method, path="/api" + route, headers=headers)
        assert status == 403 and json.loads(body) == {"error": "read_only_preview"}
    assert handled == [path]


def test_explicit_company_host_completes_native_feedback_correction_and_source(
    clarifications, tmp_path
):
    runtime, model, viewer, goal, _, service, command = clarifications()
    actor = service._authorizer(viewer, goal.owner_object_id).actor_object_id
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor,
        clarification_owner_object_ids=frozenset({goal.owner_object_id}),
        product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
    )
    runtime = replace(runtime, goal_clarifications=service)
    app = preview_host(
        ProductGoalBrowserHttpApp(
            runtime,
            bearer_secret=SecretStr(SECRET),
            policy=policy,
            origin=ORIGIN,
            secure_cookie=False,
        ),
        tmp_path,
        company_writes=True,
    )
    headers = (*session(app), (b"content-type", b"application/json"))
    status, _, raw = invoke(app, method="GET", path="/api/session", headers=headers)
    assert status == 200 and json.loads(raw)["operations"]["clarification"]
    path = f"/api/goals/{goal.goal_id}/gap/clarifications"
    body = command.model_dump(mode="json")
    assert invoke(app, method="POST", path=path, body=body)[0] == 401
    assert invoke(app, method="POST", path=path, headers=headers[:2], body=body)[0] == 403
    wrong = body | {"question_id": "wrong-question"}
    status, _, raw = invoke(app, method="POST", path=path, headers=headers, body=wrong)
    assert status == 409 and "question" in json.loads(raw)["message"].lower()
    calls = model.calls
    status, _, raw = invoke(app, method="POST", path=path, headers=headers, body=body)
    assert status == 201, raw
    evidence_id = json.loads(raw)["evidence_id"]
    status, _, raw = invoke(app, method="POST", path=path, headers=headers, body=body)
    assert status == 200 and json.loads(raw)["evidence_id"] == evidence_id
    status, _, raw = invoke(
        app,
        method="GET",
        path="/api/evidence/" + evidence_id,
        headers=headers,
    )
    assert status == 200 and json.loads(raw)["content"] == command.response_text
    assert model.calls == calls


@pytest.mark.parametrize("with_actor", [False, True])
def test_preview_normal_question_releases_real_evidence_without_company_mutation(
    connection_factory,
    tmp_path,
    with_actor,
):
    tenant = TenantId("preview-grounded-ask")
    viewer = principal(tenant)
    provider = ContextAnswerProvider()
    runtime = compose_runtime(connection_factory, provider)
    atlas = register_object(runtime.objects, tenant, "Atlas", "preview-atlas")
    owner = register_object(
        runtime.objects, tenant, "Rook", "preview-company", kind=ObjectKind.ORGANIZATION
    )
    person = (
        register_object(
            runtime.objects, tenant, "Simanta Gautam", "preview-person", kind=ObjectKind.PERSON
        )
        if with_actor
        else None
    )
    evidence = commit_evidence(
        runtime.evidence,
        tenant,
        source="preview-source",
        item="approval",
        content="Atlas is approved.",
    )
    bind_objects(runtime.objects, evidence, (atlas,), viewer)
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=None if person is None else person.object_id,
        product_goal_owner_object_ids=frozenset({owner.object_id}),
    )
    app = preview_host(
        ProductGoalBrowserHttpApp(
            runtime,
            bearer_secret=SecretStr(SECRET),
            policy=policy,
            origin=ORIGIN,
            secure_cookie=False,
        ),
        tmp_path,
    )
    with connection_factory() as connection:
        before = _canonical_write_counts(connection, tenant)
    question_text = "Can I see whether Atlas is approved?" if with_actor else "Is Atlas approved?"
    import asyncio

    from tests.product.test_unified_ask import request

    headers = session(app)

    async def complete():
        status, answer = await request(
            app, headers, "/api/ask", "POST", {"question": question_text}
        )
        if status == 202:
            return await request(app, headers, "/api/ask/" + answer["conversation_id"] + "/events")
        return status, answer

    status, answer = asyncio.run(complete())
    assert status == 200 and answer["status"] == "completed", answer
    assert answer["mode"] == "quick_answer"
    assert answer["segments"][0]["text"] == "Atlas is approved."
    assert answer["segments"][0]["citations"][0]["evidence_id"] == evidence.evidence_id
    source_path = "/api/evidence/" + answer["segments"][0]["citations"][0]["evidence_id"]
    assert invoke(app, method="GET", path=source_path)[0] == 401
    status, _, source_body = invoke(app, method="GET", path=source_path, headers=session(app))
    assert status == 200
    source = json.loads(source_body)
    assert source["evidence_id"] == evidence.evidence_id
    assert source["content"] == "Atlas is approved."
    assert {cap.value for cap in provider.requests[0].capabilities} == {"search", "answer"}
    question = provider.requests[0].context.trigger.question
    assert question == question_text
    if with_actor:
        assert '"Simanta Gautam"' in provider.requests[0].instructions
        assert "premise is not proof of a recorded request" in provider.requests[0].instructions
    with connection_factory() as connection:
        assert _canonical_write_counts(connection, tenant) == before
        assert connection.execute(
            "SELECT mode FROM semantic_runs.runs WHERE tenant_id=%s", (tenant,)
        ).fetchall() == [("question",)]


@pytest.mark.parametrize("fail", [False, True])
def test_preview_allowance_reserves_failed_calls_and_cannot_restart(tmp_path, fail):
    directory = tmp_path / "fresh"
    schema, response = tmp_path / "schema.json", tmp_path / "response.json"
    schema.write_text("{}")
    command = ("codex", "--output-schema", str(schema), "--output-last-message", str(response))
    dispatched = []

    def runner(command, prompt, workspace, timeout, **kwargs):
        assert json.loads((directory / "usage.json").read_text())["physical_calls"] == 1
        assert kwargs["child_environment"]["FYRALIS_GOAL_API_TOKEN"] == ""
        dispatched.append(prompt)
        kwargs["diagnostic_sink"]({"cli_event": "turn.completed", "usage": {"input_tokens": 12}})
        if fail:
            raise TimeoutError("preserved timeout")
        response.write_text('{"answer":"ok"}')
        return subprocess.CompletedProcess(command, 0)

    calls = AskCalls(directory, calls=1, runner=runner)
    if fail:
        with pytest.raises(TimeoutError):
            calls.invoke(command, "question", tmp_path, 1)
        assert (directory / "call-0001-failure.json").exists()
    else:
        calls.invoke(command, "question", tmp_path, 1)
        assert (directory / "call-0001-response.json").exists()
    with pytest.raises(ConversationAllowanceExceeded):
        calls.invoke(command, "second", tmp_path, 1)
    assert dispatched == ["question"]
    assert json.loads((directory / "usage.json").read_text())["input_tokens"] == 12
    with pytest.raises(FileExistsError):
        AskCalls(directory, calls=1, runner=runner)


def test_explicit_restart_retains_spending_and_excludes_another_host(tmp_path):
    directory = tmp_path / "restart"
    schema, response = tmp_path / "schema.json", tmp_path / "response.json"
    schema.write_text("{}")
    command = ("codex", "--output-schema", str(schema), "--output-last-message", str(response))
    dispatched = []

    def runner(command, prompt, workspace, timeout, **kwargs):
        dispatched.append(prompt)
        response.write_text("{}")
        kwargs["diagnostic_sink"]({"cli_event": "turn.completed", "usage": {"input_tokens": 12}})
        return subprocess.CompletedProcess(command, 0)

    first = AskCalls(directory, calls=2, runner=runner)
    first.invoke(command, "first", tmp_path, 1)
    with pytest.raises(BlockingIOError):
        AskCalls(directory, calls=2, resume=True)
    first.close()
    with pytest.raises(ValueError, match="preserve the original allowance"):
        AskCalls(directory, calls=3, resume=True)
    restarted = AskCalls(directory, calls=2, resume=True, runner=runner)
    assert restarted.budget.snapshot()["physical_calls"] == 1
    restarted.invoke(command, "second", tmp_path, 1)
    assert restarted.budget.snapshot()["input_tokens"] == 24
    assert (directory / "call-0002-response.json").exists()
    with pytest.raises(ConversationAllowanceExceeded):
        restarted.invoke(command, "third", tmp_path, 1)
    assert dispatched == ["first", "second"]
    restarted.close()


def test_restart_refuses_an_unsettled_dispatch_without_resetting_usage(tmp_path):
    directory = tmp_path / "unsettled"
    calls = AskCalls(directory, calls=2)
    calls.budget.begin_call("reserved", b"{}")
    calls.save("usage.json", calls.budget.snapshot())
    calls.save("call-0001-request.json", {"prompt": "reserved"})
    calls.close()
    with pytest.raises(ValueError, match="Unsettled Ask dispatch"):
        AskCalls(directory, calls=2, resume=True)
    assert json.loads((directory / "usage.json").read_text())["physical_calls"] == 1


def test_preview_shutdown_closes_future_borrows_before_joining_read_workers(
    connection_factory, tmp_path
):
    import asyncio

    from psycopg_pool import ConnectionPool, PoolClosed

    with connection_factory() as c:
        database = c.info.dbname
    pool = ConnectionPool(min_size=1, max_size=2, kwargs={"dbname": database})
    pool.wait()
    (tmp_path / "index.html").write_text("preview")
    sent = []

    async def product(scope, receive, send):
        assert (await receive())["type"] == "lifespan.startup"
        await send({"type": "lifespan.startup.complete"})
        assert (await receive())["type"] == "lifespan.shutdown"
        # Shutdown doesn't evict a transaction already using its connection.
        assert borrowed.execute("SELECT 1").fetchone()[0] == 1
        with pytest.raises(PoolClosed), pool.connection():
            pass
        await send({"type": "lifespan.shutdown.complete"})

    async def workflow():
        messages = iter([{"type": "lifespan.startup"}, {"type": "lifespan.shutdown"}])

        async def receive():
            return next(messages)

        async def send(message):
            sent.append(message)

        await preview_host(product, tmp_path, on_shutdown=lambda: pool.close(timeout=0))(
            {"type": "lifespan"}, receive, send
        )

    with pool.connection() as borrowed:
        asyncio.run(workflow())
    assert sent[-1]["type"] == "lifespan.shutdown.complete"
    assert borrowed.closed


@pytest.mark.parametrize("missing_second_input", [False, True])
def test_parallel_cli_reservations_preserve_ordinals_limits_and_unknown_holds(
    tmp_path,
    missing_second_input,
):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    directory = tmp_path / "parallel-cli"
    entered = {name: Event() for name in ("first", "second")}
    release = {name: Event() for name in entered}
    observed = {}
    commands = {}
    for name in (*entered, "third"):
        workspace = tmp_path / name
        workspace.mkdir()
        schema, response = workspace / "schema.json", workspace / "response.json"
        schema.write_text(json.dumps({"type": "object", "description": name}))
        commands[name] = (
            "codex",
            "--output-schema",
            str(schema),
            "--output-last-message",
            str(response),
        )

    def runner(command, prompt, workspace, timeout, **kwargs):
        assert prompt in entered  # A refused third invocation cannot reach this runner.
        requests = [json.loads(path.read_text()) for path in directory.glob("call-*-request.json")]
        assert any(row["prompt"] == prompt for row in requests)
        assert kwargs["child_environment"]["FYRALIS_GOAL_API_TOKEN"] == ""
        observed[prompt] = str(workspace)
        kwargs["interaction_sink"]({"event": "process_started", "call_id": "cli-" + prompt})
        entered[prompt].set()
        assert release[prompt].wait(5), "Parent did not release admitted fixture invocation"
        usage = {"output_tokens": 1 if prompt == "first" else 2}
        if prompt == "first" or not missing_second_input:
            usage["input_tokens"] = 13 if prompt == "first" else 17
        kwargs["diagnostic_sink"](
            {
                "event": "cli_progress",
                "cli_event": "turn.completed",
                "call_id": "cli-" + prompt,
                "usage": usage,
                # The actual host callback must overwrite this untrusted identity.
                "physical_call_ordinal": 999,
            }
        )
        Path(command[command.index("--output-last-message") + 1]).write_text(
            json.dumps({"answer": prompt})
        )
        return subprocess.CompletedProcess(command, 0)

    ledger = AskCalls(directory, calls=2, input_tokens=100, runner=runner)
    executor = ThreadPoolExecutor(2)
    try:
        first = executor.submit(
            ledger.invoke,
            commands["first"],
            "first",
            tmp_path / "first",
            5,
        )
        assert entered["first"].wait(5)
        second = executor.submit(
            ledger.invoke,
            commands["second"],
            "second",
            tmp_path / "second",
            5,
        )
        assert entered["second"].wait(5)
        pending = json.loads((directory / "usage.json").read_text())
        assert pending["physical_calls"] == pending["in_flight_calls"] == 2
        assert pending["reported_input_calls"] == 0 and pending["input_tokens"] is None
        # CLI usage is reported after inference; unlike the API adapter, invoke()
        # does not reserve estimated backend tokens. This is not a hard token cap.
        assert pending["reserved_input_tokens"] == 0
        with pytest.raises(ConversationAllowanceExceeded) as refused:
            ledger.invoke(commands["third"], "third", tmp_path / "third", 5)
        assert refused.value.error_code == "conversation_call_allowance_exhausted"
        assert not (directory / "call-0003-request.json").exists()
        assert observed == {name: str(tmp_path / name) for name in entered}

        release["second"].set()
        assert second.result(timeout=5).returncode == 0
        halfway = json.loads((directory / "usage.json").read_text())
        assert halfway["in_flight_calls"] == 1
        assert halfway["unknown_input_calls"] == int(missing_second_input)
        assert (directory / "call-0002-response.json").exists()
        assert not (directory / "call-0001-response.json").exists()
        release["first"].set()
        assert first.result(timeout=5).returncode == 0

        usage = json.loads((directory / "usage.json").read_text())
        assert usage["physical_calls"] == usage["reported_turns"] == 2
        assert usage["in_flight_calls"] == usage["reserved_input_tokens"] == 0
        assert usage["reported_input_calls"] == 2 - int(missing_second_input)
        assert usage["unknown_input_calls"] == int(missing_second_input)
        assert usage["input_tokens"] == (13 if missing_second_input else 30)
        assert usage["output_tokens"] == 3
        assert usage["prompt_bytes"] == len(b"firstsecond")
        assert usage["response_schema_bytes"] == sum(
            len(Path(commands[name][2]).read_bytes()) for name in entered
        )
        for ordinal, name in enumerate(entered, 1):
            request = json.loads((directory / f"call-{ordinal:04d}-request.json").read_text())
            response = json.loads((directory / f"call-{ordinal:04d}-response.json").read_text())
            assert request["prompt"] == name
            assert json.loads(response["text"]) == {"answer": name}
        events = [
            json.loads(line) for line in (directory / "events.jsonl").read_text().splitlines()
        ]
        completed = [event for event in events if event.get("cli_event") == "turn.completed"]
        assert [(event["physical_call_ordinal"], event["call_id"]) for event in completed] == [
            (2, "cli-second"),
            (1, "cli-first"),
        ]
        assert ledger.budget.admission_status()["dispatch"] == "held"
        expected_reason = (
            "conversation_unknown_input_usage"
            if missing_second_input
            else "conversation_call_allowance_exhausted"
        )
        assert ledger.budget.admission_status()["reason"] == expected_reason
        if missing_second_input:
            ledger.event(
                {
                    "event": "provider_completed",
                    "physical_call_ordinal": 1,
                    "usage": {"input_tokens": 90},
                }
            )
            assert ledger.budget.snapshot() == usage  # Another call cannot settle unknown usage.
    finally:
        for signal in release.values():
            signal.set()
        executor.shutdown(wait=True)
        ledger.close()

    restarted = AskCalls(directory, calls=2, input_tokens=100, resume=True, runner=runner)
    try:
        assert restarted.budget.snapshot() == usage
        assert restarted.budget.admission_status()["reason"] == expected_reason
        with pytest.raises(ConversationAllowanceExceeded) as refused:
            restarted.invoke(commands["third"], "third", tmp_path / "third", 5)
        assert refused.value.error_code == expected_reason
        assert json.loads((directory / "usage.json").read_text()) == usage
        assert not (directory / "call-0003-request.json").exists()
    finally:
        restarted.close()


def test_parallel_cli_reported_token_overrun_preserves_charge_and_holds_dispatch(tmp_path):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Event

    entered = {name: Event() for name in ("first", "second")}
    release = {name: Event() for name in entered}
    commands = {}
    for name in (*entered, "third"):
        workspace = tmp_path / name
        workspace.mkdir()
        schema = workspace / "schema.json"
        schema.write_text("{}")
        commands[name] = (
            "codex",
            "--output-schema",
            str(schema),
            "--output-last-message",
            str(workspace / "response.json"),
        )

    def runner(command, prompt, workspace, timeout, **kwargs):
        assert prompt in entered
        entered[prompt].set()
        assert release[prompt].wait(5)
        kwargs["diagnostic_sink"]({"cli_event": "turn.completed", "usage": {"input_tokens": 60}})
        # This is the existing real process poll's observation boundary, after
        # backend usage arrives. Both earlier reservations remain actual spend.
        kwargs["abort"]()
        Path(command[command.index("--output-last-message") + 1]).write_text("{}")
        return subprocess.CompletedProcess(command, 0)

    directory = tmp_path / "reported-overrun"
    ledger = AskCalls(directory, calls=3, input_tokens=100, runner=runner)
    executor = ThreadPoolExecutor(2)
    try:
        first = executor.submit(ledger.invoke, commands["first"], "first", tmp_path / "first", 5)
        assert entered["first"].wait(5)
        second = executor.submit(
            ledger.invoke,
            commands["second"],
            "second",
            tmp_path / "second",
            5,
        )
        assert entered["second"].wait(5)
        pending = ledger.budget.snapshot()
        assert pending["physical_calls"] == pending["in_flight_calls"] == 2
        assert pending["input_tokens"] is None and pending["reserved_input_tokens"] == 0
        release["second"].set()
        assert second.result(timeout=5).returncode == 0
        release["first"].set()
        with pytest.raises(ConversationAllowanceExceeded) as stopped:
            first.result(timeout=5)
        assert stopped.value.error_code == "conversation_input_tokens_exhausted"
        usage = json.loads((directory / "usage.json").read_text())
        assert usage["physical_calls"] == usage["reported_input_calls"] == 2
        assert usage["input_tokens"] == 120  # Do not erase the actual late overrun.
        assert usage["in_flight_calls"] == usage["unknown_input_calls"] == 0
        assert json.loads((directory / "call-0001-failure.json").read_text())["type"] == (
            "ConversationAllowanceExceeded"
        )
        assert (directory / "call-0002-response.json").exists()
        with pytest.raises(ConversationAllowanceExceeded) as refused:
            ledger.invoke(commands["third"], "third", tmp_path / "third", 5)
        assert refused.value.error_code == "conversation_input_tokens_exhausted"
        assert not (directory / "call-0003-request.json").exists()
    finally:
        for signal in release.values():
            signal.set()
        executor.shutdown(wait=True)
        ledger.close()
