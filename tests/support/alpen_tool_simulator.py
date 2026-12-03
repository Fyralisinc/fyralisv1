"""Provider-shaped loopback responses for the Alpen Work operations."""

import json
from contextlib import contextmanager
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from urllib.parse import unquote, urlsplit


@dataclass(frozen=True)
class Endpoint:
    native: str
    path: str
    payload: dict
    expected: tuple[str, object]
    parent: str | None = None
    selection: str | None = None


RECORDS = {
    "notion.page.read": Endpoint(
        "launch-page",
        "/v1/pages/launch-page",
        {
            "object": "page",
            "id": "launch-page",
            "last_edited_time": "2026-11-19T15:00:00Z",
            "properties": {"Go/No-go": {"type": "select", "select": {"name": "Review required"}}},
        },
        ("last_edited_time", "2026-11-19T15:00:00Z"),
    ),
    "fireflies.transcript.read": Endpoint(
        "meeting-42",
        "/graphql",
        {
            "data": {
                "transcript": {
                    "id": "meeting-42",
                    "title": "Partner readiness",
                    "summary": {"overview": "Own the hold until incident is clear."},
                }
            }
        },
        ("title", "Partner readiness"),
    ),
    "gmail.message.read": Endpoint(
        "message-77",
        "/gmail/v1/users/me/messages/message-77",
        {
            "id": "message-77",
            "threadId": "partner-thread",
            "snippet": "Communicate a hold if required.",
            "payload": {"headers": [{"name": "Subject", "value": "Partner review"}]},
        },
        ("threadId", "partner-thread"),
    ),
    "calendar.event.read": Endpoint(
        "event-4",
        "/calendar/v3/calendars/launch-cal/events/event-4",
        {
            "id": "event-4",
            "status": "confirmed",
            "summary": "Partner review",
            "start": {"dateTime": "2026-11-19T17:00:00Z"},
        },
        ("status", "confirmed"),
        parent="launch-cal",
    ),
    "drive.file.read": Endpoint(
        "packet-pdf",
        "/drive/v3/files/packet-pdf",
        {
            "id": "packet-pdf",
            "name": "Launch packet.pdf",
            "mimeType": "application/pdf",
            "parents": ["signing-folder"],
            "version": "7",
            "headRevisionId": "rev-7",
            "trashed": False,
        },
        ("headRevisionId", "rev-7"),
    ),
    "docs.document.read": Endpoint(
        "memo-doc",
        "/v1/documents/memo-doc",
        {
            "documentId": "memo-doc",
            "revisionId": "docs-v8",
            "title": "Partner runbook",
            "body": {
                "content": [
                    {"paragraph": {"elements": [{"textRun": {"content": "Escalate alarms.\n"}}]}}
                ]
            },
        },
        ("revisionId", "docs-v8"),
    ),
    "sheets.range.read": Endpoint(
        "budget-sheet",
        "/v4/spreadsheets/budget-sheet/values/Launch!A2:B2",
        {"range": "Launch!A2:B2", "majorDimension": "ROWS", "values": [["Reserve", 1200]]},
        ("values", [["Reserve", 1200]]),
        selection="Launch!A2:B2",
    ),
    "meet.transcript.entry.read": Endpoint(
        "entry-4",
        "/v2/conferenceRecords/room-1/transcripts/review-1/entries/entry-4",
        {
            "name": "conferenceRecords/room-1/transcripts/review-1/entries/entry-4",
            "participant": "conferenceRecords/room-1/participants/owner",
            "text": "Notify Rowan before release.",
        },
        ("text", "Notify Rowan before release."),
        parent="conferenceRecords/room-1/transcripts/review-1",
    ),
    "telegram.chat.read": Endpoint(
        "-10042",
        "/bot123:sim-only/getChat",
        {"ok": True, "result": {"id": -10042, "title": "Partner group", "type": "supergroup"}},
        ("type", "supergroup"),
    ),
    "mercury.transaction.read": Endpoint(
        "tx-mercury",
        "/api/v1/transaction/tx-mercury",
        {"id": "tx-mercury", "accountId": "checking", "status": "sent", "amount": -300},
        ("status", "sent"),
    ),
    "brex.expense.read": Endpoint(
        "exp-brex",
        "/v1/expenses/exp-brex",
        {
            "id": "exp-brex",
            "payment_status": "PAID",
            "amount": {"amount": 2500, "currency": "USD"},
            "expense_type": "CARD",
            "employee": {"email": "private-fixture@example.invalid"},
        },
        ("payment_status", "PAID"),
    ),
    "ramp.transaction.read": Endpoint(
        "tx-ramp",
        "/developer/v1/transactions/tx-ramp",
        {
            "id": "tx-ramp",
            "state": "CLEARED",
            "amount": 25,
            "currency_code": "USD",
            "merchant_name": "Blue Yonder",
        },
        ("state", "CLEARED"),
    ),
    "gusto.payroll.read": Endpoint(
        "payroll-7",
        "/v1/companies/company-7/payrolls/payroll-7",
        {
            "payroll_uuid": "payroll-7",
            "processed": False,
            "calculated_at": None,
            "pay_period": {"start_date": "2026-11-01", "end_date": "2026-11-15"},
            "employee_compensations": [{"employee_uuid": "private-fixture"}],
        },
        ("processed", False),
        parent="company-7",
    ),
    "deel.contract.read": Endpoint(
        "contract-7",
        "/rest/contracts/contract-7",
        {
            "data": {
                "id": "contract-7",
                "status": "active",
                "type": "ongoing_time_based",
                "title": "Partner support",
            }
        },
        ("status", "active"),
    ),
    "cloudwatch.alarm.read": Endpoint(
        "dispatch-error-budget",
        "",
        {
            "AlarmName": "dispatch-error-budget",
            "StateValue": "OK",
            "AlarmArn": "arn:aws:cloudwatch:us-east-1:1:alarm:dispatch-error-budget",
        },
        ("StateValue", "OK"),
    ),
    "grafana.dashboard.read": Endpoint(
        "launch-health",
        "/api/dashboards/uid/launch-health",
        {
            "dashboard": {
                "uid": "launch-health",
                "title": "Launch health",
                "version": 9,
                "tags": ["prod"],
            },
            "meta": {"canEdit": False},
        },
        ("version", 9),
    ),
    "miro.board.read": Endpoint(
        "board-7",
        "/v2/boards/board-7",
        {
            "id": "board-7",
            "name": "Partner topology",
            "description": "Staged route",
            "modifiedAt": "2026-11-19T16:00:00Z",
        },
        ("description", "Staged route"),
    ),
    "figma.file.read": Endpoint(
        "figma-7",
        "/v1/files/figma-7",
        {"name": "Partner walkthrough", "version": "9", "lastModified": "2026-11-19T15:00:00Z"},
        ("version", "9"),
    ),
    "docusign.envelope.read": Endpoint(
        "envelope-7",
        "/restapi/v2.1/accounts/sign-account/envelopes/envelope-7",
        {
            "envelopeId": "envelope-7",
            "status": "completed",
            "completedDateTime": "2026-11-19T12:00:00Z",
        },
        ("status", "completed"),
        parent="sign-account",
    ),
    "discord.channel.read": Endpoint(
        "991",
        "/api/v10/channels/991",
        {
            "id": "991",
            "name": "partner-launch",
            "type": 0,
            "topic": "Share the approved update only.",
        },
        ("name", "partner-launch"),
    ),
}


