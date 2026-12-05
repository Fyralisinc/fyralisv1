"""Independently expected queries for the signed installed analytics rehearsal."""

import csv
import hashlib
import io
import json
from base64 import b64encode
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures/jagadamba_analytics"


@dataclass(frozen=True)
class AnalyticsCase:
    id: str
    question: str
    as_of: str
    filters: dict[str, str]
    expected: dict[str, Any]
    expected_source_rows: tuple[int, ...]
    disposition: str

    @classmethod
    def from_item(cls, item: dict[str, Any]) -> "AnalyticsCase":
        filters = dict(item["filters"])
        if "view" in item:
            filters["view"] = item["view"]
        return cls(
            id=item["id"],
            question=item["question"],
            as_of=item["as_of"],
            filters=filters,
            expected=item["expected"],
            expected_source_rows=tuple(item.get("expected_source_rows", ())),
            disposition=item.get("disposition", "answer"),
        )

    def context(self, domain: str, *, revision: int | None = None) -> dict[str, Any]:
        value = {"domain": domain, "as_of": self.as_of, "filters": self.filters}
        if revision is not None:
            value["revision"] = revision
        return value


@dataclass(frozen=True)
class AnalyticsExport:
    domain: str
    name: str
    content: bytes
    expected_rows: int
    source_as_of: str
    expected_total: str | dict[str, str] | None
    cases: tuple[AnalyticsCase, ...]

    @property
    def sha256(self) -> str:
        return hashlib.sha256(self.content).hexdigest()

    def payload(
        self,
        command_id: str,
        expected_revision: int | None = None,
        *,
        as_of: str | None = None,
    ) -> dict[str, Any]:
        body = {
            "command_id": command_id,
            "content_base64": b64encode(self.content).decode("ascii"),
            "media_type": "text/csv",
            "expected_rows": self.expected_rows,
            "as_of": as_of or self.source_as_of,
        }
        if self.expected_total is not None:
            body["expected_total"] = self.expected_total
        if expected_revision is not None:
            body["expected_revision"] = expected_revision
        return body


def _csv(records: list[dict[str, Any]]) -> bytes:
    # The source line is assigned by the real importer from the physical CSV position.
    fields = list(dict.fromkeys(key for row in records for key in row if key != "source_row"))
    stream = io.StringIO(newline="")
    writer = csv.DictWriter(stream, fieldnames=fields, extrasaction="ignore", lineterminator="\n")
    writer.writeheader()
    writer.writerows(records)
    return stream.getvalue().encode()


def _export(
    domain: str,
    name: str,
    content: bytes,
    source_as_of: str,
    expected_total: str | dict[str, str] | None,
    cases: list[dict[str, Any]] | tuple[dict[str, Any], ...],
) -> AnalyticsExport:
    count = sum(1 for _ in csv.DictReader(io.StringIO(content.decode("utf-8-sig"))))
    return AnalyticsExport(
        domain,
        name,
        content,
        count,
        source_as_of,
        expected_total,
        tuple(AnalyticsCase.from_item(case) for case in cases),
    )


def benchmark_exports() -> tuple[AnalyticsExport, ...]:
    from tests.support import jagadamba_procurement_fixtures as procurement
    from tests.support import jagadamba_receivables_fixtures as receivables

    inv_cases = json.loads((FIXTURES / "inventory-benchmark.json").read_text())
    exports = []
    for key, item in procurement.EXPORTS.items():
        name = "procurement.csv" if key == "base" else f"procurement-{key}.csv"
        cases = [case for case in procurement.ASK_CASES if case["export"] == key]
        exports.append(
            _export(
                "procurement",
                name,
                _csv(item["rows"]),
                procurement.SOURCE_AS_OF,
                item["control_total"],
                cases,
            )
        )
    for name in ("inventory-stale.csv", "inventory.csv"):
        cases = [case for case in inv_cases if case["fixture"] == name]
        as_of = {case["data_as_of"] for case in cases}
        if len(as_of) != 1:
            raise ValueError(f"Expected one source cutoff for {name}")
        exports.append(
            _export(
                "inventory",
                name,
                (FIXTURES / name).read_bytes(),
                next(iter(as_of)),
                None,
                cases,
            )
        )
    exports.append(
        _export(
            "receivables",
            "receivables.csv",
            _csv(receivables.EXPORT_ROWS),
            receivables.TREND_CUTOFF,
            receivables.EXPECTED_CONTROL,
            receivables.ASK_CASES,
        )
    )
    for export in exports:
        if not export.cases:
            raise ValueError(f"The synthetic fixture {export.name} has no oracle cases")
    identifiers = [case.id for export in exports for case in export.cases]
    if len(identifiers) != 30 or len(set(identifiers)) != 30:
        raise ValueError("The installed analytics run requires 30 independent question cases")
    return tuple(exports)


def fixture_exports() -> dict[str, AnalyticsExport]:
    """Return the latest small load input in each domain, including its independent oracle."""
    return {
        export.domain: export
        for export in benchmark_exports()
        if export.name == f"{export.domain}.csv"
    }
