#!/usr/bin/env python3
"""Run a 1,000-signal multi-source pilot with automatic Scientific Learning."""

from __future__ import annotations

from pathlib import Path

from scripts import run_full_system_e2e_100 as full
from scripts import run_multisource_automatic_learning_pilot_200 as pilot

ROOT = Path(__file__).resolve().parents[1]
KIND = "multisource-automatic-learning-scale-1000-v2"
ARTIFACT_ROOT = ROOT / "artifacts" / "evaluation" / KIND
RUN_ROOT = ARTIFACT_ROOT / "runs"
PREFLIGHT = ARTIFACT_ROOT / "provider-free-preflight-v1.json"
SIGNAL_COUNT = 1_000
BATCH_SIZE = 20
RESTART_AFTER = 500
EXPECTED_BATCH_COUNT = 50
SEMANTIC_CALL_LIMIT = 120
LEARNING_CALL_LIMIT = 180
RENDERED_PROMPT_LIMIT = 100_000


def _configure_runner() -> None:
    pilot.KIND = KIND
    pilot.ARTIFACT_ROOT = ARTIFACT_ROOT
    pilot.RUN_ROOT = RUN_ROOT
    pilot.PREFLIGHT = PREFLIGHT
    pilot.SIGNAL_COUNT = SIGNAL_COUNT
    pilot.BATCH_SIZE = BATCH_SIZE
    pilot.RESTART_AFTER = RESTART_AFTER
    pilot.EXPECTED_BATCH_COUNT = EXPECTED_BATCH_COUNT
    pilot.SEMANTIC_CALL_LIMIT = SEMANTIC_CALL_LIMIT
    pilot.LEARNING_CALL_LIMIT = LEARNING_CALL_LIMIT
    pilot._configure_runner()
    full.RENDERED_PROMPT_LIMIT = RENDERED_PROMPT_LIMIT
    full._RUNTIME_PATHS = tuple(  # type: ignore[assignment]
        dict.fromkeys(
            (
                *full._RUNTIME_PATHS,
                "migrations/manifest.json",
                "migrations/semantic_runs/020_scientific_learning_v7.sql",
                "migrations/semantic_runs/021_scientific_learning_v8.sql",
                "migrations/semantic_runs/022_scientific_learning_v9.sql",
                "migrations/semantic_runs/023_scientific_learning_v10.sql",
                "migrations/semantic_runs/024_scientific_learning_v11.sql",
                "migrations/semantic_runs/025_investigation_question_capacity.sql",
                "migrations/semantic_runs/026_inline_search_replay.sql",
                "scripts/migrate.py",
                "scripts/run_multisource_automatic_learning_scale_1000.py",
            )
        )
    )


def main(argv: tuple[str, ...] | None = None) -> int:
    _configure_runner()
    return pilot.main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
