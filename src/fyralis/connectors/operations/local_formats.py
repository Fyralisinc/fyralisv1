"""Trusted local table/document operations over immutable artifacts; no code execution."""

from __future__ import annotations

import csv
import io
import json
import zipfile
from collections import defaultdict
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from decimal import Decimal, localcontext
from typing import TYPE_CHECKING, Any, Literal, cast
from xml.sax.saxutils import escape

if TYPE_CHECKING:
    from openpyxl.worksheet.worksheet import Worksheet

from pydantic import Field

from fyralis.foundation import Contract, PrincipalContext
from fyralis.tools import (
    ArtifactOutput,
    ArtifactRef,
    ArtifactStore,
    ToolBinding,
    ToolContext,
    ToolRef,
    ToolRejected,
    ToolResource,
    canonical_json,
    confirmed_readback,
)

CSV = "text/csv"
JSON = "application/json"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
PDF = "application/pdf"
MAX_BYTES = 16 * 1024 * 1024
MAX_EXPANSION = 64 * 1024 * 1024


@contextmanager
def _processing() -> Iterator[None]:
    # Only pure decoding/computation belongs inside this boundary. Publication is outside;
    # a failed readback after an effect must remain uncertain in the native action journal.
    try:
        with localcontext() as context:
            context.prec = 256
            yield
    except (ValueError, KeyError, ArithmeticError, UnicodeError, RecursionError) as error:
        raise ToolRejected("invalid_format", str(error)[:1000]) from None


def _quantity(value: object) -> Decimal:
    token = str(value)
    if len(token) > 100 or isinstance(value, bool):
        raise ValueError("Use bounded decimal quantities")
    number = Decimal(token)
    if (
        not number.is_finite()
        or abs(number.adjusted()) > 100
        or abs(int(number.as_tuple().exponent)) > 100
    ):
        raise ValueError("Use finite bounded decimal quantities")
    return number


def checked_zip(raw: bytes) -> None:
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            items = archive.infolist()
            if len(items) > 2000 or sum(i.file_size for i in items) > MAX_EXPANSION:
                raise ValueError("Archive expansion/member limit exceeded")
            for item in items:
                if item.file_size > MAX_BYTES or item.file_size > max(1, item.compress_size) * 200:
                    raise ValueError("Archive member expansion limit exceeded")
                if item.filename.endswith((".xml", ".rels")):
                    with archive.open(item) as stream:
                        content = stream.read(MAX_BYTES + 1)
                    normalized = content.replace(b"\x00", b"")
                    if len(content) > MAX_BYTES or any(
                        x in normalized for x in (b"<!DOCTYPE", b"<!ENTITY")
                    ):
                        raise ValueError("External/expanded document content is unsupported")
                    import xml.etree.ElementTree as ET

                    depth = nodes = 0
                    for event, node in ET.iterparse(io.BytesIO(content), events=("start", "end")):
                        if event == "start":
                            if any(
                                key.rsplit("}", 1)[-1] == "TargetMode"
                                and value.casefold() == "external"
                                for key, value in node.attrib.items()
                            ):
                                raise ValueError("External document relationships are unsupported")
                            depth += 1
                            nodes += 1
                            if depth > 64 or nodes > 500000:
                                raise ValueError("XML structure exceeds its profile")
                        else:
                            depth -= 1
                            node.clear()
    except (zipfile.BadZipFile, OSError) as error:
        raise ValueError("Invalid bounded document archive") from error


def _rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    if len(rows) > 100000:
        raise ValueError("Table exceeds100000 rows")
    for row in rows:
        if len(row) > 128 or any(not isinstance(k, str) or len(k) > 200 for k in row):
            raise ValueError("Table column bounds exceeded")
        for value in row.values():
            if isinstance(value, (dict, list)) or len(str(value)) > 10000:
                raise ValueError("Use bounded scalar table cells")
    return rows


