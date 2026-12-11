"""Run the portable installed API and assets together, with deterministic fixture semantics."""

import contextlib
import http.cookiejar
import json
import secrets
import socket
import threading
import time
from urllib.error import HTTPError
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener

import uvicorn
from pydantic import SecretStr

from fyralis.product import ProductGoalBrowserHttpApp
from fyralis.product.session import ProductOperatorRouter
from scripts.serve_company_preview import preview_host


class Host:
    def __init__(self, directory, release, root, *, roles=("operator", "reviewer")):
        self.directory = directory
        self.release = release
        self.root = root
        self.server = None
        self.credentials = {}
        for role in roles:
            path = directory / (role + ".token")
            with path.open("x") as file:
                path.chmod(0o600)
                file.write(secrets.token_urlsafe(36))
            self.credentials[role] = path
        self.reserve(0)

    def reserve(self, port):
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", port))
        self.port = self.sock.getsockname()[1]
        self.origin = f"http://127.0.0.1:{self.port}"

    def start(self, roles, *, ask_roles=("operator",), invoice_access=None, analytics_access=None):
        invoice_access = invoice_access or {}
        analytics_access = analytics_access or {}
        profiles = []
        for name, policy, runtime in roles:
            secret = SecretStr(self.credentials[name].read_text().strip())
            app = ProductGoalBrowserHttpApp(
                runtime,
                bearer_secret=secret,
                policy=policy,
                origin=self.origin,
                operation_availability={"ask": name in ask_roles},
                secure_cookie=False,
                require_session_context=True,
                release_id=self.release.release_id,
                **({"invoice_access": invoice_access[name]} if name in invoice_access else {}),
                **(
                    {"analytics_access": analytics_access[name]} if name in analytics_access else {}
                ),
            )
            profiles.append((secret, app))
        package = preview_host(
            ProductOperatorRouter(tuple(profiles)),
            self.root / "plugins/web/client/dist",
            work_writes=True,
            release_manifest=self.root / "release.json",
            **({"invoice_writes": True} if invoice_access else {}),
            **({"analytics_writes": True} if analytics_access else {}),
        )
        self.server = uvicorn.Server(
            uvicorn.Config(
                package,
                host="127.0.0.1",
                port=self.port,
                lifespan="on",
                access_log=False,
                log_level="warning",
                proxy_headers=False,
                server_header=False,
            )
        )
        self.thread = threading.Thread(target=self.server.run, kwargs={"sockets": [self.sock]})
        self.thread.start()
        for _ in range(300):
            if self.server.started:
                return
            if not self.thread.is_alive():
                raise RuntimeError("Packaged ASGI host exited at startup")
            time.sleep(0.02)
        raise TimeoutError("Packaged ASGI host failed to bind")

    def stop(self):
        if self.server:
            self.server.should_exit = True
            self.thread.join(15)
            if self.thread.is_alive():
                raise RuntimeError("Local pilot host shutdown did not complete")
            self.server = None
        with contextlib.suppress(OSError):
            self.sock.close()


class Session:
    def __init__(self, host, role):
        self.host = host
        self.role = role
        self.client = build_opener(
            ProxyHandler({}), HTTPCookieProcessor(http.cookiejar.CookieJar())
        )
        self.headers = {"Origin": host.origin}
        self.headers["Authorization"] = "Bearer " + host.credentials[role].read_text()
        body = self.request("POST", "/api/session", status=201)
        del self.headers["Authorization"]
        assert body["release_id"] == host.release.release_id, body
        self.headers.update(
            {
                "X-Fyralis-CSRF": body["csrf_token"],
                "X-Fyralis-Session-Context": body["session_context"],
            }
        )
        self.identity = body["identity"]

    def request(self, method, path, payload=None, *, status=200, raw_response=False):
        req = Request(
            self.host.origin + path,
            method=method,
            headers={**self.headers, "Content-Type": "application/json"},
            data=json.dumps(payload or {}).encode() if method == "POST" else None,
        )
        try:
            response = self.client.open(req, timeout=35)
        except HTTPError as err:
            response = err
        with response:
            raw = response.read()
            body = raw if raw_response else json.loads(raw) if raw else None
            if isinstance(status, int):
                status = (status,)
            assert response.status in status, (method, path, response.status, body)
            return body
