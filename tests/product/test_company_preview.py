import json
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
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


@pytest.mark.parametrize("authorize_ask,authorize_company", [(False, False), (True, False), (True, True)])
def test_actual_preview_startup_records_product_and_native_goal_roles(
    maintained, tmp_path, monkeypatch, authorize_ask, authorize_company
):
    import sys
    import uvicorn
    from scripts import serve_company_preview as preview

    fixture, _, reader, goal = maintained
    actor = register_object(
        fixture.objects, reader.tenant_id, "Preview operator", "preview-actor", kind=ObjectKind.PERSON
    )
    with fixture.connect() as connection:
        database = connection.info.dbname
    token = tmp_path / "operator.token"
    token.write_text(SECRET)
    static = tmp_path / "static"
    static.mkdir()
    (static / "index.html").write_text("<html>native role fixture</html>")
    arguments = [
        "preview", "--database", database, "--tenant", str(reader.tenant_id),
        "--principal", str(reader.principal_id), "--company", "Atlas", "--static-root", str(static),
        "--token-file", str(token), "--model", "gpt-6-luna", "--reasoning-effort", "medium",
    ]
    receipts = tmp_path / "calls"
    if authorize_ask:
        arguments += ["--authorize-ask", "--max-calls", "2", "--receipts", str(receipts)]
    if authorize_company:
        arguments += [
            "--authorize-company", "--actor-object-id", str(actor.object_id),
            "--write-owner-object-id", str(goal.owner_object_id),
        ]
    captured = {}
    original = preview.compose_runtime

    def compose(connect, model, **kwargs):
        runtime = original(connect, model, **kwargs)
        captured.update(runtime=runtime, model=model, settings=kwargs)
        return runtime

    monkeypatch.setenv("OPENAI_API_KEY", "provider-free-startup-only")
    monkeypatch.setattr(sys, "argv", arguments)
    monkeypatch.setattr(preview, "compose_runtime", compose)
    monkeypatch.setattr(uvicorn, "run", lambda *args, **kwargs: None)
    preview.main()
    product = captured["settings"]["semantic_config"]
    assert product.provider_id == ("openai-responses" if authorize_ask else "disabled")
    assert product.model_version == "gpt-6-luna:medium"
    for service in (
        captured["runtime"].goal_gaps, captured["runtime"].goal_next,
        captured["runtime"].goal_outcomes,
    ):
        assert service._config.provider_id == ("codex-cli" if authorize_ask else "disabled")
        assert service._config.model_version == "gpt-6-luna:xhigh"
    if authorize_ask:
        assert captured["model"].config.reasoning_effort == "xhigh"
        assert captured["model"]._effort == "medium"
        assert json.loads((receipts / "usage.json").read_text())["physical_calls"] == 0


def test_preview_rejects_old_schema_then_accepts_the_actual_forward_upgrade(connection_factory):
    from scripts.migrate import apply_migrations

    with connection_factory() as connection:
        assert_preview_schema(connection)
        connection.execute(
            "DELETE FROM fyralis_migrations.applied_migrations "
            "WHERE migration_id IN ('semantic_runs/091_investigation_input_provenance.sql', "
            "'semantic_runs/092_product_ask_requests.sql', "
            "'semantic_runs/093_learning_cycle_progress.sql', "
            "'semantic_runs/094_product_message_receipts.sql')"
        )
        connection.execute("DROP TABLE semantic_runs.product_ask_requests")
        connection.execute(
            "ALTER TABLE semantic_runs.investigations "
            "DROP COLUMN input_evidence_ids, DROP COLUMN input_object_ids"
        )
    with (
        connection_factory() as connection,
        pytest.raises(RuntimeError, match="Apply its existing migration bundle"),
    ):
        assert_preview_schema(connection)
    with connection_factory() as connection:
        apply_migrations(connection)
    with connection_factory() as connection:
        assert_preview_schema(connection)
        connection.execute('SELECT message_receipt FROM semantic_runs.product_ask_requests LIMIT 0')


def test_preview_serves_the_production_build_assets(tmp_path):
    async def unused_api(scope, receive, send):
        raise AssertionError("Static assets must not enter the API")

    assets = tmp_path / "assets"
    assets.mkdir()
    (assets / "index-a1.js").write_text("export const product = true;")
    (assets / "index-b2.css").write_text("body { color: black; }")
    (tmp_path / "private.json").write_text('{"private":true}')
    app = preview_host(unused_api, tmp_path)
    for path, expected in (
        ("/assets/index-a1.js", b"export const product = true;"),
        ("/assets/index-b2.css", b"body { color: black; }"),
    ):
        status, headers, body = invoke(app, method="GET", path=path)
        assert status == 200 and body == expected
        assert headers["cache-control"] == "no-store"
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
    app = preview_host(api, tmp_path)

    def unavailable_read(path):
        raise TimeoutError("Cloud-backed release file is no longer available")

    monkeypatch.setattr(Path, "read_bytes", unavailable_read)
    for path, expected in (
        ("/", b"<html>qualified release</html>"),
        ("/assets/index-a1.js", b"export const product = true;"),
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
            runtime, bearer_secret=SecretStr(SECRET), policy=policy,
            origin=ORIGIN, secure_cookie=False,
        ), tmp_path, company_writes=True,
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
        app, method="GET", path="/api/evidence/" + evidence_id, headers=headers,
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
    status, _, body = invoke(
        app,
        method="POST",
        path="/api/ask",
        headers=session(app),
        body={"question": question_text},
    )
    answer = json.loads(body)
    if status == 202:
        status, _, body = invoke(
            app,
            method="GET",
            path="/api/ask/" + answer["conversation_id"],
            headers=session(app),
        )
        answer = json.loads(body)
    assert status == 200 and answer["status"] == "completed", body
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


def test_preview_shutdown_closes_future_borrows_before_joining_read_workers(connection_factory,tmp_path):
    import asyncio
    from psycopg_pool import ConnectionPool,PoolClosed
    with connection_factory() as c:database=c.info.dbname
    pool=ConnectionPool(min_size=1,max_size=2,kwargs={'dbname':database})
    pool.wait()
    (tmp_path/'index.html').write_text('preview')
    sent=[]
    async def product(scope,receive,send):
        assert (await receive())['type']=='lifespan.startup'
        await send({'type':'lifespan.startup.complete'})
        assert (await receive())['type']=='lifespan.shutdown'
        # Shutdown doesn't evict a transaction already using its connection.
        assert borrowed.execute('SELECT 1').fetchone()[0]==1
        with pytest.raises(PoolClosed):
            with pool.connection():pass
        await send({'type':'lifespan.shutdown.complete'})
    async def workflow():
        messages=iter([{'type':'lifespan.startup'},{'type':'lifespan.shutdown'}])
        async def receive():return next(messages)
        async def send(message):sent.append(message)
        await preview_host(product,tmp_path,on_shutdown=lambda:pool.close(timeout=0))({'type':'lifespan'},receive,send)
    with pool.connection() as borrowed:asyncio.run(workflow())
    assert sent[-1]['type']=='lifespan.shutdown.complete'
    assert borrowed.closed