def read_table(raw: bytes, media_type: str, sheet: str | None = None) -> list[dict[str, Any]]:
    return _read_table(raw, media_type, sheet, None)


def read_table_with_rows(
    raw: bytes, media_type: str, sheet: str | None = None
) -> list[tuple[int, dict[str, Any]]]:
    """Read a tabular original with the starting physical line or worksheet row."""
    if media_type not in {CSV, XLSX}:
        raise ValueError("Physical row locators require a CSV or XLSX original")
    locations: list[int] = []
    rows = _read_table(raw, media_type, sheet, locations)
    return list(zip(locations, rows, strict=True))


def _read_table(
    raw: bytes, media_type: str, sheet: str | None, locations: list[int] | None
) -> list[dict[str, Any]]:
    if len(raw) > MAX_BYTES:
        raise ValueError("Table file exceeds16MiB")
    if media_type == CSV:
        reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
        names = next(reader, None)
        if not names or len(names) != len(set(names)) or any(not n for n in names):
            raise ValueError("CSV headers must be nonempty and unique")
        result = []
        while True:
            number = reader.line_num + 1
            values = next(reader, None)
            if values is None:
                break
            if not values:
                continue
            if len(values) != len(names):
                raise ValueError("CSV row width differs from its headers")
            result.append(dict(zip(names, values, strict=True)))
            if locations is not None:
                locations.append(number)
            if len(result) > 100000:
                raise ValueError("Table exceeds100000 rows")
        return _rows(result)
    if media_type == JSON:

        def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
            result = {}
            for key, value in items:
                if key in result:
                    raise ValueError("Duplicate JSON key")
                result[key] = value
            return result

        value = json.loads(
            raw,
            parse_float=str,
            object_pairs_hook=pairs,
            parse_constant=lambda v: (_ for _ in ()).throw(ValueError("Nonfinite JSON")),
        )
        if isinstance(value, dict) and set(value) == {"rows"}:
            value = value["rows"]
        if not isinstance(value, list) or any(not isinstance(r, dict) for r in value):
            raise ValueError("JSON table requires an array of objects or {rows:[...]}")
        return _rows(value)
    if media_type == XLSX:
        if not sheet:
            raise ValueError("Choose an explicit XLSX sheet")
        checked_zip(raw)
        from openpyxl import load_workbook

        book = load_workbook(io.BytesIO(raw), read_only=True, data_only=False, keep_links=False)
        try:
            if sheet not in book.sheetnames:
                raise ValueError("Choose an existing XLSX sheet")
            page = cast("Worksheet", book[sheet])
            if page.max_row > 100001 or page.max_column > 128:
                raise ValueError("Worksheet dimensions exceed table bounds")
            sheet_rows = page.iter_rows()
            first = next(sheet_rows, ())
            if any(c.data_type == "f" for c in first):
                raise ValueError("Formula headers are unsupported; provide verified values")
            names = [str(c.value) if c.value is not None else "" for c in first]
            if not names or any(not n for n in names) or len(names) != len(set(names)):
                raise ValueError("XLSX headers must be unique and nonempty")
            rows = []
            for number, line in enumerate(sheet_rows, start=2):
                if any(c.data_type == "f" for c in line):
                    raise ValueError(
                        "Formula/cached calculated cells are unsupported; provide verified values"
                    )
                row = {
                    key: (
                        cell.value.isoformat()
                        if isinstance(cell.value, datetime)
                        else str(cell.value)
                        if isinstance(cell.value, float)
                        else cell.value
                    )
                    for key, cell in zip(names, line, strict=True)
                }
                if any(v is not None for v in row.values()):
                    rows.append(row)
                    if locations is not None:
                        locations.append(number)
            return _rows(rows)
        finally:
            book.close()
    raise ValueError("Choose CSV, JSON rows or XLSX with an explicit sheet")


