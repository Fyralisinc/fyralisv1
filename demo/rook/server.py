"""Local Rook story and explicit read-only questions over the qualified company clone."""

from __future__ import annotations

import argparse
import json
import threading
import uuid
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from fyralis.app.company_view import source_summary

ROOT = Path(__file__).resolve().parents[2]
RECORDING = ROOT / "artifacts/rook-demo-qa-20260915"
WEB = Path(__file__).resolve().parent / "web"
CASES = (
    ("evolution", "The changing plan", "What did Harbor actually achieve?", "Strong"),
    (
        "dependencies",
        "The engineering gates",
        "What had to work together?",
        "Strong; activation citation could be clearer",
    ),
    ("people", "People over time", "Who owned the work, and when?", "Strong"),
    ("unknowns", "The open question", "What did acceptance leave unresolved?", "Strong"),
    (
        "perspectives",
        "Research perspectives",
        "What changed our understanding?",
        "Partial: some disagreements were missed",
    ),
    (
        "search_recovery",
        "A retrieval limit",
        "Can we recover the original words?",
        "Requested quotation was not found",
    ),
)


def read(path):
    return json.loads(path.read_text())


def public_source(row):
    if row.get("access_compartments"):
        raise ValueError("The public demo cannot expose compartmented Evidence")
    return source_summary(row)


def build_recording(path=RECORDING):
    manifest, summary = read(path / "manifest.json"), read(path / "summary.json")
    cases, sources = [], {}
    for key, label, title, quality in CASES:
        answer = read(path / key / "answer.json")
        rows = {
            row["evidence_id"]: public_source(row)
            for row in read(path / key / "cited-sources.json")
        }
        for segment in answer["segments"]:
            if segment["factual"] and not segment["citations"]:
                raise ValueError("Uncited factual segment")
            for citation in segment["citations"]:
                if citation["evidence_id"] not in rows:
                    raise ValueError("Unresolved recording citation")
        sources.update(rows)
        cases.append(
            dict(
                id=key,
                label=label,
                title=title,
                quality=quality,
                question=answer["question"],
                segments=answer["segments"],
                coverage=answer["coverage_statement"],
                searches=answer["searches"],
            )
        )
    return dict(
        company="Rook Systems",
        records=238,
        period="July\u2013August 2026",
        synthetic=True,
        recorded_at=manifest["clock"],
        runtime=manifest["main"],
        cases=cases,
        sources=sources,
        calls=summary["physical_calls"],
    )


def load_recording(path=None):
    if path is None:
        path = Path(__file__).resolve().parent / "recording.json"
    recording = read(path)
    for case in recording["cases"]:
        for segment in case["segments"]:
            if segment["factual"] and not segment["citations"]:
                raise ValueError("Uncited factual segment")
            for citation in segment["citations"]:
                if citation["evidence_id"] not in recording["sources"]:
                    raise ValueError("Unresolved recording citation")
    return recording


class Questions:
    """One in-memory action at a time; duplicate browser submissions do not spend twice."""

    def __init__(self, ask):
        self.ask = ask
        self.lock = threading.Lock()
        self.jobs = {}
        self.active = None

    def submit(self, request_id, question):
        uuid.UUID(request_id)
        if not isinstance(question, str) or not 1 <= len(question.strip()) <= 2000:
            raise ValueError("Enter a question of at most 2,000 characters")
        with self.lock:
            if request_id in self.jobs:
                if self.jobs[request_id]["question"] != question.strip():
                    raise ValueError("Request ID already belongs to a different question")
                return request_id
            if self.active:
                raise RuntimeError("A question is already running. Wait for its answer.")
            self.active = request_id
            self.jobs[request_id] = dict(id=request_id, question=question.strip(), status="running")
        threading.Thread(target=self._run, args=(request_id,), daemon=True).start()
        return request_id

    def _run(self, request_id):
        try:
            result = self.ask(request_id, self.jobs[request_id]["question"])
            value = dict(status="completed", result=result)
        except Exception:
            value = dict(
                status="failed",
                error=(
                    "This question did not complete. No saved answer was substituted. "
                    "See the local question receipt for details."
                ),
            )
        with self.lock:
            self.jobs[request_id].update(value)
            self.active = None

    def get(self, request_id):
        with self.lock:
            return dict(self.jobs[request_id])


