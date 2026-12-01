"""Bounded model projection and revision-pinned inspection of this Work's originals."""

import hashlib
import json
from collections.abc import Sequence
from typing import cast

from fyralis.execution.contracts import (
    RecordCollection,
    WorkContext,
    WorkFrame,
    WorkFrameView,
    WorkInput,
    WorkInspection,
    WorkInspectionResult,
    WorkRecordRead,
    WorkRecordReference,
)
from fyralis.execution.handoffs import json_pointer
from fyralis.foundation import Contract
from fyralis.foundation.pursuit_allowance import PursuitAllowanceView
from fyralis.tools import ToolDescription, ToolFeedback, ToolInvocation, ToolResult, canonical_json

CONTEXT_BYTES = 262_144
INLINE_BYTES = 65_536
INLINE_CANDIDATES = 128
INLINE_COLLECTION_BYTES = {"inputs": 24_576, "results": 32_768, "invocations": 8_192}
INLINE_TOOL_BYTES = 32_768
COLLECTIONS: tuple[RecordCollection, ...] = (
    "inputs",
    "results",
    "invocations",
    "messages",
    "plans",
    "tools",
    "decisions",
)


class ContextCapacityError(ValueError):
    pass


def _encoded(value: object) -> str:
    return value.model_dump_json() if isinstance(value, Contract) else canonical_json(value)


def _records(
    frame: WorkFrame,
    tools: Sequence[ToolDescription],
    collection: RecordCollection,
) -> tuple[tuple[str, object], ...]:
    if collection == "inputs":
        return tuple((r.key, r) for r in frame.inputs)
    if collection == "results":
        return tuple((r.command_id, r) for r in frame.results)
    if collection == "invocations":
        return tuple((r.command_id, r) for r in frame.invocations)
    if collection == "decisions":
        return tuple((r.command_id, r) for r in frame.decision_receipts)
    if collection == "plans":
        return tuple((str(r.version), r) for r in frame.plan_history)
    if collection == "messages":
        return tuple((str(i), r) for i, r in enumerate(frame.messages))
    return tuple(
        ("tool:" + hashlib.sha256(r.tool.model_dump_json().encode()).hexdigest(), r) for r in tools
    )


def _reference(frame: WorkFrame, key: str, record: object) -> WorkRecordReference:
    encoded = (
        canonical_json(_invocation_record(frame, record))
        if isinstance(record, ToolInvocation)
        else _encoded(record)
    )
    reference = label = read_pointer = None
    if isinstance(record, WorkInput):
        reference = record.reference
        label, read_pointer = _input_hint(record)
    elif isinstance(record, ToolResult):
        label = f"{record.tool.tool_id} · {record.status}"[:240]
        read_pointer = "/data" if record.data_json is not None else "/receipt"
    elif isinstance(record, ToolDescription):
        label = f"{record.tool.tool_id} version {record.tool.version} · {record.description}"[:240]
        read_pointer = "/input_schema"
    return WorkRecordReference(
        key=key,
        revision=hashlib.sha256(encoded.encode()).hexdigest(),
        invalidated=key in frame.invalidated_commands,
        reference=reference,
        label=label,
        read_pointer=read_pointer,
    )


def _input_hint(record: WorkInput) -> tuple[str, str]:
    if record.kind != "evidence" or not record.key.startswith("goal-original:"):
        return record.kind, "/data"
    try:
        candidate = json.loads(record.content_json)["original"]["candidate"]
        source = candidate["source_instance_id"]
        if not isinstance(source, str):
            return record.kind, "/data"
        content = candidate.get("content")
        if not isinstance(content, str):
            return source[:240], "/data"
        pointer = "/data/original/candidate/content"
        if source.startswith("goal-work-results:"):
            native = json.loads(content)
            tool = native.get("result", {}).get("tool", {}).get("tool_id")
            if isinstance(tool, str):
                return f"Work result · {tool}"[:240], pointer
        return f"{source[:100]} · {content[:130]}"[:240], pointer
    except (KeyError, TypeError, AttributeError, ValueError):
        return record.kind, "/data"


def _invocation_record(frame: WorkFrame, record: ToolInvocation) -> dict[str, object]:
    return {
        "receipt": record.model_dump(mode="json"),
        "step_key": frame.invocation_steps.get(record.command_id),
        "input_references": [
            r.model_dump(mode="json") for r in frame.invocation_sources.get(record.command_id, ())
        ],
    }


