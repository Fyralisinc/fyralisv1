"""Exact original read -> canonical Goal writer, using native MCP with providers disabled."""

import asyncio
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import jsonschema
import pytest

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner, _BatchSession
from fyralis.connectors import normalize_document
from fyralis.evidence import DocumentBlock, DocumentBlockKind
from fyralis.foundation import RunId
from fyralis.objects import ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider, ScriptedProvider
from fyralis.retrieval import RetrievalHandleError, RetrievalStaleSnapshot
from fyralis.semantic_loop import GoalOperation, RunCapability, reconciliation_request
from tests.retrieval.conftest import bind_objects, register_object
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.native_mcp import client, reference_choices, short_context
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence
from tests.support.semantic_loop_object_states import _start_run

SOURCE = "Maya reviews Project Lantern's design. Compatibility and capacity remain unknown."
ORIGINAL = "Project Lantern needs its design reviewed. Maya is the design reviewer."
UNKNOWN = "Compatibility and capacity remain unknown."
EXTRA = "Theo raised a checkpoint edge case in Project Lantern's design review."
MULTI_SOURCE_MODES = {"correction_extra_source", "recover_correction"}
CORRECTION_MODES = {"correction", "reviewer_read"} | MULTI_SOURCE_MODES
HISTORICAL_READ_MODES = {
    "historical_reads",
    "historical_read_recovery",
    "historical_read_revoked",
}


