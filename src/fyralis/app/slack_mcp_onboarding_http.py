from __future__ import annotations

import asyncio
import html
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from fyralis.app.slack_mcp_onboarding import (
    SlackMcpOnboardingError,
    SlackMcpOnboardingService,
    SlackMcpOnboardingSnapshotV1,
)


@dataclass
class SlackMcpDemoHttpResponse:
    status: int
    body: bytes
    headers: dict[str, str] = field(default_factory=dict)


class SlackMcpOnboardingHttpApp:
    def __init__(self, service: SlackMcpOnboardingService) -> None:
        self._service = service

    def handle(self, method: str, target: str) -> SlackMcpDemoHttpResponse:
        parsed = urlsplit(target)
        if method == "GET" and parsed.path == "/healthz":
            return self._response(200, b"ok\n", "text/plain; charset=utf-8")
        if method == "GET" and parsed.path == "/":
            return self._response(200, self._page(), "text/html; charset=utf-8")
        if method == "GET" and parsed.path == "/oauth/slack/start":
            try:
                return self._continue_to_slack(self._service.begin())
            except SlackMcpOnboardingError:
                self._service.fail("OAuth metadata discovery failed")
                return self._redirect("/")
        if method == "GET" and parsed.path == "/oauth/slack/callback":
            return self._complete_callback(parsed.query)
        return self._response(404, b"not found\n", "text/plain; charset=utf-8")

    def _complete_callback(self, raw_query: str) -> SlackMcpDemoHttpResponse:
        query = parse_qs(raw_query)
        try:
            state = _single(query, "state")
            denial = _single(query, "error", required=False)
            if denial is not None:
                raise SlackMcpOnboardingError("Slack authorization was denied")
            code = _single(query, "code")
            if state is None or code is None:
                raise ValueError("OAuth callback is incomplete")
            asyncio.run(self._service.complete(state=state, code=code))
        except SlackMcpOnboardingError as error:
            self._service.fail(str(error))
        except ValueError:
            self._service.fail("Slack returned an invalid OAuth callback")
        return self._redirect("/")

    def _page(self) -> bytes:
        snapshot = self._service.snapshot()
        status = _status_card(snapshot)
        return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Fyralis · Connect Slack</title>
  <style>
    :root {{ color-scheme: light; --ink:#17211b; --muted:#68736d; --line:#dce4df;
      --surface:#fff; --canvas:#f3f7f4; --brand:#176b47; --brand-dark:#105137; }}
    * {{ box-sizing:border-box; }}
    body {{ margin:0; min-height:100vh; color:var(--ink); background:
      radial-gradient(circle at 15% 10%, #dff3e8 0, transparent 34%), var(--canvas);
      font:15px/1.5 Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont,
        "Segoe UI"; }}
    .shell {{ width:min(960px, calc(100% - 32px)); margin:0 auto; padding:28px 0 56px; }}
    header {{ display:flex; align-items:center; gap:10px; margin-bottom:44px; font-weight:750; }}
    .fyralis {{ width:30px; height:30px; display:grid; place-items:center; border-radius:9px;
      background:var(--brand); color:white; letter-spacing:-1px; }}
    main {{ display:grid; grid-template-columns:1.15fr .85fr; gap:24px; align-items:start; }}
    .hero {{ padding:28px 10px 20px 0; }}
    .eyebrow {{ color:var(--brand); font-size:12px; font-weight:800; letter-spacing:.11em;
      text-transform:uppercase; }}
    h1 {{ margin:12px 0 14px; max-width:620px; font-size:clamp(34px, 5vw, 58px);
      line-height:1.04; letter-spacing:-.045em; }}
    .lede {{ max-width:590px; color:var(--muted); font-size:17px; }}
    .flow {{ margin-top:30px; display:grid; gap:0; }}
    .step {{ position:relative; display:grid; grid-template-columns:34px 1fr; gap:13px;
      min-height:62px; }}
    .step:not(:last-child)::after {{ content:""; position:absolute; left:16px; top:34px;
      bottom:0; width:2px; background:#c8d8cf; }}
    .number {{ width:34px; height:34px; border:1px solid #b9cec1; border-radius:50%;
      display:grid; place-items:center; background:#edf6f0; color:var(--brand); font-weight:800; }}
    .step strong {{ display:block; margin-top:5px; }} .step span {{ color:var(--muted); }}
    .card {{ background:var(--surface); border:1px solid var(--line); border-radius:20px;
      padding:26px; box-shadow:0 18px 48px rgba(28,61,43,.08); }}
    .source {{ display:flex; align-items:center; gap:13px; padding-bottom:20px;
      border-bottom:1px solid var(--line); }}
    .slack {{ width:44px; height:44px; display:grid; place-items:center; border-radius:12px;
      background:#4a154b; color:white; font-size:22px; font-weight:850; }}
    .source h2 {{ margin:0; font-size:19px; }} .source p {{ margin:2px 0 0; color:var(--muted); }}
    .scope {{ margin:20px 0; padding:15px; border-radius:12px; background:#f6f8f7; }}
    .scope strong {{ display:block; margin-bottom:8px; }}
    .scope div {{ margin:5px 0; color:#47534c; }} .check {{ color:var(--brand); font-weight:900; }}
    .button {{ display:block; width:100%; border:0; border-radius:11px; padding:13px 16px;
      background:var(--brand); color:white; text-decoration:none; text-align:center;
      font-weight:800; }}
    .button:hover {{ background:var(--brand-dark); }}
    .fine {{ margin:14px 0 0; color:var(--muted); font-size:12px; text-align:center; }}
    .status {{ margin-top:20px; padding-top:20px; border-top:1px solid var(--line); }}
    .pill {{ display:inline-flex; align-items:center; gap:7px; padding:5px 9px; border-radius:999px;
      background:#e9f6ee; color:#12643e; font-size:12px; font-weight:800; }}
    .pill.failed {{ background:#fff0ef; color:#9b2c24; }}
    dl {{ display:grid; grid-template-columns:1fr auto; gap:9px 14px; margin:16px 0 0; }}
    dt {{ color:var(--muted); }}
    dd {{ margin:0; max-width:210px; text-align:right; overflow-wrap:anywhere; }}
    code {{ font:12px ui-monospace, SFMono-Regular, Menlo, monospace; }}
    @media (max-width:760px) {{ main {{ grid-template-columns:1fr; }} .hero {{ padding-top:0; }}
      header {{ margin-bottom:25px; }} }}
  </style>
</head>
<body><div class="shell">
  <header><div class="fyralis">F</div><span>Fyralis</span><span style="color:#91a099">/</span>
    <span style="color:#68736d;font-weight:600">Data sources</span></header>
  <main>
    <section class="hero">
      <div class="eyebrow">MCP-powered ingestion</div>
      <h1>Bring Slack context into Fyralis.</h1>
      <p class="lede">Connect once. Fyralis discovers Slack's OAuth configuration, asks for only
        public and private channel access, then validates the live MCP tool catalog before any
        ingestion worker runs.</p>
      <div class="flow">
        <div class="step"><div class="number">1</div><div><strong>Discover OAuth</strong>
          <span>Read Slack's protected-resource and authorization-server metadata.</span>
        </div></div>
        <div class="step"><div class="number">2</div><div><strong>Approve in Slack</strong>
          <span>Select a workspace and review the exact channel permissions.</span></div></div>
        <div class="step"><div class="number">3</div><div>
          <strong>Validate the MCP connection</strong>
          <span>Vault the user token, inventory channels and pin the discovered tool catalog.</span>
        </div></div>
      </div>
    </section>
    <aside class="card">
      <div class="source"><div class="slack">S</div><div><h2>Slack</h2>
        <p>Public and private channels</p></div></div>
      <div class="scope"><strong>Fyralis will be able to</strong>
        <div><span class="check">✓</span> List visible public and private channels</div>
        <div><span class="check">✓</span> Read channel history and threads</div>
        <div><span class="check">✓</span> Include newly visible channels on later inventory</div>
        <div><span class="check">✓</span> Exclude direct and group messages</div>
      </div>
      {status}
    </aside>
  </main>
</div></body></html>""".encode()

    @staticmethod
    def _redirect(location: str) -> SlackMcpDemoHttpResponse:
        return SlackMcpDemoHttpResponse(303, b"", {"Location": location})

    @staticmethod
    def _continue_to_slack(location: str) -> SlackMcpDemoHttpResponse:
        safe_location = html.escape(location, quote=True)
        body = f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta http-equiv="refresh" content="0; url={safe_location}">
  <title>Continue to Slack</title>
</head>
<body>
  <main>
    <h1>Continue to Slack</h1>
    <p>Fyralis is ready to request channel access.</p>
    <p><a href="{safe_location}">Continue to Slack</a></p>
  </main>
</body>
</html>""".encode()
        return SlackMcpDemoHttpResponse(200, body, {"Content-Type": "text/html; charset=utf-8"})

    @staticmethod
    def _response(status: int, body: bytes, content_type: str) -> SlackMcpDemoHttpResponse:
        return SlackMcpDemoHttpResponse(status, body, {"Content-Type": content_type})


def build_slack_mcp_onboarding_server(
    app: SlackMcpOnboardingHttpApp,
    *,
    host: str,
    port: int,
) -> ThreadingHTTPServer:
    if host != "127.0.0.1":
        raise ValueError("throwaway Slack MCP onboarding must bind to IPv4 loopback")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self._send(app.handle("GET", self.path))

        def _send(self, response: SlackMcpDemoHttpResponse) -> None:
            self.send_response(response.status)
            for name, value in response.headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(response.body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'"
            )
            self.end_headers()
            self.wfile.write(response.body)

        def log_message(self, format: str, *args: object) -> None:
            del format, args

    return ThreadingHTTPServer((host, port), Handler)


def _status_card(snapshot: SlackMcpOnboardingSnapshotV1) -> str:
    if snapshot.phase == "disconnected":
        return (
            '<a class="button" href="/oauth/slack/start">Connect Slack</a>'
            '<p class="fine">You will continue to Slack to approve access.</p>'
        )
    if snapshot.phase == "authorizing":
        return '<div class="status"><span class="pill">Waiting for Slack approval</span></div>'
    if snapshot.phase == "failed":
        return (
            '<div class="status"><span class="pill failed">Connection failed</span>'
            f"<p>{html.escape(snapshot.failure or 'Slack onboarding failed safely')}</p>"
            '<a class="button" href="/oauth/slack/start">Try again</a></div>'
        )
    workspace = html.escape(snapshot.workspace_name or snapshot.workspace_id or "")
    catalog = html.escape((snapshot.mcp_catalog_digest or "")[:12])
    return f"""<div class="status">
      <span class="pill">● Connected</span>
      <dl>
        <dt>Workspace</dt><dd>{workspace}</dd>
        <dt>Channels</dt>
          <dd>{snapshot.channel_count} ({snapshot.private_channel_count} private)</dd>
        <dt>MCP server</dt><dd>{html.escape(snapshot.mcp_server_name or "")}
          {html.escape(snapshot.mcp_server_version or "")}</dd>
        <dt>Tools discovered</dt><dd>{snapshot.discovered_tool_count}</dd>
        <dt>Catalog</dt><dd><code>{catalog}…</code></dd>
        <dt>Credential</dt><dd><code>tenant vault</code></dd>
        <dt>Worker handoff</dt>
          <dd><code>{html.escape(snapshot.handoff_configuration_path or "")}</code></dd>
      </dl>
      <p class="fine">OAuth is complete. The token-free worker configuration is ready.</p>
    </div>"""


def _single(values: dict[str, list[str]], name: str, *, required: bool = True) -> str | None:
    candidates = values.get(name)
    if candidates is None:
        if required:
            raise ValueError(f"{name} is required")
        return None
    if len(candidates) != 1 or not candidates[0]:
        raise ValueError(f"{name} must appear exactly once")
    return candidates[0]
