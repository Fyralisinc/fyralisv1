"""Scripted semantic choices; real shared coordinator, MCP Search, admission and persistence."""

import asyncio
import json
import subprocess
from pathlib import Path

import httpx2
import jsonschema
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.objects import ObjectKind
from fyralis.providers import CodexCliConfig
from fyralis.semantic_loop import reconciliation_request
from fyralis.workflows import SharedIdentitySessions
from tests.evidence.conftest import candidate
from tests.providers.state_review_fixture import ScriptedReviewProvider, reviewed_terminal
from tests.retrieval.conftest import bind_objects, register_object
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.providers_question_review import reviewed_fixture
from tests.support.providers_shared_identity_core import final

STATUS = "What is Sara Kim's assignment and current status on LNS-22?"
ROLE = "What is Sara Kim's role?"
ANSWERS = {
    1: "Sara Kim is assigned LNS-22 to align Experiment 12 harness timers; status is In Progress.",
    2: "Sara Kim is assigned LNS-22. Timer alignment and a corrected replay are verified; closure "
    "is not established. Loom's research questions and customer workload qualification "
    "remain open.",
    4: "Sara Kim remains assignee of LNS-22, whose status is Done. Timer alignment was committed. "
    "Loom's research questions and customer workload qualification remain open.",
}


class SequenceProvider(ScriptedReviewProvider):
    def __init__(self):
        super().__init__(CodexCliConfig(), tool_runner=self.scripted_turn)
        self.calls = 0
        self.searches = 0
        self.stage = 0
        self.delivered = None

    def reconcile_identity_batch(self, request, sources, search, apply, lookup, current, **kwargs):
        self.current = current
        return super().reconcile_identity_batch(
            request, sources, search, apply, lookup, current, **kwargs
        )

    def scripted_turn(self, command, prompt, workspace, timeout, environment, abort=None):
        self.calls += 1
        assert "RECONCILE SOURCE MEANING WITH EXISTING QUESTIONS" in prompt
        assert "For a new belief set `belief` to null" not in prompt
        assert prompt.count("This shared wire format routes both changed and new") == 1
        initial = json.loads(
            prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n", 1)[1].split(
                "\nBELIEF_RECONCILIATION_REQUEST_JSON_END", 1
            )[0]
        )
        if self.stage == 4:
            assert not any(o["canonical_name"] == "Sara Kim" for o in initial["objects"])
        prefix = "mcp_servers.fyralis_search.url="
        url = json.loads(next(v[len(prefix) :] for v in command if v.startswith(prefix)))

        async def tools():
            async with (
                httpx2.AsyncClient(
                    headers={"Authorization": f"Bearer {next(iter(environment.values()))}"}
                ) as client,
                streamable_http_client(url, http_client=client) as streams,
                ClientSession(*streams) as session,
            ):
                await session.initialize()
                accepted = await session.call_tool(
                    "apply_identity_decisions", {"batch": {"sources": [], "finish": True}}
                )
                assert accepted.structured_content["state_ready"]
                if self.stage == 4:
                    result = await session.call_tool(
                        "search_memory",
                        {"questions": ["Sara Kim LNS-22 assignment current status harness timers"]},
                    )
                    self.searches += 1
                    assert not result.is_error, result
                    self.delivered = result.structured_content
                    assert next(iter(self.delivered)) == "context_delta"
                    sara = next(
                        o
                        for o in self.delivered["context_delta"]["objects"]["upsert"]
                        if o.get("canonical_name") == "Sara Kim"
                    )
                    status = next(
                        e for e in sara["current_beliefs"] if e["stable_question"] == STATUS
                    )
                    assert "closure is not established" in status["current_answer"]
                    assert sara["write_scope"] == "direct"
                    assert "visible_evidence" not in self.delivered["search"]["results"]

        asyncio.run(tools())
        request = reconciliation_request(self.current())
        response = final()
        response["identity_batch"] = None
        response["response"]["objects"] = []
        trigger = request.trigger_evidence_handles[0].token
        if self.stage == 3:
            response["response"]["no_change_evidence_handles"] = [trigger]
        else:
            sara = next(o for o in request.objects if o.canonical_name == "Sara Kim")
            prior = next((b for b in sara.beliefs if b.topic == STATUS), None)
            basis = [trigger]
            if self.stage == 4:
                original = next(e for e in request.evidence if "research engineer" in e.content)
                basis.append(original.handle.token)
            belief = final()["response"]["objects"][0]["beliefs"][0]
            belief.update(
                belief=prior.belief.token if prior else None,
                stable_question=None if prior else STATUS,
                current_answer=ANSWERS[self.stage],
                basis_evidence_handles=basis,
                admission_path="existing_consequence" if prior else "direct_durable",
                consequence="Establishes or updates Sara Kim's existing assignment and status.",
            )
            beliefs = [belief]
            if self.stage == 1:
                beliefs.append(
                    {
                        **belief,
                        "stable_question": ROLE,
                        "current_answer": "Sara Kim is a research engineer.",
                    }
                )
            response["response"]["objects"] = [
                {"object": sara.object.token, "beliefs": beliefs, "remove": []}
            ]
        response = reviewed_fixture(response, [trigger])
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        response = reviewed_terminal(self, response, schema)
        jsonschema.validate(response, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(response))
        return subprocess.CompletedProcess(command, 0, "", "")


