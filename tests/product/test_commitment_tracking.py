"""A forwarded meeting note enters Ask and becomes assigned, verifiable Work."""

import asyncio
import os
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
from psycopg_pool import ConnectionPool

from fyralis.app.commitment_tracking import (
    CommitmentMember,
    CommitmentTracking,
    SuggestedCommitment,
)
from tests.product.test_management_commitment_probe import (
    INPUT_DIR,
    NOW,
    _intake,
)
from tests.support.analytics_host import mount, signed_analytics_session


@pytest.mark.skipif(
    f'"{INPUT_DIR}" not in __import__("os").environ', reason="Requires synthetic speech fixture"
)
def test_signed_commitment_tracking(tmp_path, postgres_database_url, pytestconfig):
    source = Path(os.environ[INPUT_DIR])
    note = (source / "meeting-note.txt").read_text().strip()
    now = SimpleNamespace(value=datetime(2026, 12, 2, 10, tzinfo=UTC))
    calls = []

    def fixture_reader(*, text, local_date, instructions):
        calls.append(text)
        return (
            SuggestedCommitment(
                owner="Maya",
                action="Upload the signed supplier register",
                due_date=date(2026, 12, 4),
                proof="Signed supplier register and dated upload receipt",
            ),
        )

    with ConnectionPool(postgres_database_url, min_size=0, max_size=8, open=False) as pool:
        installation = mount(pool.connection, tmp_path)
        _, audio_id, intake = _intake(
            installation,
            pool.connection,
            (source / "meeting.wav").read_bytes(),
            note,
            lambda _: None,
            tmp_path,
            return_review=True,
        )
        plugin = pytestconfig.pluginmanager.get_plugin("commitment-tracking-live")
        service = CommitmentTracking(
            pool.connection,
            installation.issuer.tenant_id,
            intake,
            (
                CommitmentMember(
                    principal_id=str(installation.issuer.principal_id), name="Manager", lead=True
                ),
                CommitmentMember(principal_id="jagadamba-analytics-executive-1", name="Maya"),
            ),
            plugin.reader if plugin else fixture_reader,
            clock=lambda: now.value,
        )

        async def run():
            async def session(role):
                return await signed_analytics_session(
                    installation,
                    tmp_path,
                    role,
                    None,
                    commitment_tracking=service,
                )

            lead, maya, unrelated = [
                await session(role) for role in ("importer", "executive-1", "limited")
            ]
            sources, _ = await lead("GET", "/api/ask/commitments")
            assert {item["event_id"] for item in sources["sources"]} == {audio_id, "2" * 64}
            await maya("GET", "/api/ask/commitments", status=403)
            await unrelated("GET", "/api/work/commitments", status=403)
            draft, _ = await lead("POST", "/api/ask/commitments", {"event_id": audio_id})
            assert len(draft["items"]) == 1 and draft["items"][0]["owner"].casefold() == "maya", (
                draft
            )
            assert draft["items"][0]["due_date"] == "2026-12-04", draft
            reopened, _ = await lead("POST", "/api/ask/commitments", {"event_id": audio_id})
            assert reopened == draft
            text_draft, _ = await lead("POST", "/api/ask/commitments", {"event_id": "2" * 64})
            assert (
                len(text_draft["items"]) == 1
                and text_draft["items"][0]["owner"].casefold() == "maya"
            )
            if not plugin:
                assert (
                    len(calls) == 2
                    and calls[0].startswith("Management meeting")
                    and calls[1] == note
                )

            edited = {
                "principal_id": "jagadamba-analytics-executive-1",
                "action": draft["items"][0]["action"],
                "due_date": draft["items"][0]["due_date"],
                "proof": draft["items"][0]["proof"],
            }
            confirm = f"/api/work/commitments/{draft['draft_id']}/confirm"
            await maya("POST", confirm, {"items": [edited]}, status=403)
            await lead(
                "POST", confirm, {"items": [{**edited, "principal_id": "unissued"}]}, status=400
            )
            await lead("POST", confirm, {"items": [edited, edited]}, status=400)
            tasks, _ = await lead("POST", confirm, {"items": [edited]})
            replay, _ = await lead("POST", confirm, {"items": [edited]})
            assert replay == tasks
            await lead(
                "POST",
                confirm,
                {"items": [{**edited, "proof": "Changed confirmation"}]},
                status=409,
            )
            (task,) = tasks["tasks"]
            task_url = f"/api/work/commitments/{task['task_id']}"
            view, _ = await maya("GET", "/api/work/commitments")
            assert view["tasks"] == [task] and task["reminder"] == "upcoming"
            now.value = datetime(2026, 12, 4, 1, tzinfo=UTC)
            view, _ = await (await session("executive-1"))("GET", "/api/work/commitments")
            assert view["tasks"][0]["reminder"] == "due"
            await unrelated("POST", task_url + "/report", {}, status=403)
            claim, _ = await maya("POST", task_url + "/report", {})
            assert claim["status"] == "reported" and claim["reminder"] == "due"
            await maya(
                "POST",
                task_url + "/verify",
                {"evidence": "Opened upload receipt R-412"},
                status=403,
            )
            await lead("POST", task_url + "/verify", {"evidence": "done"}, status=400)
            proved, _ = await lead(
                "POST",
                task_url + "/verify",
                {
                    "evidence": "Reviewed the signed register and upload receipt R-412 dated December 4",
                },
            )
            assert proved["status"] == "verified" and proved["reminder"] is None
            assert proved["verified_by"] == str(installation.issuer.principal_id)
            final, _ = await (await session("executive-1"))("GET", "/api/work/commitments")
            assert final["tasks"][0]["status"] == "verified"
            if plugin:
                plugin.witness({"voice_draft": draft, "text_draft": text_draft, "final": final})

        asyncio.run(run())
