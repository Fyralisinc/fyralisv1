"""Signed index keeps current grants and bounded discovery across six installed routines."""

import asyncio
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import UTC, datetime
from time import perf_counter

from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.connectors.operations.workflow_records import RECORDS_CHECK
from fyralis.foundation import FrozenClock
from fyralis.tools import PostgresToolAuthority
from tests.product.test_staff_workflow_presets import _CASES, NoModel, _start
from tests.support.staff_workflow_host import IMPORTER, mount_staff_workflow_host
from tests.support.staff_workflow_qualification_journey import records


async def _six_workflows(connect, directory):
    owner = "finance-operator"
    cases = _CASES
    sources = {kind: f"erp-test-{kind}" for kind in cases}
    model = NoModel()
    host = mount_staff_workflow_host(
        connect,
        directory,
        clock=FrozenClock(datetime(2026, 12, 7, 10, tzinfo=UTC)),
        ask_model=model,
        work_model=model,
        author_model=model,
        owner=owner,
        staff_channel="web",
        sources=tuple(sources.values()),
        staff=tuple(sorted({name for c in cases.values() for name in c["staff"]})),
        staff_workflow_presets={
            kind: StaffPresetInputs.model_validate(
                {
                    "sources": {
                        file: {"resource_id": sources[kind], "artifact_id": file}
                        for file in case["fresh"]
                    },
                    "staff": {role: role for role in case["business_checks"]["required_roles"]},
                }
            )
            for kind, case in cases.items()
        },
    )
    for kind, case in cases.items():
        for filename, table in case["fresh"].items():
            host.source(sources[kind], filename, records(table))
    session = await host.session(owner, shaurya_workspace=True)

    async def activate(kind):
        preview = (await _start(session, kind, request_id="index-" + kind))["staff_case_preview"]
        response, _ = await session(
            "POST", "/api/work/staff-cases/confirm", {"token": preview["token"]}
        )
        return response["subscription_id"]

    async with asyncio.TaskGroup() as group:
        tasks = {kind: group.create_task(activate(kind)) for kind in cases}
    subscriptions = {kind: task.result() for kind, task in tasks.items()}
    return host, session, sources, subscriptions


def test_signed_index_batches_authority_and_rechecks_revocations(
    postgres_database_url,
    tmp_path,
    monkeypatch,
):
    async def journey(connect):
        host, owner, sources, installed = await _six_workflows(connect, tmp_path)
        importer = await host.session(
            IMPORTER,
            shaurya_workspace=True,
            importer_setups={
                "collections": host.work.staff_cases.presets.configs["collections"].sources,
            },
        )
        staff = await host.session(_CASES["collections"]["staff"][0], shaurya_workspace=True)
        principal = host.principals[host.owner]
        discovery = []
        implementation = host.work.workflow_resource_references

        def counted(p, tools):
            discovery.append(p)
            return implementation(p, tools)

        monkeypatch.setattr(host.work, "workflow_resource_references", counted)
        path = "/api/work/staff-cases/workspace"

        async def read_index():
            before = len(discovery)
            start = perf_counter()
            data, _ = await owner("GET", path)
            elapsed = perf_counter() - start
            references = len(discovery) - before
            print(f"Six-workflow index {elapsed:.3f}s, {references} reference discoveries")
            assert references <= 1
            assert elapsed < 8
            return {row["kind"]: row for row in data["workflows"]}

        def ids(rows):
            return {
                kind: row["subscriptions"][0]["subscription_id"]
                for kind, row in rows.items()
                if row["subscriptions"]
            }

        all_rows = await read_index()
        assert ids(all_rows) == installed and all(
            row["setup_available"] for row in all_rows.values()
        )
        assert all_rows["management"]["management_delegation_available"]
        staff_cases = host.work.staff_cases
        outer_read = ContextVar("staff_case_read_connection", default=False)
        open_cases = staff_cases._db
        live_binding = staff_cases._binding

        @contextmanager
        def tracked_case_read(p):
            with open_cases(p) as conn:
                token = outer_read.set(True)
                try:
                    yield conn
                finally:
                    outer_read.reset(token)

        def check_binding(p, spec, expected=None):
            assert not outer_read.get(), "live authority can require a different pool connection"
            return live_binding(p, spec, expected)

        monkeypatch.setattr(staff_cases, "_db", tracked_case_read)
        monkeypatch.setattr(staff_cases, "_binding", check_binding)
        management, _ = await owner("GET", f"{path}/management")
        assert management["management_delegation_available"]
        assert management["subscription_id"] == installed["management"]
        assert management["monitor"]["settings"]["authoring_id"]
        assert (await staff("GET", path))[0]["workflows"] == []
        imports = (await importer("GET", path))[0]["workflows"]
        assert [(row["kind"], row["setup_available"], row["subscriptions"]) for row in imports] == [
            ("collections", True, []),
        ]

        issuer = host.principals[IMPORTER]
        authority = PostgresToolAuthority(
            connect,
            can_manage=lambda p, tenant: p == issuer and tenant == issuer.tenant_id,
            publication_fence=host.work.authority.publication_fence,
        )
        current = authority.grant(principal, RECORDS_CHECK)
        narrowed = current.model_copy(
            update={"resource_ids": current.resource_ids - {sources["collections"]}}
        )
        authority.put_grant(issuer, narrowed, expected=current)
        reduced = await read_index()
        assert ids(reduced) == {
            kind: sid for kind, sid in installed.items() if kind != "collections"
        }
        assert reduced["collections"]["status"] == "unavailable"
        assert not reduced["collections"]["setup_available"]
        await owner(
            "GET", f"{path}/collections?subscription_id={installed['collections']}", status=403
        )
        authority.put_grant(issuer, current, expected=narrowed)
        assert ids(await read_index()) == installed

    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=8, reset=reset_pool_connection
    ) as pool:
        pool.wait(timeout=15)
        asyncio.run(journey(pool.connection))
