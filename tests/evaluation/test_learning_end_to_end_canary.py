import json
from datetime import UTC, datetime

import psycopg
from psycopg import sql

from fyralis.app.companyyear_bundle import file_digest
from fyralis.semantic_loop import (
    NoChangeCall,
    SemanticTurnRequest,
    SemanticTurnResponse,
    StateEntryAdd,
    UpdateObjectStateCall,
)
from scripts.run_learning_end_to_end_canary import (
    ARTIFACT_ROOT,
    PREFLIGHT,
    _create_database,
    _execute,
    _json_digest,
    _ReferenceModel,
    _runtime_digest,
    _validate_preflight,
)
from scripts.run_state_first_longitudinal_assay import _with_required_state_reviews


class _NoCometStateModel(_ReferenceModel):
    @_with_required_state_reviews
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        trigger_content = "\n".join(
            item.content
            for item in request.context.visible_evidence
            if item.handle in request.context.trigger.evidence_handles
        )
        if "Launch Comet" in trigger_content:
            self.semantic_requests.append(request)
            return SemanticTurnResponse(
                calls=(NoChangeCall(reason="No current Comet State was established."),)
            )
        return super().deliberate(request)


class _DualDownstreamStateModel(_ReferenceModel):
    @_with_required_state_reviews
    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        trigger = {
            item.handle: item.content
            for item in request.context.visible_evidence
            if item.handle in request.context.trigger.evidence_handles
        }
        if any("Launch Delta" in content for content in trigger.values()):
            self.semantic_requests.append(request)
            objects = {
                item.canonical_name: item.handle for item in request.context.resolved_objects
            }
            evidence_handles = tuple(trigger)
            return SemanticTurnResponse(
                calls=(
                    UpdateObjectStateCall(
                        object=objects["Launch Delta"],
                        add=(
                            StateEntryAdd(

                                dimension="manual approval wait",
                                statement=(
                                    "Launch Delta is currently waiting for manual approval in "
                                    "Security Review Process."
                                ),
                                basis_evidence_handles=evidence_handles,
                            ),
                        ),
                    ),
                    UpdateObjectStateCall(
                        object=objects["Security Review Process"],
                        add=(
                            StateEntryAdd(

                                dimension="Launch Delta approval",
                                statement=(
                                    "Security Review Process currently has manual approval "
                                    "pending for Launch Delta."
                                ),
                                basis_evidence_handles=evidence_handles,
                            ),
                        ),
                    ),
                )
            )
        return super().deliberate(request)


def test_learning_end_to_end_digest_matches_serialized_datetime() -> None:
    timestamp = datetime(2026, 8, 24, 2, 15, tzinfo=UTC)

    assert _json_digest({"at": timestamp}) == _json_digest({"at": timestamp.isoformat()})


def test_learning_end_to_end_live_cardinality_adjudication_is_exact() -> None:
    historical_root = ARTIFACT_ROOT.parent / "learning-end-to-end-live-v1"
    path = historical_root / "live-cardinality-adjudication-v1.json"
    adjudication = json.loads(path.read_text(encoding="utf-8"))
    expected_digest = adjudication.pop("receipt_digest")
    source = adjudication["source"]
    source_path = historical_root.parents[2] / source["receipt_path"]
    raw = json.loads(source_path.read_text(encoding="utf-8"))
    raw_digest = raw.pop("receipt_digest")

    assert _json_digest(adjudication) == expected_digest
    assert adjudication["passed"] is True
    assert adjudication["provider_calls"] == 0
    assert adjudication["current_expectations_digest"] == (
        "1b90d76a0cdb9dd7b36ed8f3082c6f6d814c5a29b73f1d93a1617d7dc95de106"
    )
    assert file_digest(source_path) == source["receipt_sha256"]
    assert _json_digest(raw) == raw_digest == source["receipt_digest"]
    assert raw["failed_invariants"] == ["seven_observed_and_one_synthesized_entry"]
    assert raw["physical_model_calls"] == raw["model_shaped_calls"] == 5
    assert raw["metrics"]["observed_entry_versions"] == 8
    assert raw["metrics"]["synthesized_entry_versions"] == 1
    assert len(raw["downstream_outcome"]["object_state_receipt"]["updates"]) == 2
    assert raw["learning_replay"]["replayed"] is True
    assert raw["downstream_replay"]["replayed"] is True
    assert all(
        raw["metrics"][key] == 0 for key in ("propositions", "memory_commits", "investigations")
    )


def test_learning_end_to_end_preflight_matches_current_runtime() -> None:
    _validate_preflight(PREFLIGHT, _runtime_digest())
    receipt = json.loads(PREFLIGHT.read_text(encoding="utf-8"))

    assert receipt["passed"] is True
    assert receipt["failed_invariants"] == []
    assert receipt["physical_model_calls"] == 0
    assert receipt["model_shaped_calls"] == 5
    assert receipt["learning_outcome"]["disposition"] == "written"
    assert receipt["learning_replay"]["replayed"] is True
    assert receipt["downstream_outcome"]["disposition"] == "completed_with_writes"
    assert receipt["downstream_replay"]["replayed"] is True
    assert receipt["retrieval_probe"]["expected_evidence_retrieved"] is True
    assert receipt["retrieval_probe"]["read_only"] is True
    assert receipt["metrics"]["observed_entry_versions"] == 7
    assert receipt["metrics"]["synthesized_entry_versions"] == 1
    assert len(receipt["metrics"]["downstream_governing_entry_ids"]) == 1


def test_learning_end_to_end_executes_and_replays_synthesized_context() -> None:
    database, database_url = _create_database()
    try:
        model = _ReferenceModel()
        result = _execute(database_url, model)

        assert result["failed_invariants"] == []
        assert len(model.semantic_requests) == 4
        assert len(model.learning_requests) == 1
        assert result["metrics"]["learning_batch_status"] == "completed"
        assert result["metrics"]["learning_provider_calls"] == 1
        assert result["retrieval_probe"]["expected_evidence_retrieved"] is True
        assert result["retrieval_probe"]["read_only"] is True
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database)))


def test_learning_end_to_end_skips_downstream_when_learning_has_no_entry() -> None:
    database, database_url = _create_database()
    try:
        model = _NoCometStateModel()
        result = _execute(database_url, model)

        assert "downstream_skipped_without_synthesized_entry" in result["failed_invariants"]
        assert result["downstream_outcome"] is None
        assert result["downstream_replay"] is None
        assert len(model.semantic_requests) == 3
        assert len(model.learning_requests) == 0
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database)))


def test_learning_end_to_end_accepts_two_grounded_downstream_states() -> None:
    database, database_url = _create_database()
    try:
        model = _DualDownstreamStateModel()
        result = _execute(database_url, model)

        assert result["failed_invariants"] == []
        assert result["metrics"]["observed_entry_versions"] == 8
        assert len(result["downstream_outcome"]["object_state_receipt"]["updates"]) == 2
        assert len(result["metrics"]["downstream_governing_entry_ids"]) == 1
        assert len(result["metrics"]["downstream_effect_governing_entry_ids"]) == 2
        assert all(
            lineage == result["metrics"]["downstream_governing_entry_ids"]
            for lineage in result["metrics"]["downstream_effect_governing_entry_ids"]
        )
    finally:
        with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
            admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(database)))
