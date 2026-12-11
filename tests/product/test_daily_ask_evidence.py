"""The signed Daily workspace and Ask distinguish a checked balance from recorded movements."""

import asyncio
from copy import deepcopy

from psycopg_pool import ConnectionPool

from fyralis.app import staff_workflow_records
from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_workflow_evidence import STAFF_WORKFLOW_RECORD_SOURCE
from fyralis.connectors.operations.workflow_records import RECORDS_CHECK
from fyralis.tools import ArtifactRef, PostgresToolAuthority, canonical_json
from tests.product.test_staff_workflow_presets import _CASES, NoModel
from tests.support.shaurya_ceo_workflow_qualification import (
    CEO,
    _record_path,
    _resource,
    _source_path,
    mount,
    send_ask,
)
from tests.support.staff_workflow_host import IMPORTER
from tests.support.staff_workflow_qualification_journey import records


def test_signed_daily_ask_distinguishes_record_evidence_and_requires_opening(
    postgres_database_url,
    tmp_path,
    monkeypatch,
):
    class Answer(NoModel):
        revised = False

        def interpret_ask_turn(self, *, message, context):
            choices = {tuple(row["key"]): row for row in context["workspace_records"]}
            d8, d9 = (choices["Rewa", cutoff] for cutoff in ("D8", "D9"))
            assert (
                d8["workflow_coverage"]
                == d9["workflow_coverage"]
                == ("current" if self.revised else "unknown")
            )
            assert "coverage" not in d9
            assert d9["record_coverage"] == "known" and d9["status"] == "matched"
            assert values(d9)["expected_ledger"] == values(d9)["reported_count"] == "377"
            assert values(d9)["ledger_less_count"] == "0"
            if self.revised:
                assert d8["record_coverage"] == "known" and d8["status"] == "shortage"
                assert values(d8)["expected_ledger"] == "30"
                assert values(d8)["reported_count"] == "29"
                assert values(d8)["ledger_less_count"] == "1"
                reply = "D8 has a one-tonne shortage. D9 is matched at 377 tonnes."
            else:
                assert d8["record_coverage"] == "unknown" and d8["status"] == "unknown"
                assert values(d8)["net_recorded_movement"] == "-10"
                assert values(d8)["expected_ledger"] is None
                assert values(d8)["ledger_less_count"] is None
                assert "opening" in d8["reason"].lower()
                reply = (
                    "D8 records a 10-tonne transfer out. Its closing balance and variance are "
                    "unknown. D9 is matched at 377 tonnes."
                )
            return {
                "route": "workspace_data",
                "reply": reply,
                "workspace_record_refs": [d8["ref"], d9["ref"]],
            }

    def values(record):
        return {cell["id"]: cell["value"] for cell in record["cells"]}

    async def journey(connect):
        fixture = _CASES["daily"]
        exports = deepcopy(fixture["fresh"])
        exports["physical-survey.csv"][1][-1] = "377"
        provider = Answer()
        host = mount(connect, tmp_path, provider, [fixture])
        owner = await host.session(CEO, shaurya_workspace=True)
        importer = await host.session(IMPORTER, shaurya_workspace=True)
        employee = await host.session(fixture["staff"][0], shaurya_workspace=True)
        principal = host.principals[CEO]
        originals = {}

        async def publish(name):
            old = originals.get(name)
            payload = host.source_payload(
                _resource(name), name, records(exports[name]), old.logical_revision if old else None
            )
            result, _ = await importer(
                "POST", "/api/artifacts", payload.model_dump(mode="json"), status=201
            )
            originals[name] = ArtifactRef.model_validate(result["artifact"])

        for name in exports:
            await publish(name)
        setup_path = "/api/work/staff-cases/setup/daily"
        setup, _ = await owner("GET", setup_path)
        reviewed, _ = await owner(
            "POST",
            setup_path + "/review",
            {
                "request_id": "daily-evidence-review",
                "method": setup["method"],
                "sources": {item["key"]: item["reference"] for item in setup["sources"]},
            },
        )
        activation, _ = await owner(
            "POST",
            "/api/work/staff-cases/confirm",
            {
                "token": reviewed["token"],
            },
        )
        sid = activation["subscription_id"]

        def d8_observation():
            ledger, tenant = host.runtime.evidence, principal.tenant_id
            keys = ledger.current_document_keys_by_attribute(
                tenant,
                STAFF_WORKFLOW_RECORD_SOURCE,
                "staff_record_key",
                canonical_json(("Rewa", "D8")),
            )
            visible = (
                ledger.document_manifest(tenant, STAFF_WORKFLOW_RECORD_SOURCE, key, principal)
                for key in keys
            )
            latest = max((item for item in visible if item), key=lambda item: item.catalog_version)
            (section,) = latest.sections
            return section.evidence_id

        guarded_daily = staff_workflow_records._BUILD["daily"]

        def legacy_daily(observation):
            status, cells = guarded_daily(observation)
            if observation.key == ("Rewa", "D8"):
                cells = [
                    cell.model_copy(update={"value": "-10"})
                    if cell.id == "expected_ledger"
                    else cell
                    for cell in cells
                    if cell.id != "net_recorded_movement"
                ]
            return status, cells

        # Persist an old bad observation through the actual native publication boundary.
        # A normal poll must withdraw that reading without changing its accepted originals.
        with monkeypatch.context() as legacy:
            legacy.setitem(staff_workflow_records._BUILD, "daily", legacy_daily)
            host.work.staff_cases.poll(principal)
        bad_observation = d8_observation()
        before, _ = await owner("GET", "/api/evidence/" + bad_observation)
        assert "Expected closing stock (posted ledger): -10 tonnes" in before["content"]
        host.work.staff_cases.poll(principal)
        await owner("GET", "/api/evidence/" + bad_observation, status=(403, 404))
        thread = "daily-evidence"
        initial = await send_ask(
            owner,
            "daily-evidence-initial",
            "What can we verify for Rewa D8 and D9?",
            thread_id=thread,
        )
        assert "closing balance and variance are unknown" in initial["answer"]
        overview, _ = await owner("GET", _record_path("daily", sid))
        d8 = next(row for row in overview["domain"]["records"] if row["key"] == ["Rewa", "D8"])
        d9 = next(row for row in overview["domain"]["records"] if row["key"] == ["Rewa", "D9"])
        assert values(d8)["net_recorded_movement"] == "-10"
        assert values(d8)["expected_ledger"] is None and values(d9)["expected_ledger"] == "377"
        initial_paths = {
            tuple(source["rows"]): _source_path("daily", source["scope"], source["evidence_id"])
            for source in initial["workspace_sources"]
        }
        assert set(initial_paths) == {(6,), (2, 3, 4, 5), (2,)}
        for path in initial_paths.values():
            await owner("GET", path)
            await employee("GET", path, status=403)

        initial_observation = d8_observation()
        admitted, _ = await owner("GET", "/api/evidence/" + initial_observation)
        assert "Net recorded movement: -10 tonnes" in admitted["content"]
        assert "Expected closing stock (posted ledger): unknown" in admitted["content"]
        host.work.staff_cases.poll(principal)
        assert d8_observation() == initial_observation
        await owner("GET", "/api/evidence/" + bad_observation, status=(403, 404))

        # A physical count alone cannot establish a variance when the opening balance is absent.
        survey = "physical-survey.csv"
        exports[survey].append(["Rewa", "D8", "C10", "29"])
        await publish(survey)
        host.work.staff_cases.poll(principal)
        listing, _ = await owner("GET", _record_path("daily", sid))
        still_incomplete = next(
            row for row in listing["domain"]["records"] if row["id"] == d8["id"]
        )
        assert still_incomplete["status"] == "unknown"
        assert values(still_incomplete)["reported_count"] == "29"
        assert values(still_incomplete)["ledger_less_count"] is None

        movement = "yard-movements.csv"
        exports[movement].append(["Rewa", "D8", "G6", "opening", "40"])
        await publish(movement)
        await owner("GET", initial_paths[(6,)], status=409)
        host.work.staff_cases.poll(principal)
        provider.revised = True
        corrected = await send_ask(
            owner,
            "daily-evidence-corrected",
            "Now check Rewa D8 and D9 again.",
            thread_id=thread,
            parent=initial["conversation_id"],
        )
        assert corrected["answer"] == "D8 has a one-tonne shortage. D9 is matched at 377 tonnes."
        assert d8_observation() != initial_observation
        admitted, _ = await owner("GET", "/api/evidence/" + d8_observation())
        assert "Expected closing stock (posted ledger): 30 tonnes" in admitted["content"]
        assert "Ledger less physical count: 1 tonnes" in admitted["content"]
        paths = [
            _source_path("daily", source["scope"], source["evidence_id"])
            for source in corrected["workspace_sources"]
        ]
        for path in paths:
            await owner("GET", path)
            await employee("GET", path, status=403)

        issuer = host.principals[IMPORTER]
        authority = PostgresToolAuthority(
            connect,
            can_manage=lambda p, t: p == issuer and t == issuer.tenant_id,
            publication_fence=host.work.authority.publication_fence,
        )
        grant = authority.grant(principal, RECORDS_CHECK)
        revoked = grant.model_copy(
            update={
                "resource_ids": grant.resource_ids - {_resource(movement)},
            }
        )
        authority.put_grant(issuer, revoked, expected=grant)
        thread_uri = "/api/ask/threads/" + thread
        blocked, _ = await owner("GET", thread_uri)
        assert blocked["messages"][-1]["saved_reply_unavailable"]
        await owner("GET", paths[0], status=403)
        authority.put_grant(issuer, grant, expected=revoked)
        reopened, _ = await owner("GET", thread_uri)
        assert reopened["messages"][0]["saved_reply_unavailable"]
        assert reopened["messages"][-1]["answer"] == corrected["answer"]
        assert reopened["messages"][-1]["workspace_sources"] == corrected["workspace_sources"]
        await owner("GET", paths[0])

    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=8, reset=reset_pool_connection
    ) as pool:
        pool.wait(timeout=15)
        asyncio.run(journey(pool.connection))
