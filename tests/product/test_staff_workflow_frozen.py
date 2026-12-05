"""Only the explicit frozen runner can open these independent trials."""

import asyncio
import json
import os
from pathlib import Path

import pytest

from tests.support.staff_workflow_qualification import (
    CASES,
    CORPUS,
    LIVE_DIR,
    NATIVE_DIR,
    digest,
    write_json,
)


@pytest.mark.parametrize("case_id", CASES)
def test_signed_staff_teaching_case(case_id, request, tmp_path):
    mode = os.getenv("FYRALIS_STAFF_TRIAL_MODE")
    if mode not in ("native", "live"):
        pytest.skip("Run through the packaged staff qualification entry point")
    from tests.support.staff_workflow_freeze import verify_freeze
    from tests.support.staff_workflow_qualification_journey import run_case

    release = Path(os.environ["FYRALIS_STAFF_FROZEN_RELEASE"])
    manifest = release.parent / "manifest.json"
    verify_freeze(manifest)
    output = Path(os.environ["FYRALIS_STAFF_TRIAL_OUTPUT"])
    assert output.resolve().parent == release.parent.parent
    if mode == "native":
        assert output.name == NATIVE_DIR or output.name.startswith("native-replay-")
    else:
        assert output.name == LIVE_DIR
    corpus = json.loads((release.parent / "source" / CORPUS).read_bytes())
    assert tuple(c["id"] for c in corpus) == CASES
    case = next(c for c in corpus if c["id"] == case_id)
    from psycopg_pool import ConnectionPool

    from fyralis.app.database_scope import reset_pool_connection

    dsn = request.getfixturevalue("postgres_database_url")
    live = request.getfixturevalue("staff_trial_models")
    assert (live is not None) == (mode == "live")

    def progress(stage, **fields):
        with (output / (case_id + ".jsonl")).open("a") as journal:
            journal.write(json.dumps({"stage": stage, **fields}) + "\n")

    contact_start = live.physical_calls() if live else 0

    try:
        with ConnectionPool(dsn, min_size=2, max_size=12, reset=reset_pool_connection) as pool:
            pool.wait(timeout=15)
            result = asyncio.run(run_case(pool.connection, tmp_path, case, live, progress))
    finally:
        if live:
            live.state.case = None
        contact_end = live.physical_calls() if live else 0
        progress(
            "allowance",
            first_ordinal=contact_start + 1,
            last_ordinal=contact_end,
            physical_model_calls=contact_end - contact_start,
        )
    write_json(
        output / (case_id + ".json"),
        {
            "mode": mode,
            "case": case_id,
            "manifest_sha256": digest(manifest),
            "physical_model_calls": contact_end - contact_start,
            **result,
        },
    )

    assert not result["missing_business_evidence"], result["missing_business_evidence"]
