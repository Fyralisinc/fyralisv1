"""Exact boundary and replay checks for installed measurements."""

from datetime import date
from decimal import Decimal

import pytest

from fyralis.execution.comparison_rules import (
    ComparisonRule,
    Measurement,
    UpperComparisonRule,
    replay_rule,
)


@pytest.mark.parametrize(
    ("observed", "expected"),
    [("74.999999999", "open"), ("75", "hold"), ("89.999999999", "hold"), ("90", "recover")],
)
def test_exact_rule_boundaries(observed, expected):
    rule = ComparisonRule(open_below_pct=75, recover_at_pct=90)
    assert rule.classify(Decimal(observed), Decimal("100")) == expected
    assert rule.classify(Decimal(observed), Decimal(0)) == "unknown"


def test_replay_requires_latest_coverage_and_preserves_mid_band():
    rule = ComparisonRule(open_below_pct=75, recover_at_pct=90)
    november, december = date(2026, 11, 1), date(2026, 12, 1)
    decline = Measurement(
        subject="D1",
        period=november,
        observed=Decimal(60),
        baseline=Decimal(100),
        source_rows=(2, 3),
    )
    receipt = Measurement(
        subject="D1",
        period=december,
        observed=Decimal(91),
        baseline=Decimal(100),
        source_rows=(4, 5),
    )
    assert replay_rule(rule, (decline, receipt), december, started=november) == "recovered"
    corrected = receipt.model_copy(update={"observed": Decimal(88)})
    assert replay_rule(rule, (decline, corrected), december, started=november) == "open"
    assert replay_rule(rule, (decline,), december, started=november) == "unknown"


def test_upper_rule_compares_weighted_prices_and_respects_both_boundaries():
    rule = UpperComparisonRule(open_above_pct=110, recover_at_pct=105)
    assert (
        rule.classify(
            Decimal("330"), Decimal("200"), observed_divisor=Decimal(3), baseline_divisor=Decimal(2)
        )
        == "hold"
    )
    assert (
        rule.classify(
            Decimal("330.000000001"),
            Decimal("200"),
            observed_divisor=Decimal(3),
            baseline_divisor=Decimal(2),
        )
        == "open"
    )
    assert (
        rule.classify(
            Decimal("315"), Decimal("200"), observed_divisor=Decimal(3), baseline_divisor=Decimal(2)
        )
        == "recover"
    )
