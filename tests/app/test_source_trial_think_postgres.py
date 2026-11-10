import hashlib
import json
from collections.abc import Callable
from pathlib import Path

import psycopg
import pytest
from psycopg import Connection
from pydantic import ValidationError

from fyralis.app.source_trial import (
    TrialImportLimitsV1,
    TrialLiveThinkControllerV1,
    TrialScriptedThinkControllerV1,
    TrialSourceImportError,
    TrialSourceImporterV1,
    TrialThinkControlsV1,
    TrialThinkPlannerV1,
    TrialThinkPreflightV1,
    TrialThinkPreflightV2,
)
from fyralis.foundation import FrozenClock
from fyralis.providers import CodexCliConfig
from fyralis.semantic_loop import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    NoChangeCall,
    SemanticTurnRequest,
    SemanticTurnResponse,
)
from tests.app.test_source_trial_postgres import _slack_observation, _spool


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _route_counts(postgres_database_url: str) -> tuple[int, int]:
    with psycopg.connect(postgres_database_url) as connection:
        row = connection.execute(
            """
            SELECT
                count(*) FILTER (WHERE status = 'pending'),
                count(*) FILTER (WHERE status = 'published')
            FROM evidence.route_outbox
            """
        ).fetchone()
    assert row is not None
    return int(row[0]), int(row[1])


class _RecordingNoChangeModel:
    def __init__(self) -> None:
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        return SemanticTurnResponse(calls=(NoChangeCall(reason="bounded live transport fake"),))


def test_think_preflight_is_content_free_exact_and_does_not_claim_routes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant,
    tmp_path: Path,
) -> None:
    spool = _spool(tmp_path / "spool", tuple(_slack_observation(i) for i in range(6)))
    importer = TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant))
    imported = importer.run(
        (spool,),
        tmp_path / "import.json",
        limits=TrialImportLimitsV1(
            max_observations=6,
            max_evidence=6,
            cohort_size=3,
            assimilation_batch_size=2,
        ),
    )
    controls = TrialThinkControlsV1(
        assimilation_batch_size=2,
        rendered_prompt_character_limit=60_000,
    )

    with pytest.raises(TrialSourceImportError, match="digest does not match"):
        TrialThinkPlannerV1(connection_factory).freeze(
            tmp_path / "import.json",
            "0" * 64,
            controls,
            tmp_path / "rejected-preflight.json",
        )

    plan = TrialThinkPlannerV1(connection_factory).freeze(
        tmp_path / "import.json",
        _sha256(tmp_path / "import.json"),
        controls,
        tmp_path / "think-preflight.json",
    )

    assert len(plan.batches) == 3
    assert plan.binding_count == 12
    assert plan.schema_version == "trial-think-preflight-v2"
    assert tuple(len(batch.evidence_ids) for batch in plan.batches) == (2, 2, 2)
    assert all(
        batch.mandatory_context_characters > batch.trigger_characters for batch in plan.batches
    )
    assert len({item for batch in plan.batches for item in batch.evidence_ids}) == 6
    assert plan.maximum_physical_calls_per_batch == 5
    assert plan.physical_call_ceiling == 15
    assert plan.maximum_rendered_prompt_characters == 900_000
    assert plan.controls.semantic_config.prompt_version == STATE_ONLY_PROMPT_VERSION
    assert plan.controls.semantic_config.protocol_version == STATE_ONLY_PROTOCOL_VERSION
    assert plan.controls.maximum_stage_batches is None
    assert _route_counts(postgres_database_url) == (6, 0)
    text = (tmp_path / "think-preflight.json").read_text(encoding="utf-8")
    assert "Synthetic message" not in text
    assert json.loads(text)["corpus_digest"] == imported.corpus_digest

    historical = plan.model_dump(mode="json")
    historical["schema_version"] = "trial-think-preflight-v1"
    for batch in historical["batches"]:
        batch.pop("mandatory_context_characters")
    historical_bytes = json.dumps(historical)
    assert TrialThinkPreflightV1.model_validate_json(historical_bytes).schema_version.endswith("v1")
    with pytest.raises(ValidationError):
        TrialThinkPreflightV2.model_validate_json(historical_bytes)


def test_think_preflight_rejects_a_batch_that_cannot_fit_bootstrap_context(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant,
    tmp_path: Path,
) -> None:
    observations = tuple(
        value.model_copy(
            update={"payload": value.payload.model_copy(update={"text": "x" * 30_000})}
        )
        for value in (_slack_observation(i) for i in range(3))
    )
    spool = _spool(tmp_path / "spool", observations)
    TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        (spool,),
        tmp_path / "import.json",
        limits=TrialImportLimitsV1(
            max_observations=3,
            max_evidence=3,
            cohort_size=3,
            assimilation_batch_size=3,
        ),
    )
    with pytest.raises(TrialSourceImportError, match="mandatory bootstrap limit"):
        TrialThinkPlannerV1(connection_factory).freeze(
            tmp_path / "import.json",
            _sha256(tmp_path / "import.json"),
            TrialThinkControlsV1(assimilation_batch_size=3),
            tmp_path / "think-preflight.json",
        )
    assert not (tmp_path / "think-preflight.json").exists()