class LiveAnswerer:
    def __init__(self, database, receipts, call_limit=20):
        self.database, self.receipts, self.call_limit = database, receipts, call_limit
        self.calls = 0
        if not database.startswith("fyralis_rook_demo_session_"):
            raise ValueError("Live questions require an isolated fyralis_rook_demo_session_ clone")
        receipts.mkdir(parents=True, exist_ok=False)

    def __call__(self, request_id, question):
        import psycopg

        from fyralis.answering import QuestionRequest
        from fyralis.app import compose_runtime
        from fyralis.foundation import FrozenClock, PrincipalContext, RunId
        from fyralis.providers import CodexCliConfig, CodexCliProvider
        from fyralis.providers.codex_transport import _run_process
        from fyralis.semantic_loop import SemanticExecutionConfig

        output = self.receipts / request_id
        output.mkdir()

        def save(name, value):
            (output / name).write_text(json.dumps(value, indent=2, default=str) + "\n")

        def record(event):
            with (output / "progress.jsonl").open("a") as stream:
                stream.write(json.dumps(event, default=str) + "\n")

        def process(command, prompt, workspace, timeout):
            if self.calls >= self.call_limit:
                raise RuntimeError("Session model-call allowance exhausted")
            self.calls += 1
            call = self.calls
            save(
                f"input-{call}.json",
                {
                    "prompt": prompt,
                    "schema": read(Path(command[command.index("--output-schema") + 1])),
                },
            )
            try:
                return _run_process(command, prompt, workspace, timeout, diagnostic_sink=record)
            finally:
                last = Path(command[command.index("--output-last-message") + 1])
                save(f"output-{call}.json", {"raw": last.read_text() if last.exists() else None})

        config = SemanticExecutionConfig(
            provider_id="codex-cli",
            model_version="gpt-5.6-sol",
            max_search_rounds=2,
            max_protocol_corrections=0,
            max_semantic_repairs=0,
        )
        principal = PrincipalContext.model_validate_json(
            json.dumps(
                dict(
                    tenant_id="rook-shared48",
                    principal_id="object-test",
                    compartments=[],
                    policy_version=1,
                )
            )
        )
        request = QuestionRequest(
            tenant_id=principal.tenant_id,
            question_run_id=RunId("rook-demo-" + request_id),
            principal=principal,
            question=question,
            config=config,
        )
        save("request.json", request.model_dump(mode="json"))
        provider = CodexCliProvider(
            CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=480),
            runner=process,
        )
        app = compose_runtime(
            lambda: psycopg.connect("postgresql:///" + self.database),
            provider,
            clock=FrozenClock(datetime.now(UTC)),
            semantic_config=config,
        )
        try:
            answer = app.answering.ask(request)
            data = answer.model_dump(mode="json")
            save("answer.json", data)
            ids = sorted(
                {
                    citation["evidence_id"]
                    for segment in data["segments"]
                    for citation in segment["citations"]
                }
            )
            with psycopg.connect(
                "postgresql:///" + self.database, options="-c default_transaction_read_only=on"
            ) as connection:
                rows = [
                    row[0]
                    for row in connection.execute(
                        "SELECT to_jsonb(t) FROM evidence.items t "
                        "WHERE tenant_id=%s AND evidence_id=ANY(%s)",
                        (str(principal.tenant_id), ids),
                    )
                ]
            sources = {row["evidence_id"]: public_source(row) for row in rows}
            if set(sources) != set(ids):
                raise ValueError("Citation source unavailable")
            return dict(
                question=question,
                segments=data["segments"],
                sources=sources,
                coverage=data["coverage_statement"],
                searches=data["searches"],
            )
        except Exception as error:
            save("failure.json", {"type": type(error).__name__, "message": str(error)})
            raise


def handler(recording, questions=None, company=None):
    class Handler(BaseHTTPRequestHandler):
        def local(self):
            hosts = {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}
            return self.headers.get("Host") in hosts and self.headers.get("Origin") in {
                None,
                *("http://" + h for h in hosts),
            }

        def respond(self, status, value, mime="application/json"):
            body = (
                json.dumps(value, ensure_ascii=False).encode()
                if mime == "application/json"
                else value
            )
            self.send_response(status)
            self.send_header("Content-Type", mime + "; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self'; "
                "object-src 'none'; base-uri 'none'; frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self.local():
                return self.respond(403, {"error": "Local demo only"})
            route = urlsplit(self.path).path
            if route == "/api/company" and company is not None:
                try:
                    day = parse_qs(urlsplit(self.path).query).get("day", ["latest"])[0]
                    return self.respond(200, company.snapshot(day))
                except ValueError:
                    return self.respond(400, {"error": "Choose a date in July or August 2026"})
            if route.startswith("/api/history/") and company is not None:
                try:
                    return self.respond(200, company.history(route.rsplit("/", 1)[1]))
                except KeyError:
                    return self.respond(404, {"error": "Object not visible"})
            if route == "/api/demo":
                return self.respond(200, {**recording, "live_enabled": questions is not None})
            if route.startswith("/api/questions/") and questions:
                try:
                    return self.respond(200, questions.get(route.rsplit("/", 1)[1]))
                except KeyError:
                    return self.respond(404, {"error": "Question not found"})
            assets = {
                "/": ("index.html", "text/html"),
                "/app.js": ("app.js", "text/javascript"),
                "/data.js": ("data.js", "text/javascript"),
                "/styles.css": ("styles.css", "text/css"),
            }
            if route in assets:
                name, mime = assets[route]
                return self.respond(200, (WEB / name).read_bytes(), mime)
            self.respond(404, {"error": "Not found"})

        def do_POST(self):
            if not self.local():
                return self.respond(403, {"error": "Local demo only"})
            if self.path != "/api/questions" or questions is None:
                return self.respond(405, {"error": "Live questions are not enabled"})
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 1 <= size <= 12000 or self.headers.get_content_type() != "application/json":
                    raise ValueError("Expected a small JSON request")
                value = json.loads(self.rfile.read(size))
                if not isinstance(value, dict):
                    raise ValueError("Expected a JSON object")
                request_id = questions.submit(value["id"], value["question"])
            except (KeyError, ValueError, TypeError, AttributeError, UnicodeError) as error:
                return self.respond(400, {"error": str(error)})
            except RuntimeError as error:
                return self.respond(409, {"error": str(error)})
            self.respond(202, {"id": request_id})

        def log_message(self, format, *args):
            pass

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8791)
    parser.add_argument("--database", required=True, help="Isolated migrated Rook company clone")
    parser.add_argument("--receipts", type=Path)
    args = parser.parse_args()
    live = Questions(LiveAnswerer(args.database, args.receipts)) if args.receipts else None
    from demo.rook.company import Company

    company = Company(args.database)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), handler(load_recording(), live, company))
    print(f"Rook demo: http://127.0.0.1:{server.server_port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