def test_done_revises_existing_person_question_after_new_harness_and_late_search(
    connection_factory, tenant
):
    app, _ids, viewer = staged(connection_factory, tenant, ())
    sara = register_object(app.objects, tenant, "Sara Kim", "sara", kind=ObjectKind.PERSON)
    loom = register_object(app.objects, tenant, "Loom", "loom")
    provider = SequenceProvider()
    runner = SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), provider, CONFIG
    )
    texts = [
        "Sara Kim is a research engineer. Sara Kim is assigned LNS-22 to align Experiment 12 "
        "harness timers for Loom; status is In Progress.",
        "Sara Kim verified the timer alignment and corrected replay for LNS-22. Closure is not "
        "established. Loom's research questions and customer workload qualification remain open.",
        "The Experiment 12 harness is a maintained measurement system, distinct from Loom.",
        "Experiment 12 harness: LNS-22 status In Progress -> Done. Assignee remains Sara Kim. "
        "Timer alignment committed. Closing this fix does not close Loom's research questions "
        "or qualify the customer workload.",
    ]
    role_before = None
    harness = None
    for stage, text in enumerate(texts, 1):
        provider.stage = stage
        if stage == 3:
            harness = register_object(
                app.objects, tenant, "Experiment 12 harness", "harness", kind=ObjectKind.SYSTEM
            )
        source = candidate(
            tenant, "decisions", f"transition-{stage}", "1", order=stage, content=text
        ).model_copy(
            update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
        )
        evidence = app.evidence.append_for_identity(source, f"held:transition-{stage}").evidence
        bind_objects(app.objects, evidence, (sara, loom) if stage < 3 else (harness,), viewer)
        result = runner.run(viewer, (evidence.evidence_id,))
        assert result.acknowledged
        before_calls = provider.calls
        assert runner.run(viewer, (evidence.evidence_id,)).replayed
        assert provider.calls == before_calls
        with connection_factory() as conn:
            rows = conn.execute(
                "SELECT dimension,entry_id,entry_version,statement,entry_version_id "
                "FROM semantic_runs.object_local_state_entry_versions ORDER BY entry_version"
            ).fetchall()
        role = next(r for r in rows if r[0] == ROLE)
        if role_before is None:
            role_before = role
        assert role == role_before
        if stage in (2, 3):
            assert "closure is not established" in [r for r in rows if r[0] == STATUS][-1][3]
    statuses = [r for r in rows if r[0] == STATUS]
    assert [r[2] for r in statuses] == [1, 2, 3]
    assert len({r[1] for r in statuses}) == 1
    assert "Done" in statuses[-1][3]
    assert "research questions and customer workload qualification remain open" in statuses[-1][3]
    assert len(rows) == 4  # Three status versions and one unchanged role.
    assert provider.calls == 4 and provider.searches == 1