@contextmanager
def serve(state, on_request=lambda _: None):
    calls = []
    paths = {endpoint.path: key for key, endpoint in RECORDS.items() if endpoint.path}

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def answer(self):
            url = urlsplit(self.path)
            op = paths.get(unquote(url.path))
            body = self.rfile.read(int(self.headers.get("Content-Length", "0")))
            headers = {name.lower(): value for name, value in self.headers.items()}
            calls.append((op, self.command, url.query, json.loads(body) if body else None, headers))
            if op is None:
                self.send_error(404)
                return
            expected_method = "POST" if op == "fireflies.transcript.read" else "GET"
            if self.command != expected_method:
                self.send_error(405)
                return
            on_request(op)
            payload = state[op]
            if isinstance(payload, int):
                self.send_error(payload)
                return
            if isinstance(payload, tuple):
                status, response_headers = payload
                self.send_response(status)
                for name, value in response_headers.items():
                    self.send_header(name, value)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(payload).encode())

        do_GET = do_POST = answer

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.02}, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}", calls
        finally:
            server.shutdown()
            worker.join(timeout=4)


class CloudWatch:
    def __init__(self, state):
        self.state = state
        self.calls = []

    def describe_alarms(self, *, AlarmNames):
        self.calls.append(AlarmNames)
        return {"MetricAlarms": [self.state["cloudwatch.alarm.read"]], "CompositeAlarms": []}
