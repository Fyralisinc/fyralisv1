#!/usr/bin/env python3
"""Bounded live inquiry assay over exact archived Alpen evidence; no employee messaging."""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import time
from pathlib import Path
from unittest.mock import patch

from fyralis.app import compose_runtime
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.foundation import ObjectId, PrincipalId, RunId
from fyralis.providers import CodexCliConfig
from fyralis.providers.codex_transport import _run_process
from fyralis.providers.learning_wire import decode_learning_effect
from fyralis.providers.openai_embeddings import OpenAIEmbeddingTransport
from fyralis.semantic_loop.capabilities import (
    CapabilityChange,
    CapabilityPublication,
    CapabilityReference,
)
from fyralis.semantic_loop.capability_inquiries import CapabilityNeed
from fyralis.semantic_loop.scientific_learning import (
    LearningDiscoveryOutput,
    LearningSeedProposal,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from scripts.run_capability_autonomy_alpen import CapturedProvider, Trial, append, deny, save
from tests.capabilities.test_partial_alpen import INCIDENT
from tests.support.semantic_loop_native_learning_effect import capability_review

DEFAULT = Path("/Users/rachinkalakheti/fyralis-capability-inquiry-alpen-20261023-01")
BASELINE = Path(
    "/Users/rachinkalakheti/fyralis-capability-autonomy-partial-alpen-20261023-01/live/discovered-programs.json"
)
MODEL = "gpt-6.1-sol"
OUTCOME = (
    "Assess whether Alpen can carry the incident hotfix through Testnet and mainnet "
    "promotion, and what would be required before relying on that delivery."
)


class InquiryTrial(Trial):
    def __init__(self, root):
        super().__init__(root, "live")
        self.recipient = self.viewer.model_copy(
            update={"principal_id": PrincipalId("archived-alpen-recipient-review")}
        )

    def compose(self, provider):
        def authorize(principal, owner):
            receipt = self.directory / "initial-review.json"
            if principal != self.recipient or not receipt.exists():
                return None
            question = json.loads(receipt.read_text()).get("human_question")
            return (
                None
                if question is None
                else GoalDeclarationGrant(
                    actor_object_id=ObjectId(question["recipient_object_id"]),
                    required_compartments=frozenset(),
                )
            )

        return compose_runtime(
            self.connect,
            provider,
            scientific_learning_model=provider,
            clock=self.clock,
            capability_inquiry_authorizer=authorize,
            goal_gap_authorizer=lambda p, g: False,
            goal_gap_reader_authorizer=lambda p, g: p == self.viewer,
            goal_next_authorizer=lambda p, g: False,
        )


class BaselineReplay:
    """Replay only one exact prior autonomous definition, never author a live result."""

    def __init__(self, trial):
        self.trial = trial

    def run_learning_pass_with_tools(self, request, select, prepare, **options):
        incident = next(e for e in request.frontier_entries if INCIDENT in e.entry_version_id)
        ids = select(
            LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis="Restore the saved partial incident capability as a baseline.",
                        why_useful="Fixture setup; no fresh autonomous gap or routing claim.",
                        focus_object_ids=(incident.object_id,),
                        source_entry_version_ids=(incident.entry_version_id,),
                    ),
                )
            )
        )
        q = prepare(ids[0])
        for trajectory in q.current().trajectories:
            for entry in trajectory.entries:
                for source in entry.source_metadata:
                    if source.source_locator:
                        offset = 0
                        while True:
                            page = q.read_source(source.source_locator, offset)
                            if page["next_offset"] is None:
                                break
                            offset = page["next_offset"]
        q.read_capabilities({})
        q.explain(
            "Fixture setup replays the exact saved live partial incident description. "
            "Branch execution, images, deployment and mainnet promotion remain unproved."
        )
        saved = next(
            r
            for r in json.loads(BASELINE.read_text())
            if r["definition"]["name"] == "Deployed-base hotfix scoping and branch request"
        )
        owner = ObjectId(
            self.trial.mapping["objects"][self.trial.packet["goal"]["owner_object_id"]]
        )
        change = CapabilityChange.model_validate_json(
            json.dumps(
                {
                    "key": "restored-live-hotfix",
                    "operation": "create",
                    "provider_object_id": owner,
                    "definition": saved["definition"],
                    "assessment": saved["assessment"],
                    "episode": saved["episodes"][0] if saved["episodes"] else None,
                }
            )
        )
        q.publish_capabilities(
            CapabilityPublication(
                command_id="restore-saved-live-program", changes=(change,)
            ).model_dump(mode="json")
        )
        q.explain(
            "Saved live program restored unchanged as reported action. No gap, recipient "
            "or later response is supplied by this fixture setup."
        )
        effect = {
            "decision": "no_candidate",
            "reason": "Baseline fixture setup only.",
            "capability_review": capability_review(q.current()).model_dump(mode="json"),
        }
        output, issues = decode_learning_effect({"result": effect}, q.current())
        assert not issues, issues
        assert q.submit(output)["status"] == "accepted"
        save(self.trial.directory / "baseline-context.json", q.current().model_dump(mode="json"))


