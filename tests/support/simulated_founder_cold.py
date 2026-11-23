"""Fresh process: saved native founder reads with inference and database writes forbidden."""

import asyncio
import json
import sys
from pathlib import Path

import psycopg

from scripts.serve_company_preview import NoModel
from tests.product.test_unified_ask import request
from tests.support.simulated_founder_journey import environment, login


class NoCalls(NoModel):
    def __getattr__(self, name):
        def forbidden(*args, **kwargs):
            raise AssertionError("Cold recovery attempted provider contact: " + name)

        return forbidden


def main(path):
    data = json.loads(Path(path).read_text())

    def connect():
        return psycopg.connect(data["dsn"], options="-c default_transaction_read_only=on")

    env = environment(connect, Path(path).parent, data["source"], NoCalls(), saved=data["saved"])
    app = env.host()
    headers = login(app)
    peer = login(app, True)
    for answer in data["answers"]:
        code, value = asyncio.run(request(app, headers, "/ask/" + answer["conversation_id"]))
        assert code == 200 and value["segments"] == answer["segments"], (code, value)
    for mail in data["source"]["mail_evidence_ids"]:
        code, value = asyncio.run(request(app, headers, "/evidence/" + mail))
        assert code == 200, (code, value)
        code, value = asyncio.run(request(app, peer, "/evidence/" + mail))
        assert code in {403, 404}, (code, value)
    for endpoint in [
        "/company/home",
        "/company/personal-goals",
        "/goals/" + data["saved"]["goal_id"] + "/focus",
    ]:
        code, value = asyncio.run(request(app, headers, endpoint))
        assert code == 200, (code, value)
    print(
        json.dumps(
            {
                "saved_answers": "exact",
                "goals": "readable",
                "private_scope": "enforced",
                "database_writes": "read-only connection",
                "provider_calls": 0,
            }
        )
    )


if __name__ == "__main__":
    main(sys.argv[1])
