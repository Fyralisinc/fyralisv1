"""Real kubectl three-way apply against an isolated loopback API preserves UI-owned data."""

import base64
import json
import os
import subprocess
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import yaml

ROOT = Path(__file__).parents[2]


@pytest.mark.parametrize("source", ["notion", "miro-app", "miro-token"])
def test_empty_bootstrap_secret_reapply_preserves_guided_pair(tmp_path, source):
    kubectl = os.environ.get("FYRALIS_KUBECTL")
    if not kubectl:
        pytest.skip("requires pinned kubectl, no cluster is contacted")
    path = ROOT / "deploy/local/collaboration-notion-app-bootstrap/app-secret.yaml"
    target = "notion-app"
    if source != "notion":
        path = ROOT / "deploy/local/collaboration-miro-app-bootstrap/app-secrets.yaml"
        target = source
    manifest = next(
        d
        for d in yaml.safe_load_all(path.read_text())
        if d["kind"] == "Secret" and d["metadata"]["name"] == target
    )
    assert manifest["data"] == {}
    state = {"secret": None, "requests": []}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def respond(self, code, payload):
            raw = json.dumps(payload).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            path = urlsplit(self.path).path
            state["requests"].append(("GET", path))
            if path == "/api":
                self.respond(
                    200,
                    {
                        "kind": "APIVersions",
                        "apiVersion": "v1",
                        "versions": ["v1"],
                        "serverAddressByClientCIDRs": [],
                    },
                )
            elif path == "/apis":
                self.respond(200, {"kind": "APIGroupList", "apiVersion": "v1", "groups": []})
            elif path == "/api/v1":
                self.respond(
                    200,
                    {
                        "kind": "APIResourceList",
                        "apiVersion": "v1",
                        "groupVersion": "v1",
                        "resources": [
                            {
                                "name": "secrets",
                                "singularName": "secret",
                                "namespaced": True,
                                "kind": "Secret",
                                "verbs": ["get", "create", "patch"],
                            }
                        ],
                    },
                )
            elif path.endswith("/secrets/" + target):
                if state["secret"] is None:
                    self.respond(
                        404,
                        {
                            "kind": "Status",
                            "apiVersion": "v1",
                            "status": "Failure",
                            "reason": "NotFound",
                            "code": 404,
                        },
                    )
                else:
                    self.respond(200, state["secret"])
            else:
                self.respond(
                    404, {"kind": "Status", "apiVersion": "v1", "reason": "NotFound", "code": 404}
                )

        def do_POST(self):
            state["requests"].append(("POST", urlsplit(self.path).path))
            value = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            value["metadata"]["resourceVersion"] = "1"
            state["secret"] = value
            self.respond(201, value)

        def do_PATCH(self):
            state["requests"].append(("PATCH", urlsplit(self.path).path))
            patch = json.loads(self.rfile.read(int(self.headers["Content-Length"])))

            def merge(target, changes):
                for key, value in changes.items():
                    if value is None:
                        target.pop(key, None)
                    elif isinstance(value, dict):
                        merge(target.setdefault(key, {}), value)
                    else:
                        target[key] = value

            merge(state["secret"], patch)
            self.respond(200, state["secret"])

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    config = tmp_path / "no-cluster-config"
    config.write_text('{"apiVersion":"v1","kind":"Config","clusters":[],"contexts":[],"users":[]}')
    path = tmp_path / "empty-app.json"
    path.write_text(json.dumps(manifest))
    command = [
        kubectl,
        "--kubeconfig",
        str(config),
        "--server",
        f"http://127.0.0.1:{server.server_port}",
        "apply",
        "--validate=false",
        "--openapi-patch=false",
        "-f",
        str(path),
    ]
    try:
        subprocess.run(command, check=True, capture_output=True, text=True)
        assert state["secret"]["data"] == {}
        value = base64.b64encode(b"synthetic-ui-owned-atomic-app-pair").decode()
        state["secret"]["data"]["credential"] = value
        subprocess.run(command, check=True, capture_output=True, text=True)
        assert state["secret"]["data"] == {"credential": value}
        assert sum(method == "POST" for method, _ in state["requests"]) == 1
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)
