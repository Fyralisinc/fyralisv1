# ruff: noqa: E501
from __future__ import annotations

import asyncio
import html
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from fyralis.app.jira_mcp_onboarding import (
    JiraMcpOnboardingError,
    JiraMcpOnboardingService,
    JiraMcpOnboardingSnapshotV1,
)


@dataclass
class JiraMcpHttpResponse:
    status: int
    body: bytes
    headers: dict[str, str] = field(default_factory=dict)


class JiraMcpOnboardingHttpApp:
    def __init__(self, service: JiraMcpOnboardingService) -> None:
        self._service = service

    def handle(self, method: str, target: str, body: bytes = b"") -> JiraMcpHttpResponse:
        parsed = urlsplit(target)
        if method == "GET" and parsed.path == "/healthz":
            return self._response(200, b"ok\n", "text/plain; charset=utf-8")
        if method == "GET" and parsed.path == "/api/status":
            return self._response(
                200,
                self._service.snapshot().model_dump_json().encode(),
                "application/json",
            )
        if method == "GET" and parsed.path == "/":
            return self._response(200, self._page(), "text/html; charset=utf-8")
        if method == "GET" and parsed.path == "/oauth/atlassian/start":
            try:
                return self._redirect(self._service.begin())
            except JiraMcpOnboardingError as error:
                self._service.fail(str(error))
                return self._redirect("/")
        if method == "GET" and parsed.path == "/oauth/atlassian/callback":
            return self._callback(parsed.query)
        if method == "POST" and parsed.path == "/setup/site":
            return self._select_site(body)
        if method == "POST" and parsed.path == "/setup/activate":
            return self._activate(body)
        return self._response(404, b"not found\n", "text/plain; charset=utf-8")

    def _callback(self, raw_query: str) -> JiraMcpHttpResponse:
        query = parse_qs(raw_query)
        try:
            state = _single(query, "state")
            denial = _single(query, "error", required=False)
            if denial is not None:
                raise JiraMcpOnboardingError("Atlassian authorization was denied")
            code = _single(query, "code")
            if state is None or code is None:
                raise JiraMcpOnboardingError("Atlassian OAuth callback is incomplete")
            asyncio.run(self._service.complete(state=state, code=code))
        except (JiraMcpOnboardingError, ValueError) as error:
            message = str(error)
            if not (
                message == "OAuth state is invalid or already used"
                and self._service.snapshot().phase != "authorizing"
            ):
                self._service.fail(message)
        return self._redirect("/")

    def _select_site(self, body: bytes) -> JiraMcpHttpResponse:
        try:
            form = _form(body)
            asyncio.run(
                self._service.select_site(
                    cloud_id=_form_one(form, "cloud_id"),
                    csrf_token=_form_one(form, "csrf_token"),
                )
            )
        except (JiraMcpOnboardingError, ValueError) as error:
            self._service.fail(str(error))
        return self._redirect("/")

    def _activate(self, body: bytes) -> JiraMcpHttpResponse:
        try:
            form = _form(body)
            mode = _form_one(form, "project_mode")
            if mode not in {"selected", "all_visible"}:
                raise JiraMcpOnboardingError("Jira Project selection mode is invalid")
            modules = tuple(sorted(set(form.get("modules", []))))
            self._service.activate(
                cloud_id=_form_one(form, "cloud_id"),
                project_mode=mode,  # type: ignore[arg-type]
                project_ids=tuple(sorted(set(form.get("project_ids", [])))),
                modules=modules,
                audience_confirmed=form.get("audience_confirmed") == ["yes"],
                csrf_token=_form_one(form, "csrf_token"),
            )
        except (JiraMcpOnboardingError, ValueError) as error:
            self._service.fail(str(error))
        return self._redirect("/")

    def _page(self) -> bytes:
        snapshot = self._service.snapshot()
        if snapshot.phase == "selecting_scope":
            content = _setup(snapshot, self._service.csrf_token)
        elif snapshot.phase in {"queued", "syncing", "connected"} or (
            snapshot.phase == "degraded" and snapshot.connection_id is not None
        ):
            content = _progress(snapshot)
        elif snapshot.phase == "authorizing":
            content = _authorizing(snapshot)
        else:
            content = _disconnected(snapshot)
        refresh = (
            '<meta http-equiv="refresh" content="2">'
            if snapshot.phase in {"queued", "syncing"}
            else ""
        )
        return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">{refresh}