@pytest.mark.parametrize(
    "mode",
    [
        "author",
        "rollback",
        "recover_read",
        "recover_draft",
        "revoked",
        "historical_reads",
        "historical_read_recovery",
        "historical_read_revoked",
    ],
)
def test_original_read_is_citable_through_native_writers_correction_and_cold_recovery(
    connection_factory, tenant, monkeypatch, mode
):
    config = CONFIG.model_copy(update={"max_search_rounds": 0})
    capabilities = frozenset(
        {RunCapability.OBJECT_STATE, RunCapability.GOAL}
        | ({RunCapability.SEARCH} if mode == "reviewer_read" else set())
    )
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE, EXTRA) if mode in MULTI_SOURCE_MODES else (SOURCE,),
        write_capabilities=capabilities,
    )
    project = register_object(app.objects, tenant, "Project Lantern", "lantern")
    maya = register_object(app.objects, tenant, "Maya", "maya", kind=ObjectKind.PERSON)
    trigger = app.evidence.get(tenant, ids[0], viewer)
    bind_objects(app.objects, trigger, (project, maya), viewer)
    theo = None
    if mode in MULTI_SOURCE_MODES:
        theo = register_object(app.objects, tenant, "Theo", "theo", kind=ObjectKind.PERSON)
        bind_objects(app.objects, app.evidence.get(tenant, ids[1], viewer), (project, theo), viewer)
    ledger = _ledger(connection_factory, tenant)
    documents = []
    for key, text in (("design-scope", ORIGINAL), ("other-scope", "A separate delivery pursuit.")):
        occurrence = _occurrence(
            tenant,
            _entitlement(str(viewer.principal_id)),
            document_key=key,
            blocks=(
                DocumentBlock(kind=DocumentBlockKind.PARAGRAPH, native_block_id="scope", text=text),
            ),
        )
        occurrence = occurrence.model_copy(
            update={
                "attributes": (("native_signal_type", "architecture_decisions.adr.decision"),),
            }
        )
        ledger.append_document_revision(normalize_document(occurrence), key)
        document = (
            ledger.document_manifest(
                tenant, occurrence.source_instance_id, occurrence.document_key, viewer
            )
            .sections[0]
            .evidence_id
        )
        documents.append((occurrence, document))
    context = _start_run(app.retrieval, app.journal, tenant, viewer, trigger, "seed-design")
    app.goals.apply(
        tenant,
        RunId("seed-design"),
        viewer,
        tuple(
            GoalOperation(
                goal_id=key,
                operation="add",
                ordinal=i,
                expected_version=0,
                owner_object_id=project.object_id,
                desired_state=desired,
                standing="inferred",
                grounded_object_ids=(project.object_id,),
                operation_evidence_ids=(ids[0], documents[i - 1][1]),
                supporting_evidence_ids=(ids[0], documents[i - 1][1]),
                reason="Scoped existing pursuit.",
                access_scope_digest=context.snapshot.access_scope_digest,
            )
            for i, (key, desired) in enumerate(
                (
                    ("design", "Review Project Lantern's design."),
                    ("sibling", "Deliver the separate Lantern report."),
                ),
                1,
            )
        ),
        expected_publication_sequence=0,
    )
    with connection_factory() as c:
        original_versions = c.execute(
            "SELECT to_jsonb(t) FROM semantic_runs.goal_versions t ORDER BY to_jsonb(t)::text"
        ).fetchall()

    acquisition_failures = []
    preparations = []
    native_sessions = []

    def count_preparations(runtime):
        prepare = runtime.semantic_loop._preview_identity_state

        def counted(request):
            preparations.append(request)
            return prepare(request)

        monkeypatch.setattr(runtime.semantic_loop, "_preview_identity_state", counted)

    if mode in HISTORICAL_READ_MODES:
        count_preparations(app)
    original_turn = _BatchSession.turn

    def fail_read_preparation_once(session):
        if mode == "rollback" and session.document_read_evidence_ids and not acquisition_failures:
            acquisition_failures.append(True)
            raise ValueError("injected acquisition preparation failure")
        turn = original_turn(session)
        native_sessions.append(session)
        return turn

    monkeypatch.setattr(_BatchSession, "turn", fail_read_preparation_once)

    class Model(CodexCliProvider):
        def __init__(self):
            super().__init__(
                CodexCliConfig(),
                tool_runner=self.transport,
                runner=lambda c, p, w, t: self.transport(c, p, w, t, {}),
            )
            self.contacts = []
            self.review_calls = 0
            self.interrupted = False

        def propose_atomic_joint_batch(self, request, sources, *args, **kwargs):
            assert request.remaining_search_rounds == 0
            projected = reconciliation_request(request, identity_pending=True)
            self.references = reference_choices(projected, sources)
            self.context = short_context(projected, sources)
            self.restored = kwargs.get("restored_state")
            return super().propose_atomic_joint_batch(request, sources, *args, **kwargs)

        def review_core_goal_participation(self, *args, **kwargs):
            self.review_calls += 1
            raise AssertionError("No independent reviewer is permitted")

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
            issued = self.context
            design = next(g for g in issued.goals if g.desired_state.startswith("Review"))
            sibling = next(g for g in issued.goals if g != design)
            sources = {e.content: e.handle.token for e in issued.evidence}
            token = sources[SOURCE]
            extra = sources[EXTRA] if mode in MULTI_SOURCE_MODES else None
            basis = next(h.token for h in design.basis_evidence if h.token != token)
            other = next(h.token for h in sibling.basis_evidence if h.token != token)
            people = {o.canonical_name: o.object.token for o in issued.object_catalog}
            row = {
                "operation": "revise",
                "goal": design.handle.token,
                "owner": None,
                "desired_state": design.desired_state,
                "standing": design.standing,
                "grounded_objects": [design.owner.token],
                "contextual_objects": [people["Maya"]] + ([people["Theo"]] if extra else []),
                "basis_evidence": [basis] + ([extra] if extra else []),
                "inherit_prior_support": True,
                "close_reason": None,
                "reason": "The original assigns design review to Maya.",
            }

            async def read_original(sdk):
                denied = await sdk.call_tool(
                    "read_evidence",
                    {
                        "reads": [{"evidence": "h_unissued", "part": "full"}],
                    },
                )
                assert denied.structured_content["code"] == "unissued_reference"
                assert denied.structured_content["rejected_reference"] == "h_unissued"
                read = await sdk.call_tool(
                    "read_evidence",
                    {
                        "reads": [{"evidence": basis, "part": "full"}],
                    },
                )
                assert not read.is_error, read
                if mode == "rollback" and read.structured_content.get("error"):
                    assert "injected acquisition preparation failure" in str(
                        read.structured_content
                    )
                    with connection_factory() as c:
                        recovery = c.execute(
                            "SELECT recovery_json FROM "
                            "workflow_assimilation.shared_identity_sessions"
                        ).fetchone()[0]
                        assert str(documents[0][1]) not in recovery["document_read_evidence_ids"]
                    read = await sdk.call_tool(
                        "read_evidence",
                        {
                            "reads": [
                                {"evidence": basis, "part": "full"},
                            ]
                        },
                    )
                delivered = read.structured_content["reads"][0]
                if delivered.get("passages"):
                    assert delivered["passages"][0]["text"] == ORIGINAL
                else:
                    assert delivered["already_read"]
                    assert (
                        next(e.content for e in issued.evidence if e.handle.token == basis)
                        == ORIGINAL
                    )
                with connection_factory() as c:
                    recovery = c.execute(
                        "SELECT recovery_json FROM workflow_assimilation.shared_identity_sessions"
                    ).fetchone()[0]
                    assert str(documents[0][1]) in recovery["document_read_evidence_ids"]
                    assert c.execute(
                        "SELECT count(*) FROM semantic_runs.goal_versions"
                    ).fetchone() == (2,)

            # The compact recovery prompt omits the initial author binding. It
            # still carries the recovered draft and uses the same author schema.
            recovered_author = (
                self.restored is not None and "NATIVE DRAFT RECOVERY JSON BEGIN" in prompt
            )
            if "NATIVE RUNTIME BINDING (atomic-joint-v3-acquisition)" in prompt or recovered_author:
                self.contacts.append("author")
                proposal = {
                    "identity_batch": None,
                    "response": {
                        "kind": "finalize",
                        "objects": [
                            {
                                "object": design.owner.token,
                                "beliefs": [
                                    {
                                        "decision": "current",
                                        "stable_question": "Are compatibility and capacity known?",
                                        "current_answer": UNKNOWN,
                                        "admission_path": "direct_durable",
                                        "consequence": "Keep both gaps explicit.",
                                        "basis_evidence_handles": [token],
                                        "contextual_objects": [],
                                    }
                                ],
                                "remove": [],
                            }
                        ],
                        "goal_updates": []
                        if mode in CORRECTION_MODES
                        else [{k: v for k, v in row.items() if k not in {"owner", "close_reason"}}],
                        "open_investigations": [],
                        "investigation_decisions": [],
                    },
                }

                async def author():
                    async with client(command, environment) as sdk:
                        tools = {t.name for t in (await sdk.list_tools()).tools}
                        assert "read_evidence" in tools
                        if self.restored:
                            if recovered_author:
                                saved = json.loads(
                                    prompt.split("NATIVE DRAFT RECOVERY JSON BEGIN", 1)[1].split(
                                        "NATIVE DRAFT RECOVERY JSON END", 1
                                    )[0]
                                )
                            else:
                                saved = (
                                    await sdk.call_tool("read_state_draft", {"query": {}})
                                ).structured_content
                            assert saved["submission"]["response"]["goal_updates"][0][
                                "basis_evidence"
                            ] == [basis]
                            receipt = (
                                await assess_fixture_support(
                                    sdk,
                                    await sdk.call_tool(
                                        "amend_state_changes",
                                        {
                                            "amendment": {
                                                "updates": [],
                                            }
                                        },
                                    ),
                                )
                            ).structured_content
                        else:
                            if mode not in CORRECTION_MODES:
                                if not self.interrupted:
                                    assert basis not in {e.handle.token for e in issued.evidence}
                                if mode in HISTORICAL_READ_MODES:
                                    # Read the newer, different Goal's original first. Exact
                                    # hydration will then insert the older design original
                                    # before it without changing an existing record or root.
                                    newer = await sdk.call_tool(
                                        "read_evidence",
                                        {"reads": [{"evidence": other, "part": "full"}]},
                                    )
                                    assert "reads" in newer.structured_content, newer
                                    if (
                                        mode
                                        in {
                                            "historical_read_recovery",
                                            "historical_read_revoked",
                                        }
                                        and not self.interrupted
                                    ):
                                        self.interrupted = True
                                        return {"interrupted": "newer original acquisition"}
                                    before_older = len(preparations)
                                    assert before_older == 1 + int(self.interrupted)
                                    before_read = native_sessions[-1]._context_preparation[1]
                                await read_original(sdk)
                                if mode in HISTORICAL_READ_MODES:
                                    assert len(preparations) == before_older
                                    repeated = await sdk.call_tool(
                                        "read_evidence",
                                        {
                                            "reads": [
                                                {"evidence": basis, "part": "full"},
                                                {"evidence": other, "part": "full"},
                                            ]
                                        },
                                    )
                                    assert "reads" in repeated.structured_content, repeated
                                    assert len(preparations) == before_older
                                    session = native_sessions[-1]
                                    order = [
                                        item.handle.token
                                        for item in session.request().context.visible_evidence
                                    ]
                                    canonical = self.references.decode(
                                        {
                                            "evidence": [basis, other],
                                        }
                                    )["evidence"]
                                    assert order.index(canonical[0]) < order.index(canonical[1])
                                    with app.database_scope.publication(repeatable_read=True):
                                        # Native admission receives the pre-read handoff;
                                        # compatible acquired originals must reach advance,
                                        # rather than an earlier exact-request-only bypass.
                                        prepared = session.prepare_turn(before_read)
                                        assert len(preparations) == before_older
                                        fresh = app.semantic_loop.preview_identity_turn(
                                            session.request(),
                                            retain_issued_state_entries=True,
                                        )
                                        assert prepared.turn == session._delivered_turn == fresh
                                    assert len(preparations) == before_older + 1
                                if mode in {"recover_read", "revoked"} and not self.interrupted:
                                    self.interrupted = True
                                    return {"interrupted": "exact original acquisition"}
                            staged = await sdk.call_tool(
                                "stage_state_changes", {"submission": proposal}
                            )
                            receipt = (await assess_fixture_support(sdk, staged)).structured_content
                        assert receipt.get("settled"), receipt
                        if mode == "recover_draft" and not self.interrupted:
                            self.interrupted = True
                            return {"interrupted": "settled draft"}
                        return {"result": {"done": True}}

                try:
                    result = asyncio.run(author())
                except BaseException:
                    if abort is not None:
                        abort()
                    raise
                if "interrupted" in result:
                    raise RuntimeError("interrupt after " + result["interrupted"])
            else:
                raise AssertionError("Author read flow invoked a separate reviewer")
            jsonschema.validate(result, schema)
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
            return subprocess.CompletedProcess(command, 0, "", "")

    model = Model()
    if mode in {
        "recover_read",
        "recover_draft",
        "revoked",
        "recover_correction",
        "historical_read_recovery",
        "historical_read_revoked",
    }:
        with pytest.raises(RuntimeError, match="interrupt after"):
            SharedIdentityBatchRunner(app, model, config).run(viewer, ids)
        # Reconstruct both app and provider. Only persisted membership/checkpoints
        # may carry a read through recovery; no prior navigation/cache survives.
        previous_contacts = model.contacts
        app = compose_runtime(
            connection_factory,
            ScriptedProvider(()),
            identity_model=NoModel(),
            semantic_config=config,
            normal_write_capabilities=capabilities,
        )
        model = Model()
        if mode in HISTORICAL_READ_MODES:
            count_preparations(app)
        model.interrupted = True
        model.contacts = previous_contacts
        if mode in {"revoked", "historical_read_revoked"}:
            # The historical case revokes the already acquired newer member,
            # rather than the older original which has not yet been read.
            occurrence, _ = documents[mode == "historical_read_revoked"]
            ledger.append_document_entitlement(
                tenant,
                occurrence.source_instance_id,
                occurrence.document_key,
                _entitlement("other-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
                "revoke",
            )
            with pytest.raises((RetrievalHandleError, RetrievalStaleSnapshot)):
                SharedIdentityBatchRunner(app, model, config).run(viewer, ids)
            assert model.contacts == ["author"]
            with connection_factory() as c:
                assert c.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone() == (
                    2,
                )
                assert c.execute(
                    "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
                ).fetchone() == (0,)
            return
    result = SharedIdentityBatchRunner(app, model, config).run(viewer, ids)
    assert result.acknowledged
    assert model.review_calls == 0
    assert model.contacts.count("correction") == (
        2 if mode == "recover_correction" else int(mode in CORRECTION_MODES)
    )
    assert len(acquisition_failures) == (mode == "rollback")
    assert model.contacts.count("author") == (
        2 if mode in {"recover_read", "recover_draft", "historical_read_recovery"} else 1
    )
    with connection_factory() as c:
        versions = c.execute(
            "SELECT to_jsonb(t) FROM semantic_runs.goal_versions t ORDER BY to_jsonb(t)::text"
        ).fetchall()
        assert all(row in versions for row in original_versions)
        assert len(versions) == 3
        assert c.execute(
            "SELECT statement FROM semantic_runs.object_local_state_entry_versions"
        ).fetchall() == [(UNKNOWN,)]
        assert set(
            c.execute(
                "SELECT evidence_id FROM evidence.route_outbox WHERE status='published'"
            ).fetchall()
        ) == {(evidence_id,) for evidence_id in ids}
    snapshot = app.retrieval.freeze_snapshot(tenant, viewer, RunId("verify-design"))
    goals = app.goals.load(tenant, viewer, snapshot, object_ids=(project.object_id,)).goals
    updated = next(g for g in goals if g.goal_id == "design")
    assert set(updated.contextual_object_ids) == {maya.object_id} | (
        {theo.object_id} if theo else set()
    )
    assert documents[0][1] in updated.supporting_evidence_ids
    if mode in MULTI_SOURCE_MODES:
        assert ids[1] in updated.supporting_evidence_ids
    assert next(g for g in goals if g.goal_id == "sibling").version == 1

    def forbidden(*args, **kwargs):
        raise AssertionError("Published cold replay must not contact providers")

    cold = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        identity_model=NoModel(),
        semantic_config=config,
        normal_write_capabilities=capabilities,
    )
    runner = SharedIdentityBatchRunner(
        cold, CodexCliProvider(CodexCliConfig(), runner=forbidden, tool_runner=forbidden), config
    )
    assert runner.run(viewer, ids).replayed
    with connection_factory() as c:
        assert (
            c.execute(
                "SELECT to_jsonb(t) FROM semantic_runs.goal_versions t ORDER BY to_jsonb(t)::text"
            ).fetchall()
            == versions
        )