def write_table(rows: list[dict[str, Any]], media_type: str) -> bytes:
    _rows(rows)
    columns = list(dict.fromkeys(k for row in rows for k in row))
    if media_type == JSON:
        return canonical_json({"rows": rows}).encode()
    if media_type == CSV:
        stream = io.StringIO(newline="")
        writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        return stream.getvalue().encode()
    if media_type == XLSX:
        from openpyxl import Workbook

        book = Workbook(write_only=False)
        page = cast("Worksheet", book.active)
        page.title = "Results"
        cells: list[list[Any]] = [list(columns), *[[row.get(k) for k in columns] for row in rows]]
        for rownum, values in enumerate(cells, 1):
            for colnum, value in enumerate(values, 1):
                cell = page.cell(rownum, colnum)
                cell.value = (
                    value if isinstance(value, (int, bool)) else "" if value is None else str(value)
                )
                if isinstance(cell.value, str):
                    cell.data_type = "s"  # Untrusted text remains a literal cell.
        binary = io.BytesIO()
        book.save(binary)
        return binary.getvalue()
    raise ValueError("Choose CSV, JSON or XLSX output")


class DocumentSection(Contract):
    heading: str = Field(default="", max_length=1000)
    paragraphs: tuple[str, ...] = Field(default=(), max_length=1000)
    table: tuple[tuple[str, ...], ...] = Field(default=(), max_length=1000)


class DocumentData(Contract):
    title: str = Field(min_length=1, max_length=1000)
    sections: tuple[DocumentSection, ...] = Field(min_length=1, max_length=100)


def render_document(data: DocumentData, media_type: str) -> bytes:
    if len(data.model_dump_json().encode()) > MAX_BYTES:
        raise ValueError("Document data exceeds profile")
    if media_type in {"text/markdown", "text/plain"}:
        parts = ["# " + data.title]
        for section in data.sections:
            parts.extend(["## " + section.heading, *section.paragraphs])
            parts.extend(" | ".join(row) for row in section.table)
        return "\n\n".join(parts).encode()
    if media_type == DOCX:
        from docx import Document

        document = Document()
        document.add_heading(data.title, 0)
        for section in data.sections:
            if section.heading:
                document.add_heading(section.heading, 1)
            for text in section.paragraphs:
                document.add_paragraph(text)
            if section.table:
                width = len(section.table[0])
                if not 1 <= width <= 128 or any(len(r) != width for r in section.table):
                    raise ValueError("Document table rows must have equal bounded width")
                table = document.add_table(rows=0, cols=width)
                for line in section.table:
                    for cell, text in zip(table.add_row().cells, line, strict=True):
                        cell.text = text
        stream = io.BytesIO()
        document.save(stream)
        return stream.getvalue()
    if media_type == PDF:
        from reportlab.lib.styles import getSampleStyleSheet  # type: ignore[import-untyped]
        from reportlab.platypus import (  # type: ignore[import-untyped]
            Paragraph,
            SimpleDocTemplate,
            Spacer,
            Table,
        )

        styles = getSampleStyleSheet()
        story = [Paragraph(escape(data.title), styles["Title"])]
        for section in data.sections:
            if section.heading:
                story.append(Paragraph(escape(section.heading), styles["Heading1"]))
            for text in section.paragraphs:
                story.extend([Paragraph(escape(text), styles["BodyText"]), Spacer(1, 6)])
            if section.table:
                story.append(
                    Table(
                        [
                            [Paragraph(escape(t), styles["BodyText"]) for t in row]
                            for row in section.table
                        ]
                    )
                )
        stream = io.BytesIO()
        SimpleDocTemplate(stream).build(story)
        return stream.getvalue()
    raise ValueError("Choose Markdown/text, DOCX or PDF")


