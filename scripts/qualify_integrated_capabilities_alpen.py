#!/usr/bin/env python3
"""Frozen standalone Learning -> request assessment -> archived-evidence reassessment.

No seeded capability map, employee impersonation, execution, messaging or automatic retries.
Each phase is explicit and uses one fresh shared four-physical-call allowance.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest.mock import patch

from fyralis.app import CapabilityOperationGrant, compose_runtime
from fyralis.app.capability_requests import CapabilityReviewCommand
from fyralis.foundation import EvidenceId, ObjectId, RunId
from fyralis.providers import CodexCliConfig
from fyralis.providers.openai_embeddings import OpenAIEmbeddingTransport
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop.capabilities import CapabilityReference
from fyralis.semantic_loop.capability_operations import (
    CapabilityRequestTerms,
    CreateCapabilityRequest,
)
from fyralis.semantic_loop.scientific_learning import (
    ScientificLearningFrontierRequest,
    ScientificLearningSeedRequest,
)
from scripts.run_capability_autonomy_alpen import CapturedProvider, Trial, deny, save
from scripts.serve_company_preview import AskCalls


class IntegratedTrial(Trial):
    def compose(self, provider):
        actor = next(o["object_id"] for o in self.packet["objects"] if o["object_kind"] == "person")
        mapped = ObjectId(self.mapping["objects"][actor]) if hasattr(self, "mapping") else None
        return compose_runtime(
            self.connect,
            provider,
            scientific_learning_model=provider,
            clock=self.clock,
            capability_operation_learning_principal=self.viewer,
            capability_operation_authorizer=lambda p, o: (
                CapabilityOperationGrant(
                    actor_object_id=mapped, roles=frozenset({"request", "plan"})
                )
                if mapped is not None and p == self.viewer
                else None
            ),
        )


def freeze(root: Path):
    files = {}
    for prefix in ("src", "migrations"):
        for path in Path(prefix).rglob("*"):
            if path.is_file() and path.suffix in {".py", ".md", ".json", ".sql"}:
                files[str(path.resolve())] = hashlib.sha256(path.read_bytes()).hexdigest()
    for name in (
        "scripts/qualify_integrated_capabilities_alpen.py",
        "scripts/run_capability_autonomy_alpen.py",
        "scripts/serve_company_preview.py",
    ):
        path = Path(name).resolve()
        files[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
    save(
        root / "runtime-manifest.json",
        {"files": files, "model": "gpt-6.1-sol", "effort": "high", "timeout": 600},
    )


def verify(root: Path):
    for name, digest in json.loads((root / "runtime-manifest.json").read_text())["files"].items():
        assert hashlib.sha256(Path(name).read_bytes()).hexdigest() == digest, name
    assert not (root / "allowance-closed.json").exists(), "Qualification allowance is closed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("prepare", "discovery", "assess", "reassess", "retire"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--capability-id")
    args = parser.parse_args()
    root = args.root
    trial = IntegratedTrial(root, "live")
    if args.phase == "prepare":
        trial.create()
        freeze(root)
        save(
            root / "preflight.json",
            {
                "passed": True,
                "initial_capability_count": 0,
                "authority": "bounded model qualification; no employee reply or execution",
            },
        )
        return
    trial.mapping = json.loads((trial.directory / "mapping.json").read_text())
    if args.phase == "retire":
        trial.retire()
        usages = [json.loads(p.read_text()) for p in root.glob("model*/usage.json")]
        save(
            root / "allowance-closed.json",
            {
                "closed": True,
                "usage": usages,
                "physical_calls": sum(u.get("physical_calls", 0) for u in usages),
                "remaining_cancelled": 4 - sum(u.get("physical_calls", 0) for u in usages),
            },
        )
        return
    verify(root)
    stage = trial.directory / args.phase
    stage.mkdir(exist_ok=False)
    if args.phase == "reassess":
        # Separate explicit allowance; never increase or reopen the exhausted discovery ledger.
        assert json.loads((root / "assessment-source-review.json").read_text())["passed"]
        original = json.loads((root / "model/usage.json").read_text())
        assert original["physical_calls"] == 2
        save(
            root / "model/closed.json",
            {"closed": True, "usage": original, "unused_calls_cancelled": 2},
        )
        calls = AskCalls(root / "model-reassessment", calls=1)
    else:
        assert not (root / "model/closed.json").exists()
        calls = AskCalls(root / "model", calls=4, resume=(root / "model").exists())

    def transport(*a: Any, **kw: Any):
        verify(root)
        return calls.invoke(*a, **kw)

    provider = CapturedProvider(
        CodexCliConfig(model="gpt-6.1-sol", reasoning_effort="high", timeout_seconds=600),
        runner=transport,
        tool_runner=transport,
        mcp_event_sink=calls.event,
        mcp_tool_result_sink=calls.event,
    )
    provider.stage = stage
    app = trial.compose(provider)
    try:
        with patch.object(OpenAIEmbeddingTransport, "embed", deny):
            if args.phase == "discovery":
                with trial.connect() as c:
                    assert (
                        c.execute(
                            "SELECT count(*) FROM semantic_runs.capability_versions"
                        ).fetchone()[0]
                        == 0
                    )
                snapshot = app.retrieval.bootstrap(
                    trial.tenant,
                    trial.viewer,
                    BootstrapRequest(
                        mode=BootstrapMode.ASSIMILATION,
                        scope_id=RunId("integrated:discovery"),
                        trigger_evidence_id=EvidenceId(
                            next(iter(trial.mapping["evidence"].values()))
                        ),
                        object_ids=tuple(ObjectId(o) for o in trial.mapping["objects"].values()),
                    ),
                ).snapshot
                result = app.scientific_learning_loop.run_pass_with_tools(
                    ScientificLearningFrontierRequest(
                        tenant_id=trial.tenant,
                        principal=trial.viewer,
                        learning_run_id=RunId("integrated:discovery"),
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
                save(stage / "result.json", result.model_dump(mode="json"))
                assert result.status == "completed"
            elif args.phase == "assess":
                assert args.capability_id
                # Capability selection is reviewed against actual discovery output first.
                with trial.connect() as c:
                    row = c.execute(
                        "SELECT record FROM semantic_runs.capability_versions WHERE "
                        "capability_id=%s ORDER BY version DESC LIMIT 1",
                        (args.capability_id,),
                    ).fetchone()
                assert row
                record = row[0]
                terms = CapabilityRequestTerms(
                    capability=CapabilityReference(
                        capability_id=args.capability_id, version=record["version"]
                    ),
                    provider_object_id=ObjectId(record["provider_object_id"]),
                    outcome="Carry the incident hotfix through Testnet and mainnet promotion",
                    quantity=Decimal("1"),
                    unit="incident remediation",
                    destination="Alpen mainnet",
                    specification="Testnet validation, deployment and mainnet release confirmation",
                    deliver_by=datetime(2026, 10, 24, 5, tzinfo=UTC),
                    acceptance_criteria=("Explicit mainnet release confirmation",),
                )
                request = app.capability_requests.create(
                    trial.viewer,
                    CreateCapabilityRequest(command_id="integrated-request", terms=terms),
                ).request
                save(trial.directory / "request.json", request.model_dump(mode="json"))
                result = app.capability_requests.assess(
                    trial.viewer,
                    request.request_id,
                    CapabilityReviewCommand(
                        command_id="integrated-assess", expected_version=request.version
                    ),
                )
                save(stage / "result.json", result.model_dump(mode="json"))
            else:
                request = json.loads((trial.directory / "request.json").read_text())
                trial.restore(app, later=True)
                trial.check_inputs(app, later=True)
                current = app.capability_requests.get(trial.viewer, request["request_id"])
                # This is actual archived original evidence, not a fabricated employee answer.
                result = app.capability_requests.assess(
                    trial.viewer,
                    current.request_id,
                    CapabilityReviewCommand(
                        command_id="integrated-reassess", expected_version=current.version
                    ),
                )
                save(stage / "result.json", result.model_dump(mode="json"))
    except BaseException as error:
        save(stage / "failure.json", {"type": type(error).__name__, "error": str(error)})
        raise
    finally:
        for key, q in getattr(provider, "prepared", {}).items():
            save(
                stage / (hashlib.sha256(key.encode()).hexdigest()[:12] + "-context.json"),
                q.current().model_dump(mode="json"),
            )
        trial.capture(args.phase)
        calls.close()


if __name__ == "__main__":
    main()
