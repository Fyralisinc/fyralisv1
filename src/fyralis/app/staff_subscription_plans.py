"""Bind a staff instruction to exact, visible columns and published method inputs."""

from __future__ import annotations

import csv
import io
from collections.abc import Callable, Sequence
from datetime import timedelta
from typing import TYPE_CHECKING, Any, get_args

from pydantic import Field, JsonValue

from fyralis.connectors import (
    CSV,
    RECORDS_CHECK,
    XLSX,
    NumericPredicate,
    RecordCheck,
    RecordSource,
    checked_zip,
)
from fyralis.execution import (
    ProposedCheck,
    ProposedSource,
    StaffSubscriptionDraft,
    StaffSubscriptionLabel,
)
from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import ArtifactRef

if TYPE_CHECKING:
    from fyralis.app.staff_cases import StaffCaseSubscription
    from fyralis.app.workflow_authoring import WorkflowAuthoringService


class IssuedTable(Contract):
    ref: ArtifactRef
    sheet: StaffSubscriptionLabel | None = None
    columns: tuple[StaffSubscriptionLabel, ...] = Field(min_length=1, max_length=128)


def _bind_source(source: ProposedSource, tables: Sequence[IssuedTable]) -> RecordSource:
    if source.table > len(tables):
        raise ValueError("Select an available source table")
    table = tables[source.table - 1]
    where = {item.column: item.equals for item in source.where}
    columns = {
        *source.keys,
        source.value,
        source.row_id,
        source.unit,
        source.multiply_by,
        *where,
        *(item.column for item in source.where_numeric),
    } - {None}
    if len(where) != len(source.where) or not columns.issubset(table.columns):
        raise ValueError("Use the exact available columns for each source")
    return RecordSource(
        source=table.ref,
        keys=source.keys,
        value=source.value,
        where=where,
        where_numeric=tuple(
            NumericPredicate(
                column=item.column, comparison=item.comparison, threshold=item.threshold
            )
            for item in source.where_numeric
        ),
        aggregate=source.aggregate,
        row_id=source.row_id,
        row_id_scope=source.row_id_scope,
        expected_rows=source.expected_rows,
        multiply_by=source.multiply_by,
        unit=source.unit,
        weight=source.weight,
        sheet=table.sheet,
    )


def bind_check(check: ProposedCheck, tables: Sequence[IssuedTable]) -> RecordCheck:
    return RecordCheck.model_validate(
        {
            "sources": tuple(_bind_source(source, tables) for source in check.sources),
            "operation": check.operation,
            "comparison": check.comparison,
            "threshold": check.threshold,
            "products": check.products,
        }
    )


def _tables(ref: ArtifactRef, raw: bytes) -> list[IssuedTable]:
    def table(sheet: str | None, fields: Sequence[Any]) -> IssuedTable:
        if not fields or any(not isinstance(name, str) or not name for name in fields):
            raise ValueError("The selected source needs text column headings")
        if len(fields) != len(set(fields)):
            raise ValueError("The selected source needs unique column headings")
        return IssuedTable(ref=ref, sheet=sheet, columns=tuple(fields))

    if ref.media_type == CSV:
        fields = next(csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline="")), [])
        return [table(None, fields)]
    from openpyxl import load_workbook

    checked_zip(raw)
    book = load_workbook(io.BytesIO(raw), read_only=True, data_only=False, keep_links=False)
    try:
        tables: list[IssuedTable] = []
        for sheet in book.worksheets:
            if sheet.max_column is None or sheet.max_column > 128 or len(tables) >= 64:
                raise ValueError("Use bounded worksheets when planning a workflow")
            headers = next(sheet.iter_rows(max_row=1), ())
            if any(cell.data_type == "f" for cell in headers):
                raise ValueError("Use verified text headers for the selected worksheet")
            tables.append(table(sheet.title, [cell.value for cell in headers]))
        return tables
    finally:
        book.close()