def extract_document(raw: bytes, media_type: str) -> list[dict[str, Any]]:
    if len(raw) > MAX_BYTES:
        raise ValueError("Document exceeds16MiB")
    if media_type in {"text/plain", "text/markdown"}:
        return [{"page": 1, "text": raw.decode("utf-8")}]
    if media_type == DOCX:
        checked_zip(raw)
        from docx import Document

        doc = Document(io.BytesIO(raw))
        text = [p.text for p in doc.paragraphs]
        text.extend(" | ".join(c.text for c in row.cells) for t in doc.tables for row in t.rows)
        return [{"section": 1, "text": "\n".join(text)}]
    if media_type == PDF:
        import pypdf.filters
        from pypdf import PdfReader
        from pypdf.generic import IndirectObject, StreamObject

        pypdf.filters.ZLIB_MAX_OUTPUT_LENGTH = MAX_BYTES
        reader = PdfReader(io.BytesIO(raw), strict=True)
        if reader.is_encrypted or len(reader.pages) > 500:
            raise ValueError("Choose an unencrypted PDF with at most500 pages")
        count = expanded = 0
        for generation, records in reader.xref.items():
            for number in records:
                count += 1
                if count > 50000:
                    raise ValueError("PDF object expansion limit exceeded")
                obj = reader.get_object(IndirectObject(number, generation, reader))
                if isinstance(obj, StreamObject):
                    filters = obj.get("/Filter", [])
                    filters = [filters] if isinstance(filters, str) else filters
                    if any(str(f) not in {"/FlateDecode", "/ASCII85Decode"} for f in filters):
                        raise ValueError("PDF stream encoding is unsupported")
                    expanded += len(obj.get_data())
                    if expanded > MAX_EXPANSION:
                        raise ValueError("PDF expansion limit exceeded")
        output: list[dict[str, Any]] = [
            {"page": n, "text": page.extract_text() or ""} for n, page in enumerate(reader.pages, 1)
        ]
        if sum(len(p["text"]) for p in output) > MAX_BYTES:
            raise ValueError("PDF extracted text exceeds profile")
        if not any(p["text"].strip() for p in output):
            raise ValueError("PDF has no verified text; OCR is unsupported")
        return output
    raise ValueError("Unsupported document format")


def _json_preview(items: list[dict[str, Any]]) -> tuple[str, bool]:
    """Keep whole entries within the existing8000-character serialized preview contract."""
    selected: list[dict[str, Any]] = []
    for item in items:
        if len(canonical_json([*selected, item])) > 8000:
            return canonical_json(selected), False
        selected.append(item)
    return canonical_json(selected), True


class TableRead(Contract):
    source: ArtifactRef
    sheet: str | None = None


class AggregateInput(Contract):
    source: ArtifactRef
    sheet: str | None = None
    group_by: tuple[str, ...] = Field(min_length=1, max_length=3)
    sum_columns: tuple[str, ...] = Field(min_length=1, max_length=8)
    unique_by: tuple[str, ...] = Field(default=(), max_length=3)
    output_id: str = Field(min_length=1, max_length=200)
    expected_revision: int | None = None
    output_format: Literal["csv", "json", "xlsx"] = "csv"


class ReconcileInput(Contract):
    orders: ArtifactRef
    receipts: ArtifactRef
    orders_sheet: str | None = None
    receipts_sheet: str | None = None
    keys: tuple[str, ...] = ("order_id", "line_id")
    receipt_id: str = "receipt_id"
    ordered_column: str = "ordered_quantity"
    received_column: str = "received_quantity"
    unit_column: str = "unit"
    due_column: str = "due_at"
    overdue_only: bool = True
    as_of: datetime
    output_id: str = Field(min_length=1, max_length=200)
    expected_revision: int | None = None
    output_format: Literal["csv", "json", "xlsx"] = "csv"


class DocumentRender(Contract):
    resource_id: str
    output_id: str
    expected_revision: int | None = None
    data: DocumentData
    sources: tuple[ArtifactRef, ...] = Field(default=(), max_length=64)
    output_format: Literal["markdown", "text", "docx", "pdf"]


class TableSummary(Contract):
    source: ArtifactRef
    row_count: int
    columns: tuple[str, ...]
    preview_json: str
    processing_complete: bool = True
    preview_complete: bool


