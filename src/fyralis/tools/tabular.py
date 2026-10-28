"""Closed, bounded tabular functions. Specifications are data, never host code."""

import time
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Any, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract
from fyralis.tools.dispatch import ToolRejected, canonical_json

CellType = Literal["string", "integer", "decimal", "boolean", "aware_datetime"]


class ColumnRule(Contract):
    slot: Literal["left", "right"]
    source: str = Field(min_length=1, max_length=200)
    target: str = Field(min_length=1, max_length=200)
    kind: CellType = "string"
    normalize: Literal["none", "strip", "casefold"] = "none"
    enum_map: dict[str, str] = Field(default_factory=dict, max_length=100)


class ComparisonRule(Contract):
    left: str = Field(min_length=1, max_length=200)
    right: str = Field(min_length=1, max_length=200)
    operation: Literal["equal", "not_equal", "less_or_equal", "greater_or_equal"] = "equal"
    null_policy: Literal["unknown", "mismatch"] = "unknown"


class TabularFunction(Contract):
    format_version: Literal[1] = 1
    profile: Literal["tabular_function_v1"] = "tabular_function_v1"
    columns: tuple[ColumnRule, ...] = Field(min_length=2, max_length=64)
    join_keys: tuple[str, ...] = Field(min_length=1, max_length=3)
    comparisons: tuple[ComparisonRule, ...] = Field(min_length=1, max_length=32)

    @model_validator(mode="after")
    def closed_shape(self) -> "TabularFunction":
        if len(self.columns) + len(self.comparisons) > 32:
            raise ValueError("Function has at most32 declared operations")
        if len(set(self.join_keys)) != len(self.join_keys):
            raise ValueError("Join columns must be unique")
        names = {
            slot: [c.target for c in self.columns if c.slot == slot] for slot in ("left", "right")
        }
        for slot, keys in names.items():
            if len(set(keys)) != len(keys) or not set(self.join_keys) <= set(keys):
                raise ValueError(f"{slot} requires unique columns and every join key")
        if any(
            c.left not in names["left"] or c.right not in names["right"] for c in self.comparisons
        ):
            raise ValueError("Comparisons must name declared columns")
        if len(self.model_dump_json().encode()) > 16 * 1024:
            raise ValueError("Function candidate exceeds16KiB")
        return self


class RowCheck(Contract):
    key: tuple[str, ...]
    status: Literal["consistent", "mismatch", "unknown"]
    reasons: tuple[str, ...]


class TabularResult(Contract):
    status: Literal["consistent", "mismatch", "unknown"]
    rows: tuple[RowCheck, ...]
    left_rows: int
    right_rows: int
    processing_complete: bool = True


class _Budget:
    def __init__(self, max_visits: int, seconds: float):
        self.remaining = max_visits
        self.ends = time.monotonic() + seconds

    def visit(self, n: int = 1) -> None:
        self.remaining -= n
        if self.remaining < 0 or time.monotonic() > self.ends:
            raise ToolRejected(
                "function_limit", "Narrow the table/function to its installed evaluation bounds."
            )


def _convert(value: Any, rule: ColumnRule) -> Any:
    if value is None or value == "":
        return None
    if isinstance(value, (dict, list, float)):
        raise ValueError("Use scalar literal cells and exact decimal strings")
    text = str(value)
    if len(text) > 10000:
        raise ValueError("Cell exceeds its bound")
    if rule.normalize == "strip":
        text = text.strip()
    elif rule.normalize == "casefold":
        text = text.casefold()
    text = rule.enum_map.get(text, text)
    if rule.kind == "string":
        return text
    if rule.kind == "integer":
        if (
            isinstance(value, bool)
            or len(text) > 100
            or text.strip() != text
            or any(c not in "-0123456789" for c in text)
        ):
            raise ValueError("Use a bounded literal integer")
        return int(text)
    if rule.kind == "decimal":
        if len(text) > 100:
            raise ValueError("Decimal token is too long")
        number = Decimal(text)
        if not number.is_finite() or abs(number.adjusted()) > 100:
            raise ValueError("Use a bounded finite decimal")
        return number
    if rule.kind == "boolean":
        if value is True or text == "true":
            return True
        if value is False or text == "false":
            return False
        raise ValueError("Use true or false")
    result = datetime.fromisoformat(text.replace("Z", "+00:00"))
    if result.tzinfo is None:
        raise ValueError("Datetime requires a timezone")
    return result


