"""Named founder profiles through the actual launcher and native browser boundary."""

import json

import pytest
from pydantic import SecretStr

from fyralis.product.session import ProductBrowserSessionApp
from scripts import serve_company_preview as preview
from tests.goals.test_goal_clarifications import clarifications as clarifications
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.product.test_browser_product_e2e import invoke as http_invoke
from tests.product.test_browser_session import Downstream, invoke

ORIGIN = "http://127.0.0.1:5278"


def login(app, secret):
    status, headers, raw = http_invoke(
        app,
        method="POST",
        path="/api/session",
        headers=(
            (b"origin", ORIGIN.encode()),
            (b"authorization", f"Bearer {secret}".encode()),
        ),
    )
    assert status == 201, raw
    view = json.loads(raw)
    return (
        (b"cookie", headers["set-cookie"].split(";", 1)[0].encode()),
        (b"x-fyralis-session-context", view["session_context"].encode()),
        (b"origin", ORIGIN.encode()),
        (b"x-fyralis-csrf", view["csrf_token"].encode()),
        (b"content-type", b"application/json"),
    ), view


def native_profile(connect, policy, secret):
    from fyralis.product import ProductGoalBrowserHttpApp
    from fyralis.semantic_loop import SemanticExecutionConfig

    disabled = SemanticExecutionConfig(provider_id="disabled", model_version="disabled")
    runtime = preview.compose_company_profile(
        connect,
        preview.NoModel(),
        policy,
        semantic_config=disabled,
        goal_gap_config=disabled,
    )
    return ProductGoalBrowserHttpApp(
        runtime,
        bearer_secret=SecretStr(secret),
        policy=policy,
        origin=ORIGIN,
        secure_cookie=False,
        operation_availability={"ask": False},
        require_session_context=True,
    ), runtime


def test_team_launcher_requires_release_before_database_or_provider(tmp_path, monkeypatch, capsys):
    config = tmp_path / "operators.json"
    config.write_text("{}")
    monkeypatch.setattr(
        "sys.argv",
        [
            "company",
            "--database",
            "must-not-connect",
            "--tenant",
            "team",
            "--company",
            "Atlas",
            "--static-root",
            str(tmp_path),
            "--operators-config",
            str(config),
        ],
    )
    with pytest.raises(SystemExit) as denied:
        preview.main()
    assert denied.value.code == 2
    assert "--operators-config requires --release-manifest" in capsys.readouterr().err


def test_bound_session_corrects_context_without_dispatching_as_another_person():
    downstream = Downstream()
    app = ProductBrowserSessionApp(
        downstream,
        bearer_secret=SecretStr("unique-person-a-secret"),
        origin="http://127.0.0.1:5278",
        secure_cookie=False,
        require_session_context=True,
    )
    status, headers, session = invoke(
        app,
        "POST",
        "/session",
        (
            (b"origin", b"http://127.0.0.1:5278"),
            (b"authorization", b"Bearer unique-person-a-secret"),
        ),
    )
    assert status == 201
    cookie = (b"cookie", headers["set-cookie"].split(";", 1)[0].encode())
    assert invoke(app, "GET", "/company/personal-goals", (cookie,))[0] == 401
    denied = invoke(
        app,
        "GET",
        "/company/personal-goals",
        (
            cookie,
            (b"x-fyralis-session-context", b"another-login"),
        ),
    )
    assert denied[2]["error"] == "session_changed" and not downstream.calls
    assert (
        invoke(
            app,
            "GET",
            "/company/personal-goals",
            (
                cookie,
                (b"x-fyralis-session-context", session["session_context"].encode()),
            ),
        )[0]
        == 200
    )
    assert len(downstream.calls) == 1
    assert "unique-person-a-secret" not in json.dumps(session)


