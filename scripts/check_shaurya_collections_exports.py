"""Run one offline Collections invoice spot check against a Finance control."""

import argparse
import csv
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Literal

from pydantic import field_validator

from fyralis.app.jagadamba_staff_presets import PRESETS
from fyralis.app.staff_preset_runtime import preset_measurement_checks
from fyralis.app.work_artifacts import MAX_BYTES, WorkArtifactService
from fyralis.connectors.operations.local_formats import CSV
from fyralis.connectors.operations.workflow_records import (
    RecordCheck,
    RecordSource,
    evaluate_records,
)
from fyralis.foundation import AccessLabel, Contract, PrincipalContext
from fyralis.tools import ToolRejected
from fyralis.tools.artifacts import Digest


def parse_cutoff(token: str) -> datetime:
    """Interpret the offset declared by Finance, without guessing a time or zone."""
    try:
        cutoff = datetime.fromisoformat(token)
        if cutoff.utcoffset() is not None:
            return cutoff.astimezone(UTC)
    except (ValueError, OverflowError):
        pass
    raise ValueError("ISO 8601 cutoff timestamps require an explicit UTC offset.")


class _FinanceControl(Contract):
    account: str
    bill: str
    expected_balance: str
    aged_amount_basis: Literal["gross", "already-net"]
    aged_cutoff: str
    allocations_cutoff: str
    balance_cutoff: str


class FinancePreflightReceipt(Contract):
    result: Literal["pass"]
    cutoff: str
    aged_sha256: Digest
    allocations_sha256: Digest

    @field_validator("cutoff")
    @classmethod
    def _offset_cutoff(cls, value: str) -> str:
        parse_cutoff(value)
        return value


class _PreflightFailure(Exception):
    pass


def _check(aged: Path, allocations: Path, control: _FinanceControl) -> FinancePreflightReceipt:
    if control.aged_amount_basis != "gross":
        raise _PreflightFailure(
            "The aged export already includes allocations. Supply the amount before allocations."
        )
    try:
        cutoff = parse_cutoff(control.balance_cutoff)
        aged_cutoff = parse_cutoff(control.aged_cutoff)
        allocations_cutoff = parse_cutoff(control.allocations_cutoff)
    except ValueError as error:
        raise _PreflightFailure(str(error)) from None
    if aged_cutoff != cutoff or allocations_cutoff != cutoff:
        raise _PreflightFailure(
            "The export and independent balance cutoffs must identify the same instant."
        )

    principal = PrincipalContext(
        tenant_id="finance-preflight", principal_id="offline-reviewer", policy_version=1
    )
    preset = PRESETS["collections"]
    with TemporaryDirectory(prefix="fyralis-finance-preflight-") as directory:
        store = WorkArtifactService(
            {"exports": (Path(directory), AccessLabel(tenant_id=principal.tenant_id))},
            authorize=lambda p, resource: p == principal and resource == "exports",
        )
        refs = {}
        for name, path in zip(preset.sources, (aged, allocations), strict=True):
            with path.open("rb") as stream:
                raw = stream.read(MAX_BYTES + 1)
            refs[name] = store.put(principal, name, "exports", name, raw, CSV)

        ((_, measurement),) = preset_measurement_checks("collections", refs, for_workspace=True)
        try:
            comparison = RecordCheck.model_validate(
                {
                    **measurement.model_dump(),
                    "comparison": "eq",
                    "threshold": control.expected_balance,
                }
            )
        except ValueError:
            raise _PreflightFailure(
                "Supply the independent balance as an exact NPR decimal."
            ) from None
        measured = evaluate_records(store, principal, comparison)
        row = next((x for x in measured.rows if x.key == (control.account, control.bill)), None)
        if row is None:
            raise _PreflightFailure(
                "Select an overdue invoice in the aged export by account and bill."
            )
        if row.reason:
            raise _PreflightFailure(f"The selected invoice cannot be reconciled. {row.reason}.")
        paid = row.operands[1]
        if paid is None or Decimal(paid) <= 0:
            raise _PreflightFailure("Please use a sample with a positive net NPR allocation.")
        if row.status != "met":
            raise _PreflightFailure(
                "The result does not match the independent Finance balance. "
                "Check the amount basis, source coverage and posting mapping."
            )
        if row.value is None or Decimal(row.value) <= 0:
            raise _PreflightFailure(
                "Use a partially paid invoice with a positive outstanding balance."
            )
        billed = measurement.sources[0]
        age = RecordCheck(
            sources=(
                RecordSource(
                    source=billed.source,
                    keys=billed.keys,
                    value="days_late",
                    where=dict(zip(billed.keys, row.key, strict=True)),
                ),
            ),
            operation="sum",
            comparison="gt",
            threshold="0",
        )
        if not any(x.status == "met" for x in evaluate_records(store, principal, age).rows):
            raise _PreflightFailure("Select an overdue invoice in the aged export.")
        aged_ref, allocations_ref = measured.sources
        return FinancePreflightReceipt(
            result="pass",
            cutoff=cutoff.isoformat(),
            aged_sha256=aged_ref.sha256,
            allocations_sha256=allocations_ref.sha256,
        )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--aged", type=Path, required=True, help="aged export CSV")
    parser.add_argument("--allocations", type=Path, required=True, help="allocation export CSV")
    parser.add_argument("--control", type=Path, required=True, help="private Finance control JSON")
    args = parser.parse_args()
    try:
        control = _FinanceControl.model_validate_json(args.control.read_bytes())
    except (OSError, ValueError):
        parser.exit(
            1,
            "Finance preflight failed. Supply the private Finance control JSON with its "
            "invoice key, amount basis, independent balance and three cutoffs.\n",
        )
    try:
        receipt = _check(args.aged, args.allocations, control)
    except _PreflightFailure as error:
        parser.exit(1, f"Finance preflight failed. {error}\n")
    except (OSError, ValueError, ArithmeticError, csv.Error, ToolRejected):
        parser.exit(
            1,
            "Finance preflight failed. Check both files against the native Collections "
            "CSV headers, field formats and size limit.\n",
        )
    print(receipt.model_dump_json())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
