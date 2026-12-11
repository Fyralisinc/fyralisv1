"""Ordinary signed Ask text selects the exact installed workflow for human activation."""

import asyncio
import json
from datetime import UTC, datetime

from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.execution import AskTurnIntent
from fyralis.foundation import FrozenClock
from fyralis.product.staff_cases import StaffCasePreview, requested_staff_preset
from scripts.serve_company_preview import NoModel
from tests.support.staff_preset_live import CORPUS, MESSAGES, routing_model
from tests.support.staff_workflow_host import IMPORTER, mount_staff_workflow_host
from tests.support.staff_workflow_qualification_journey import upload_set


class NativeRouter:
    def __init__(self):
        self.seen = []

    def interpret_ask_turn(self, *, message, context):
        assert set(context["staff_presets"]) == set(MESSAGES)
        preset = next(name for name, text in MESSAGES.items() if text == message)
        self.seen.append(preset)
        return AskTurnIntent(route="staff_preset", staff_preset=preset)


def test_signed_ordinary_ask_activates_installed_staff_presets(
    postgres_database_url,
    tmp_path,
    record_property,
):
    cases = {case["id"]: case for case in json.loads(CORPUS.read_text())}
    assert tuple(cases) == tuple(MESSAGES)
    installations = {
        name: StaffPresetInputs.model_validate(
            {
                "sources": {
                    filename: {"resource_id": "company-records", "artifact_id": "fresh-" + filename}
                    for filename in case["fresh"]
                },
                "staff": {role: role for role in case["business_checks"]["required_roles"]},
            }
        )
        for name, case in cases.items()
    }
    staff = tuple(sorted({role for case in cases.values() for role in case["staff"]}))

    async def journey(connect, model, activated):
        host = mount_staff_workflow_host(
            connect,
            tmp_path,
            clock=FrozenClock(datetime(2026, 12, 7, 10, tzinfo=UTC)),
            ask_model=model,
            work_model=NoModel(),
            author_model=NoModel(),
            sources=("company-records",),
            staff=staff,
            staff_workflow_presets=installations,
        )
        owner = await host.session(host.owner)
        importer = await host.session(IMPORTER)
        for case in cases.values():
            await upload_set(host, importer, case["fresh"], "fresh")
        proven = []
        plan_path = "/api/work/staff-cases"
        for name, message in MESSAGES.items():
            assert requested_staff_preset(message) is None, message
            body, _ = await owner(
                "POST",
                "/api/ask",
                {
                    "mode": "auto",
                    "question": message,
                    "message_text": message,
                    "request_id": "ordinary-" + name,
                    "thread_id": "ordinary-" + name,
                },
                status=(200, 202),
            )
            ask_path = "/api/ask/" + body["conversation_id"]
            for _ in range(540):
                if body.get("status") not in {"pending", "running"}:
                    break
                await asyncio.sleep(0.25)
                body, _ = await owner("GET", ask_path, status=(200, 202))
            assert body.get("semantic_calls") == 1 and body.get("staff_case_preview"), (name, body)
            review = StaffCasePreview.model_validate_json(json.dumps(body["staff_case_preview"]))
            assert review.method.capability_id == f"jagadamba-staff:{name}", (name, review.method)
            reopened, _ = await owner("GET", ask_path)
            assert reopened["staff_case_preview"] == body["staff_case_preview"]
            before, _ = await owner("GET", plan_path)
            assert review.token not in before["subscription_ids"]
            confirmation = {"token": review.token}
            if not proven:
                employee = await host.session("sales")
                await employee("POST", plan_path + "/confirm", confirmation, status=403)
            confirmed, _ = await owner("POST", plan_path + "/confirm", confirmation)
            assert confirmed["method"] == body["staff_case_preview"]["method"]
            assert confirmed["subscription_id"] == review.token
            after, _ = await owner("GET", plan_path)
            expected = set(before["subscription_ids"]) | {review.token}
            assert set(after["subscription_ids"]) == expected
            activated(name, confirmed["method"]["capability_id"])
            proven.append(name)
        record_property("activated_presets", ",".join(proven))

    with (
        ConnectionPool(
            postgres_database_url,
            min_size=2,
            max_size=12,
            reset=reset_pool_connection,
        ) as pool,
        routing_model(NativeRouter()) as (model, activated),
    ):
        pool.wait()
        asyncio.run(journey(pool.connection, model, activated))