def need_for(trial):
    return CapabilityNeed.model_validate_json((trial.directory / "need.json").read_text())


def prepare(trial):
    with (
        patch.object(subprocess, "Popen", deny),
        patch.object(OpenAIEmbeddingTransport, "embed", deny),
    ):
        trial.create()
        app = trial.compose(BaselineReplay(trial))
        snapshot = app.retrieval.freeze_snapshot(
            trial.tenant, trial.viewer, RunId("baseline:snapshot")
        )
        result = app.scientific_learning_loop.run_pass_with_tools(
            ScientificLearningFrontierRequest(
                tenant_id=trial.tenant,
                principal=trial.viewer,
                learning_run_id=RunId("baseline:restore"),
                learning_scope="company",
            ),
            ScientificLearningSeedRequest(
                tenant_id=trial.tenant,
                principal=trial.viewer,
                learning_scope="company",
                snapshot=snapshot,
                fallback_owner_object_id=ObjectId(
                    trial.mapping["objects"][trial.packet["goal"]["owner_object_id"]]
                ),
            ),
        )
        assert result.status == "completed"
        views = app.capabilities.catalog(trial.viewer, tuple(trial.mapping["objects"].values()))
        assert len(views) == 1
        record = views[0].record
        saved = next(
            r
            for r in json.loads(BASELINE.read_text())
            if r["definition"]["name"] == record.definition.name
        )
        assert record.definition.model_dump(mode="json") == saved["definition"]
        need = CapabilityNeed(
            capability=CapabilityReference(
                capability_id=record.capability_id, version=record.version
            ),
            requested_outcome=OUTCOME,
            materiality="Release decisions distinguish reported incident preparation "
            "from delivery that can currently be relied upon.",
        )
        save(trial.directory / "need.json", need.model_dump(mode="json"))
        save(trial.directory / "baseline.json", record.model_dump(mode="json"))
        trial.capture("prepared")
        save(
            trial.root / "preflight.json",
            {
                "passed": True,
                "baseline": "Exact prior live definition replay",
                "initial_capabilities": 1,
                "initial_states": len(trial.packet["initial_state_ids"]),
                "held_original_physically_absent": True,
                "physical_calls": 0,
            },
        )


def freeze(root):
    files = [p for folder in ("src", "migrations") for p in Path(folder).rglob("*") if p.is_file()]
    files += [
        Path(__file__),
        Path("scripts/run_capability_autonomy_alpen.py"),
        Path("tests/capabilities/test_partial_alpen.py"),
        BASELINE,
        root / "source-packet.json",
    ]
    save(
        root / "runtime-manifest.json",
        {
            "files": {
                str(p.resolve()): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in files
                if "__pycache__" not in str(p)
            }
        },
    )


def verify(root):
    manifest = json.loads((root / "runtime-manifest.json").read_text())
    for name, digest in manifest["files"].items():
        assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, name


