"""Public-origin startup through the existing native company/session boundaries."""

import json

import pytest

from scripts import serve_company_preview as preview
from tests.goals.test_goal_next_maintenance import maintained as maintained
from tests.product.test_browser_product_e2e import invoke

ORIGIN = "https://alpen.fyralis.xyz"
SECRET = "hosted-preview-qualification-secret-0123456789"


def test_https_launcher_corrects_origin_and_reads_native_goal_without_opening_writes(
    maintained, tmp_path, monkeypatch, capsys
):
    runtime, model, reader, goal = maintained
    with runtime.connect() as connection:
        database = connection.info.dbname
    token = tmp_path / "operator.token"
    token.write_text(SECRET)
    (tmp_path / "index.html").write_text("<html>hosted core</html>")
    arguments = [
        "company", "--database", database, "--tenant", str(reader.tenant_id),
        "--principal", str(reader.principal_id), "--company", "Synthetic pilot",
        "--static-root", str(tmp_path), "--token-file", str(token), "--origin", ORIGIN,
    ]
    monkeypatch.setattr("sys.argv", [*arguments, "--direct-local-access"])
    with pytest.raises(SystemExit) as rejected:
        preview.main()
    assert rejected.value.code == 2
    assert "remove --direct-local-access" in capsys.readouterr().err
    monkeypatch.setattr("sys.argv", arguments)
    served = []
    def serve(app, **settings):
        assert settings["host"] == "127.0.0.1" and not settings["proxy_headers"]
        served.append(app)
        # A wrong origin gets feedback; explicitly correcting it completes login.
        headers = ((b"authorization", f"Bearer {SECRET}".encode()),)
        status, _, body = invoke(app, method="POST", path="/api/session", headers=(
            *headers, (b"origin", b"http://127.0.0.1:5174"),
        ))
        assert status == 403 and json.loads(body)["error"] == "origin_denied"
        status, response, body = invoke(app, method="POST", path="/api/session", headers=(
            *headers, (b"origin", ORIGIN.encode()),
        ))
        assert status == 201
        assert "; Secure" in response["set-cookie"] and "; HttpOnly" in response["set-cookie"]
        assert "SameSite=Strict" in response["set-cookie"]
        session = json.loads(body)
        assert not session["operations"]["company_write"]
        cookie = (b"cookie", response["set-cookie"].split(";", 1)[0].encode())
        status, _, body = invoke(app, method="GET", path="/api/goals", headers=(cookie,))
        assert status == 200 and str(goal.goal_id) in body.decode()
        status, _, body = invoke(app, method="POST", path="/api/goals", headers=(cookie,))
        assert status == 403 and json.loads(body)["error"] == "read_only_preview"
        assert invoke(app, method="DELETE", path="/api/session", headers=(cookie,))[0] == 403
        assert invoke(app, method="DELETE", path="/api/session", headers=(
            cookie, (b"origin", ORIGIN.encode()),
            (b"x-fyralis-csrf", session["csrf_token"].encode()),
        ))[0] == 200
        assert invoke(app, method="GET", path="/api/goals", headers=(cookie,))[0] == 401
    monkeypatch.setattr(preview.uvicorn, "run", serve)
    preview.main()
    assert len(served) == 1 and not model.requests