class RecoveryProvider(ScriptedReviewProvider):
    """Scripted semantics over the actual shared source-review wire and persistence."""

    calls = 0

    def reconcile_identity_batch(self, request, sources, search, apply, lookup, current, **kwargs):
        self.current, self.apply = current, apply
        return super().reconcile_identity_batch(
            request, sources, search, apply, lookup, current, **kwargs
        )

    def _run_structured_stage(self, **kwargs):
        from fyralis.providers import IdentityBatchDecisions

        self.calls += 1
        result = self.apply(IdentityBatchDecisions(sources=(), finish=True))
        assert result["state_ready"]
        request = reconciliation_request(self.current())
        owner = next(o for o in request.objects if o.canonical_name == "Evan Brooks")
        prior = next((b for b in owner.beliefs if "QRY-31" in b.topic), None)
        payload = final(owner.object.token)
        payload["identity_batch"] = None
        row = payload["response"]["objects"][0]["beliefs"][0]
        row.update(
            belief=prior.belief.token if prior else None,
            stable_question=None if prior else "What is Evan Brooks's current status on QRY-31?",
            current_answer=(
                "Evan Brooks is assigned QRY-31 to measure cold-tier readback. "
                "The run command and tier setting are missing; sign-off remains open."
                if prior is None
                else "Evan Brooks is assigned QRY-31 to measure cold-tier readback. "
                "Evan reported the rerun command recovered and is sending it with the tier "
                "setting to Nikhil Rao. Receipt and cold-tier sign-off remain unconfirmed."
            ),
            inherit_prior_support=prior is not None,
            admission_path="existing_consequence" if prior else "direct_durable",
            consequence="Updates the measurement task and its outstanding sign-off condition.",
            basis_evidence_handles=[request.trigger_evidence_handles[0].token],
        )
        payload = reviewed_fixture(payload, [request.trigger_evidence_handles[0].token])
        assert not payload["response"]["objects"]
        payload = reviewed_terminal(self, payload, kwargs["schema"])
        jsonschema.validate(payload, kwargs["schema"])
        return json.dumps(payload).encode()


def test_recovered_command_revises_existing_entry_preserving_unconfirmed_signoff(
    connection_factory, tenant
):
    app, _, viewer = staged(connection_factory, tenant, ())
    evan = register_object(app.objects, tenant, "Evan Brooks", "evan", kind=ObjectKind.PERSON)
    nikhil = register_object(app.objects, tenant, "Nikhil Rao", "nikhil", kind=ObjectKind.PERSON)
    provider = RecoveryProvider(CodexCliConfig())
    runner = SharedIdentityBatchRunner(
        app, SharedIdentitySessions(connection_factory), provider, CONFIG
    )
    texts = [
        "Evan Brooks is assigned QRY-31 to measure cold-tier readback. "
        "The run command and tier setting are missing; sign-off remains open.",
        "Evan Brooks: The rerun command is recovered. "
        "Sending it with the tier setting to Nikhil Rao. "
        "Receipt and cold-tier sign-off remain unconfirmed.",
    ]
    for stage, text in enumerate(texts, 1):
        source = candidate(
            tenant, "decisions", f"recovered-{stage}", "1", order=stage, content=text
        ).model_copy(
            update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
        )
        evidence = app.evidence.append_for_identity(source, f"held:recovered-{stage}").evidence
        bind_objects(app.objects, evidence, (evan,) if stage == 1 else (evan, nikhil), viewer)
        assert runner.run(viewer, (evidence.evidence_id,)).acknowledged
        assert runner.run(viewer, (evidence.evidence_id,)).replayed
    with connection_factory() as conn:
        rows = conn.execute(
            "SELECT entry_id,entry_version,statement "
            "FROM semantic_runs.object_local_state_entry_versions "
            "ORDER BY entry_version"
        ).fetchall()
    assert len(rows) == 2 and rows[0][0] == rows[1][0]
    assert [r[1] for r in rows] == [1, 2]
    assert "command recovered" in rows[1][2]
    assert "sign-off remain unconfirmed" in rows[1][2]
    assert provider.calls == 2