class ExtractResult(Contract):
    source: ArtifactRef
    pages_json: str
    processing_complete: bool = True
    preview_complete: bool


class ReconciliationVerification(Contract):
    request: ReconcileInput
    report: ArtifactRef
    report_sheet: str | None = None


class ReconciliationChecks(Contract):
    valid: bool
    checks: dict[str, bool]
    findings: tuple[str, ...]


def _resource(
    context: ToolContext,
    store: ArtifactStore,
    refs: tuple[ArtifactRef, ...],
    *,
    destination: str | None = None,
) -> tuple[ToolResource, ...]:
    values = [
        ToolResource(
            connection_id=context.connection.connection_id,
            resource_id=r.resource_id,
            role="input",
            label=store.manifest(context.principal, r).access,
            revision=r.sha256,
        )
        for r in refs
    ]
    if destination:
        # Destination scope must also have a host-installed label, obtained by a resolver.
        label = store.label(context.principal, destination)
        values.append(
            ToolResource(
                connection_id=context.connection.connection_id,
                resource_id=destination,
                role="destination",
                label=label,
            )
        )
    return tuple(values)


def verify_reconciliation(
    store: ArtifactStore, principal: PrincipalContext, args: ReconciliationVerification
) -> ReconciliationChecks:
    policy = args.request
    orders = read_table(
        store.read(principal, policy.orders), policy.orders.media_type, policy.orders_sheet
    )
    receipts = read_table(
        store.read(principal, policy.receipts),
        policy.receipts.media_type,
        policy.receipts_sheet,
    )
    raw = store.read(principal, args.report)
    report = read_table(raw, args.report.media_type, args.report_sheet)
    expected: dict[tuple[str, ...], tuple[Decimal, Decimal, str, bool, str]] = {}
    linked: defaultdict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
    for receipt in receipts:
        linked[tuple(str(receipt[k]) for k in policy.keys)].append(receipt)
    findings: list[str] = []
    if policy.as_of.tzinfo is None:
        raise ValueError("Verifier requires an aware as_of clock")
    for row in orders:
        key = tuple(str(row[k]) for k in policy.keys)
        if key in expected:
            raise ValueError("Duplicate order identity cannot pass verification")
        ordered = _quantity(row[policy.ordered_column])
        matched = linked[key]
        if any(
            str(r[policy.unit_column]) != str(row[policy.unit_column])
            or r.get("disposition", "accepted") != "accepted"
            for r in matched
        ):
            raise ValueError("Incompatible receipt units or disposition")
        received = sum((_quantity(r[policy.received_column]) for r in matched), Decimal(0))
        if not ordered.is_finite() or not received.is_finite() or not 0 <= received <= ordered:
            raise ValueError("Invalid quantities cannot pass verification")
        due = row.get(policy.due_column)
        instant = datetime.fromisoformat(str(due).replace("Z", "+00:00")) if due else None
        if instant is not None and instant.tzinfo is None:
            raise ValueError("Due date requires a timezone")
        status = (
            "complete"
            if ordered == received
            else "unknown"
            if instant is None
            else ("overdue" if instant < policy.as_of else "pending")
        )
        flag = ordered > received and (not policy.overdue_only or status == "overdue")
        expected[key] = (ordered, received, status, flag, str(row[policy.unit_column]))
    identities = [str(r[policy.receipt_id]) for r in receipts]
    if len(identities) != len(set(identities)) or any(
        tuple(str(r[k]) for k in policy.keys) not in expected for r in receipts
    ):
        raise ValueError("Duplicate or unlinked receipts cannot pass verification")
    indexed = {tuple(str(r[k]) for k in policy.keys): r for r in report}
    coverage = len(indexed) == len(report) == len(expected) and set(indexed) == set(expected)
    arithmetic = classification = unknowns = coverage
    for key, (ordered, received, status, flag, unit) in expected.items():
        actual_row = indexed.get(key)
        if actual_row is None:
            continue
        try:
            arithmetic &= (
                Decimal(str(actual_row["ordered"])) == ordered
                and Decimal(str(actual_row["received"])) == received
                and Decimal(str(actual_row["outstanding"])) == ordered - received
                and str(actual_row["unit"]) == unit
            )
            actual_flag = str(actual_row["exception"]).lower()
            classification &= (
                actual_row["status"] == status
                and actual_flag in {"true", "false"}
                and (actual_flag == "true") == flag
            )
            unknowns &= status != "unknown" or actual_row["status"] == "unknown"
        except (KeyError, ValueError, ArithmeticError):
            arithmetic = classification = unknowns = False
    manifest = store.manifest(principal, args.report)
    checks = {
        "input_coverage": coverage,
        "quantity_arithmetic": arithmetic,
        "status_classification": classification,
        "source_currentness": all(
            store.is_current(principal, r) for r in (policy.orders, policy.receipts, args.report)
        ),
        "unknowns_disclosed": unknowns,
        "artifact_readback": (
            args.report.artifact_id == policy.output_id
            and manifest.sources == (policy.orders, policy.receipts)
        ),
    }
    findings.extend(
        f"Correct {key} against the exact original inputs." for key, ok in checks.items() if not ok
    )
    return ReconciliationChecks(valid=all(checks.values()), checks=checks, findings=tuple(findings))


