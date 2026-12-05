"""Work history keeps exact approvals and versions without copying the current frame."""

import json
from datetime import timedelta

from fyralis.execution import PostgresWorkStore, WorkDecision, WorkWait
from tests.execution.test_goal_completion import goal_company as goal_company
from tests.execution.test_runner import frame
from tests.execution.test_work import service
from tests.execution.test_work import work_database as work_database
from tests.product.test_goal_work_boundary_recovery import completed_approved_intervention
from tests.support.goal_work_loop import APPLY
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import NOW, P


def test_mixed_work_history_resumes_and_reopens_exact_control_versions(work_database, request):
    wait = WorkWait(
        key="owner",
        reason="human_decision",
        question="Who owns the next review?",
        expires_at=NOW + timedelta(minutes=10),
    )
    work, _, _ = service(work_database, [WorkDecision(kind="wait", wait=wait)])
    properties = request.node.user_properties
    work_request = frame(command_id="storage-compat").request
    submitted = work.submit(P, work_request)
    with work_database() as conn:
        (fresh,) = conn.execute(
            "SELECT frame_json FROM tool_execution.work_events WHERE work_id=%s AND version=1",
            (work_request.command_id,),
        ).fetchone()
        assert json.loads(fresh) == {"event_format": "facts-v1", "status": "queued"}
        properties.extend(
            [
                ("old_submission_bytes", len(submitted.model_dump_json().encode())),
                ("new_submission_bytes", len(fresh.encode())),
            ]
        )
        # Restore the exact full-frame submission shape written by the older release.
        conn.execute(
            "UPDATE tool_execution.work_events SET frame_json=%s WHERE work_id=%s AND version=1",
            (submitted.model_dump_json(), work_request.command_id),
        )
    waiting = work.tick(P, work_request.command_id)
    assert waiting.status == "waiting"
    reply = dict(
        command_id="owner",
        expected_version=waiting.version,
        kind="reply",
        wait_key="owner",
        message="Operations",
    )
    resumed = work.control(P, work_request.command_id, **reply)
    with work_database() as conn:
        (new_result,) = conn.execute(
            "SELECT result_json FROM tool_execution.work_commands "
            "WHERE work_id=%s AND command_id='owner'",
            (work_request.command_id,),
        ).fetchone()
        assert json.loads(new_result) == {"version": resumed.version}
        properties.extend(
            [
                ("old_reply_bytes", len(resumed.model_dump_json().encode())),
                ("new_reply_bytes", len(new_result.encode())),
            ]
        )
        conn.execute(
            "UPDATE tool_execution.work_commands SET result_json=%s "
            "WHERE work_id=%s AND command_id='owner'",
            (resumed.model_dump_json(), work_request.command_id),
        )
    cold, _, model = service(work_database, [])
    cancel = dict(
        command_id="stop", expected_version=resumed.version, kind="cancel", message="Done"
    )
    stopped = cold.control_response(P, work_request.command_id, **cancel)
    recovered = cold.control_response(P, work_request.command_id, **reply)
    assert recovered.acknowledgement.committed_version == resumed.version
    assert recovered.work == stopped.work
    assert cold.control_response(P, work_request.command_id, **cancel) == stopped
    assert cold.read(P, work_request.command_id).request == submitted.request
    assert not model.contexts
    with work_database() as conn:
        events = conn.execute(
            "SELECT version,frame_json FROM tool_execution.work_events "
            "WHERE work_id=%s ORDER BY version",
            (work_request.command_id,),
        ).fetchall()
        assert [v for v, _ in events] == list(range(1, stopped.work.version + 1))
        assert events[0][1] == submitted.model_dump_json()
        assert all(set(json.loads(raw)) == {"event_format", "status"} for _, raw in events[1:])
        assert cold.store.read_event_facts(events[0][1]).status == "queued"
        assert cold.store.read_event_facts(events[-1][1]).status == "cancelled"


def test_goal_approval_reopens_identically_from_full_and_compact_work_history(
    goal_company,
    tmp_path,
    monkeypatch,
    request,
):
    written = {}
    write = PostgresWorkStore._write

    def record(self, conn, principal, old, frame, event, **kwargs):
        saved = write(self, conn, principal, old, frame, event, **kwargs)
        if event == "native_decision":
            written["wait"], written["approved"] = old["frame"], saved
        return saved

    monkeypatch.setattr(PostgresWorkStore, "_write", record)
    _, host, p, _, coordinator, state, _, effects, _ = completed_approved_intervention(
        goal_company,
        tmp_path,
    )
    current = host.work.read_saved(p, state.work_id)
    action = next(r for r in current.results if r.tool == APPLY)
    receipt = coordinator._approval_receipt(p, current, action)
    assert receipt is not None and receipt.approval_frame_version == written["approved"].version
    with host.connect() as conn:
        command = "consume:" + receipt.decision_id
        (raw,) = conn.execute(
            "SELECT result_json FROM tool_execution.work_commands "
            "WHERE work_id=%s AND command_id=%s",
            (state.work_id, command),
        ).fetchone()
        assert set(json.loads(raw)) == {
            "approval_format",
            "version",
            "request",
            "pending",
            "inputs",
            "results",
            "invalidated_commands",
        }
        assert json.loads(raw)["approval_format"] == "basis-v1"
        (facts,) = conn.execute(
            "SELECT frame_json FROM tool_execution.work_events WHERE work_id=%s AND version=%s",
            (state.work_id, written["wait"].version),
        ).fetchone()
        old = host.work.store.read_event_facts(written["wait"].model_dump_json())
        assert old == host.work.store.read_event_facts(facts)
        assert old.revision_wait.decision_id == receipt.decision_id
        assert old.revision_wait.matches(current.request)
        assert len(facts) < len(written["wait"].model_dump_json())
        assert len(raw) < len(written["approved"].model_dump_json())
        request.node.user_properties.extend(
            [
                ("old_approval_bytes", len(written["approved"].model_dump_json().encode())),
                ("new_approval_bytes", len(raw.encode())),
                ("old_decision_wait_bytes", len(written["wait"].model_dump_json().encode())),
                ("new_decision_wait_bytes", len(facts.encode())),
            ]
        )
        changed = json.loads(raw)
        assert json.loads(changed["pending"]["arguments_json"]) != {}
        changed["pending"]["arguments_json"] = "{}"
        conn.execute(
            "UPDATE tool_execution.work_commands SET result_json=%s "
            "WHERE work_id=%s AND command_id=%s",
            (json.dumps(changed), state.work_id, command),
        )
    assert coordinator._approval_receipt(p, current, action) is None
    with host.connect() as conn:
        conn.execute(
            "UPDATE tool_execution.work_commands SET result_json=%s "
            "WHERE work_id=%s AND command_id=%s",
            (written["approved"].model_dump_json(), state.work_id, command),
        )
    assert (
        coordinator._approval_receipt(p, host.work.read_saved(p, state.work_id), action) == receipt
    )
    assert len(json.loads(effects.read_text())) == 1
