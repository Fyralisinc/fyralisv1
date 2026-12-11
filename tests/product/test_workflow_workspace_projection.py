"""Signed workspace projection over an installed native staff case."""

import asyncio
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from urllib.parse import urlencode

import pytest
from psycopg_pool import ConnectionPool

from fyralis.app.database_scope import reset_pool_connection
from fyralis.app.staff_case_activation import ReviewPending
from fyralis.app.staff_preset_runtime import StaffPresetInputs
from fyralis.connectors.operations.workflow_records import RECORDS_CHECK
from fyralis.foundation import FrozenClock
from fyralis.product.workflow_workspace import WorkflowWorkspace
from fyralis.tools import ArtifactRef, PostgresToolAuthority
from tests.product.test_staff_workflow_presets import _CASES, NoModel, _start
from tests.support.staff_workflow_host import IMPORTER, mount_staff_workflow_host
from tests.support.staff_workflow_qualification_journey import records, upload_set


def test_signed_workspace_reopens_the_same_case_after_accepted_source_revision(
    postgres_database_url,
    tmp_path,
):
    async def journey(connect):
        example = _CASES["collections"]
        clock = FrozenClock(datetime(2026, 12, 7, 10, tzinfo=UTC))
        model = NoModel()
        host = mount_staff_workflow_host(
            connect,
            tmp_path,
            clock=clock,
            ask_model=model,
            work_model=model,
            author_model=model,
            sources=("company-records",),
            staff=tuple(example["staff"]),
            staff_workflow_presets={
                "collections": StaffPresetInputs.model_validate(
                    {
                        "sources": {
                            file: {"resource_id": "company-records", "artifact_id": "fresh-" + file}
                            for file in example["fresh"]
                        },
                        "staff": {
                            role: role for role in example["business_checks"]["required_roles"]
                        },
                    }
                )
            },
        )
        owner = await host.session(host.owner, shaurya_workspace=True)
        legacy = await host.session(host.owner)
        other = await host.session(example["staff"][0], shaurya_workspace=True)
        importer = await host.session(IMPORTER)
        principal = host.principals[host.owner]
        base = "/api/work/staff-cases"
        workspace = base + "/workspace"
        page = workspace + "/collections"

        def source_url(snapshot, evidence_id, selection=None, subscription_id=None):
            scope = "coverage" if selection is None else f"cases/{selection}"
            query = urlencode(
                {
                    "subscription_id": subscription_id or snapshot["subscription_id"],
                    "snapshot_id": snapshot["snapshot_id"],
                }
            )
            return f"{page}/{scope}/evidence/{evidence_id}?{query}"

        await legacy("GET", workspace, status=404)
        index, _ = await owner("GET", workspace)
        assert {row["kind"] for row in index["workflows"]} == {
            "collections",
            "orders",
            "lost_sales",
            "dispatch",
            "management",
            "daily",
        }
        collections = next(row for row in index["workflows"] if row["kind"] == "collections")
        assert collections["status"] == "setup_required" and collections["setup_available"]
        assert not collections["subscriptions"]
        empty, _ = await owner("GET", page)
        assert empty["coverage"] == "unknown" and not empty["cases"] and not empty["snapshot_id"]
        assert (await other("GET", workspace))[0]["workflows"] == []

        originals = await upload_set(host, importer, example["fresh"], "fresh")
        preview = (await _start(owner, "collections"))["staff_case_preview"]
        subscription = (await owner("POST", base + "/confirm", {"token": preview["token"]}))[0]
        sid = subscription["subscription_id"]
        selected = "?" + urlencode({"subscription_id": sid})
        await other("GET", page + selected, status=403)
        await owner("GET", workspace + "/orders" + selected, status=403)
        unattended = (await owner("GET", page + selected))[0]
        assert not unattended["cases"]
        record = next(
            row
            for row in unattended["domain"]["records"]
            if row["key"] == example["expected"]["key"]
        )
        source_selector = "?" + urlencode(
            {
                "subscription_id": sid,
                "case_id": record["source_record_id"],
            }
        )
        source_only = (await owner("GET", page + source_selector))[0]
        assert source_only["selected_record"] == record
        assert source_only["selected_case"] is None
        assert source_only["selection_id"] == record["source_record_id"]
        assert source_only["snapshot_id"] != unattended["snapshot_id"]
        invoice_proof = originals["aged-bills.csv"].evidence_id
        await owner("GET", f"/api/evidence/{invoice_proof}", status=403)
        original_path = source_url(source_only, invoice_proof, source_only["selection_id"])
        original, _ = await owner("GET", original_path)
        assert original["evidence_id"] == invoice_proof
        assert all(text in original["content"] for text in ("Row 2", "Cobalt", "F-73", "235000"))
        assert all(text not in original["content"] for text in ("Fir", "F-72", "Reed", "F-71"))
        await other("GET", original_path, status=403)
        foreign_source = source_url(source_only, "foreign", source_only["selection_id"])
        await owner("GET", foreign_source, status=404)
        coverage, _ = await owner("GET", source_url(unattended, invoice_proof))
        assert coverage["evidence_id"] == invoice_proof
        assert "fresh-aged-bills.csv" in coverage["content"]
        assert "235000" not in coverage["content"] and "F-73" not in coverage["content"]
        await owner("GET", source_url(source_only, invoice_proof), status=409)
        projection = WorkflowWorkspace(
            host.work.staff_cases,
            reporting_timezone=source_only["reporting_timezone"],
        )
        resolved = projection.resolve_ask(
            principal,
            sid,
            source_only["snapshot_id"],
            record["source_record_id"],
        )
        assert resolved.selected_case is None
        assert resolved.selected_record.id == record["id"]
        assert not (await owner("GET", "/api/work"))[0]["items"]

        host.work.staff_cases.poll(principal)
        native = (await owner("GET", base + "/" + sid))[0]["cases"][0]
        case_id = native["case_id"]
        exact = "?" + urlencode({"subscription_id": sid, "case_id": case_id})
        opened = (await owner("GET", page + exact))[0]
        assert opened["subscription_id"] == sid and opened["coverage"] == "current"
        assert case_id in opened["active_case_ids"]
        assert opened["selected_case"]["case_id"] == case_id
        reconciled_identity = (await owner("GET", page + source_selector))[0]
        assert reconciled_identity["selected_case"]["case_id"] == case_id
        assert (
            reconciled_identity["selected_record"]["source_record_id"] == record["source_record_id"]
        )
        with pytest.raises(ReviewPending):
            projection.resolve_ask(
                principal,
                sid,
                source_only["snapshot_id"],
                record["source_record_id"],
            )
        assert (
            projection.resolve_ask(
                principal,
                sid,
                None,
                record["source_record_id"],
            ).selected_case.case_id
            == case_id
        )
        assert opened["selected_case"]["work_ids"] == native["work_ids"]
        assert {ref["evidence_id"] for ref in opened["selected_case"]["evidence"]} <= {
            ref.evidence_id for ref in originals.values()
        }
        assert opened["selected_case"]["evidence"] and all(
            ref["rows"] for ref in opened["selected_case"]["evidence"]
        )
        native_original_path = source_url(opened, invoice_proof, case_id)
        native_original, _ = await owner("GET", native_original_path)
        assert native_original["content"] == original["content"]
        await owner("GET", original_path, status=409)
        overview_pin = (await owner("GET", page + selected))[0]["snapshot_id"]
        assert overview_pin != opened["snapshot_id"]
        with pytest.raises(ReviewPending):
            projection.resolve_ask(principal, sid, overview_pin, case_id)
        assert (
            projection.resolve_ask(
                principal,
                sid,
                opened["snapshot_id"],
                case_id,
            ).selected_case.case_id
            == case_id
        )
        await owner("GET", page + selected + "&case_id=foreign", status=404)

        filename, movement = example["revisions"][0]
        dataset = deepcopy(example["fresh"])
        dataset[filename].append(movement)
        previous = originals[filename]
        upload = host.source_payload(
            previous.resource_id,
            previous.artifact_id,
            records(dataset[filename]),
            previous.logical_revision,
        )
        replacement = ArtifactRef.model_validate(
            (
                await importer(
                    "POST",
                    "/api/artifacts",
                    upload.model_dump(mode="json"),
                    status=201,
                )
            )[0]["artifact"]
        )
        stale = (await owner("GET", page + exact))[0]
        assert stale["stale"] and stale["selected_case"]["status"] == "unknown"
        assert not stale["selected_case"]["evidence"]
        await owner("GET", native_original_path, status=409)
        assert (await owner("GET", base + "/" + sid))[0]["cases"][0] == native
        with pytest.raises(ReviewPending):
            projection.resolve_ask(principal, sid, opened["snapshot_id"], case_id)

        host.work.staff_cases.poll(principal)
        corrected = (await owner("GET", page + exact))[0]
        assert corrected["coverage"] == "current" and not corrected["stale"]
        assert corrected["source_revision"] != opened["source_revision"]
        assert corrected["snapshot_id"] != opened["snapshot_id"]
        assert corrected["selected_case"]["case_id"] == case_id
        assert replacement.evidence_id in {ref["evidence_id"] for ref in corrected["sources"]}
        updated_source_path = source_url(corrected, replacement.evidence_id, case_id)
        revised_original, _ = await owner("GET", updated_source_path)
        assert movement[2] in revised_original["content"]
        assert "F-69" not in revised_original["content"]
        await owner("GET", source_url(corrected, previous.evidence_id, case_id), status=404)

        before_version = host.work.work.read_saved(principal, native["work_ids"][-1]).version
        clock._instant += timedelta(hours=2)
        refreshed = (await owner("GET", page + exact))[0]
        assert refreshed["snapshot_id"] != corrected["snapshot_id"]
        await owner("GET", updated_source_path, status=409)
        with pytest.raises(ReviewPending):
            projection.resolve_ask(principal, sid, corrected["snapshot_id"], case_id)
        after_version = host.work.work.read_saved(principal, native["work_ids"][-1]).version
        assert after_version == before_version

        other_preview = (await _start(owner, "collections", request_id="separate-installation"))[
            "staff_case_preview"
        ]
        second = (await owner("POST", base + "/confirm", {"token": other_preview["token"]}))[0]
        assert second["subscription_id"] != sid
        unselected = (await owner("GET", page))[0]
        assert unselected["subscription_id"] is None and len(unselected["subscriptions"]) == 2
        second_selector = urlencode(
            {
                "subscription_id": second["subscription_id"],
                "case_id": case_id,
            }
        )
        await owner("GET", page + "?" + second_selector, status=404)
        other_subscription_source = source_url(
            opened,
            invoice_proof,
            case_id,
            subscription_id=second["subscription_id"],
        )
        await owner("GET", other_subscription_source, status=404)
        await owner("GET", page + selected + "&subscription_id=" + sid, status=422)
        beyond_page = (await owner("GET", page + exact + "&offset=25"))[0]
        assert not beyond_page["cases"] and beyond_page["selected_case"]["case_id"] == case_id

        issuer = host.principals[IMPORTER]
        authority = PostgresToolAuthority(
            connect,
            can_manage=lambda p, tenant: p == issuer and tenant == issuer.tenant_id,
            publication_fence=host.work.authority.publication_fence,
        )
        grant = authority.grant(principal, RECORDS_CHECK)
        narrowed = grant.model_copy(update={"resource_ids": frozenset()})
        authority.put_grant(issuer, narrowed, expected=grant)
        await owner("GET", page + selected, status=403)
        refreshed_original_path = source_url(refreshed, invoice_proof, case_id)
        await owner("GET", refreshed_original_path, status=403)
        denied = (await owner("GET", workspace))[0]["workflows"][0]
        assert denied["kind"] == "collections" and not denied["subscriptions"]
        authority.put_grant(issuer, grant, expected=narrowed)
        assert (await owner("GET", page + exact))[0]["selected_case"]["case_id"] == case_id
        restored_original, _ = await owner("GET", refreshed_original_path)
        assert restored_original["content"] == original["content"]

    with ConnectionPool(
        postgres_database_url, min_size=2, max_size=12, reset=reset_pool_connection
    ) as pool:
        pool.wait(timeout=15)
        asyncio.run(journey(pool.connection))


