import pytest

from fyralis.tools import ToolRejected
from fyralis.tools.tabular import (
    ColumnRule,
    ComparisonRule,
    TabularFixture,
    TabularFunction,
    evaluate_tabular,
    qualify_tabular,
)


def spec(operation="equal"):
    return TabularFunction(
        columns=(
            ColumnRule(slot="left", source="id", target="id"),
            ColumnRule(slot="left", source="value", target="value", kind="decimal"),
            ColumnRule(slot="right", source="id", target="id"),
            ColumnRule(slot="right", source="actual", target="value", kind="decimal"),
        ),
        join_keys=("id",),
        comparisons=(ComparisonRule(left="value", right="value", operation=operation),),
    )


def test_wrong_candidate_corrected_independently_then_useful_values():
    cases = (
        TabularFixture(
            [{"id": "x", "value": "1.10"}], [{"id": "x", "actual": "1.10"}], "consistent"
        ),
        TabularFixture([{"id": "x", "value": "2"}], [{"id": "x", "actual": "1"}], "mismatch"),
        TabularFixture([{"id": "x", "value": ""}], [{"id": "x", "actual": "1"}], "unknown"),
    )
    with pytest.raises(ToolRejected):
        qualify_tabular(spec("greater_or_equal"), cases)
    receipt = qualify_tabular(spec(), cases)
    assert len(receipt["artifact_digest"]) == 64
    assert evaluate_tabular(spec(), cases[0].left, cases[0].right).status == "consistent"
    assert evaluate_tabular(spec(), cases[1].left, cases[1].right).status == "mismatch"
    assert evaluate_tabular(spec(), cases[2].left, cases[2].right).status == "unknown"


def test_limits_duplicate_and_type_recovery():
    a = [{"id": "x", "value": "1"}]
    b = [{"id": "x", "actual": "1"}]
    with pytest.raises(ToolRejected, match="bounds"):
        evaluate_tabular(spec(), a, b, max_visits=0)
    with pytest.raises(ToolRejected, match="Duplicate"):
        evaluate_tabular(spec(), a + a, b)
    with pytest.raises(ToolRejected):
        evaluate_tabular(spec(), [{"id": "x", "value": "NaN"}], b)
    assert evaluate_tabular(spec(), a, b).processing_complete