<title>Fyralis · Jira ingestion</title><style>{_CSS}</style></head>
<body><div class="layout">
  <aside class="sidebar">
    <div class="brand"><span>F</span> Fyralis</div>
    <nav><a>Overview</a><a class="active">Data sources</a><a>Observations</a><a>Settings</a></nav>
    <div class="tenant"><span>Tenant</span><strong>{html.escape(snapshot.tenant_display_name)}</strong>
      <small>{html.escape(snapshot.tenant_admin_display_name)} · Admin</small></div>
  </aside>
  <main><header><div><p class="crumb">Settings / Data sources / Jira</p>
    <h1>Jira ingestion</h1></div><span class="environment">LOCAL QUALIFICATION</span></header>
    {content}
  </main>
</div></body></html>""".encode()

    @staticmethod
    def _redirect(location: str) -> JiraMcpHttpResponse:
        return JiraMcpHttpResponse(303, b"", {"Location": location})

    @staticmethod
    def _response(status: int, body: bytes, content_type: str) -> JiraMcpHttpResponse:
        return JiraMcpHttpResponse(status, body, {"Content-Type": content_type})


def build_jira_mcp_onboarding_server(
    app: JiraMcpOnboardingHttpApp,
    *,
    host: str,
    port: int,
) -> ThreadingHTTPServer:
    if host != "127.0.0.1":
        raise ValueError("Jira MCP onboarding must bind to IPv4 loopback")

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            self._send(app.handle("GET", self.path))

        def do_POST(self) -> None:
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                self.send_error(400)
                return
            if length < 0 or length > 1_048_576:
                self.send_error(413)
                return
            self._send(app.handle("POST", self.path, self.rfile.read(length)))

        def _send(self, response: JiraMcpHttpResponse) -> None:
            self.send_response(response.status)
            for name, value in response.headers.items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(response.body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'none'; style-src 'unsafe-inline'; form-action 'self' https://auth.atlassian.com",
            )
            self.end_headers()
            self.wfile.write(response.body)

        def log_message(self, format: str, *args: object) -> None:
            del format, args

    return ThreadingHTTPServer((host, port), Handler)


def _disconnected(snapshot: JiraMcpOnboardingSnapshotV1) -> str:
    error = (
        f'<div class="alert"><strong>Connection needs attention</strong><p>{html.escape(snapshot.failure)}</p></div>'
        if snapshot.failure
        else ""
    )
    return f"""{error}<section class="hero panel">
      <div class="jira-logo">J</div><div class="hero-copy"><span class="eyebrow">ATLASSIAN MCP</span>
      <h2>Connect Jira to your tenant</h2>
      <p>Authorize once, select any number of visible Projects, choose the data Fyralis may read,
      and start ingestion immediately. No API token, Jira URL, Project ID or JQL is required.</p>
      <div class="steps"><span><b>1</b> Authorize</span><i></i><span><b>2</b> Select Projects</span>
      <i></i><span><b>3</b> Watch observations land</span></div></div>
      <a class="primary" href="/oauth/atlassian/start">Connect Jira <span>↗</span></a>
    </section>
    <section class="trust-grid">
      <div class="mini"><b>Read-only authority</b><p>Only Jira read and deterministic search tools.</p></div>
      <div class="mini"><b>Tenant controlled</b><p>Projects and data categories are selected after OAuth.</p></div>
      <div class="mini"><b>Raw lineage</b><p>Every MCP exchange is custodied before observation.</p></div>
    </section>"""


def _authorizing(snapshot: JiraMcpOnboardingSnapshotV1) -> str:
    return f"""<section class="panel waiting"><div class="spinner"></div>
      <span class="eyebrow">WAITING FOR ATLASSIAN</span><h2>Complete authorization</h2>
      <p>Sign in to Atlassian and approve Jira read access. This page contains no credentials.</p>
      <a class="secondary" href="/oauth/atlassian/start">Restart authorization</a>
      <small>Tenant: {html.escape(str(snapshot.tenant_id))}</small></section>"""


def _setup(snapshot: JiraMcpOnboardingSnapshotV1, csrf_token: str) -> str:
    principal = snapshot.principal
    assert principal is not None and snapshot.selected_cloud_id is not None
    sites = "".join(
        f'<option value="{html.escape(site.cloud_id)}"'
        f"{' selected' if site.cloud_id == snapshot.selected_cloud_id else ''}>"
        f"{html.escape(site.display_name)} · {html.escape(site.url)}</option>"
        for site in snapshot.sites
    )
    projects = "".join(
        f'<label class="project"><input type="checkbox" name="project_ids" '
        f'value="{html.escape(project.project_id)}" checked><span class="project-key">'
        f"{html.escape(project.project_key)}</span><span><b>{html.escape(project.display_name)}</b>"
        f"<small>{html.escape(project.project_type)} · ID {html.escape(project.project_id)}</small>"
        f"</span></label>"
        for project in snapshot.projects
    )
    modules = "".join(
        f'<label class="module"><input type="checkbox" '
        f'{"" if name == "issues" else "name=modules "}value="{name}" checked'
        f"{' disabled' if name == 'issues' else ''}><span><b>{title}</b><small>{copy}</small>"
        f"</span></label>"
        for name, title, copy in (
            (
                "issues",
                "Issues and fields",
                "Descriptions, types, statuses, links and custom fields",
            ),
            ("comments", "Comments", "Each visible comment as an attributed observation"),
            ("changelogs", "Change history", "Oldest-first field-change events"),
        )
    )
    return f"""<section class="setup-head"><span class="pill ok">OAuth connected</span>
      <h2>Choose what this tenant may ingest</h2><p>Connected as <b>{html.escape(principal.display_name)}</b>.
      One connection can ingest multiple Projects at once.</p></section>
    <div class="setup-grid"><form class="panel form" method="post" action="/setup/activate">
      <input type="hidden" name="csrf_token" value="{html.escape(csrf_token)}">
      <input type="hidden" name="cloud_id" value="{html.escape(snapshot.selected_cloud_id)}">
      <input type="hidden" name="modules" value="issues">
      <div class="section-title"><span>1</span><div><h3>Jira site</h3><p>One site per source connection</p></div></div>
      <select aria-label="Jira site" disabled>{sites}</select>
      <div class="section-title"><span>2</span><div><h3>Projects</h3><p>{len(snapshot.projects)} visible to this account</p></div></div>
      <div class="segmented"><label><input type="radio" name="project_mode" value="selected" checked>
        Selected Projects</label><label><input type="radio" name="project_mode" value="all_visible">
        All visible + future</label></div>
      <div class="project-list">{projects}</div>
      <div class="section-title"><span>3</span><div><h3>Data categories</h3><p>Core read-side Jira data</p></div></div>
      <div class="module-list">{modules}</div>
      <label class="confirmation"><input type="checkbox" name="audience_confirmed" value="yes">
        <span>I confirm that content visible to this Atlassian account from the selected Projects
        will be ingested for <b>{html.escape(snapshot.tenant_display_name)}</b> and governed by
        Fyralis tenant access.</span></label>
      <button class="primary wide" type="submit">Connect and start ingestion →</button>
    </form><aside class="panel summary"><span class="eyebrow">CONNECTION SUMMARY</span>
      <dl><dt>Tenant</dt><dd>{html.escape(snapshot.tenant_display_name)}</dd>
      <dt>Account</dt><dd>{html.escape(principal.display_name)}</dd>
      <dt>Visible Projects</dt><dd>{len(snapshot.projects)}</dd>
      <dt>Authentication</dt><dd>OAuth 2.1 + PKCE</dd><dt>Transport</dt><dd>Atlassian MCP v2</dd></dl>
      <div class="secure"><b>What you do not provide</b><p>No API token, service account,
      Jira URL, Project IDs, JQL, MCP URL or webhook secret.</p></div></aside></div>"""


def _progress(snapshot: JiraMcpOnboardingSnapshotV1) -> str:
    state = {
        "queued": "Queued",
        "syncing": "Syncing",
        "connected": "Connected",
        "degraded": "Needs attention",
    }.get(snapshot.phase, snapshot.phase)
    pill = "warn" if snapshot.phase == "degraded" else "ok"
    selected = [
        project
        for project in snapshot.projects
        if project.project_id in snapshot.selected_project_ids
    ]
    recent = (
        "".join(
            f'<tr><td><span class="event {html.escape(item.stage)}"></span>'
            f"{html.escape(item.stage.replace('_', ' ').title())}</td>"
            f"<td>{html.escape(item.resource_kind.replace('_', ' '))}</td>"
            f"<td><code>{html.escape(item.display_key or item.source_id)}</code></td>"
            f"<td>{html.escape(item.observed_at.strftime('%H:%M:%S'))}</td></tr>"
            for item in snapshot.recent[:12]
        )
        or '<tr><td colspan="4" class="empty">Waiting for the first MCP observation…</td></tr>'
    )
    error = (
        f'<div class="alert"><p>{html.escape(snapshot.failure or "")}</p></div>'
        if snapshot.failure
        else ""
    )
    return f"""{error}<section class="connection-head panel"><div><span class="pill {pill}">● {state}</span>
      <h2>{html.escape(snapshot.sites[0].display_name if snapshot.sites else "Jira")}</h2>
      <p>{len(selected)} Projects · {len(snapshot.enabled_modules)} data categories · MCP OAuth</p></div>
      <div class="head-actions">{('<a class="secondary" href="/oauth/atlassian/start">Reconnect Jira</a>' if snapshot.phase == "degraded" else "")}
      <a class="secondary" href="/">Refresh</a></div></section>
    <section class="metrics">
      <div class="metric"><span>RAW CAPTURED</span><strong>{snapshot.raw_captures}</strong><small>custodied MCP calls</small></div>
      <div class="metric"><span>NORMALIZED</span><strong>{snapshot.normalized_observations}</strong><small>accepted source records</small></div>
      <div class="metric accent"><span>EVIDENCE-READY</span><strong>{snapshot.canonical_candidates}</strong><small>canonical candidates</small></div>
      <div class="metric"><span>REJECTED</span><strong>{snapshot.rejected}</strong><small>scope or contract failures</small></div>
    </section>
    <section class="panel activity"><div class="activity-head"><div><h3>Observations landing</h3>
      <p>Safe metadata only. Issue and comment bodies never render here.</p></div>
      {('<span class="live">● LIVE</span>' if snapshot.phase in {"queued", "syncing"} else "")}</div>
      <table><thead><tr><th>Stage</th><th>Resource</th><th>Jira key</th><th>Observed</th></tr></thead>
      <tbody>{recent}</tbody></table></section>"""


def _form(body: bytes) -> dict[str, list[str]]:
    try:
        return parse_qs(body.decode("utf-8"), keep_blank_values=False)
    except UnicodeDecodeError as error:
        raise ValueError("form body is not UTF-8") from error


def _form_one(values: dict[str, list[str]], name: str) -> str:
    candidates = values.get(name)
    if candidates is None or len(candidates) != 1 or not candidates[0]:
        raise ValueError(f"{name} must appear exactly once")
    return candidates[0]


def _single(values: dict[str, list[str]], name: str, *, required: bool = True) -> str | None:
    candidates = values.get(name)
    if candidates is None:
        if required:
            raise ValueError(f"{name} is required")
        return None
    if len(candidates) != 1 or not candidates[0]:
        raise ValueError(f"{name} must appear exactly once")
    return candidates[0]


_CSS = """
:root{--ink:#14211b;--muted:#68756e;--line:#dce5df;--canvas:#f5f7f5;--surface:#fff;
--green:#146c48;--green2:#0e5638;--blue:#1868db;--blue-soft:#eaf2ff;--red:#b42318}
*{box-sizing:border-box}body{margin:0;background:var(--canvas);color:var(--ink);font:14px/1.5
Inter,ui-sans-serif,system-ui,-apple-system,"Segoe UI",sans-serif}.layout{min-height:100vh;display:grid;
grid-template-columns:238px 1fr}.sidebar{position:sticky;top:0;height:100vh;padding:26px 18px;background:#10271d;
color:white;display:flex;flex-direction:column}.brand{font-size:18px;font-weight:800;display:flex;align-items:center;
gap:10px}.brand span{display:grid;place-items:center;width:32px;height:32px;border-radius:9px;background:#34a36c}
nav{display:grid;gap:6px;margin-top:46px}nav a{padding:10px 12px;border-radius:9px;color:#a9beb2}
nav a.active{background:#214132;color:#fff;font-weight:700}.tenant{margin-top:auto;border-top:1px solid #315044;
padding:18px 8px 0;display:grid}.tenant span,.tenant small{color:#9ab0a4}.tenant strong{margin:3px 0}
main{width:min(1180px,calc(100% - 48px));margin:0 auto;padding:35px 0 70px}header{display:flex;justify-content:
space-between;align-items:center;margin-bottom:28px}.crumb{margin:0;color:var(--muted);font-size:12px}h1{margin:4px 0 0;
font-size:29px;letter-spacing:-.03em}.environment{padding:5px 9px;border:1px solid #cbd8d0;border-radius:999px;
font-size:10px;color:#5c6c63;font-weight:800;letter-spacing:.08em}.panel{background:var(--surface);border:1px solid var(--line);
border-radius:16px;box-shadow:0 9px 30px rgba(28,51,39,.045)}.hero{min-height:260px;padding:34px;display:grid;
grid-template-columns:62px 1fr auto;gap:24px;align-items:start}.jira-logo{width:58px;height:58px;border-radius:15px;
display:grid;place-items:center;background:var(--blue);color:white;font-size:29px;font-weight:900}.hero h2,.setup-head h2,
.connection-head h2{font-size:28px;line-height:1.2;letter-spacing:-.03em;margin:7px 0}.hero-copy>p,.setup-head>p,
.connection-head p{color:var(--muted);max-width:670px}.eyebrow{font-size:11px;letter-spacing:.12em;color:var(--blue);
font-weight:850}.primary,.secondary,button{display:inline-flex;align-items:center;justify-content:center;gap:8px;border:0;
border-radius:10px;padding:12px 16px;text-decoration:none;font-weight:800;cursor:pointer}.primary{background:var(--blue);
color:white}.primary:hover{background:#0e52b7}.secondary{background:#f0f4f1;color:#2e4437}.wide{width:100%;font-size:15px}
.steps{display:flex;align-items:center;gap:11px;margin-top:34px;color:#3f5147;font-size:13px}.steps b{display:inline-grid;
place-items:center;width:24px;height:24px;border-radius:50%;background:var(--blue-soft);color:var(--blue);margin-right:4px}
.steps i{width:34px;height:1px;background:#cfd9d3}.trust-grid,.metrics{display:grid;grid-template-columns:repeat(3,1fr);
gap:14px;margin-top:14px}.mini,.metric{background:white;border:1px solid var(--line);border-radius:13px;padding:18px}
.mini p,.metric small{margin:4px 0 0;color:var(--muted)}.waiting{padding:60px;text-align:center}.waiting small{display:block;
margin-top:20px;color:var(--muted)}.spinner{margin:0 auto 20px;width:38px;height:38px;border:4px solid #dbe5df;
border-top-color:var(--blue);border-radius:50%}.setup-head{margin-bottom:20px}.pill{display:inline-flex;padding:5px 9px;
border-radius:999px;font-size:11px;font-weight:850}.pill.ok{background:#e8f6ee;color:#11643e}.pill.warn{background:#fff0ef;
color:var(--red)}.setup-grid{display:grid;grid-template-columns:minmax(0,1fr) 300px;gap:18px;align-items:start}.form{padding:26px}
.section-title{display:flex;gap:12px;align-items:center;margin:2px 0 12px}.section-title>span{width:28px;height:28px;
display:grid;place-items:center;border-radius:50%;background:var(--blue-soft);color:var(--blue);font-weight:850}.section-title h3,
.section-title p{margin:0}.section-title p{color:var(--muted);font-size:12px}.section-title:not(:first-of-type){margin-top:28px}
select{width:100%;padding:11px;border:1px solid var(--line);border-radius:9px;background:#f8faf9}.segmented{display:flex;
gap:8px;margin-bottom:12px}.segmented label{padding:8px 11px;background:#f1f5f2;border-radius:8px}.project-list{border:1px solid var(--line);
border-radius:11px;max-height:290px;overflow:auto}.project{display:grid;grid-template-columns:20px 52px 1fr;gap:9px;align-items:center;
padding:11px 13px;border-bottom:1px solid #edf1ee}.project:last-child{border-bottom:0}.project-key{font:700 12px ui-monospace,
monospace;color:var(--blue)}.project small,.module small{display:block;color:var(--muted)}.module-list{display:grid;
grid-template-columns:repeat(3,1fr);gap:9px}.module{display:flex;gap:9px;padding:13px;border:1px solid var(--line);
border-radius:10px}.confirmation{display:flex;gap:10px;padding:15px;margin:22px 0;background:#f5f8ff;border:1px solid #d9e5fb;
border-radius:10px}.summary{padding:22px;position:sticky;top:24px}.summary dl{display:grid;grid-template-columns:1fr auto;
gap:11px;margin:20px 0}.summary dt{color:var(--muted)}.summary dd{margin:0;text-align:right;font-weight:700}.secure{padding:14px;
background:#edf6f1;border-radius:10px}.secure p{margin:5px 0 0;color:#52645a}.connection-head{padding:22px 25px;
display:flex;justify-content:space-between;align-items:center}.connection-head h2{margin-top:12px}.metrics{grid-template-columns:repeat(4,1fr)}
.metric span{font-size:10px;font-weight:850;letter-spacing:.1em;color:var(--muted)}.metric strong{display:block;font-size:32px;
line-height:1.2;margin-top:9px}.metric.accent{border-color:#b9d0f3;background:#f7faff}.activity{padding:24px;margin-top:14px}
.activity-head{display:flex;justify-content:space-between;align-items:center}.activity h3,.activity p{margin:0}.activity p{color:var(--muted)}
.live{font-size:11px;color:#13834f;font-weight:850}table{width:100%;border-collapse:collapse;margin-top:18px}th,td{text-align:left;
padding:11px 8px;border-bottom:1px solid #edf1ee}th{color:var(--muted);font-size:10px;letter-spacing:.08em}.event{display:inline-block;
width:7px;height:7px;border-radius:50%;background:#7b8b82;margin-right:8px}.event.raw{background:#7357c7}.event.normalized{background:#1970c9}
.event.canonical_candidate{background:#15915a}.event.rejected{background:var(--red)}code{font:12px ui-monospace,monospace}.empty{text-align:center;
color:var(--muted);padding:28px}.alert{padding:13px 16px;border:1px solid #f0c7c2;background:#fff4f2;border-radius:10px;
color:#7f2018;margin-bottom:14px}.alert p{margin:3px 0}.head-actions{display:flex;gap:8px}
@media(max-width:850px){.layout{grid-template-columns:1fr}.sidebar{height:auto;position:static;padding:15px 20px;flex-direction:row;
align-items:center}.sidebar nav{display:none}.tenant{margin:0 0 0 auto;border:0;padding:0}.tenant span,.tenant small{display:none}main{width:min(100% - 28px,1180px);
padding-top:22px}.hero{grid-template-columns:56px 1fr}.hero>.primary{grid-column:1/-1}.steps{flex-wrap:wrap}.setup-grid{grid-template-columns:1fr}
.summary{position:static}.module-list,.metrics,.trust-grid{grid-template-columns:1fr}.project{grid-template-columns:20px 50px 1fr}}
"""


__all__ = [
    "JiraMcpHttpResponse",
    "JiraMcpOnboardingHttpApp",
    "build_jira_mcp_onboarding_server",
]
