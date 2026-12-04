"""Signed, provider-free guided setup with the native source importer and confirmation."""

import asyncio
from datetime import UTC, datetime
from pathlib import Path

from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.foundation import FrozenClock
from fyralis.semantic_loop import SemanticExecutionConfig
from scripts.company_host_config import CompanyOperator, CompanyOperators
from scripts.company_work_preview import LocalWorkConfig, ReviewedCompanyWork
from scripts.serve_company_preview import compose_company_profile
from scripts.serve_company_work_team import validate_jagadamba_roster, workflow_importer_setups
from tests.product.test_staff_workflow_presets import _CASES, NoModel
from tests.support.staff_workflow_host import (
    IMPORTER,
    INDEX,
    PREVIEW,
    UPLOAD,
    mount_staff_workflow_host,
)
from tests.support.staff_workflow_qualification_journey import records

ROOT = "/api/work/staff-cases"
SETUP = ROOT + "/setup/collections"


def test_collections_setup_corrects_import_and_confirms_only_the_reviewed_head(
    postgres_database_url, tmp_path
):
    async def journey(connect):
        case = _CASES["collections"]
        models = NoModel()
        clock = FrozenClock(datetime(2026, 12, 7, 10, tzinfo=UTC))
        host = mount_staff_workflow_host(
            connect,
            tmp_path,
            clock=clock,
            staff_channel="web",
            ask_model=models,
            work_model=models,
            author_model=models,
            sources=("company-records",),
            staff=tuple(case["staff"]),
            staff_workflow_presets={
                "collections": StaffPresetInputs.model_validate(
                    {
                        "sources": {
                            filename: {"resource_id": "company-records", "artifact_id": filename}
                            for filename in case["fresh"]
                        },
                        "staff": {"sales": "sales"},
                    }
                ),
            },
        )
        owner_config = host.reviewed.config
        importer_config = LocalWorkConfig(
            policy_id="signed-source-importer",
            policy_version=1,
            workflow_import_only=True,
            deadline=owner_config.deadline,
            max_model_calls=1,
            max_tool_calls=2,
            workspaces=tuple(
                workspace
                for workspace in owner_config.workspaces
                if workspace.resource_id == "company-records"
            ),
            references=tuple(
                mapping
                for mapping in owner_config.references
                if mapping.native_kind == "workspace" and mapping.native_id == "company-records"
            ),
            tools=(INDEX, PREVIEW, UPLOAD),
        )
        roster = CompanyOperators(
            shaurya_workspace=True,
            operators=tuple(
                CompanyOperator(
                    policy=policy,
                    secret_file=Path("unused"),
                    web_staff_questions=role != IMPORTER,
                    workflow_setup_imports=("collections",) if role == IMPORTER else (),
                )
                for role, policy in host.policies.items()
            ),
        )
        configs = [
            owner_config if role == host.owner else importer_config if role == IMPORTER else None
            for role in host.policies
        ]
        validate_jagadamba_roster(roster, configs)
        importer_policy = host.policies[IMPORTER]
        assigned = workflow_importer_setups(roster, configs)[importer_policy.principal.principal_id]
        importer_work = ReviewedCompanyWork(
            connect,
            importer_config,
            importer_policy,
            models,
            clock=clock,
            invoice_tools=True,
            import_targets=frozenset(
                (source.resource_id, source.artifact_id)
                for sources in assigned.values()
                for source in sources.values()
            ),
        )
        semantic_config = SemanticExecutionConfig(
            provider_id="synthetic-staff", model_version="staff-teaching-v1"
        )
        importer_runtime = compose_company_profile(
            connect,
            models,
            importer_policy,
            reviewed_work=importer_work,
            semantic_config=semantic_config,
            goal_gap_config=semantic_config,
            scientific_learning_model=models,
            identity_model=models,
        )
        assert importer_work.installation is not host.work
        assert importer_work.installation.staff_cases is None
        assert importer_runtime.workflow_authoring is None
        owner = await host.session(host.owner, shaurya_workspace=True)
        importer = await host.session(
            IMPORTER,
            shaurya_workspace=True,
            runtime=importer_runtime,
            importer_setups=assigned,
        )
        sales = await host.session("sales", shaurya_workspace=True)

        async def put(session, name, rows, revision=None, *, status=201):
            payload = host.source_payload("company-records", name, rows, revision)
            body, _ = await session(
                "POST", "/api/artifacts", payload.model_dump(mode="json"), status=status
            )
            return body

        async def review(session, setup, request_id, *, status=200):
            body, _ = await session(
                "POST",
                SETUP + "/review",
                {
                    "request_id": request_id,
                    "method": setup["method"],
                    "sources": {source["key"]: source["reference"] for source in setup["sources"]},
                },
                status=status,
            )
            return body

        initial, _ = await owner("GET", SETUP)
        assert initial["can_review"]
        assert all(source["status"] == "missing" for source in initial["sources"])
        assert not any(source["can_import"] for source in initial["sources"])
        import_view, _ = await importer("GET", SETUP)
        assert not import_view["can_review"] and not import_view["recipients"]
        assert all(source["can_import"] for source in import_view["sources"])
        await sales("GET", SETUP, status=403)
        await review(importer, initial, "not-an-operator", status=403)

        aged, bank = case["fresh"]
        bills, payments = (records(case["fresh"][name]) for name in (aged, bank))
        bad_bills = [
            {
                **{k: v for k, v in row.items() if k != "overdue_rupees"},
                "wrong_amount": row["overdue_rupees"],
            }
            for row in bills
        ]
        await put(owner, aged, bad_bills, status=(403, 409))
        await put(importer, "unrelated.csv", bad_bills, status=403)
        await put(importer, aged, bad_bills)
        await put(importer, bank, payments)

        mistaken, _ = await owner("GET", SETUP)
        first = mistaken["sources"][0]
        assert first["status"] == "invalid"
        assert "overdue_rupees" in first["detail"]
        await review(owner, mistaken, "wrong-mapping", status=422)

        await put(importer, aged, bills, 1)
        corrected, _ = await owner("GET", SETUP)
        assert corrected["sources"][0]["reference"]["logical_revision"] == 2
        assert (
            corrected["sources"][0]["sample"]["cells"]["overdue_rupees"]
            == bills[0]["overdue_rupees"]
        )
        assert corrected["recipients"][0]["principal_id"] == "sales"
        assert corrected["channel"] == "web"
        assert "activated" not in corrected
        first_review = await review(owner, corrected, "first-review")
        listed, _ = await owner("GET", ROOT)
        assert listed["subscription_ids"] == []
        questions, _ = await sales("GET", "/api/work/web-staff-questions")
        assert questions["questions"] == []
        await sales("POST", ROOT + "/confirm", {"token": first_review["token"]}, status=403)

        updated_bills = [{**row, "overdue_rupees": "240000"} for row in bills]
        await put(importer, aged, updated_bills, 1, status=409)
        await put(importer, aged, updated_bills, 2)
        await review(owner, corrected, "stale-selection", status=409)
        await owner("POST", ROOT + "/confirm", {"token": first_review["token"]}, status=422)

        current, _ = await owner("GET", SETUP)
        final = await review(owner, current, "current-review")
        assert final["plan"]["opening"]["sources"][0]["source"]["logical_revision"] == 3
        confirmed, _ = await owner("POST", ROOT + "/confirm", {"token": final["token"]})
        assert confirmed["subscription_id"] == final["token"]
        assert confirmed["method"] == current["method"]
        again, _ = await owner("POST", ROOT + "/confirm", {"token": final["token"]})
        assert again == confirmed
        listed, _ = await owner("GET", ROOT)
        assert listed["subscription_ids"] == [final["token"]]

    with ConnectionPool(
        postgres_database_url, min_size=1, max_size=4, reset=reset_pool_connection
    ) as pool:
        asyncio.run(journey(pool.connection))