def evaluate_tabular(
    spec: TabularFunction,
    left: list[dict[str, Any]],
    right: list[dict[str, Any]],
    *,
    max_visits: int = 5_000_000,
    seconds: float = 10,
) -> TabularResult:
    budget = _Budget(max_visits, seconds)
    tables = []
    try:
        for slot, rows in (("left", left), ("right", right)):
            if len(rows) > 100000:
                raise ValueError("Table exceeds100000 rows")
            converted = {}
            rules = [r for r in spec.columns if r.slot == slot]
            for row in rows:
                budget.visit()
                cells = {}
                for rule in rules:
                    budget.visit()
                    if rule.source not in row:
                        raise ValueError(f"Missing declared column {rule.source}")
                    cells[rule.target] = _convert(row[rule.source], rule)
                key = tuple(cells[k] for k in spec.join_keys)
                if any(v is None for v in key):
                    raise ValueError("Join keys cannot be empty")
                if key in converted:
                    raise ValueError("Duplicate join key; aggregate explicitly before joining")
                converted[key] = cells
            tables.append(converted)
        output = []
        for key in sorted(tables[0].keys() | tables[1].keys(), key=str):
            budget.visit()
            a, b = tables[0].get(key), tables[1].get(key)
            states, reasons = [], []
            if a is None or b is None:
                states, reasons = ["unknown"], ["Unmatched input row"]
            else:
                for comparison in spec.comparisons:
                    budget.visit()
                    x, y = a[comparison.left], b[comparison.right]
                    if x is None or y is None:
                        states.append(comparison.null_policy)
                        reasons.append(f"Missing {comparison.left}/{comparison.right}")
                    else:
                        if type(x) is not type(y):
                            raise ValueError("Comparison types differ")
                        if comparison.operation == "equal":
                            matched = x == y
                        elif comparison.operation == "not_equal":
                            matched = x != y
                        elif comparison.operation == "less_or_equal":
                            matched = x <= y
                        else:
                            matched = x >= y
                        states.append("consistent" if matched else "mismatch")
                        if not matched:
                            reasons.append(
                                f"{comparison.left} {comparison.operation} "
                                f"{comparison.right} failed"
                            )
            status: Literal["consistent", "mismatch", "unknown"] = (
                "mismatch"
                if "mismatch" in states
                else "unknown"
                if "unknown" in states
                else "consistent"
            )
            output.append(RowCheck(key=tuple(map(str, key)), status=status, reasons=tuple(reasons)))
        overall: Literal["consistent", "mismatch", "unknown"] = (
            "mismatch"
            if any(r.status == "mismatch" for r in output)
            else "unknown"
            if not output or any(r.status == "unknown" for r in output)
            else "consistent"
        )
        result = TabularResult(
            status=overall, rows=tuple(output), left_rows=len(left), right_rows=len(right)
        )
        budget.visit(len(output))
        if len(result.model_dump_json().encode()) > 16 * 1024 * 1024:
            raise ValueError("Output exceeds artifact limit")
        return result
    except (ValueError, TypeError, InvalidOperation) as error:
        raise ToolRejected("invalid_table", str(error)[:1000]) from None


@dataclass(frozen=True)
class TabularFixture:
    left: list[dict[str, Any]]
    right: list[dict[str, Any]]
    expected: Literal["consistent", "mismatch", "unknown"]


def qualify_tabular(spec: TabularFunction, fixtures: tuple[TabularFixture, ...]) -> dict[str, str]:
    """Only trusted callers supply fixtures and expected results."""
    if {f.expected for f in fixtures} != {"consistent", "mismatch", "unknown"}:
        raise ValueError("Independent fixtures must cover consistent/mismatch/unknown")
    for index, fixture in enumerate(fixtures):
        if evaluate_tabular(spec, fixture.left, fixture.right).status != fixture.expected:
            raise ToolRejected(
                "qualification_failed",
                f"Candidate failed independent case{index}; correct its mapping/comparisons.",
            )
    import hashlib

    def hashed(value: object) -> str:
        return hashlib.sha256(canonical_json(value).encode()).hexdigest()

    return {
        "artifact_digest": hashed(spec.model_dump(mode="json")),
        "suite_digest": hashed(
            [{"left": f.left, "right": f.right, "expected": f.expected} for f in fixtures]
        ),
        "input_schema_digest": hashed(
            {
                "columns": [c.model_dump(mode="json") for c in spec.columns],
                "keys": list(spec.join_keys),
            }
        ),
        "output_schema_digest": hashed(TabularResult.model_json_schema()),
    }
