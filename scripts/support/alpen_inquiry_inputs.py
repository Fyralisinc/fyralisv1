"""Complete historical inputs and a native current-inquiry continuation fence."""

import hashlib
import json

from fyralis.foundation import ObjectId, RunId


def phase_membership(packet):
    """State support is not the selected conversation inventory."""
    phases = packet.get("phase_original_ids")
    threads = packet.get("complete_threads")
    if not isinstance(phases, dict) or set(phases) != {"initial", "later"} or not threads:
        raise PermissionError("Explicit phase originals and complete-thread membership required")
    sources = {row["evidence_id"]: row for row in packet["sources"]}
    if len(sources) != len(packet["sources"]):
        raise PermissionError("Duplicate original identity")
    selected = {}
    for phase in ("initial", "later"):
        ids = phases[phase]
        if len(ids) != len(set(ids)) or not set(ids) <= sources.keys():
            raise PermissionError("Phase originals must name unique available records")
        selected[phase] = frozenset(ids)
        groups = {}
        for identifier in ids:
            row = sources[identifier]
            attrs = dict(row["attributes"])
            if row["source_locator"].startswith("slack://"):
                key = (
                    row["source_instance_id"],
                    attrs.get("slack_channel_id"),
                    attrs.get("slack_thread_timestamp"),
                )
                if not all(key):
                    raise PermissionError("Slack original lacks native conversation identity")
                groups.setdefault(key, set()).add(identifier)
        declared = {}
        for thread in threads:
            if thread["phase"] != phase:
                continue
            key = (thread["source_instance_id"], thread["channel"], thread["thread"])
            if thread.get("complete") is not True or key in declared:
                raise PermissionError("Thread membership is incomplete or duplicated")
            declared[key] = set(thread["original_ids"])
        if declared != groups:
            raise PermissionError("Actual phase originals do not match complete-thread membership")
    if selected["initial"] & selected["later"]:
        raise PermissionError("Historical withholding phases must not overlap")
    if selected["initial"] | selected["later"] != sources.keys():
        raise PermissionError("Packet originals must all have an explicit phase")
    return selected


def verified_packet(packet_path, source_check_path):
    packet = json.loads(packet_path.read_text())
    phases = phase_membership(packet)
    proof = json.loads(source_check_path.read_text())
    if (
        not all(proof.get(k) is True for k in ("passed", "read_only", "threads_complete"))
        or proof.get("packet_sha256") != hashlib.sha256(packet_path.read_bytes()).hexdigest()
        or proof.get("phase_counts") != {p: len(ids) for p, ids in phases.items()}
    ):
        raise PermissionError("Current source-bound complete-context verification required")
    return packet


def current_checkpoint(app, principal, need):
    """Capture current native meaning; never reconstruct State from an archived seed."""
    snapshot = app.retrieval.freeze_snapshot(
        principal.tenant_id, principal, RunId("inquiry-continuation-checkpoint")
    )
    with app.connect() as c:
        owners = c.execute(
            "SELECT DISTINCT object_id FROM semantic_runs.object_local_state_entry_versions "
            "WHERE tenant_id=%s AND entry_version_id=ANY(%s)",
            (str(principal.tenant_id), list(need.source_entry_version_ids)),
        ).fetchall()
    objects = tuple(sorted({*need.focus_object_ids, *(ObjectId(r[0]) for r in owners)}))
    states = app.object_states.load(principal.tenant_id, principal, snapshot, objects)
    inquiries = app.investigations.read_current(
        principal, (need.resume_investigation_id,) if need.resume_investigation_id else ()
    )
    if need.resume_investigation_id and (not inquiries or inquiries[0].status != "open"):
        raise PermissionError("Continuation requires the accessible current open inquiry")
    knowledge, next_offset = app.capabilities.catalog_page(principal, objects, limit=8)
    return {
        "principal": principal.model_dump(mode="json"),
        "need": need.model_dump(mode="json"),
        "snapshot": snapshot.model_dump(mode="json", exclude={"frozen_at", "scope_id"}),
        "states": states.model_dump(mode="json"),
        "inquiries": [i.model_dump(mode="json") for i in inquiries],
        "knowledge": [v.model_dump(mode="json") for v in knowledge],
        "knowledge_next_offset": next_offset,
    }


def review_current(app, principal, need, checkpoint, command):
    if checkpoint != current_checkpoint(app, principal, need):
        raise PermissionError(
            "Current State/inquiry checkpoint changed; do not restore an older seed"
        )
    result = app.human_inquiries.review(principal, need, command)
    if (
        need.resume_investigation_id
        and result.result.status == "completed"
        and result.investigation_id != need.resume_investigation_id
    ):
        raise AssertionError("Continuation did not retain the original inquiry")
    return result
