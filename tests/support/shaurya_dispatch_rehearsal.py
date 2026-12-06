"""Kite rehearsal inputs and assertions for the shared signed, bounded runner.

This module supplies no worker or provider entry point. The outer qualification runner owns
fresh storage, proof and allowance checks, provider composition, and the ordinary worker lifetime.
"""

from __future__ import annotations

import asyncio
import csv
import re
from base64 import b64decode
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlencode

from fyralis.connectors import normalize_document
from fyralis.evidence import (
    DocumentBlock,
    DocumentBlockKind,
    DocumentEntitlement,
    DocumentOccurrence,
    EntitlementCapability,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import AccessLabel, SourceInstanceId
from fyralis.objects import AddAliasRequest, BindEvidenceRequest, Mention
from fyralis.tools import ArtifactRef
from scripts.serve_shaurya_demo import DEMO_STAFF_NAMES
from tests.support.shaurya_brief_morning import changed_morning_exports
from tests.support.staff_workflow_qualification_journey import records

COMPANY = "Shaurya Cement (synthetic Dispatch trial)"
CASE_KEY = ("W90", "2")
GATE = "gate-loads.csv"
RECEIVER = "receiver-notes.csv"
ORIGINALS = {GATE: "dispatch-gate-register", RECEIVER: "dispatch-receiving-register"}
ROWS = {GATE: (2,), RECEIVER: (5,)}
SIGNED_NOTE = (
    Path(__file__).resolve().parents[1] / "fixtures/shaurya_dispatch/receiver-note-WH-1.csv"
)
DISPATCH, RECEIVING = "dispatch", "receiving"
ROLE_NAMES = {role: DEMO_STAFF_NAMES[role] for role in (DISPATCH, RECEIVING)}
ROSTER_SOURCE = SourceInstanceId("synthetic:dispatch-role-directory:v1")
ROSTER_ENTRY = (
    f"{ROLE_NAMES[DISPATCH]} maintains dispatch gate loads and the carrier movement log. "
    f"{ROLE_NAMES[RECEIVING]} maintains signed receiver notes and their revision register."
)
OPEN_ASK = "What can we establish about Kite shipment W90, line 2?"
UPDATED_ASK = "What do our latest records say about Kite shipment W90, line 2?"
# Held out from the model. This is a reported observation until the accepted original arrives.
RECEIVING_REPLY = (
    f"{COMPANY}: Receiving counted all 800 bags off the truck for W90 line 2. "
    "Our register uses WH-1 "
    "for the signed acceptance. I'll send the signed copy through the receiving register."
)
WORKSPACE = "/api/work/staff-cases/workspace/dispatch"
CASES = "/api/work/staff-cases"
WORK_INBOX = "/api/work/web-staff-questions"
HUMAN_INBOX = "/api/human-questions"


def publish_reviewed_roles(host, owner_role: str, ceo_role: str):
    """Admit the approved role directory for exact existing roster members."""
    owner = host.principals[owner_role]
    runtime = host.runtime
    permitted = (owner_role, ceo_role, *ROLE_NAMES)
    recipients = tuple(sorted({str(host.principals[role].principal_id) for role in permitted}))
    now = host.work.clock.now()
    key = "approved-dispatch-role-directory"
    locator = "fyralis://dispatch-register/role-directory"
    normalized = normalize_document(
        DocumentOccurrence(
            tenant_id=owner.tenant_id,
            source_instance_id=ROSTER_SOURCE,
            document_key=key,
            revision_key="v1",
            revision_order=1,
            title="Dispatch and Receiving responsibilities",
            source_locator=locator,
            source_updated_at=now,
            mime_type="text/plain",
            access=AccessLabel(tenant_id=owner.tenant_id, required_compartments=owner.compartments),
            entitlement=DocumentEntitlement(
                capability=EntitlementCapability.FINE_GRAINED,
                allowed_principal_ids=recipients,
                observed_at=now,
            ),
            raw_content_digest=sha256(ROSTER_ENTRY.encode()).hexdigest(),
            attributes=(("native_signal_type", "staff_role_directory.document.responsibilities"),),
            blocks=(
                DocumentBlock(
                    kind=DocumentBlockKind.PARAGRAPH,
                    text=ROSTER_ENTRY,
                    native_block_id="approved-dispatch-responsibilities",
                    source_locator=locator,
                ),
            ),
        )
    )
    with host.work.connect() as connection, connection.transaction():
        evidence = runtime.evidence.on_connection(connection)
        objects = runtime.objects.on_connection(connection)
        evidence.register_source(
            SourceDescriptor(
                tenant_id=owner.tenant_id,
                source_instance_id=ROSTER_SOURCE,
                descriptor_version=1,
                source_type="dispatch_role_directory",
                semantic_role="Approved dispatch and receiving responsibilities",
                authority_notes="This directory identifies the custodians of dispatch originals.",
                freshness_notes="Each issued directory identifies its approved revision.",
                revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
            )
        )
        accepted = evidence.append_document_revision(normalized, key)
        (original,) = accepted.inserted_evidence
        for role, name in ROLE_NAMES.items():
            object_id = host.policies[role].actor_object_id
            objects.add_alias(
                AddAliasRequest(tenant_id=owner.tenant_id, object_id=object_id, alias=name),
                f"{key}:alias:{role}",
            )
            start = original.candidate.content.index(name)
            bound = objects.bind(
                BindEvidenceRequest(
                    tenant_id=owner.tenant_id,
                    principal=owner,
                    evidence_id=original.evidence_id,
                    mention=Mention(text=name, start=start, end=start + len(name)),
                    resolver_version=key,
                ),
                f"{key}:bind:{role}",
            ).binding
            assert bound is not None and bound.object_ids == (object_id,), bound
    return original


def dispatch_exports(*, signed_receipt: bool = False) -> dict[str, list[dict[str, str]]]:
    """Keep the native Kite line and unrelated receiving rows from the six-workflow fixture."""
    originals = changed_morning_exports()
    gate = [row for row in records(originals[GATE]) if _key(row) == CASE_KEY]
    receiver = records(originals[RECEIVER])
    (note,) = [row for row in receiver if _key(row) == CASE_KEY]
    assert len(gate) == 1 and gate[0]["carrier"] == "Kite" and gate[0]["shipped"] == "800"
    assert note["note"] == "WH-1" and note["unloaded"] == "800" and note["accepted"] == "300"
    receiver = [row for row in receiver if _key(row) != CASE_KEY]
    if signed_receipt:
        with SIGNED_NOTE.open(newline="") as original:
            (replacement,) = csv.DictReader(original)
        assert replacement == (note | {"accepted": "800"})
        receiver.append(replacement)
    return {GATE: gate, RECEIVER: receiver}


def _key(row: dict[str, str]) -> tuple[str, str]:
    return row["shipment"], row["product_line"]


async def upload_original(host, importer, filename, rows, *, previous=None) -> ArtifactRef:
    """Use the signed importer to accept the exact source revision."""
    request = host.source_payload(ORIGINALS[filename], filename, rows, expected_revision=previous)
    issued, _ = await importer(
        "POST",
        "/api/artifacts",
        request.model_dump(mode="json"),
        status=201,
    )
    ref = ArtifactRef.model_validate(issued["artifact"])
    assert ref.artifact_id == filename and ref.resource_id == ORIGINALS[filename]
    assert ref.logical_revision == (1 if previous is None else previous + 1)
    assert ref.sha256 == sha256(b64decode(request.data_base64)).hexdigest()
    assert ref.evidence_id and ref.payload_digest
    return ref


async def activate_dispatch(operator) -> str:
    setup_path = CASES + "/setup/dispatch"
    setup, _ = await operator("GET", setup_path)
    review, _ = await operator(
        "POST",
        setup_path + "/review",
        {
            "request_id": "kite-w90-native-dispatch-setup",
            "method": setup["method"],
            "sources": {item["key"]: item["reference"] for item in setup["sources"]},
        },
    )
    subscription, _ = await operator("POST", CASES + "/confirm", {"token": review["token"]})
    return subscription["subscription_id"]


async def inspect_dispatch(operator, outsider, sid: str, originals, *, signed_receipt: bool):
    """Read the exact current record and contributing originals through the signed workspace."""
    listing, _ = await operator("GET", WORKSPACE + "?" + urlencode({"subscription_id": sid}))
    (row,) = [item for item in listing["domain"]["records"] if tuple(item["key"]) == CASE_KEY]
    selector = {"subscription_id": sid, "case_id": row["id"]}
    location = WORKSPACE + "?" + urlencode(selector)
    detail, _ = await operator("GET", location)
    await outsider("GET", location, status=403)
    assert detail["selected_record"] == row and not detail["stale"], detail
    assert row["status"] == ("reconciled" if signed_receipt else "missing_receipt"), row
    cells = {item["id"]: (item["value"], item["unit"]) for item in row["cells"]}
    assert cells["shipped"] == ("800", "bags")
    assert tuple(cells[key][0] for key in ("unloaded", "accepted", "awaiting_acceptance")) == (
        ("800", "800", "0") if signed_receipt else (None, None, None)
    ), row
    assert not row["work_ids"], row
    scope = selector | {"snapshot_id": detail["snapshot_id"]}
    contributors = {item["artifact_id"]: item for item in row["source_refs"] if item["row_numbers"]}
    assert set(contributors) == ({GATE, RECEIVER} if signed_receipt else {GATE}), row
    opened = {}
    for name, item in contributors.items():
        ref = originals[name]
        assert tuple(item["row_numbers"]) == ROWS[name], item
        assert (item["evidence_id"], item["logical_revision"]) == (
            ref.evidence_id,
            ref.logical_revision,
        )
        query = urlencode({"subscription_id": sid, "snapshot_id": scope["snapshot_id"]})
        path = f"{WORKSPACE}/cases/{row['id']}/evidence/{ref.evidence_id}?{query}"
        original, _ = await operator("GET", path)
        await outsider("GET", path, status=403)
        assert original["evidence_id"] == ref.evidence_id
        assert original["content"].startswith(f"{name}\nAccepted revision {ref.logical_revision}\n")
        expected = (
            ("carrier: Kite", "shipped: 800")
            if name == GATE
            else ("note: WH-1", "unloaded: 800", "accepted: 800")
        )
        assert all(marker in original["content"] for marker in (*expected, "shipment: W90"))
        assert [line for line in original["content"].splitlines() if line.startswith("Row ")] == [
            f"Row {position}" for position in ROWS[name]
        ]
        opened[name] = {"path": path, "source": original}
    return {"record": row, "scope": scope, "coverage": detail["coverage"], "originals": opened}


async def assert_no_dispatch_work(operator, participants, sid: str):
    """Prove the missing receipt did not create a parallel Work inquiry."""
    state, _ = await operator("GET", CASES + "/" + sid)
    assert not [case for case in state["cases"] if tuple(case["key"]) == CASE_KEY], state
    for request in participants:
        inbox, _ = await request("GET", WORK_INBOX)
        assert not inbox["questions"], inbox


async def await_receiving_learning_question(
    receiver,
    recipient_object_id: str,
    *,
    seconds: float,
):
    """Observe a genuine native inbox delivery while the ordinary workers are running."""
    async with asyncio.timeout(seconds):
        while True:
            body, _ = await receiver("GET", HUMAN_INBOX)
            candidates = [
                item for item in body["items"] if re.search(r"\bW90\b", item["question"], re.I)
            ]
            if candidates:
                (card,) = candidates
                question = card["question"]
                assert re.search(
                    r"\b(?:product\s+)?line\s*(?:#|no\.?\s*)?2\b|\bW90\s*/\s*2\b", question, re.I
                ), card
                assert re.search(r"\b(?:signed|signature|accepted|acceptance)\b", question, re.I), (
                    card
                )
                assert re.search(
                    r"\b(?:receipt|note|record|register|acceptance|accepted|quantity|bags)\b",
                    question,
                    re.I,
                ), card
                assert card["investigation_id"]
                assert card["human_question"]["recipient_object_id"] == recipient_object_id
                return card
            await asyncio.sleep(0.25)


async def sign_receiving_reply(receiver, wrong_actor, card):
    """Keep the original response attributed and verify exact replay and recipient denial."""
    path = f"{HUMAN_INBOX}/{card['question_id']}/replies"
    text = {"command_id": "receiving-w90-signed-reply", "response_text": RECEIVING_REPLY}
    await wrong_actor("POST", path, text, status=403)
    issued, _ = await receiver("POST", path, text)
    replay, _ = await receiver("POST", path, text)
    assert issued["investigation_id"] == card["investigation_id"]
    assert replay["replayed"] and replay["evidence_id"] == issued["evidence_id"], replay
    return issued
