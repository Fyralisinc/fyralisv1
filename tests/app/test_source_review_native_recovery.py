"""Trusted source review survives native correction, rollback and provider-free recovery."""

import asyncio
import copy
import json
import os
import subprocess
import sys
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.app import shared_identity_batch as batch_module
from fyralis.app.shared_identity_batch import (
    SharedIdentityBatchRunner,
    _AtomicJointRejected,
    _BatchSession,
    _saved_source_review,
)
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers import state_review_session as review_module
from fyralis.semantic_loop import RunCapability, question_review, state_change_review
from tests.app.test_catalog_state_lookup_flow import _seed_state
from tests.app.test_native_required_review_contract import rows
from tests.retrieval.conftest import bind_objects, register_object
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice
from tests.support.native_mcp import client
from tests.support.providers_state_change_review import case

ORIGINALS = (
    "Reporter synthetic:user: Atlas has operating capacity of eight jobs. "
    "Mosaic retains its baseline control.",
    "Reporter synthetic:user: Atlas retains its eight-job capacity after the restart.",
)
WRONG = "Atlas has eight-job capacity; another participant confirmed it after the restart."
CORRECTED = "The same participant reports Atlas capacity of eight jobs before and after restart."
FINDING = {
    "code": "source_attribution_incorrect",
    "error": "Both originals have the same reporter; correct the distinct-reporter claim.",
}