def test_two_native_profiles_isolate_sources_correct_access_and_survive_restart(
    maintained, tmp_path
):
    from fyralis.app import GoalHostPolicy
    from fyralis.foundation import PrincipalId
    from fyralis.objects import ObjectKind
    from fyralis.product.session import BrowserSessionView, ProductOperatorRouter
    from tests.retrieval.conftest import commit_evidence, register_object

    seed, model, reader, goal = maintained
    people = [
        register_object(
            seed.objects, reader.tenant_id, name, "actor-" + name, kind=ObjectKind.PERSON
        )
        for name in ("Alice", "Bob")
    ]
    readers = [
        reader.model_copy(
            update={
                "principal_id": PrincipalId("team-" + str(i)),
                "compartments": frozenset({"private"}) if i == 0 else frozenset(),
            }
        )
        for i in range(2)
    ]
    policies = [
        GoalHostPolicy(
            principal=p,
            actor_object_id=person.object_id,
            company_name="Atlas",
            product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
        )
        for p, person in zip(readers, people, strict=True)
    ]
    original = commit_evidence(
        seed.evidence,
        reader.tenant_id,
        source="team-private",
        item="1",
        content="Alice's private original",
        compartments=frozenset({"private"}),
    )
    secrets = ("team-a-secret-012345678901234567", "team-b-secret-012345678901234567")

    def host(selected=policies, credentials=secrets):
        profiles = tuple(
            (SecretStr(secret), native_profile(seed.connect, policy, secret)[0])
            for policy, secret in zip(selected, credentials, strict=True)
        )
        return preview.preview_host(ProductOperatorRouter(profiles), tmp_path)

    app = host()
    sessions = [login(app, secret) for secret in secrets]
    for i, (headers, view) in enumerate(sessions):
        BrowserSessionView.model_validate_json(json.dumps(view))
        assert view["identity"]["principal_id"] == str(readers[i].principal_id)
        assert view["actor_object_id"] == str(people[i].object_id)
        assert view["context_required"] and view["operations"]["understanding"]
        assert not any(value for key, value in view["operations"].items() if key != "understanding")
        for path in (
            "/api/goals",
            f"/api/goals/{goal.goal_id}/focus",
            "/api/company/personal-goals",
        ):
            status, _, raw = http_invoke(app, method="GET", path=path, headers=headers)
            assert status == 200, raw
        assert (
            http_invoke(
                app,
                method="POST",
                path="/api/ask",
                headers=headers,
                body={"question": "Do not dispatch"},
            )[0]
            == 403
        )
    path = f"/api/evidence/{original.evidence_id}"
    first = http_invoke(app, method="GET", path=path, headers=sessions[0][0])
    assert first[0] == 200 and json.loads(first[2])["content"] == original.candidate.content
    assert http_invoke(app, method="GET", path=path, headers=sessions[1][0])[0] == 404
    # Native current access labels are perturbed only in this synthetic fixture.
    with seed.connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['withdrawn'] WHERE evidence_id=%s",
            (str(original.evidence_id),),
        )
    assert http_invoke(app, method="GET", path=path, headers=sessions[0][0])[0] == 404
    with seed.connect() as connection:
        connection.execute(
            "UPDATE evidence.items SET access_compartments=ARRAY['private'] WHERE evidence_id=%s",
            (str(original.evidence_id),),
        )
    assert http_invoke(app, method="GET", path=path, headers=sessions[0][0])[2] == first[2]
    stale = (sessions[1][0][0], *sessions[0][0][1:])
    assert http_invoke(app, method="GET", path=path, headers=stale)[0] == 401
    restarted = host()
    assert http_invoke(restarted, method="GET", path=path, headers=sessions[0][0])[0] == 401
    fresh, _ = login(restarted, secrets[0])
    assert http_invoke(restarted, method="GET", path=path, headers=fresh)[2] == first[2]
    rotated = host([policies[1]], [secrets[1]])
    assert (
        http_invoke(
            rotated,
            method="POST",
            path="/api/session",
            headers=(
                (b"origin", ORIGIN.encode()),
                (b"authorization", f"Bearer {secrets[0]}".encode()),
            ),
        )[0]
        == 401
    )
    assert login(rotated, secrets[1])[1]["actor_object_id"] == str(people[1].object_id)
    assert not model.requests