def test_scripted_think_drain_pauses_resumes_and_accounts_for_every_batch(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant,
    tmp_path: Path,
) -> None:
    spool = _spool(tmp_path / "spool", tuple(_slack_observation(i) for i in range(6)))
    TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        (spool,),
        tmp_path / "import.json",
        limits=TrialImportLimitsV1(
            max_observations=6,
            max_evidence=6,
            cohort_size=3,
            assimilation_batch_size=2,
        ),
    )
    controls = TrialThinkControlsV1(
        assimilation_batch_size=2,
        rendered_prompt_character_limit=60_000,
    )
    TrialThinkPlannerV1(connection_factory).freeze(
        tmp_path / "import.json",
        _sha256(tmp_path / "import.json"),
        controls,
        tmp_path / "preflight.json",
    )
    controller = TrialScriptedThinkControllerV1(connection_factory, clock=FrozenClock(instant))

    preflight_digest = _sha256(tmp_path / "preflight.json")
    first = controller.run(
        tmp_path / "preflight.json",
        preflight_digest,
        tmp_path / "stage-1.json",
        batch_limit=1,
    )
    assert first.attempted_batches == 1
    assert first.completed_batches == 1
    assert first.physical_calls == 1
    assert first.remaining_planned_batches == 2
    assert _route_counts(postgres_database_url) == (4, 2)

    resumed = controller.run(
        tmp_path / "preflight.json",
        preflight_digest,
        tmp_path / "stage-rest.json",
        batch_limit=5,
    )
    assert resumed.attempted_batches == 2
    assert resumed.completed_batches == 2
    assert resumed.physical_calls == 2
    assert resumed.remaining_planned_batches == 0
    assert _route_counts(postgres_database_url) == (0, 6)
    assert all(item.succeeded for item in (*first.calls, *resumed.calls))
    assert all(item.rendered_prompt_characters <= 60_000 for item in resumed.calls)
    assert "Synthetic message" not in (tmp_path / "stage-rest.json").read_text()
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_effects"
        ).fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM semantic_runs.runs").fetchone() == (3,)


def test_live_think_requires_exact_spend_ack_and_drains_all_frozen_batches(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant,
    tmp_path: Path,
) -> None:
    spool = _spool(tmp_path / "spool", tuple(_slack_observation(i) for i in range(6)))
    import_path = tmp_path / "import.json"
    TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        (spool,),
        import_path,
        limits=TrialImportLimitsV1(
            max_observations=6,
            max_evidence=6,
            cohort_size=3,
            assimilation_batch_size=2,
        ),
    )
    preflight_path = tmp_path / "preflight.json"
    TrialThinkPlannerV1(connection_factory).freeze(
        import_path,
        _sha256(import_path),
        TrialThinkControlsV1(
            assimilation_batch_size=2,
            rendered_prompt_character_limit=60_000,
        ),
        preflight_path,
    )
    model = _RecordingNoChangeModel()
    controller = TrialLiveThinkControllerV1(
        connection_factory,
        config=CodexCliConfig(model="gpt-test-codex", reasoning_effort="medium"),
        model=model,
        clock=FrozenClock(instant),
    )

    with pytest.raises(TrialSourceImportError, match="data egress"):
        controller.run(
            preflight_path,
            _sha256(preflight_path),
            tmp_path / "rejected.json",
            data_egress_acknowledged=False,
            acknowledged_physical_call_ceiling=15,
        )
    assert model.requests == []
    assert _route_counts(postgres_database_url) == (6, 0)

    with pytest.raises(TrialSourceImportError, match="physical-call ceiling"):
        controller.run(
            preflight_path,
            _sha256(preflight_path),
            tmp_path / "wrong-ceiling.json",
            data_egress_acknowledged=True,
            acknowledged_physical_call_ceiling=5,
        )
    assert model.requests == []
    assert _route_counts(postgres_database_url) == (6, 0)

    partial_receipt_path = tmp_path / "live-partial.json"
    partial = controller.run(
        preflight_path,
        _sha256(preflight_path),
        partial_receipt_path,
        data_egress_acknowledged=True,
        acknowledged_physical_call_ceiling=15,
        batch_limit=1,
    )

    assert partial.attempted_batches == partial.completed_batches == 1
    assert partial.acknowledged_physical_call_ceiling == 15
    assert partial.maximum_physical_calls == 5
    assert partial.remaining_planned_batches == 2

    receipt_path = tmp_path / "live.json"
    result = controller.run(
        preflight_path,
        _sha256(preflight_path),
        receipt_path,
        data_egress_acknowledged=True,
        acknowledged_physical_call_ceiling=15,
    )

    assert result.attempted_batches == result.completed_batches == 2
    assert result.physical_calls == result.model_calls_external == 2
    assert result.acknowledged_physical_call_ceiling == 15
    assert result.maximum_physical_calls == 10
    assert result.remaining_planned_batches == 0
    assert result.provider_kind == "codex-cli-v1"
    assert result.model == "gpt-test-codex"
    assert result.reasoning_effort == "medium"
    assert result.state_effect_count == 0
    assert len(model.requests) == 3
    assert _route_counts(postgres_database_url) == (0, 6)
    raw = receipt_path.read_text(encoding="utf-8")
    assert "Synthetic message" not in raw
    assert json.loads(raw)["data_egress_acknowledged"] is True