def run(trial, phase):
    verify(trial.root)
    assert json.loads((trial.root / "preflight.json").read_text())["passed"]
    stage = trial.directory / phase
    stage.mkdir(exist_ok=False)
    physical = 0

    def transport(command, prompt, workspace, timeout, environment, abort):
        nonlocal physical
        assert physical == 0, "No implicit retry or extra physical launch"
        verify(trial.root)
        budget = json.loads((trial.root / "budget.json").read_text())
        assert budget["status"] == "open" and budget["used"] < budget["limit"]
        slot = budget["used"] + 1
        with (trial.root / f"launch-{slot}-intent.json").open("x") as stream:
            json.dump({"phase": phase, "model": MODEL, "reasoning": "high", "timeout": 600}, stream)
        budget["used"] = slot
        save(trial.root / "budget.json", budget)
        physical += 1
        (stage / "prompt.txt").write_text(prompt)
        for p in workspace.iterdir():
            if p.is_file():
                shutil.copyfile(p, stage / p.name)
        save(
            stage / "launch.json",
            {"command": command, "native_timeout": timeout, "physical_timeout": min(timeout, 600)},
        )
        start = time.monotonic()
        try:
            return _run_process(
                command,
                prompt,
                workspace,
                min(timeout, 600),
                child_environment=environment,
                diagnostic_sink=lambda e: append(stage / "diagnostics.jsonl", e),
                interaction_sink=lambda e: append(stage / "interactions.jsonl", e),
                abort=abort,
            )
        finally:
            save(
                stage / "transport.json",
                {"seconds": time.monotonic() - start, "physical_launches": physical},
            )
            for p in workspace.iterdir():
                if p.is_file():
                    shutil.copyfile(p, stage / p.name)

    provider = CapturedProvider(
        CodexCliConfig(model=MODEL, reasoning_effort="high", timeout_seconds=600),
        runner=deny,
        tool_runner=transport,
        diagnostic_sink=lambda e: append(stage / "diagnostics.jsonl", e),
        mcp_event_sink=lambda e: append(stage / "host-events.jsonl", e),
        mcp_tool_result_sink=lambda e: append(stage / "tool-results.jsonl", e),
    )
    provider.stage = stage
    app = trial.compose(provider)
    need = need_for(trial)
    if phase == "reassessment":
        first = json.loads((trial.directory / "initial-review.json").read_text())
        assert first["question_id"] and first["investigation_id"] and first["human_question"]
        assert json.loads((trial.root / "initial-source-review.json").read_text())["passed"]
        trial.restore(app, later=True)
        trial.check_inputs(app, later=True)
        original = trial.packet["support_closures"][trial.packet["late_state_ids"][0]][0]
        need = need.model_copy(
            update={
                "resume_investigation_id": first["investigation_id"],
                "answer_evidence_id": trial.mapping["evidence"][original],
            }
        )
        save(stage / "need.json", need.model_dump(mode="json"))
    try:
        with patch.object(OpenAIEmbeddingTransport, "embed", deny):
            review = app.capability_inquiries.review(trial.viewer, need, "alpen:" + phase)
        save(trial.directory / (phase + "-review.json"), review.model_dump(mode="json"))
        if review.question_id and phase == "initial":
            # A test login grants only the actual model-selected Person; no reply impersonation.
            disclosed = app.capability_inquiries.get_question(trial.recipient, review.question_id)
            save(stage / "recipient-disclosure.json", disclosed.model_dump(mode="json"))
        save(
            stage / "result.json",
            {
                "completed": review.result.status == "completed",
                "question_issued": bool(review.question_id),
                "assessment": review.assessment.model_dump(mode="json")
                if review.assessment
                else None,
                "physical_launches": physical,
            },
        )
        print(json.dumps(review.model_dump(mode="json"), indent=2))
    except BaseException as error:
        save(stage / "failure.json", {"type": type(error).__name__, "error": str(error)})
        raise
    finally:
        for key, question in getattr(provider, "prepared", {}).items():
            save(
                stage / (hashlib.sha256(key.encode()).hexdigest()[:12] + "-context.json"),
                question.current().model_dump(mode="json"),
            )
        trial.capture(phase)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("prepare", "initial", "reassessment", "close"))
    parser.add_argument("--root", type=Path, default=DEFAULT)
    args = parser.parse_args()
    trial = InquiryTrial(args.root)
    if args.mode == "prepare":
        assert not (args.root / "budget.json").exists()
        prepare(trial)
        freeze(args.root)
        save(
            args.root / "budget.json",
            {
                "status": "open",
                "limit": 3,
                "used": 0,
                "model": MODEL,
                "reasoning": "high",
                "per_launch_seconds": 600,
                "embeddings": 0,
                "authority": "Fresh user-authorized Alpen gap/routing/reassessment test",
                "no_implicit_retry": True,
            },
        )
    elif args.mode == "close":
        trial.retire()
        budget = json.loads((args.root / "budget.json").read_text())
        budget.update(status="closed", unused_closed=budget["limit"] - budget["used"])
        save(args.root / "budget.json", budget)
        save(
            args.root / "database-closeout.json",
            {
                "database": trial.meta,
                "retained_owned_copies": [],
                "free_gib": round(shutil.disk_usage(args.root).free / 1024**3, 2),
            },
        )
    else:
        run(trial, args.mode)


if __name__ == "__main__":
    main()
