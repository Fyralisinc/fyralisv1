"""Run each fixed Jagadamba comparison on immutable originals and revisions."""

import csv
import io
import json
from pathlib import Path

import pytest

from fyralis.app.jagadamba_staff_presets import PRESETS
from fyralis.app.work_artifacts import WorkArtifactService
from fyralis.connectors.operations.local_formats import CSV
from fyralis.connectors.operations.workflow_records import evaluate_records
from fyralis.foundation import AccessLabel
from tests.tools.test_dispatch import P

CORPUS = Path(__file__).parents[1] / "fixtures/staff_taught_workflows/six_cases.json"
CASES = json.loads(CORPUS.read_text())


@pytest.mark.parametrize("case", CASES, ids=[case["id"] for case in CASES])
def test_preset_uses_original_rows_and_tracks_posted_revisions(tmp_path, case):
    preset = PRESETS[case["id"]]
    assert preset.version == 1
    assert preset.sources == tuple(case["fresh"])
    assert preset.roles == tuple(case["business_checks"]["required_roles"])
    assert preset.progress_source == case["mechanics"].get("progress_source")
    key = tuple(case["expected"]["key"])
    assert all(
        question.format(value="0", **{f"key_{i}": v for i, v in enumerate(key)})
        for question in preset.questions
    )

    store = WorkArtifactService(
        {"records": (tmp_path, AccessLabel(tenant_id=P.tenant_id))},
        authorize=lambda principal, resource: principal == P,
    )

    def upload(filename, rows, revision=None):
        raw = io.StringIO(newline="")
        csv.writer(raw).writerows(rows)
        return store.put(
            P,
            f"{filename}:{revision}",
            "records",
            filename,
            raw.getvalue().encode(),
            CSV,
            expected_revision=revision,
        )

    refs = {filename: upload(filename, rows) for filename, rows in case["fresh"].items()}

    def result(check):
        rows = evaluate_records(store, P, check).rows
        (row,) = (row for row in rows if row.key == key)
        assert all(row.source_rows)
        return row

    primary, opening, settlement, supplemental = preset.checks(refs)
    assert preset.primary_label
    assert len(preset.measurement_labels) == len(supplemental)
    assert result(primary).value == case["mechanics"]["fresh_value"]
    opened = {row.key for row in evaluate_records(store, P, opening).rows if row.status == "met"}
    assert opened == {key}
    assert result(settlement).status == "unmet"

    expected = case["expected"]
    measured = {result(rule).value for rule in supplemental}
    if case["id"] == "orders":
        orders = case["fresh"][preset.sources[0]]
        available = orders[1][orders[0].index("available_bags")]
        assert measured == {expected["arrived_initial"], available}
    elif case["id"] == "dispatch":
        assert expected["arrived"] in measured
    elif case["id"] == "lost_sales":
        assert expected["decline"] in measured
    elif case["id"] == "management":
        assert {
            expected[field]
            for field in (
                "prior_intensity",
                "spend_change",
                "tariff_effect_at_current_use",
                "remaining_bill_effect",
            )
        } <= measured

    bodies = case["fresh"]
    revised = {filename: list(rows) for filename, rows in bodies.items()}
    expected_values = case["mechanics"].get(
        "monitored_values",
        [
            case["mechanics"]["fresh_value"],
            expected.get("after_first"),
            expected.get("after_second"),
        ],
    )
    assert result(settlement).value == expected_values[0]
    for i, (filename, row) in enumerate(case["revisions"], 1):
        revised[filename].append(row)
        refs[filename] = upload(filename, revised[filename], refs[filename].logical_revision)
        _, _, revised_settlement, revised_supplemental = preset.checks(refs)
        assert result(revised_settlement).value == expected_values[i]
        assert result(revised_settlement).status == (
            "met" if i == 2 and case["id"] in {"daily", "dispatch", "lost_sales"} else "unmet"
        )
    if case["id"] == "lost_sales":
        assert expected["contribution"] in {result(rule).value for rule in revised_supplemental}
