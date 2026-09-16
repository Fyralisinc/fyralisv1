#!/usr/bin/env python3
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

from fyralis.foundation import (
    AccessLabel,
    EvidenceId,
    ObjectId,
    TenantId,
)
from fyralis.memory import MemoryEditBatch, Remember
from fyralis.semantic_loop import RememberCall, parse_memory_tool_call
from fyralis_evaluation import ReferenceAdmission, ReferenceEvidence, ReferenceMemory
from fyralis_evaluation.phase0 import compose_phase0
from fyralis_evaluation.scenarios import ExpectedEffect, OpenScenarioSuite

ROOT = Path(__file__).resolve().parents[1]


def _run_check(script: str) -> None:
    subprocess.run([sys.executable, str(ROOT / "scripts" / script)], check=True)


def _reference_smoke() -> None:
    tenant = TenantId("i0")
    admission = ReferenceAdmission(
        evidence={
            EvidenceId("e1"): ReferenceEvidence(
                evidence_id=EvidenceId("e1"), access=AccessLabel(tenant_id=tenant)
            )
        },
        objects=frozenset({ObjectId("atlas")}),
    )
    provider_call = RememberCall(statement="Atlas legal approval is pending ⟦e1⟧.")
    if parse_memory_tool_call("remember", provider_call.model_dump()) != provider_call:
        raise AssertionError("provider-visible natural-language tool contract failed")
    batch = MemoryEditBatch(
        edits=(
            Remember(
                meaning="Atlas legal approval is pending.",
                object_ids=(ObjectId("atlas"),),
                basis_evidence_ids=(EvidenceId("e1"),),
            ),
        )
    )
    memory = ReferenceMemory()
    first = memory.apply(
        tenant_id=tenant,
        command_id="i0-command",
        at=datetime(2026, 8, 9, tzinfo=UTC),
        batch=batch,
        admission=admission,
    )
    replay = memory.apply(
        tenant_id=tenant,
        command_id="i0-command",
        at=datetime(2026, 8, 9, tzinfo=UTC),
        batch=batch,
        admission=admission,
    )
    if first != replay or len(memory.current(tenant)) != 1:
        raise AssertionError("reference memory replay/currentness contract failed")


def _open_scenarios() -> None:
    suite = OpenScenarioSuite.load(ROOT / "fyralis_evaluation" / "open_cases.json")
    effects = {
        "new-coherent-update": frozenset({ExpectedEffect.REMEMBER}),
        "same-meaning-new-support": frozenset({ExpectedEffect.SAME_AS}),
        "same-identity-state-update": frozenset({ExpectedEffect.REPLACE}),
        "identity-uncertain": frozenset({ExpectedEffect.ABSTAIN}),
        "explicit-retraction": frozenset({ExpectedEffect.RETIRE}),
        "irrelevant-observation": frozenset({ExpectedEffect.NO_CHANGE}),
        "routine-operational-noise": frozenset({ExpectedEffect.NO_CHANGE}),
        "valuable-decision-inside-operational-update": frozenset({ExpectedEffect.REMEMBER}),
        "plural-batch-partial-contribution": frozenset({ExpectedEffect.REMEMBER}),
    }
    effects.update(
        {case.case_id: case.required_effects for case in suite.cases if case.case_id not in effects}
    )
    suite.assert_oracle_effects(effects)


def main() -> int:
    _run_check("check_architecture.py")
    _run_check("check_contract_snapshot.py")
    application = compose_phase0()
    if application.connector.poll(None) != ((), None):
        raise AssertionError("synthetic connector no-op composition failed")
    _reference_smoke()
    _open_scenarios()
    print("I0: PASS — contracts, fakes, reference memory, open scenarios, boundaries")
    print("I0 makes no runtime implementation or model-quality claim.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