def inspect_record(
    frame: WorkFrame,
    tools: Sequence[ToolDescription],
    request: WorkInspection,
) -> WorkInspectionResult:
    records = _records(frame, tools, request.collection)
    if request.mode == "list":
        selected = records[request.offset : request.offset + request.limit]
        end = request.offset + len(selected)
        return WorkInspectionResult(
            request=request,
            entries=tuple(_reference(frame, k, v) for k, v in selected),
            next_offset=end if end < len(records) else None,
        )
    try:
        record = next((v for k, v in records if k == request.key), None)
        if record is None:
            raise KeyError("unavailable")
        if _reference(frame, request.key, record).revision != request.revision:
            return WorkInspectionResult(
                request=request,
                feedback=ToolFeedback(
                    code="record_changed",
                    message="List the current record references, then read its issued revision.",
                ),
            )
        value: object = json.loads(_encoded(record))
        if isinstance(record, (ToolResult, WorkInput)):
            raw = record.data_json if isinstance(record, ToolResult) else record.content_json
            try:
                data = json.loads(raw) if raw is not None else None
            except ValueError:
                data = raw
            value = {"receipt": value, "data": data}
        elif isinstance(record, ToolInvocation):
            value = _invocation_record(frame, record)
        elif isinstance(record, ToolDescription):
            value = {
                "receipt": value,
                "input_schema": json.loads(record.input_schema_json),
                "output_schema": json.loads(record.output_schema_json),
            }
        if request.pointer:
            value = json_pointer(value, request.pointer)
        text = value if isinstance(value, str) else canonical_json(value)
        if request.offset > len(text):
            raise ValueError("offset")
        end = min(len(text), request.offset + request.limit)
        return WorkInspectionResult(
            request=request,
            text=text[request.offset : end],
            format="text" if isinstance(value, str) else "json",
            next_offset=end if end < len(text) else None,
        )
    except (KeyError, IndexError, TypeError, ValueError, RecursionError):
        return WorkInspectionResult(
            request=request,
            feedback=ToolFeedback(
                code="record_unavailable",
                message="Choose an issued record, valid JSON pointer and character offset "
                "from this Work.",
            ),
        )


