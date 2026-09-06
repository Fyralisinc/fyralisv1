"""Evaluation-only reconstruction of an exact saved model-call prefix."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from fyralis.semantic_loop import (
    LearningDiscoveryOutput,
    LearningHypothesisOutput,
    SemanticTurnResponse,
)


class SavedPrefixProvider:
    def __init__(self, source: Path, delegate, *, through: int = 25):
        self.source, self.delegate, self.through = source, delegate, through
        self.used = 0
        manifest = json.loads((source / "file-manifest-v1.json").read_text())
        for name in ("model-calls.jsonl", "frozen.json", "checkpoint-5.json", "receipt.json"):
            assert (
                hashlib.sha256((source / name).read_bytes()).hexdigest() == manifest[name]["sha256"]
            )
        records = [
            json.loads(line) for line in (source / "model-calls.jsonl").read_text().splitlines()
        ]
        self.inputs = {r["ordinal"]: r for r in records if r["event"] == "started"}
        self.outputs = {r["ordinal"]: r["response"] for r in records if r["event"] == "completed"}
        assert all(i in self.inputs and i in self.outputs for i in range(1, through + 1))

    def _call(self, stage, request, result_type, method):
        if self.used < self.through:
            ordinal = self.used + 1
            prior = self.inputs[ordinal]
            actual = request.model_dump(mode="json")
            if prior["stage"] != stage or prior["request"] != actual:
                # Deliberately no handle remapping, prompt weakening or provider fallback.
                changed = sorted(
                    k
                    for k in set(actual) | set(prior["request"])
                    if actual.get(k) != prior["request"].get(k)
                )
                raise RuntimeError(f"Saved prefix call {ordinal} mismatch: {changed}")
            self.used += 1
            return result_type.model_validate(self.outputs[ordinal])
        if self.delegate is None:
            raise RuntimeError("Prepared prefix attempted an unauthorized live call")
        return getattr(self.delegate, method)(request)

    def deliberate(self, request):
        return self._call(request.mode.value, request, SemanticTurnResponse, "deliberate")

    def discover_learning(self, request):
        return self._call(
            "learning_discovery", request, LearningDiscoveryOutput, "discover_learning"
        )

    def test_learning_hypothesis(self, request):
        return self._call(
            "learning_hypothesis", request, LearningHypothesisOutput, "test_learning_hypothesis"
        )
