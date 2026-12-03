"""Reviewed current-file reconciliation probes using the installed independent verifier."""

import json
from typing import TYPE_CHECKING, Annotated

from pydantic import Field, model_validator

from fyralis.app.condition_observer import ConditionProbe, ConditionReading, ConditionSource
from fyralis.connectors.operations.local_formats import (
    ReconcileInput,
    ReconciliationVerification,
    verify_reconciliation,
)
from fyralis.evidence import Evidence
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import ArtifactRef, ToolRef

if TYPE_CHECKING:
    from fyralis.app.company_work_installation import CompanyWorkInstallation

Key = Annotated[str, Field(min_length=1, max_length=200)]
CHECKER = ToolRef(tool_id="table.verify_reconciliation", version=1)


class MaintainedReconciliation(Contract):
    resource_id: Key
    check_key: Key
    orders_id: Key
    receipts_id: Key
    report_id: Key
    orders_sheet: Key | None = None
    receipts_sheet: Key | None = None
    report_sheet: Key | None = None
    overdue_only: bool = True

    @model_validator(mode="after")
    def distinct_sources(self) -> "MaintainedReconciliation":
        if len({self.orders_id, self.receipts_id, self.report_id}) != 3:
            raise ValueError(
                "A maintained reconciliation requires three distinct original artifacts"
            )
        return self


def reconciliation_probe(
    host: "CompanyWorkInstallation", p: PrincipalContext, spec: MaintainedReconciliation
) -> ConditionProbe:
    def evaluate(items: tuple[Evidence, ...]) -> ConditionReading:
        if not any(
            spec.resource_id in tool.resource_ids
            for tool in host.dispatcher.discover(p, refs=frozenset({CHECKER}))
        ):
            return ConditionReading("unknown", "checker_unavailable", False)
        refs = tuple(
            ArtifactRef.model_validate(json.loads(e.candidate.content)["artifact"]).model_copy(
                update={
                    "evidence_id": str(e.evidence_id),
                    "payload_digest": e.stable_payload_digest,
                }
            )
            for e in items
        )
        checked = verify_reconciliation(
            host.artifacts,
            p,
            ReconciliationVerification(
                request=ReconcileInput(
                    orders=refs[0],
                    receipts=refs[1],
                    as_of=host.clock.now(),
                    orders_sheet=spec.orders_sheet,
                    receipts_sheet=spec.receipts_sheet,
                    output_id=spec.report_id,
                    overdue_only=spec.overdue_only,
                ),
                report=refs[2],
                report_sheet=spec.report_sheet,
            ),
        )
        return ConditionReading(
            "satisfied" if checked.valid else "unsatisfied",
            "independent_report_verified" if checked.valid else "report_requires_refresh",
        )

    return ConditionProbe(
        subject_id=spec.resource_id,
        check_key=spec.check_key,
        checker=CHECKER,
        sources=tuple(
            ConditionSource(host.artifact_source(spec.resource_id), key)
            for key in (spec.orders_id, spec.receipts_id, spec.report_id)
        ),
        evaluate=evaluate,
    )
