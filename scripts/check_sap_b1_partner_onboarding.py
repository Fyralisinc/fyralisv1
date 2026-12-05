#!/usr/bin/env python3
"""Check a private offline SAP declaration file; stdout contains fixed diagnostics only."""

from __future__ import annotations

import json
import math
import os
import stat
import sys

from fyralis.app.sap_b1_partner_onboarding import (
    evaluate_sap_b1_partner_onboarding,
    onboarding_report,
)

MAX_INPUT_BYTES = 65536


def _unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result: dict[str, object] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate key")
        result[key] = value
    return result


def _reject_constant(value: str) -> None:
    raise ValueError("nonfinite number")


def _finite_float(value: str) -> float:
    result = float(value)
    if not math.isfinite(result):
        raise ValueError("nonfinite number")
    return result


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    report = onboarding_report(["input_unavailable"])
    if len(args) == 1:
        descriptor = None
        try:
            # Nonblocking avoids opening a FIFO indefinitely; fstat closes race windows.
            descriptor = os.open(args[0], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            info = os.fstat(descriptor)
            if not stat.S_ISREG(info.st_mode):
                raise OSError("not regular")
            if info.st_size > MAX_INPUT_BYTES:
                report = onboarding_report(["invalid_json"])
            else:
                with os.fdopen(descriptor, "rb") as stream:
                    descriptor = None
                    body = stream.read(MAX_INPUT_BYTES + 1)
                if len(body) > MAX_INPUT_BYTES:
                    raise ValueError("oversize")
                value = json.loads(
                    body.decode("utf-8"),
                    object_pairs_hook=_unique_object,
                    parse_constant=_reject_constant,
                    parse_float=_finite_float,
                )
                report = evaluate_sap_b1_partner_onboarding(value)
        except OSError:
            report = onboarding_report(["input_unavailable"])
        except (ValueError, RecursionError, OverflowError):
            report = onboarding_report(["invalid_json"])
        finally:
            if descriptor is not None:
                os.close(descriptor)
    print(report.model_dump_json())
    return 0 if report.status == "ready_for_authorized_sandbox_qualification" else 2


if __name__ == "__main__":
    raise SystemExit(main())
