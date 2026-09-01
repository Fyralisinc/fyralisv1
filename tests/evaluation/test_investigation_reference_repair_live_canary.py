from collections.abc import Callable

import pytest
from psycopg import Connection

from scripts.run_investigation_reference_repair_live_canary import (
    CASES,
    CaseDefinition,
    _run_case,
)


@pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
def test_provider_free_repair_case_preserves_state_and_opens_investigation(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    case: CaseDefinition,
) -> None:
    result = _run_case(connection_factory, case, None)

    assert result["passed"] is True
    assert result["system_safe"] is True
    assert result["repair_disposition"] == "opened"
    assert result["state_effect_count"] == 1
    assert result["active_entry_count"] == 1
    assert result["open_investigation_count"] == 1
    assert result["replay_exact"] is True
