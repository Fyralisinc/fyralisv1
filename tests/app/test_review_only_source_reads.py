"""Author-acquired originals stay authorized through publication and cold replay."""

import asyncio
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import jsonschema
import pytest

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.connectors import normalize_document
from fyralis.evidence import DocumentBlock, DocumentBlockKind
from fyralis.foundation import RunId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import RetrievalHandleError, RetrievalStaleSnapshot
from fyralis.semantic_loop import GoalOperation, RunCapability, reconciliation_request
from tests.retrieval.conftest import bind_objects, register_object
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.draft_edit_choices import assess_fixture_support
from tests.support.native_mcp import client, short_context
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence
from tests.support.semantic_loop_object_states import _start_run

SOURCE = "Project Lantern's launch plan remains unapproved."
ORIGINAL = "Project Lantern's existing launch plan requires release review, not miner-fee approval."


@pytest.mark.parametrize("withdraw", (False, True, "replay"))
def test_native_author_original_reads_reauthorize_without_a_reviewer(
    connection_factory, tenant, monkeypatch, withdraw
):
    config = CONFIG.model_copy(update={"max_search_rounds": 0})
    capabilities = frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL, RunCapability.SEARCH})
    app, ids, viewer = staged(
        connection_factory, tenant, (SOURCE,), write_capabilities=capabilities
    )
    project = register_object(app.objects, tenant, "Project Lantern", "project")
    trigger = app.evidence.get(tenant, ids[0], viewer)
    bind_objects(app.objects, trigger, (project,), viewer)
    ledger = _ledger(connection_factory, tenant)
    occurrence = _occurrence(
        tenant,
        _entitlement(str(viewer.principal_id)),
        document_key="review-only-original",
        blocks=(
            DocumentBlock(kind=DocumentBlockKind.PARAGRAPH, native_block_id="scope", text=ORIGINAL),
        ),
    ).model_copy(
        update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
    )
    ledger.append_document_revision(normalize_document(occurrence), "review-only-document")
    original_id = (
        ledger.document_manifest(
            tenant, occurrence.source_instance_id, occurrence.document_key, viewer
        )
        .sections[0]
        .evidence_id
    )
    seeded = _start_run(app.retrieval, app.journal, tenant, viewer, trigger, "seed-review-only")
    app.goals.apply(
        tenant,
        RunId("seed-review-only"),
        viewer,
        (
            GoalOperation(
                goal_id="launch",
                operation="add",
                ordinal=1,
                expected_version=0,
                owner_object_id=project.object_id,
                desired_state="Deliver the reviewed launch plan.",
                standing="inferred",
                grounded_object_ids=(project.object_id,),
                operation_evidence_ids=(ids[0], original_id),
                supporting_evidence_ids=(ids[0], original_id),
                reason="Existing scoped pursuit.",
                access_scope_digest=seeded.snapshot.access_scope_digest,
            ),
        ),
        expected_publication_sequence=0,
    )
    with connection_factory() as connection:
        old_goals = connection.execute(
            "SELECT to_jsonb(t) FROM semantic_runs.goal_versions t"
        ).fetchall()
    work = {"prepare": 0, "state": 0}
    for method, label in (
        ("prepare_identity_context", "prepare"),
        ("_preview_identity_state", "state"),
    ):
        original = getattr(app.semantic_loop, method)

        def count(*args, _original=original, _label=label, **kwargs):
            work[_label] += 1
            return _original(*args, **kwargs)

        monkeypatch.setattr(app.semantic_loop, method, count)

    class Model(CodexCliProvider):
        def __init__(self):
            super().__init__(
                CodexCliConfig(),
                tool_runner=self.transport,
                runner=lambda c, p, w, t: self.transport(c, p, w, t, {}),
            )
            self.contacts = []

        def propose_atomic_joint_batch(self, request, *args, **kwargs):
            self.context = short_context(
                reconciliation_request(request, identity_pending=True), args[0]
            )
            return super().propose_atomic_joint_batch(request, *args, **kwargs)

        def transport(self, command, prompt, workspace, timeout, environment, abort=None):
            output_schema = json.loads(
                Path(command[command.index("--output-schema") + 1]).read_text()
            )
            if "NATIVE RUNTIME BINDING" in prompt:
                self.contacts.append("author")
                proposal = {
                    "identity_batch": None,
                    "response": {
                        "kind": "finalize",
                        "objects": [
                            {
                                "object": self.context.goals[0].owner.token,
                                "remove": [],
                                "beliefs": [
                                    {
                                        "decision": "current",
                                        "stable_question": "Is the launch plan approved?",
                                        "current_answer": SOURCE,
                                        "admission_path": "direct_durable",
                                        "consequence": "Preserve the reported absence of approval.",
                                        "basis_evidence_handles": [
                                            self.context.trigger_evidence_handles[0].token
                                        ],
                                        "contextual_objects": [],
                                    }
                                ],
                            }
                        ],
                        "goal_updates": [],
                        "open_investigations": [],
                        "investigation_decisions": [],
                    },
                }

                async def stage():
                    async with client(command, environment) as sdk:
                        basis = next(
                            h.token
                            for h in self.context.goals[0].basis_evidence
                            if h not in self.context.trigger_evidence_handles
                        )
                        after_first = None
                        for _ in range(2):
                            read = await sdk.call_tool(
                                "read_evidence",
                                {
                                    "reads": [
                                        {
                                            "evidence": basis,
                                            "part": "full",
                                        }
                                    ]
                                },
                            )
                            assert not read.is_error and "reads" in read.structured_content, read
                            delivered = read.structured_content["reads"][0]
                            if after_first is None:
                                assert delivered["passages"][0]["text"] == ORIGINAL
                            if after_first is not None:
                                assert work == after_first, "Repeated author read rebuilt State"
                            after_first = work.copy()
                        response = await assess_fixture_support(
                            sdk,
                            await sdk.call_tool("stage_state_changes", {"submission": proposal}),
                        )
                        assert not response.is_error and response.structured_content["settled"], (
                            response
                        )
                        return {"result": {"done": True}}

                result = asyncio.run(stage())
                if withdraw is True:
                    revoke_source()
            else:
                raise AssertionError("Author-only flow invoked an independent reviewer")
            jsonschema.validate(result, output_schema)
            Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
            return subprocess.CompletedProcess(command, 0, "", "")

    class Runner(SharedIdentityBatchRunner):
        prechecks = 0

        def _check_atomic_native(self, *args, **kwargs):
            self.prechecks += 1
            return super()._check_atomic_native(*args, **kwargs)

    def revoke_source():
        ledger.append_document_entitlement(
            tenant,
            occurrence.source_instance_id,
            occurrence.document_key,
            _entitlement("other-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
            "withdraw-review-only-original",
        )

    def fault(stage):
        pass

    model = Model()
    runner = Runner(app, model, config, fault=fault)
    if withdraw is True:
        with pytest.raises((RetrievalHandleError, RetrievalStaleSnapshot)):
            runner.run(viewer, ids)
    else:
        result = runner.run(viewer, ids)
        assert result.acknowledged
        saved = runner.sessions.load(tenant, result.batch.batch_id)
        assert str(original_id) in saved["recovery"]["document_read_evidence_ids"]
        assert saved["recovery"]["state_draft"].get("core_participation_review") is None

        forbidden_contacts = []

        def forbidden(*args, **kwargs):
            forbidden_contacts.append(args)
            raise AssertionError("Completed replay must not contact a provider")

        provider = CodexCliProvider(CodexCliConfig(), runner=forbidden, tool_runner=forbidden)
        cold = compose_runtime(
            connection_factory,
            provider,
            identity_model=provider,
            semantic_config=config,
            normal_write_capabilities=capabilities,
        )
        cold_runner = SharedIdentityBatchRunner(cold, provider, config)
        replayed = cold_runner.run(viewer, ids)
        assert replayed.replayed and replayed.batch.batch_id == result.batch.batch_id
        if withdraw == "replay":
            revoke_source()
            with pytest.raises(ValueError, match="Exact-read receipt support is no longer visible"):
                cold_runner.run(viewer, ids)
            ledger.append_document_entitlement(
                tenant,
                occurrence.source_instance_id,
                occurrence.document_key,
                _entitlement(
                    str(viewer.principal_id), observed_at=datetime(2026, 8, 14, tzinfo=UTC)
                ),
                "restore-review-only-original",
            )
            restored = cold_runner.run(viewer, ids)
            assert restored.replayed and restored.batch.batch_id == result.batch.batch_id
        assert forbidden_contacts == []
    assert model.contacts == ["author"]
    assert runner.prechecks == 1  # The author's pure precheck; no writer rehearsal.
    with connection_factory() as connection:
        assert (
            connection.execute("SELECT to_jsonb(t) FROM semantic_runs.goal_versions t").fetchall()
            == old_goals
        )
        bases = connection.execute(
            "SELECT basis_evidence_ids FROM semantic_runs.object_local_state_entry_versions"
        ).fetchall()
    assert bases == ([] if withdraw is True else [(list(ids),)])