def test_absent_source_review_does_not_compute_review_fingerprints(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("Ordinary drafts must not compute external-review fingerprints")

    monkeypatch.setattr(state_change_review, "source_review_approval", forbidden)
    assert state_change_review.source_review_feedback(None, {}, None) is None
    assert _saved_source_review(None) is None
    assert _saved_source_review({"native_staging": {"payload": {}}}) is None


def test_saved_candidate_replay_rejects_unreviewed_source_failure_before_any_writer(monkeypatch):
    request, archived = case("Prior observation", WRONG)
    proposal = question_review.normalize(archived, request)
    fences = []

    def publication(**kwargs):
        fences.append(kwargs)
        return nullcontext()

    def forbidden(*args, **kwargs):
        raise AssertionError("An unreviewed candidate must not reach identity or canonical writes")

    monkeypatch.setattr(batch_module, "reconciliation_request", lambda *args, **kwargs: request)
    runner = SimpleNamespace(
        app=SimpleNamespace(database_scope=SimpleNamespace(publication=publication)),
        _atomic_identity=forbidden,
    )
    session = SimpleNamespace(
        tenant="review-tenant",
        _delivered_turn=object(),
        turn=forbidden,
        state_draft={
            "atomic_joint_status": "candidate",
            "proposal": proposal,
            "source_review": {"feedback": FINDING},
        },
    )
    with pytest.raises(_AtomicJointRejected) as denied:
        SharedIdentityBatchRunner._admit_atomic_native(
            runner,
            session,
            proposal,
            cards=[],
            seen_state=set(),
            seen_goals=set(),
            seen_investigations=set(),
            selector_digest="held-selectors",
            batch=None,
            events=(),
            owner="held-owner",
        )
    assert denied.value.feedback["code"] == "source_review_required"
    assert denied.value.feedback["source_review"] == FINDING
    assert fences == [{"repeatable_read": True}]


def test_actual_checkpoint_preserves_failure_and_new_nested_approval_over_old_pending():
    pending = {"feedback": copy.deepcopy(FINDING)}
    approved = {**pending, "approved": {"candidate": "exact-candidate", "context": "fresh-view"}}
    events = []
    session = SimpleNamespace(
        state_draft={"native_staging": {"source_review": pending}},
        fence=lambda: events.append("fence"),
        save_recovery=lambda: events.append("save"),
    )
    _BatchSession.checkpoint_state(session, {"atomic_joint_status": "candidate"})
    assert session.state_draft["source_review"] == pending
    _BatchSession.checkpoint_state(
        session,
        {
            **session.state_draft,
            "native_staging": {"source_review": approved},
        },
    )
    assert session.state_draft["source_review"] == approved
    assert _saved_source_review(session.state_draft) == approved
    _BatchSession.checkpoint_state(session, {"atomic_joint_status": "rejected"})
    assert session.state_draft["source_review"] == approved
    assert events == ["fence", "save"] * 3
    assert pending == {"feedback": FINDING}


@pytest.mark.parametrize("interrupt", [False, True], ids=["ordinary", "publication-rollback"])
def test_source_review_sdk_correction_publication_and_cold_recovery(
    connection_factory,
    postgres_database_url,
    tenant,
    tmp_path,
    monkeypatch,
    interrupt,
    record_property,
):
    with connection_factory() as connection:
        record_property(
            "owned_test_database",
            connection.execute(
                "SELECT current_database(), oid FROM pg_database WHERE datname=current_database()"
            ).fetchone(),
        )
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        ORIGINALS,
        write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
    )
    atlas = register_object(app.objects, tenant, "Atlas", "source-review-atlas")
    mosaic = register_object(app.objects, tenant, "Mosaic", "source-review-mosaic")
    originals = [app.evidence.get(tenant, evidence_id, viewer) for evidence_id in ids]
    assert {original.candidate.author_locator for original in originals} == {"synthetic:user"}
    assert tuple(original.candidate.content for original in originals) == ORIGINALS
    bind_objects(app.objects, originals[0], (atlas, mosaic), viewer)
    bind_objects(app.objects, originals[1], (atlas,), viewer)
    _, old = _seed_state(app, tenant, viewer, mosaic, originals[0], 1)
    before = rows(connection_factory)
    contacts, sessions, checkpoints = [], [], []
    proof = {}
    real_session = review_module.StateReviewSession

    def capture_session(*args, **kwargs):
        checkpoint = kwargs.get("checkpoint")

        def capture(value):
            checkpoints.append(copy.deepcopy(value))
            if checkpoint is not None:
                checkpoint(value)

        kwargs["checkpoint"] = capture
        session = real_session(*args, **kwargs)
        sessions.append(session)
        return session

    monkeypatch.setattr(review_module, "StateReviewSession", capture_session)

    class Model(CodexCliProvider):
        def __init__(self):
            super().__init__(CodexCliConfig(), tool_runner=self.transport)

        def review_atomic_joint_proposal(self, *args, **kwargs):
            raise AssertionError("Source correction must finish within the original contact")

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            contacts.append("native-author")
            assert len(sessions) == 1
            session = sessions[0]
            packet = json.loads(
                prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n")[1].split(
                    "\nBELIEF_RECONCILIATION_REQUEST_JSON_END"
                )[0]
            )
            owner = next(
                row["handle"]
                for row in packet["object_catalog"]
                if row["canonical_name"] == "Atlas"
            )
            sources = packet["trigger_evidence_handles"]
            assert len(sources) == 2 and all(source.startswith("R") for source in sources)
            proposal = {
                "identity_batch": None,
                "response": {
                    "kind": "finalize",
                    "objects": [
                        {
                            "object": owner,
                            "beliefs": [
                                {
                                    "decision": "current",
                                    "stable_question": "What is Atlas capacity?",
                                    "current_answer": WRONG,
                                    "admission_path": "direct_durable",
                                    "consequence": "Retains capacity before and after restart.",
                                    "basis_evidence_handles": sources,
                                    "contextual_objects": [],
                                }
                            ],
                            "remove": [],
                        }
                    ],
                    "open_investigations": [],
                    "investigation_decisions": [],
                },
            }

            async def drive():
                async with client(command, environment) as sdk:
                    tools = {tool.name for tool in (await sdk.list_tools()).tools}
                    assert not any("approve" in name or "source_review" in name for name in tools)
                    missing = (
                        await assess_fixture_support(
                            sdk,
                            await sdk.call_tool(
                                "stage_state_changes",
                                {
                                    "submission": proposal,
                                },
                            ),
                        )
                    ).structured_content
                    assert not missing["settled"] and missing["required_state_reviews"], missing
                    (required,) = missing["required_state_reviews"]
                    staged_wrong = (
                        await assess_fixture_support(
                            sdk,
                            await sdk.call_tool(
                                "amend_state_changes",
                                {
                                    "amendment": {
                                        "additions": [
                                            {
                                                "target": draft_choice(
                                                    missing, kind="collection", label="objects"
                                                ),
                                                "value": {
                                                    "object": required["object"],
                                                    "beliefs": [
                                                        {
                                                            "belief": required["belief"],
                                                            "decision": "unaffected",
                                                        }
                                                    ],
                                                    "remove": [],
                                                },
                                            }
                                        ],
                                    }
                                },
                            ),
                        )
                    ).structured_content
                    assert staged_wrong["settled"], staged_wrong
                    rejection = session.require_source_review(FINDING)
                    assert not rejection["settled"] and "same reporter" in str(rejection)
                    assert rows(connection_factory) == before

                    for change in (
                        {},
                        {"consequence": "Capacity informs restart readiness."},
                        {"current_answer": CORRECTED},
                    ):
                        view = (
                            await sdk.call_tool(
                                "read_state_draft",
                                {
                                    "query": {},
                                },
                            )
                        ).structured_content
                        updates = (
                            []
                            if not change
                            else [
                                {
                                    "target": draft_choice(view, fields=tuple(change)),
                                    "fields": change,
                                }
                            ]
                        )
                        pending = (
                            await assess_fixture_support(
                                sdk,
                                await sdk.call_tool(
                                    "amend_state_changes",
                                    {
                                        "amendment": {"updates": updates},
                                    },
                                ),
                            )
                        ).structured_content
                        assert not pending["settled"] and "same reporter" in str(pending), pending
                        assert rows(connection_factory) == before
                        with pytest.raises(ValueError, match="pending"):
                            session.finalize({"result": {"done": True}})

                    read = await sdk.call_tool(
                        "read_evidence",
                        {"reads": [{"evidence": source, "part": "full"} for source in sources]},
                    )
                    assert not read.is_error, read
                    material = read.structured_content
                    assert len(material["reads"]) == 2
                    delivered = {item["passages"][0]["text"] for item in material["reads"]}
                    assert delivered == set(ORIGINALS)
                    candidate = session.read_issued({})["submission"]
                    new_answer = candidate["response"]["objects"][0]["beliefs"][0]
                    assert new_answer["current_answer"] == CORRECTED
                    assert len(new_answer["basis_evidence_handles"]) == 2
                    # This explicit trusted fixture judgment compares the exact candidate
                    # with both actual originals. It is not an automated semantic oracle.
                    approved = session.approve_source_review(candidate)
                    assert not approved["settled"] and approved["source_support_required"], approved
                    assert session._source_review["approved"]
                    acknowledged = (
                        await assess_fixture_support(
                            sdk,
                            await sdk.call_tool(
                                "amend_state_changes",
                                {
                                    "amendment": {"updates": []},
                                },
                            ),
                        )
                    ).structured_content
                    assert acknowledged["settled"], acknowledged
                    assert rows(connection_factory) == before
                    proof.update(source_reviewed=True, sdk_acknowledged=True)
                    return {"result": {"done": True}}

            result = asyncio.run(drive())
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
            return subprocess.CompletedProcess(command, 0, "", "")

    def fault(phase):
        if phase == "after_state_commit" and interrupt:
            raise RuntimeError("source-review publication interrupted")

    runner = SharedIdentityBatchRunner(app, Model(), CONFIG, fault=fault)
    if interrupt:
        with pytest.raises(RuntimeError, match="source-review publication interrupted"):
            runner.run(viewer, ids)
        assert rows(connection_factory) == before
    else:
        assert runner.run(viewer, ids).acknowledged
    assert any("source_review" in checkpoint for checkpoint in checkpoints)
    assert checkpoints[-1]["source_review"]["approved"]

    request = tmp_path / "cold-source-review-request.json"
    request.write_text(
        json.dumps(
            {
                "dsn": postgres_database_url,
                "principal": viewer.model_dump(mode="json"),
                "sources": list(ids),
            }
        )
    )
    cold_code = r"""
import json,sys
import psycopg
from pathlib import Path
from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import PrincipalContext
from fyralis.providers import CodexCliConfig,CodexCliProvider,ScriptedProvider
from fyralis.semantic_loop import RunCapability
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG
p=json.loads(Path(sys.argv[1]).read_text())
def connect():
    options='-c default_transaction_read_only=on' if sys.argv[2]=='readonly' else ''
    return psycopg.connect(p['dsn'],options=options)
def forbidden(*a,**k):raise AssertionError('Cold continuation/replay must not dispatch a model')
app=compose_runtime(connect,ScriptedProvider(()),identity_model=NoModel(),semantic_config=CONFIG,normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE}))
model=CodexCliProvider(CodexCliConfig(),runner=forbidden,tool_runner=forbidden)
r=SharedIdentityBatchRunner(app,model,CONFIG).run(PrincipalContext.model_validate_json(json.dumps(p['principal'])),tuple(p['sources']))
print(json.dumps({'acknowledged':r.acknowledged,'replayed':r.replayed}))
"""

    def cold(mode):
        completed = subprocess.run(
            [sys.executable, "-c", cold_code, str(request), mode],
            env={**os.environ, "PYTHONPATH": "src:."},
            text=True,
            capture_output=True,
            check=False,
        )
        assert completed.returncode == 0, completed.stdout + completed.stderr
        return json.loads(completed.stdout)

    assert cold("publication" if interrupt else "readonly")["acknowledged"]
    after = rows(connection_factory)
    assert all(row in after for row in before)
    assert len(after) == len(before) + 1
    (added,) = [row[0] for row in after if row not in before]
    assert added["object_id"] == str(atlas.object_id)
    assert added["statement"] == CORRECTED
    assert set(added["basis_evidence_ids"]) == set(map(str, ids))
    assert not any(
        row[0]["object_id"] == str(mosaic.object_id) and row not in before for row in after
    )
    assert old[0].entry_version_id == before[0][0]["entry_version_id"]
    assert cold("readonly") == {"acknowledged": True, "replayed": True}
    assert rows(connection_factory) == after
    assert contacts == ["native-author"] and all(proof.values())
    record_property(
        "native_source_review",
        {
            "rollback": interrupt,
            "one_contact": True,
            "two_originals_reviewed": True,
            "exact_correction_published": True,
            "fresh_readonly_replay": True,
        },
    )