def test_profile_command_correction_persists_native_actor_without_model(clarifications, tmp_path):
    from fyralis.app import GoalHostPolicy
    from fyralis.foundation import PrincipalId
    from fyralis.product.session import ProductOperatorRouter

    seed, model, viewer, goal, _, service, command = clarifications()
    actor = service._authorizer(viewer, goal.owner_object_id).actor_object_id
    policy = GoalHostPolicy(
        principal=viewer,
        actor_object_id=actor,
        product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
        clarification_owner_object_ids=frozenset({goal.owner_object_id}),
    )
    other = policy.model_copy(
        update={
            "principal": viewer.model_copy(update={"principal_id": PrincipalId("other")}),
            "clarification_owner_object_ids": frozenset(),
        }
    )
    a, runtime = native_profile(seed.connect, policy, "person-a-command-secret-012345678901")
    b, _ = native_profile(seed.connect, other, "person-b-command-secret-012345678901")
    app = preview.preview_host(
        ProductOperatorRouter(
            (
                (SecretStr("person-a-command-secret-012345678901"), a),
                (SecretStr("person-b-command-secret-012345678901"), b),
            )
        ),
        tmp_path,
        company_writes=True,
    )
    headers, _ = login(app, "person-a-command-secret-012345678901")
    b_headers, b_view = login(app, "person-b-command-secret-012345678901")
    assert not b_view["operations"]["clarification"]
    path = f"/api/goals/{goal.goal_id}/gap/clarifications"
    body = command.model_dump(mode="json")
    calls = model.calls
    assert http_invoke(app, method="POST", path=path, headers=b_headers, body=body)[0] == 403
    bad = http_invoke(
        app, method="POST", path=path, headers=headers, body=body | {"question_id": "wrong"}
    )
    assert bad[0] == 409 and "question" in json.loads(bad[2])["message"].lower()
    good = http_invoke(app, method="POST", path=path, headers=headers, body=body)
    assert good[0] == 201, good[2]
    evidence_id = json.loads(good[2])["evidence_id"]
    assert http_invoke(app, method="POST", path=path, headers=headers, body=body)[0] == 200
    evidence = runtime.evidence.get(viewer.tenant_id, evidence_id, viewer)
    assert evidence.candidate.content == command.response_text
    assert dict(evidence.candidate.attributes)["actor_object_id"] == str(actor)
    feedback = {"command_id": "restored-b-report", "text": "An explicitly authorized human report."}
    assert (
        http_invoke(app, method="POST", path="/api/ask/feedback", headers=b_headers, body=feedback)[
            0
        ]
        == 403
    )
    # Restore the exact native reporting role in this synthetic fixture, then
    # relogin and complete it. Production team configuration still forbids writes.
    restored_policy = other.model_copy(
        update={
            "clarification_owner_object_ids": frozenset({goal.owner_object_id}),
        }
    )
    restored_profile, _ = native_profile(
        seed.connect, restored_policy, "person-b-command-secret-012345678901"
    )
    restored = preview.preview_host(restored_profile, tmp_path, company_writes=True)
    fresh, view = login(restored, "person-b-command-secret-012345678901")
    assert view["operations"]["clarification"]
    result = http_invoke(
        restored, method="POST", path="/api/ask/feedback", headers=fresh, body=feedback
    )
    assert result[0] == 201, result[2]
    assert (
        http_invoke(
            restored, method="POST", path="/api/ask/feedback", headers=fresh, body=feedback
        )[0]
        == 200
    )
    assert model.calls == calls


