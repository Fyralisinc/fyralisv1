"""Verify the Dispatch trial through the separate signed CEO read routes."""

from __future__ import annotations

import re
from urllib.parse import urlencode

from tests.support.shaurya_ceo_workflow_qualification import (
    ExpectedRecord,
    check_citations,
    read_record,
    send_ask,
)
from tests.support.shaurya_dispatch_rehearsal import (
    CASE_KEY,
    GATE,
    OPEN_ASK,
    RECEIVER,
    RECEIVING,
    RECEIVING_REPLY,
    ROLE_NAMES,
    ROWS,
    UPDATED_ASK,
)

THREAD_ID = "ceo-kite-dispatch-qualification"
ANSWER_ID = "ceo-kite-accepted-receipt"
OPENING = ExpectedRecord(
    "dispatch",
    CASE_KEY,
    "missing_receipt",
    {"shipped": "800", "unloaded": None, "accepted": None, "awaiting_acceptance": None},
    {GATE: ROWS[GATE]},
)
ACCEPTED = ExpectedRecord(
    "dispatch",
    CASE_KEY,
    "reconciled",
    {"shipped": "800", "unloaded": "800", "accepted": "800", "awaiting_acceptance": "0"},
    ROWS,
)


class DispatchCEO:
    def __init__(self, owner_object_id: str):
        self.owner_object_id = owner_object_id

    async def opening(self, ceo, outsider, workspace, originals, state):
        result = await self._question(
            ceo,
            outsider,
            workspace,
            originals,
            OPENING,
            "ceo-kite-missing-receipt",
            OPEN_ASK,
        )
        answer = result["answer"]["answer"].casefold()
        assert re.search(r"\b800\b", answer) and re.search(r"ship|dispatch|gate", answer), answer
        assert re.search(r"accept|receipt|sign", answer), answer
        assert re.search(r"unknown|missing|cannot|can.t|no |unverified|unconfirmed", answer), answer
        assert not re.search(r"\b800\s*(?:bags?\s*)?(?:were\s+)?(?:accepted|signed)", answer), (
            answer
        )
        source, _ = await ceo("GET", f"/api/evidence/{state['observation_evidence_id']}")
        await outsider(
            "GET", f"/api/evidence/{state['observation_evidence_id']}", status=(403, 404)
        )
        assert "missing receipt" in source["content"].casefold(), source
        result["observation"] = source
        return result

    async def reconsidered(self, ceo, outsider, initial_state, issued, reply, processing):
        path, understanding = await self._understanding(ceo, outsider, initial_state)
        inquiry = _inquiry(understanding, issued)
        assert inquiry["status"] == "open", inquiry
        references = understanding["inquiry_sources"][issued["investigation_id"]]
        (source_pin,) = [item for item in references if item["evidence_id"] == reply["evidence_id"]]
        assert source_pin["author"] in {ROLE_NAMES[RECEIVING], f"Employee {RECEIVING}"}
        original_path = f"/api/evidence/{reply['evidence_id']}"
        source, _ = await ceo("GET", original_path)
        await outsider("GET", original_path, status=(403, 404))
        assert source["source_locator"].startswith("fyralis://inquiry-answers/"), source
        assert (
            source["content"] == RECEIVING_REPLY and source["evidence_id"] == reply["evidence_id"]
        )
        assert processing["review"]["investigation_id"] == inquiry["investigation_id"]
        return {
            "understanding_path": path,
            "understanding": understanding,
            "original_path": original_path,
            "original": source,
        }

    async def updated(self, ceo, outsider, workspace, originals, outcome, issued):
        result = await self._question(
            ceo,
            outsider,
            workspace,
            originals,
            ACCEPTED,
            ANSWER_ID,
            UPDATED_ASK,
        )
        answer = result["answer"]["answer"].casefold()
        assert re.search(r"\b800\b", answer) and re.search(r"unload|offload", answer), answer
        assert re.search(
            r"\b800\b[^.;]{0,65}(?:signed|accepted)|"
            r"(?:signed|accepted)[^.;]{0,38}\b800\b",
            answer,
        ), answer
        assert not re.search(r"(?:no|zero|0)\s+(?:bags?\s+)?(?:signed|accepted)", answer), answer
        assert re.search(r"\b0\b|\bzero\b|\bnone\b|nothing|no bags|all .*accepted", answer), answer
        note = result["workspace"]["originals"][RECEIVER]["source"]
        assert all(
            token in note["content"] for token in ("note: WH-1", "unloaded: 800", "accepted: 800")
        )
        path, understanding = await self._understanding(ceo, outsider, outcome)
        assert _inquiry(understanding, issued) == outcome["investigation"]["inquiry"]
        result.update({"understanding_path": path, "understanding": understanding})
        return result

    async def cold(self, ceo, outsider, expected, issued, reply):
        thread_path = f"/api/ask/threads/{THREAD_ID}"
        saved, _ = await ceo("GET", thread_path)
        await outsider("GET", thread_path, status=(403, 404))
        (answer,) = [
            message
            for message in saved["messages"]
            if message["conversation_id"] == expected["answer"]["conversation_id"]
        ]
        assert answer["answer"] == expected["answer"]["answer"]
        assert answer["workspace_sources"] == expected["answer"]["workspace_sources"]
        originals = await check_citations(ceo, outsider, answer, (expected["workspace"],))
        understanding, _ = await ceo("GET", expected["understanding_path"])
        await outsider("GET", expected["understanding_path"], status=403)
        assert _inquiry(understanding, issued) == _inquiry(expected["understanding"], issued)
        reply_path = f"/api/evidence/{reply['evidence_id']}"
        original, _ = await ceo("GET", reply_path)
        await outsider("GET", reply_path, status=(403, 404))
        assert original["content"] == RECEIVING_REPLY
        return {
            "thread_path": thread_path,
            "answer": answer,
            "originals": originals,
            "understanding": understanding,
            "reply": original,
        }

    async def _question(self, ceo, outsider, owner_workspace, originals, expected, request, text):
        subscription = owner_workspace["scope"]["subscription_id"]
        workspace = await read_record(
            ceo,
            outsider,
            originals,
            {"dispatch": subscription},
            expected,
        )
        thread = THREAD_ID if request == ANSWER_ID else f"{THREAD_ID}-opening"
        answer = await send_ask(ceo, request, text, thread_id=thread)
        cited = await check_citations(ceo, outsider, answer, (workspace,))
        return {"answer": answer, "workspace": workspace, "originals": cited}

    async def _understanding(self, ceo, outsider, outcome):
        path = "/api/understanding?" + urlencode(
            {
                "owner_object_id": self.owner_object_id,
                "subject_object_id": outcome["subject_object_id"],
            }
        )
        understanding, _ = await ceo("GET", path)
        await outsider("GET", path, status=403)
        return path, understanding


def _inquiry(understanding, issued):
    (inquiry,) = [
        item
        for item in understanding["inquiries"]
        if item["investigation_id"] == issued["investigation_id"]
    ]
    return inquiry