def plan_subscription(
    service: WorkflowAuthoringService,
    principal: PrincipalContext,
    authoring_id: str,
    instruction: str,
    propose: Callable[..., StaffSubscriptionDraft],
) -> StaffCaseSubscription:
    from fyralis.app.staff_cases import CaseSourceSlot, StaffCaseSubscription

    service.operator(principal, "author")
    service.operator(principal, "use")
    if service.host.saved_reads_only:
        raise PermissionError("This workspace has saved reads only")
    if not instruction.strip() or len(instruction) > 16000:
        raise ValueError("Describe the cases, sources and timing within 16000 characters")
    frame = service.read(principal, authoring_id)
    if frame["phase"] != "reusable" or frame["method"] is None or frame["draft"] is None:
        raise ValueError("Publish and qualify the method before scheduling it")
    tools = service._tools(principal)
    resources = {
        resource for tool in tools if tool.tool == RECORDS_CHECK for resource in tool.resource_ids
    }
    artifacts = service.host.artifacts
    tables: list[IssuedTable] = []
    for resource in sorted(resources):
        index = artifacts.index(principal, resource, 0, 65)
        if index.next_offset is not None:
            raise ValueError("Narrow the record source workspace before planning this subscription")
        for ref in index.artifacts:
            if ref.media_type in {CSV, XLSX}:
                tables.extend(_tables(ref, artifacts.read(principal, ref)))
            if len(tables) > 64:
                raise ValueError("Narrow the source workspace to at most 64 tables")
    if not tables:
        raise ValueError("No authorized source tables are available")
    slots = {item["key"]: item for item in frame["draft"]["preparation"]["slots"]}
    references = service.host.workflow_resource_references(principal, tools)
    now = service.clock.now()
    context = {
        "operations": list(get_args(RecordCheck.model_fields["operation"].annotation)),
        "operation_meanings": RecordCheck.model_fields["operation"].description,
        "method": frame["review"],
        "slots": list(slots.values()),
        "references": [
            {
                "reference": i,
                "kind": ref.reference_kind,
                "name": ref.name,
                "identity": ref.native_id,
            }
            for i, ref in enumerate(references, 1)
        ],
        "now": now.isoformat(),
        "policy_expires_at": service.policy.expires_at.isoformat(),
        "tables": [
            {
                "table": i,
                "resource": item.ref.resource_id,
                "artifact": item.ref.artifact_id,
                "revision": item.ref.logical_revision,
                "sheet": item.sheet,
                "columns": list(item.columns),
            }
            for i, item in enumerate(tables, 1)
        ],
    }
    proposal = StaffSubscriptionDraft.model_validate(
        propose(instruction=instruction, context=context)
    )
    opening, settlement = (
        bind_check(proposal.opening, tables),
        bind_check(proposal.settlement, tables),
    )
    supplied = [
        *(item.slot for item in proposal.key_slots),
        *(item.slot for item in proposal.source_slots),
        *(item.slot for item in proposal.fixed_slots),
        *(item.slot for item in proposal.text_slots),
        *(item.slot for item in proposal.reference_slots),
    ]
    if proposal.case_slot is not None:
        supplied.append(proposal.case_slot)
    if len(supplied) != len(set(supplied)) or not set(supplied) <= slots.keys():
        raise ValueError("Use each declared Work input at most once")
    if any(
        slot["required"] and key != "work_id" and key not in supplied for key, slot in slots.items()
    ):
        raise ValueError("Bind all required inputs for future cases")
    if any(
        slots[item.slot]["type"] != "string" or slots[item.slot].get("many")
        for item in proposal.text_slots
    ):
        raise ValueError("Use a text template only for a single text input")
    if any(item.index >= len(opening.sources[0].keys) for item in proposal.key_slots):
        raise ValueError("Select an available position in the business key")
    checks = {"opening": opening, "settlement": settlement}
    if any(item.index >= len(checks[item.check].sources) for item in proposal.source_slots):
        raise ValueError("Bind source inputs to a source used in the selected check")
    values: dict[str, JsonValue] = {item.slot: item.value for item in proposal.fixed_slots}
    for item in proposal.reference_slots:
        if item.reference > len(references):
            raise ValueError("Choose an issued reference for the Work input")
        reference = references[item.reference - 1]
        slot = slots[item.slot]
        if (
            slot["type"] != "reference"
            or slot.get("many")
            or slot.get("reference_kind")
            not in {
                reference.reference_kind,
                reference.name,
            }
        ):
            raise ValueError("Choose a reference with the kind required by the published input")
        values[item.slot] = {
            "connection_id": reference.connection_id,
            "reference_kind": reference.reference_kind,
            "native_id": reference.native_id,
        }
    ends_at = now + timedelta(seconds=proposal.duration_seconds)
    if ends_at > service.policy.expires_at:
        raise ValueError("Choose an end within the approved workflow policy period")
    return StaffCaseSubscription(
        authoring_id=authoring_id,
        opening=opening,
        settlement=settlement,
        values=values,
        key_slots={item.slot: item.index for item in proposal.key_slots},
        text_slots={item.slot: item.template for item in proposal.text_slots},
        source_slots={
            item.slot: CaseSourceSlot(check=item.check, index=item.index, field=item.field)
            for item in proposal.source_slots
        },
        case_slot=proposal.case_slot,
        follow_up_seconds=proposal.follow_up_seconds,
        progress_source=proposal.progress_source,
        ends_at=ends_at,
        max_cases=proposal.max_cases,
        max_runs=proposal.max_runs,
    )