@pytest.mark.parametrize(
    "flags",
    [
        ["--authorize-ask"],
        ["--authorize-company"],
        ["--authorize-work"],
        ["--question-embeddings"],
        ["--max-calls", "1"],
        ["--resume-ask"],
        ["--receipts", "must-not-create"],
        ["--capability-provider-object-id", "provider"],
    ],
)
def test_release_refuses_spending_before_manifest_database_or_adapter(
    tmp_path, monkeypatch, capsys, flags
):
    monkeypatch.setattr(
        "sys.argv",
        [
            "company",
            "--database",
            "must-not-connect",
            "--tenant",
            "team",
            "--company",
            "Atlas",
            "--static-root",
            str(tmp_path),
            "--operators-config",
            str(tmp_path / "missing.json"),
            "--release-manifest",
            str(tmp_path / "missing-release.json"),
            *flags,
        ],
    )
    with pytest.raises(SystemExit):
        preview.main()
    assert "keeps models, embeddings, Work and company writes disabled" in capsys.readouterr().err
    assert not (tmp_path / "must-not-create").exists()


def test_roster_correction_retains_unique_private_profiles_and_rejects_scope_growth(tmp_path):
    from scripts.company_host_config import read_operators

    values = []
    for person in ("alice", "bob"):
        secret = tmp_path / f"{person}.token"
        secret.write_text(f"synthetic-{person}-credential-012345678901234567890")
        secret.chmod(0o600)
        values.append(
            {
                "policy": {
                    "principal": {"tenant_id": "team", "principal_id": person, "policy_version": 1},
                    "actor_object_id": person,
                    "company_name": "Atlas",
                    "product_goal_owner_object_ids": ["owner"],
                },
                "secret_file": str(secret),
            }
        )
    path = tmp_path / "operators.json"

    def read(data):
        path.write_text(json.dumps({"operators": data}))
        return read_operators(path, tenant="team", company="Atlas")

    assert len(read(values)) == 2
    readable = [
        values[0]
        | {
            "policy": values[0]["policy"]
            | {
                "next_owner_object_ids": ["owner"],
                "outcome_owner_object_ids": ["owner"],
            }
        },
        values[1],
    ]
    assert len(read(readable)) == 2
    for field, value in (
        ("decision_owner_object_ids", ["owner"]),
        ("company_name", "foreign"),
        ("actor_object_id", None),
    ):
        bad = [values[0] | {"policy": values[0]["policy"] | {field: value}}, values[1]]
        with pytest.raises(ValueError):
            read(bad)
        assert len(read(values)) == 2
    with pytest.raises(ValueError, match="unique"):
        read([values[0], values[0]])
    values[0]["secret_file"] = values[1]["secret_file"]
    with pytest.raises(ValueError, match="distinct"):
        read(values)


def test_explicit_saved_next_read_scope_does_not_enable_native_writes(maintained, tmp_path):
    from fyralis.app import GoalHostPolicy
    from fyralis.objects import ObjectKind
    from tests.retrieval.conftest import register_object

    seed, model, reader, goal = maintained
    assert seed.goal_gap_worker.run_once(reader).next_processed == 1
    actor = register_object(
        seed.objects, reader.tenant_id, "Saved reader", "saved-reader", kind=ObjectKind.PERSON
    )
    policy = GoalHostPolicy(
        principal=reader,
        actor_object_id=actor.object_id,
        product_goal_owner_object_ids=frozenset({goal.owner_object_id}),
        next_owner_object_ids=frozenset({goal.owner_object_id}),
        outcome_owner_object_ids=frozenset({goal.owner_object_id}),
    )
    profile, _ = native_profile(seed.connect, policy, "saved-reader-token-01234567890123456789")
    app = preview.preview_host(profile, tmp_path)
    headers, session = login(app, "saved-reader-token-01234567890123456789")
    calls = len(model.requests)
    code, _, body = http_invoke(
        app, method="GET", path=f"/api/goals/{goal.goal_id}/focus", headers=headers
    )
    assert code == 200, body
    assert json.loads(body)["latest_next"]["status"] == "completed"
    assert session["operations"]["understanding"]
    assert not any(value for key, value in session["operations"].items() if key != "understanding")
    assert (
        http_invoke(
            app,
            method="POST",
            path=f"/api/goals/{goal.goal_id}/next",
            headers=headers,
            body={"command_id": "must-not-run"},
        )[0]
        == 403
    )
    assert len(model.requests) == calls
