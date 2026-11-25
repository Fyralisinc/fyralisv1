"""A real commit precedes an injected external-ack loss; no inference is dispatched."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers.native_joint_wire import expand
from fyralis.semantic_loop import reconciliation_request
from scripts.support.assimilation_fail_fast_cases import prepare_case, read_case, run_case


def test_l6_joint_commit_survives_external_ack_loss_and_fresh_process_forbidden_replay(
    connection_factory, postgres_database_url, tmp_path, monkeypatch, record_property
):
    prepared = prepare_case(
        connection_factory, "L6", tmp_path / "postcommit", campaign_id="postcommit-mechanics"
    )
    before = read_case(connection_factory, prepared)

    class NativeDecisions:
        model_version = "campaign-mechanical-decisions-v1"
        supports_identity_selectors = True
        supports_atomic_joint_submission = True
        supports_atomic_joint_staging = True
        requires_core_goal_participation_review = True
        calls = 0

        def propose_atomic_joint_batch(self, request, *args, **kwargs):
            self.calls += 1
            current = reconciliation_request(request, identity_pending=True)
            objects = {item.canonical_name: item.object.token for item in current.object_catalog}
            goal = next(
                item for item in current.goals if "wet-feed dispatch request" in item.desired_state
            )
            evidence = current.trigger_evidence_handles[0].token
            return expand(
                {
                    "identity_batch": None,
                    "response": {
                        "kind": "finalize",
                        "objects": [
                            {
                                "object": objects["Mill B"],
                                "remove": [],
                                "beliefs": [
                                    {
                                        "decision": "current",
                                        "stable_question": "Which feasibility measurements remain?",
                                        "current_answer": "Actual sustained throughput and wet-feed compatibility are "
                                        "unmeasured. Arun Rao will characterize them; the60 t/h request is not yet "
                                        "established feasible.",
                                        "admission_path": "direct_durable",
                                        "consequence": "Retain the measurement gap.",
                                        "basis_evidence_handles": [evidence],
                                        "contextual_objects": [objects["Arun Rao"]],
                                    }
                                ],
                            }
                        ],
                        "goal_updates": [
                            {
                                "operation": "revise",
                                "goal": goal.handle.token,
                                "owner": None,
                                "desired_state": goal.desired_state,
                                "standing": goal.standing,
                                "grounded_objects": [item.token for item in goal.grounded_objects],
                                "contextual_objects": [
                                    item.token for item in goal.contextual_objects
                                ],
                                "basis_evidence": [evidence],
                                "inherit_prior_support": True,
                                "close_reason": None,
                                "reason": "Retain this source's feasibility constraint.",
                            }
                        ],
                        "open_investigations": [
                            {
                                "question": "Is Mill B compatible with the requested wet feed?",
                                "resolution_need": (
                                    "Establish wet-feed compatibility for the requested service."
                                ),
                                "focus_objects": [objects["Mill B"]],
                                "materiality": "Rated throughput alone cannot establish this feasibility.",
                                "seed_evidence_handles": [evidence],
                                "reviewed_investigation_ids": [],
                                "novelty_reason": "The existing inquiry asks sustained throughput; this asks "
                                "the separate wet-feed compatibility condition.",
                                "reuse_investigation_id": None,
                            }
                        ],
                        "investigation_decisions": [],
                    },
                }
            )

        def review_core_goal_participation(self, *args, **kwargs):
            raise AssertionError("Author-only commit called an independent reviewer")

    model = NativeDecisions()
    original_run = SharedIdentityBatchRunner.run
    committed = {}

    def lose_external_ack(runner, *args, **kwargs):
        result = original_run(runner, *args, **kwargs)
        if runner.model is model:
            # A separate connection sees the final effects before the exception. This
            # wrapper is outside run(), unlike in-transaction named fault callbacks.
            committed["rows"] = read_case(connection_factory, prepared)
            committed["batch_id"] = result.batch.batch_id
            assert result.acknowledged
            assert len(committed["rows"]["semantic_runs.goal_versions"]) == (
                len(before["semantic_runs.goal_versions"]) + 1
            )
            assert len(committed["rows"]["semantic_runs.investigations"]) == 2
            with connection_factory() as connection:
                statuses = connection.execute(
                    "SELECT status FROM evidence.route_outbox WHERE tenant_id=%s "
                    "AND event_id=ANY(%s)",
                    (str(prepared.tenant_id), list(prepared.route_event_ids)),
                ).fetchall()
            assert len(statuses) == len(prepared.source_ids)
            assert {status for (status,) in statuses} == {"published"}
            raise RuntimeError("external acknowledgement lost after observed commit")
        return result

    with monkeypatch.context() as delivery:
        delivery.setattr(SharedIdentityBatchRunner, "run", lose_external_ack)
        with pytest.raises(RuntimeError, match="external acknowledgement lost"):
            run_case(connection_factory, model, prepared)
    assert model.calls == 1
    after = read_case(connection_factory, prepared)
    assert after == committed["rows"]
    for table in (
        "evidence.items",
        "semantic_runs.goal_versions",
        "semantic_runs.object_local_state_entry_versions",
    ):
        assert {json.dumps(row, sort_keys=True) for row in before[table]} <= {
            json.dumps(row, sort_keys=True) for row in after[table]
        }
    assert len(after["semantic_runs.object_local_state_entry_versions"]) == (
        len(before["semantic_runs.object_local_state_entry_versions"]) + 1
    )
    assert any(
        row["investigation_id"] == prepared.inquiry_id
        for row in after["semantic_runs.investigations"]
    )

    receipt = tmp_path / "fresh-process.json"
    script = """
import hashlib,json,sys
from pathlib import Path
import os,psycopg
from scripts.support.assimilation_fail_fast_cases import load_case,cold_replay_case
def connect(): return psycopg.connect(os.environ['FYRALIS_CAMPAIGN_TEST_DATABASE'])
value=cold_replay_case(connect,load_case(Path(sys.argv[1])))
root=Path.cwd().resolve(); imported={}
for name,module in sorted(sys.modules.items()):
    if name.startswith('fyralis.') and getattr(module,'__file__',None):
        path=Path(module.__file__).resolve()
        assert path.is_relative_to(root/'src'),(name,str(path))
        imported[name]={'path':str(path),'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
value['actual_imports']=imported
Path(sys.argv[2]).write_text(json.dumps(value,indent=2)+'\\n')
"""
    environment = dict(
        os.environ,
        FYRALIS_CAMPAIGN_TEST_DATABASE=postgres_database_url,
        PYTHONDONTWRITEBYTECODE="1",
        PYTHONPATH="src:.",
    )
    process = subprocess.run(
        [sys.executable, "-c", script, str(prepared.artifact_dir / "case.json"), str(receipt)],
        cwd=Path(__file__).parents[2],
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert process.returncode == 0, process.stderr
    replay = json.loads(receipt.read_text())
    assert replay["acknowledged"] and replay["replayed"] and replay["canonical_unchanged"]
    assert replay["batch_id"] == committed["batch_id"] and replay["provider_calls"] == 0
    assert replay["actual_imports"] and read_case(connection_factory, prepared) == after
    record_property("real_postcommit_replay", json.dumps(replay))
    # Controlled writer/ack/recovery mechanics; this does not qualify the L6 semantic oracle.