def local_format_bindings(connection_id: str, store: ArtifactStore) -> tuple[ToolBinding, ...]:
    def verify(ctx: ToolContext, value: Contract) -> ReconciliationChecks:
        return verify_reconciliation(store, ctx.principal, cast(ReconciliationVerification, value))

    def summary(ctx: ToolContext, value: Contract) -> TableSummary:
        args = cast(TableRead, value)
        rows = read_table(
            store.read(ctx.principal, args.source), args.source.media_type, args.sheet
        )
        preview, complete = _json_preview(rows[:5])
        return TableSummary(
            source=args.source,
            row_count=len(rows),
            columns=tuple(dict.fromkeys(k for r in rows for k in r)),
            preview_json=preview,
            preview_complete=len(rows) <= 5 and complete,
        )

    def extract(ctx: ToolContext, value: Contract) -> ExtractResult:
        args = cast(TableRead, value)
        pages = extract_document(store.read(ctx.principal, args.source), args.source.media_type)
        text, complete = _json_preview(pages)
        return ExtractResult(source=args.source, pages_json=text, preview_complete=complete)

    def aggregate(ctx: ToolContext, value: Contract) -> ArtifactOutput:
        args = cast(AggregateInput, value)
        with _processing():
            rows = read_table(
                store.read(ctx.principal, args.source), args.source.media_type, args.sheet
            )
            totals: dict[tuple[str, ...], dict[str, Decimal]] = {}
            seen: set[tuple[str, ...]] = set()
            for row in rows:
                if args.unique_by:
                    identity = tuple(str(row[k]) for k in args.unique_by)
                    if identity in seen:
                        raise ValueError("Duplicate input identity; correct original rows")
                    seen.add(identity)
                key = tuple(str(row[k]) for k in args.group_by)
                target = totals.setdefault(key, {column: Decimal(0) for column in args.sum_columns})
                for column in args.sum_columns:
                    number = _quantity(row[column])
                    if not number.is_finite():
                        raise ValueError("Use finite exact quantities")
                    target[column] += number
            result = [
                {
                    **dict(zip(args.group_by, key, strict=True)),
                    **{k: str(v) for k, v in total.items()},
                }
                for key, total in totals.items()
            ]
            media = {"csv": CSV, "json": JSON, "xlsx": XLSX}[args.output_format]
        ctx.check_dispatch()
        ref = store.put(
            ctx.principal,
            ctx.command_id,
            args.source.resource_id,
            args.output_id,
            write_table(result, media),
            media,
            expected_revision=args.expected_revision,
            sources=(args.source,),
        )
        ctx.acknowledge(canonical_json(ref.model_dump(mode="json")))
        return ArtifactOutput(
            artifacts=(ref,),
            summary_json=canonical_json({"input_rows": len(rows), "output_rows": len(result)}),
        )

    def reconcile(ctx: ToolContext, value: Contract) -> ArtifactOutput:
        args = cast(ReconcileInput, value)
        with _processing():
            if args.as_of.tzinfo is None or not 1 <= len(args.keys) <= 3:
                raise ValueError("Use an aware clock and one to three exact join keys")
            orders = read_table(
                store.read(ctx.principal, args.orders), args.orders.media_type, args.orders_sheet
            )
            receipts = read_table(
                store.read(ctx.principal, args.receipts),
                args.receipts.media_type,
                args.receipts_sheet,
            )
            indexed: dict[tuple[str, ...], dict[str, Any]] = {}
            quantities: defaultdict[tuple[str, ...], Decimal] = defaultdict(Decimal)
            seen: set[str] = set()
            for row in orders:
                key = tuple(str(row[k]) for k in args.keys)
                if key in indexed:
                    raise ValueError("Duplicate order line")
                indexed[key] = row
            for row in receipts:
                identity = str(row[args.receipt_id])
                if identity in seen:
                    raise ValueError("Duplicate receipt identity; do not double-count")
                seen.add(identity)
                key = tuple(str(row[k]) for k in args.keys)
                if key not in indexed or row[args.unit_column] != indexed[key][args.unit_column]:
                    raise ValueError("Unknown order link or incompatible unit")
                if row.get("disposition", "accepted") != "accepted":
                    raise ValueError("Returns/rejected goods require explicit supported handling")
                number = _quantity(row[args.received_column])
                if not number.is_finite() or number < 0:
                    raise ValueError("Invalid received quantity")
                quantities[key] += number
            result = []
            for key, row in indexed.items():
                ordered = _quantity(row[args.ordered_column])
                received = quantities[key]
                if not ordered.is_finite() or ordered < 0 or received > ordered:
                    raise ValueError("Invalid order quantity or over-receipt")
                remaining = ordered - received
                due = row.get(args.due_column)
                instant = datetime.fromisoformat(str(due).replace("Z", "+00:00")) if due else None
                if instant is not None and instant.tzinfo is None:
                    raise ValueError("Due date requires a timezone")
                status = (
                    "complete"
                    if remaining == 0
                    else "unknown"
                    if instant is None
                    else "overdue"
                    if instant < args.as_of
                    else "pending"
                )
                flagged = remaining > 0 and (not args.overdue_only or status == "overdue")
                result.append(
                    {
                        **dict(zip(args.keys, key, strict=True)),
                        "ordered": str(ordered),
                        "received": str(received),
                        "outstanding": str(remaining),
                        "unit": row[args.unit_column],
                        "status": status,
                        "exception": flagged,
                    }
                )
            media = {"csv": CSV, "json": JSON, "xlsx": XLSX}[args.output_format]
        ctx.check_dispatch()
        ref = store.put(
            ctx.principal,
            ctx.command_id,
            args.orders.resource_id,
            args.output_id,
            write_table(result, media),
            media,
            expected_revision=args.expected_revision,
            sources=(args.orders, args.receipts),
        )
        ctx.acknowledge(canonical_json(ref.model_dump(mode="json")))
        return ArtifactOutput(
            artifacts=(ref,),
            summary_json=canonical_json(
                {
                    "orders": len(orders),
                    "receipts": len(receipts),
                    "exceptions": sum(bool(r["exception"]) for r in result),
                    "unknown": sum(r["status"] == "unknown" for r in result),
                }
            ),
        )

    def render(ctx: ToolContext, value: Contract) -> ArtifactOutput:
        args = cast(DocumentRender, value)
        media = {"markdown": "text/markdown", "text": "text/plain", "docx": DOCX, "pdf": PDF}[
            args.output_format
        ]
        with _processing():
            raw = render_document(args.data, media)
        ctx.check_dispatch()
        ref = store.put(
            ctx.principal,
            ctx.command_id,
            args.resource_id,
            args.output_id,
            raw,
            media,
            expected_revision=args.expected_revision,
            sources=args.sources,
        )
        ctx.acknowledge(canonical_json(ref.model_dump(mode="json")))
        return ArtifactOutput(artifacts=(ref,))

    def saved(ctx: ToolContext, args: Contract) -> ArtifactOutput | None:
        args = cast(DocumentRender | ReconcileInput | AggregateInput, args)
        resource = (
            args.resource_id
            if isinstance(args, DocumentRender)
            else args.orders.resource_id
            if isinstance(args, ReconcileInput)
            else args.source.resource_id
        )
        ref = store.receipt(ctx.principal, resource, ctx.command_id)
        return ArtifactOutput(artifacts=(ref,)) if ref else None

    specs: tuple[
        tuple[
            str, type[Contract], type[Contract], Callable[[ToolContext, Contract], Contract], bool
        ],
        ...,
    ] = (
        ("table.inspect", TableRead, TableSummary, summary, False),
        ("document.extract", TableRead, ExtractResult, extract, False),
        ("table.aggregate", AggregateInput, ArtifactOutput, aggregate, True),
        ("table.reconcile", ReconcileInput, ArtifactOutput, reconcile, True),
        ("document.render", DocumentRender, ArtifactOutput, render, True),
        (
            "table.verify_reconciliation",
            ReconciliationVerification,
            ReconciliationChecks,
            verify,
            False,
        ),
    )
    result = []
    descriptions = {
        "table.reconcile": (
            "Reconcile every order row into a full audit table; future/unknown dates stay visible. "
            "With overdue_only=true, exception marks only past-due outstanding quantity. "
            "Quantity column is configurable."
        ),
        "table.verify_reconciliation": (
            "Independently verify full original-row coverage, quantities, date/exception rules, "
            "units, source lineage and currentness. /valid=true requires every check to pass."
        ),
    }
    for name, input_type, output_type, invoke, write in specs:

        def refs(args: Contract) -> tuple[ArtifactRef, ...]:
            if isinstance(args, ReconciliationVerification):
                return (args.request.orders, args.request.receipts, args.report)
            args = cast(DocumentRender | ReconcileInput | AggregateInput | TableRead, args)
            return (
                args.sources
                if isinstance(args, DocumentRender)
                else (args.orders, args.receipts)
                if isinstance(args, ReconcileInput)
                else (args.source,)
            )

        def resolve(
            ctx: ToolContext, args: Contract, write: bool = write
        ) -> tuple[ToolResource, ...]:
            args = cast(DocumentRender | ReconcileInput | AggregateInput | TableRead, args)
            src = refs(args)
            destination = (
                (args.resource_id if isinstance(args, DocumentRender) else src[0].resource_id)
                if write
                else None
            )
            return _resource(ctx, store, src, destination=destination)

        def authorize(ctx: ToolContext, args: Contract, out: Contract) -> bool:
            for ref in refs(args):
                store.read(ctx.principal, ref)
            for ref in getattr(out, "artifacts", ()):
                store.read(ctx.principal, ref)
            return True

        def current(ctx: ToolContext, args: Contract, out: Contract) -> bool:
            return all(
                store.is_current(ctx.principal, r)
                for r in (*refs(args), *getattr(out, "artifacts", ()))
            )

        result.append(
            ToolBinding(
                ToolRef(tool_id=name, version=1),
                descriptions.get(name, name),
                "write" if write else "read",
                connection_id,
                input_type,
                output_type,
                resolve,
                invoke,
                confirmed_readback(saved) if write else None,
                authorize,
                current,
            )
        )
    return tuple(result)
