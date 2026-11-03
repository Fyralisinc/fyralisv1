"""Qualify the actual pilot composition/startup/clean shutdown without provider contact."""

import json

import pytest

from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
)
from scripts import serve_capability_pilot as pilot
from scripts.serve_company_preview import AskCalls
from tests.capabilities.test_operations_http import invoke
from tests.capabilities.test_operations_service import operations_env as operations_env


@pytest.mark.parametrize("public_origin", [None, "https://alpen.fyralis.xyz"])
def test_pilot_composes_named_sessions_and_releases_its_budget_lease_on_shutdown(
    operations_env, tmp_path, monkeypatch, public_origin
):
    e = operations_env
    secret = tmp_path / "operator-secret"
    secret.write_text("qualification-planner-012345678901234567890123456789")
    config = tmp_path / "pilot.json"
    with e.connection_factory() as c:
        database = c.execute("SELECT current_database()").fetchone()[0]
    config.write_text(
        json.dumps(
            {
                "database": database,
                "company": "CementCo qualification",
                "provider_object_id": str(e.owner.object_id),
                "learning_principal": e.origin.model_dump(mode="json"),
                "operators": [
                    {
                        "principal": e.planner.model_dump(mode="json"),
                        "actor_object_id": str(e.actors["Maya"].object_id),
                        "roles": ["plan"],
                        "resource_object_ids": [str(e.bay.object_id)],
                        "secret_file": str(secret),
                    }
                ],
            }
        )
    )
    receipt = tmp_path / "calls"
    monkeypatch.setattr(
        "sys.argv",
        [
            "serve_capability_pilot.py",
            "--config",
            str(config),
            "--static-root",
            str(tmp_path),
            "--receipts",
            str(receipt),
            "--max-calls",
            "1",
            "--hostname",
            "localhost",
        ] + (["--origin", public_origin] if public_origin is not None else []),
    )
    served = []
    composed = []
    compose = pilot.compose_runtime

    def capture_runtime(*args, **kwargs):
        runtime = compose(*args, **kwargs)
        composed.append(runtime)
        return runtime

    monkeypatch.setattr(pilot, "compose_runtime", capture_runtime)
    monkeypatch.setattr(pilot.uvicorn, "run", lambda app, **kw: served.append(app))
    pilot.main()
    assert len(served) == 1
    assert composed[0].config.prompt_version == INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION
    assert composed[0].config.protocol_version == INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION
    origin = public_origin or "http://localhost:5176"
    status, headers, _ = invoke(
        served[0],
        "/api/session",
        method="POST",
        headers=(
            (b"origin", origin.encode()),
            (b"authorization", b"Bearer " + secret.read_bytes()),
        ),
    )
    assert status == 201
    assert (b"; Secure" in headers[b"set-cookie"]) == (public_origin is not None)
    cookie = (b"cookie", headers[b"set-cookie"].split(b";", 1)[0])
    path = f"/api/capability-requests?provider_object_id={e.owner.object_id}"
    assert invoke(served[0], path, headers=(cookie,))[0] == 200
    assert json.loads((receipt / "host.json").read_text())["origin"] == origin
    assert json.loads((receipt / "usage.json").read_text())["physical_calls"] == 0
    # The native provider owns no persistent close lifecycle. The allowance owner must release
    # its exclusive lock so an exact, budget-preserving restart can acquire it.
    reopened = AskCalls(receipt, calls=1, resume=True)
    reopened.close()