def test_partial_workflow_coverage_allows_only_the_selected_current_count_rows(
    postgres_database_url,
    tmp_path,
):
    async def journey(connect):
        example = _CASES["daily"]
        model = NoModel()
        host = mount_staff_workflow_host(
            connect,
            tmp_path,
            clock=FrozenClock(datetime(2026, 12, 7, 10, tzinfo=UTC)),
            ask_model=model,
            work_model=model,
            author_model=model,
            sources=("company-records",),
            staff=tuple(example["staff"]),
            staff_workflow_presets={
                "daily": StaffPresetInputs.model_validate(
                    {
                        "sources": {
                            file: {"resource_id": "company-records", "artifact_id": file}
                            for file in example["fresh"]
                        },
                        "staff": {
                            role: role for role in example["business_checks"]["required_roles"]
                        },
                    }
                )
            },
        )
        for name, table in example["fresh"].items():
            host.source("company-records", name, records(table))
        owner = await host.session(host.owner, shaurya_workspace=True)
        other = await host.session(example["staff"][0], shaurya_workspace=True)
        preview = (await _start(owner, "daily"))["staff_case_preview"]
        activated, _ = await owner(
            "POST", "/api/work/staff-cases/confirm", {"token": preview["token"]}
        )
        sid = activated["subscription_id"]
        host.work.staff_cases.poll(host.principals[host.owner])
        base = "/api/work/staff-cases/workspace/daily"
        overview, _ = await owner("GET", base + "?" + urlencode({"subscription_id": sid}))
        record = next(row for row in overview["domain"]["records"] if row["key"] == ["Rewa", "D9"])
        for selector in (record["source_record_id"], record["native_case_id"]):
            assert selector
            selected = urlencode({"subscription_id": sid, "case_id": selector})
            detail, _ = await owner("GET", base + "?" + selected)
            assert not detail["stale"] and detail["coverage"] == "unknown"
            source = next(
                ref
                for ref in detail["selected_record"]["source_refs"]
                if ref["artifact_id"] == "physical-survey.csv"
            )
            assert source["row_numbers"] == [2]
            query = urlencode({"subscription_id": sid, "snapshot_id": detail["snapshot_id"]})
            path = f"{base}/cases/{selector}/evidence/{source['evidence_id']}?{query}"
            original, _ = await owner("GET", path)
            assert all(text in original["content"] for text in ("Row 2", "Rewa", "C8", "363"))
            assert "Other" not in original["content"] and "C9" not in original["content"]
            await other("GET", path, status=403)
            await owner("GET", path.replace(detail["snapshot_id"], "expired"), status=409)
            await owner("GET", path.replace(source["evidence_id"], "unlinked"), status=404)
            await owner(
                "GET", f"{base}/coverage/evidence/{source['evidence_id']}?{query}", status=409
            )
            with pytest.raises(ReviewPending):
                WorkflowWorkspace(host.work.staff_cases).resolve_ask(
                    host.principals[host.owner],
                    sid,
                    detail["snapshot_id"],
                    selector,
                )

        updated_rows = records(example["fresh"]["physical-survey.csv"])
        updated_rows[0]["counted_tonnes"] = "364"
        replacement = host.source(
            "company-records", "physical-survey.csv", updated_rows, expected_revision=1
        )
        await owner("GET", path, status=409)
        host.work.staff_cases.poll(host.principals[host.owner])
        reread, _ = await owner("GET", base + "?" + selected)
        assert not reread["stale"] and reread["coverage"] == "unknown"
        latest = urlencode({"subscription_id": sid, "snapshot_id": reread["snapshot_id"]})
        current_source, _ = await owner(
            "GET",
            f"{base}/cases/{selector}/evidence/{replacement.evidence_id}?{latest}",
        )
        assert "Accepted revision 2" in current_source["content"]
        assert "364" in current_source["content"] and "C9" not in current_source["content"]

    with ConnectionPool(
        postgres_database_url, min_size=1, max_size=6, reset=reset_pool_connection
    ) as pool:
        pool.wait(timeout=15)
        asyncio.run(journey(pool.connection))