def build_work_context(
    frame: WorkFrame,
    tools: tuple[ToolDescription, ...],
    *,
    pursuit_allowance: PursuitAllowanceView | None = None,
    correctable_commands: tuple[str, ...] = (),
) -> WorkContext:
    excluded = {
        "results",
        "decision_receipts",
        "inputs",
        "invocations",
        "messages",
        "plan_history",
        "invalidated_commands",
        "invocation_steps",
        "invocation_sources",
        "records",
        "record_counts",
    }
    values = {
        name: getattr(frame, name)
        for name in WorkFrameView.model_fields
        if name not in excluded and hasattr(frame, name)
    }
    records = {c: _records(frame, tools, c) for c in COLLECTIONS}
    recent = {
        c: tuple(_reference(frame, k, v) for k, v in rows[-8:]) for c, rows in records.items()
    }
    pending = frame.pending.command_id if frame.pending else None
    recent_invocations = {r.key for r in recent["invocations"]} | {pending}
    values.update(
        labels=frame.effective_labels(),
        messages=frame.messages[-4:],
        plan_history=frame.plan_history[-1:],
        records=recent,
        record_counts={c: len(rows) for c, rows in records.items()},
        invalidated_commands=tuple(
            k for k in frame.invalidated_commands if any(r.key == k for r in recent["results"])
        ),
        invocation_steps={
            k: v for k, v in frame.invocation_steps.items() if k in recent_invocations
        },
        invocation_sources={k: v for k, v in frame.invocation_sources.items() if k == pending},
    )
    inspection = frame.inspection
    latest = inspection.request if inspection is not None else None
    if (
        inspection is not None
        and inspection.feedback is None
        and isinstance(latest, WorkRecordRead)
    ):
        values["inspection"] = inspect_record(frame, tools, latest)
    context = WorkContext(
        frame=WorkFrameView.model_validate(values), tools=(), pursuit_allowance=pursuit_allowance
    )

    def fits(candidate: WorkContext) -> bool:
        return len(candidate.model_dump_json().encode()) <= CONTEXT_BYTES

    if not fits(context):
        raise ContextCapacityError(
            "Mandatory Work agreement exceeds the bounded decision context; narrow its scope."
        )
    # The model selected these pages for its current decision. Reauthorize each
    # against the issued revision and fit them together before optional bodies.
    pages = []
    for read in frame.inspection_reads:
        if read == latest or read.key in frame.invalidated_commands:
            continue
        page = inspect_record(frame, tools, read)
        if page.feedback is None:
            pages.append(page)
    if pages:
        context = context.model_copy(
            update={"frame": context.frame.model_copy(update={"prior_inspections": tuple(pages)})}
        )
        if not fits(context):
            raise ContextCapacityError(
                "Together the selected records exceed this decision's context. "
                "Split the decision or use smaller, exact source fields."
            )
    # Cover a normal Goal's source cohort with one compact index. Large histories can
    # still page to any other original through the same revision-pinned inspection.
    if len(records["inputs"]) > len(recent["inputs"]):
        source_index = tuple(_reference(frame, k, v) for k, v in records["inputs"][-32:])
        indexed = context.model_copy(
            update={
                "frame": context.frame.model_copy(
                    update={
                        "records": {**recent, "inputs": source_index},
                    }
                )
            }
        )
        if fits(indexed):
            context = indexed
    tool_bytes = INLINE_TOOL_BYTES
    for tool in tools:
        size = len(tool.model_dump_json().encode()) + 1
        if size > tool_bytes:
            continue
        candidate = WorkContext(
            frame=context.frame, tools=(*context.tools, tool), pursuit_allowance=pursuit_allowance
        )
        if fits(candidate):
            context = candidate
            tool_bytes -= size
    inputs = frame.inputs[-INLINE_CANDIDATES:]
    input_order = {item.key: index for index, item in enumerate(inputs)}
    # Select the current Goal and approved scope before admitting old source bodies.
    preferred_inputs = tuple(sorted(inputs, key=lambda item: item.kind in {"goal", "goal_next"}))
    candidates: tuple[tuple[str, Sequence[WorkInput | ToolResult | ToolInvocation]], ...] = (
        ("results", frame.results[-INLINE_CANDIDATES:]),
        ("inputs", preferred_inputs),
        ("invocations", frame.invocations[-INLINE_CANDIDATES:]),
    )
    for field, items in candidates:
        remaining = INLINE_COLLECTION_BYTES[field]
        for item in reversed(items):
            raw = (
                item.data_json
                if isinstance(item, ToolResult)
                else item.content_json
                if isinstance(item, WorkInput)
                else item.arguments_json
            )
            if raw is not None and len(raw) > INLINE_BYTES:
                continue
            size = len(item.model_dump_json().encode()) + 1  # Include the array separator.
            if size > remaining:
                continue
            payload = context.frame.model_dump()
            payload[field] = (item, *getattr(context.frame, field))
            if isinstance(item, WorkInput):
                payload[field] = tuple(
                    sorted(payload[field], key=lambda value: input_order[value.key])
                )
            if isinstance(item, (ToolResult, ToolInvocation)):
                # Inline originals and their meaning enter the bounded view atomically.
                if item.command_id in frame.invocation_steps:
                    payload["invocation_steps"] = {
                        **payload["invocation_steps"],
                        item.command_id: frame.invocation_steps[item.command_id],
                    }
                if (
                    item.command_id in frame.invalidated_commands
                    and item.command_id not in payload["invalidated_commands"]
                ):
                    payload["invalidated_commands"] = (
                        *payload["invalidated_commands"],
                        item.command_id,
                    )
            candidate = WorkContext(
                frame=WorkFrameView.model_validate(payload),
                tools=context.tools,
                pursuit_allowance=pursuit_allowance,
            )
            if fits(candidate):
                context = candidate
                remaining -= size
    from fyralis.execution.runner import completion_satisfied

    context = WorkContext.model_validate_json(context.model_dump_json())
    invalidated = set(frame.invalidated_commands)
    completed = tuple(
        r for r in frame.results if r.status == "completed" and r.command_id not in invalidated
    )
    commands = tuple(result.command_id for result in completed)
    handoff_steps = {(rule.source_tool, rule.source_step) for rule in frame.request.handoffs}
    reads = (*context.frame.prior_inspections, context.frame.inspection)
    inspected = {
        page.request.key
        for page in reads
        if page is not None
        and page.feedback is None
        and isinstance(page.request, WorkRecordRead)
        and page.request.collection == "tools"
    }
    issued = WorkContext(
        frame=context.frame,
        tools=context.tools,
        pursuit_allowance=pursuit_allowance,
        correctable_commands=correctable_commands,
        qualified_completion=commands if commands and completion_satisfied(frame, commands) else (),
        qualified_handoffs=tuple(
            (r.tool, step, r.command_id)
            for r in completed
            if (step := frame.invocation_steps.get(r.command_id)) is not None
            and (r.tool, step) in handoff_steps
        ),
        inspected_tools=tuple(
            cast(ToolDescription, tool)
            for key, tool in records["tools"]
            if key in inspected and tool not in context.tools
        ),
    )
    if not fits(issued):
        raise ContextCapacityError(
            "Current correction choices exceed the bounded decision context."
        )
    return issued
