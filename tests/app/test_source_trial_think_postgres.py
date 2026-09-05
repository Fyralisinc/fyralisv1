import hashlib
import json
from collections.abc import Callable
from pathlib import Path

import psycopg
import pytest
from psycopg import Connection

from fyralis.app.source_trial import (
    TrialImportLimitsV1,
    TrialScriptedThinkControllerV1,
    TrialSourceImportError,
    TrialSourceImporterV1,
    TrialThinkControlsV1,
    TrialThinkPlannerV1,
)
from fyralis.foundation import FrozenClock
from fyralis.semantic_loop import STATE_ONLY_PROMPT_VERSION, STATE_ONLY_PROTOCOL_VERSION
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
        maximum_stage_batches=25,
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
    assert tuple(len(batch.evidence_ids) for batch in plan.batches) == (2, 2, 2)
    assert len({item for batch in plan.batches for item in batch.evidence_ids}) == 6
    assert plan.maximum_physical_calls_per_batch == 5
    assert plan.physical_call_ceiling == 15
    assert plan.maximum_rendered_prompt_characters == 900_000
    assert plan.controls.semantic_config.prompt_version == STATE_ONLY_PROMPT_VERSION
    assert plan.controls.semantic_config.protocol_version == STATE_ONLY_PROTOCOL_VERSION
    assert _route_counts(postgres_database_url) == (6, 0)
    text = (tmp_path / "think-preflight.json").read_text(encoding="utf-8")
    assert "Synthetic message" not in text
    assert json.loads(text)["corpus_digest"] == imported.corpus_digest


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
        maximum_stage_batches=25,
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
