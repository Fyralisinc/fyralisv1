from __future__ import annotations

import hashlib
import json
import unicodedata
from typing import Annotated, Literal

from pydantic import Field, model_validator

from fyralis.evidence import DocumentBlock, DocumentBlockKind
from fyralis.foundation import Contract

from .content import GoogleDriveContentFamilyV1, GoogleDriveFileManifestV1

Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class GoogleDriveSheetNormalizationError(ValueError):
    """Safe failure while interpreting a bounded Google Sheets response."""


class GoogleDriveSheetLimitsV1(Contract):
    max_response_bytes: Annotated[int, Field(ge=1, le=1_000_000_000)] = 32_000_000
    max_sheets: Annotated[int, Field(ge=1, le=10_000)] = 1_000
    max_data_ranges: Annotated[int, Field(ge=1, le=100_000)] = 10_000
    max_rows_per_range: Annotated[int, Field(ge=1, le=1_000_000)] = 100_000
    max_nonempty_cells: Annotated[int, Field(ge=1, le=10_000_000)] = 1_000_000
    max_cells_scanned: Annotated[int, Field(ge=1, le=20_000_000)] = 2_000_000
    max_cell_characters: Annotated[int, Field(ge=1, le=1_000_000)] = 100_000


class GoogleDriveSheetStructuralNormalizationV1(Contract):
    """Deterministic workbook structure; not custody, entitlement or Evidence authority."""

    schema_version: Literal["google-drive-sheet-structural-normalization-v1"] = (
        "google-drive-sheet-structural-normalization-v1"
    )
    manifest: GoogleDriveFileManifestV1
    response_digest: Sha256Hex
    title: str
    locale: str
    time_zone: str
    blocks: Annotated[tuple[DocumentBlock, ...], Field(min_length=1)]
    nonempty_cell_count: Annotated[int, Field(ge=0)]
    structural_content_digest: Sha256Hex
    normalization_digest: Sha256Hex

    @model_validator(mode="after")
    def digests_and_family_match(self) -> GoogleDriveSheetStructuralNormalizationV1:
        if self.manifest.content_family is not GoogleDriveContentFamilyV1.GOOGLE_SHEET:
            raise ValueError("Google Sheets normalization requires a sheet manifest")
        if not self.title.strip() or not self.locale.strip() or not self.time_zone.strip():
            raise ValueError("Google Sheets identity fields cannot be blank")
        if self.structural_content_digest != _digest(
            [block.model_dump(mode="json") for block in self.blocks]
        ):
            raise ValueError("Google Sheets structural content digest does not match")
        if self.normalization_digest != _normalization_digest(self):
            raise ValueError("Google Sheets normalization digest does not match")
        return self


def normalize_google_drive_sheet_response_v1(
    manifest: GoogleDriveFileManifestV1,
    raw_response: bytes,
    *,
    limits: GoogleDriveSheetLimitsV1 | None = None,
) -> GoogleDriveSheetStructuralNormalizationV1:
    """Interpret one bounded `spreadsheets.get(includeGridData)` response without model use."""
    if type(manifest) is not GoogleDriveFileManifestV1 or type(raw_response) is not bytes:
        raise TypeError("Google Sheets normalization requires exact manifest and response bytes")
    trusted = GoogleDriveFileManifestV1.model_validate(
        manifest.model_dump(mode="python"), strict=True
    )
    selected = limits or GoogleDriveSheetLimitsV1()
    if len(raw_response) > selected.max_response_bytes:
        raise GoogleDriveSheetNormalizationError("Google Sheets response byte bound exceeded")
    payload = _json_object(raw_response)
    if payload.get("spreadsheetId") != trusted.file_id:
        raise GoogleDriveSheetNormalizationError("Google Sheets response identity does not match")
    properties = _object(payload.get("properties"), "spreadsheet properties")
    title = _text(properties.get("title"), "spreadsheet title")
    locale = _text(properties.get("locale"), "spreadsheet locale")
    time_zone = _text(properties.get("timeZone"), "spreadsheet time zone")
    raw_sheets = _list(payload.get("sheets"), "sheets")
    if not raw_sheets or len(raw_sheets) > selected.max_sheets:
        raise GoogleDriveSheetNormalizationError("Google Sheets sheet bound was exceeded")

    sheets: list[tuple[int, dict[str, object]]] = []
    seen_indexes: set[int] = set()
    for raw_sheet in raw_sheets:
        sheet = _object(raw_sheet, "sheet")
        sheet_properties = _object(sheet.get("properties"), "sheet properties")
        index = _integer(sheet_properties.get("index"), "sheet index")
        if index < 0 or index in seen_indexes:
            raise GoogleDriveSheetNormalizationError("Google Sheets index is duplicated or invalid")
        seen_indexes.add(index)
        sheets.append((index, sheet))
    sheets.sort(key=lambda item: item[0])

    workbook_locator = f"https://docs.google.com/spreadsheets/d/{trusted.file_id}/edit"
    blocks: list[DocumentBlock] = [
        DocumentBlock(
            kind=DocumentBlockKind.HEADING,
            text=title,
            native_block_id=f"google-sheets:workbook:{trusted.file_id}:title",
            heading_level=1,
            source_locator=workbook_locator,
        )
    ]
    nonempty_cells = 0
    cells_scanned = 0
    range_count = 0
    occupied: set[tuple[int, int, int]] = set()
    for _, sheet in sheets:
        sheet_properties = _object(sheet.get("properties"), "sheet properties")
        sheet_id = _integer(sheet_properties.get("sheetId"), "sheet ID")
        sheet_title = _text(sheet_properties.get("title"), "sheet title")
        sheet_locator = f"{workbook_locator}#gid={sheet_id}"
        blocks.append(
            DocumentBlock(
                kind=DocumentBlockKind.HEADING,
                text=sheet_title,
                native_block_id=f"google-sheets:sheet:{sheet_id}:title",
                heading_level=2,
                source_locator=sheet_locator,
            )
        )
        for data_index, raw_data in enumerate(_list(sheet.get("data", []), "sheet data")):
            range_count += 1
            if range_count > selected.max_data_ranges:
                raise GoogleDriveSheetNormalizationError("Google Sheets data-range bound exceeded")
            data = _object(raw_data, "grid data")
            start_row = _integer(data.get("startRow", 0), "start row")
            start_column = _integer(data.get("startColumn", 0), "start column")
            if start_row < 0 or start_column < 0:
                raise GoogleDriveSheetNormalizationError("Google Sheets range origin is invalid")
            raw_rows = _list(data.get("rowData", []), "row data")
            if len(raw_rows) > selected.max_rows_per_range:
                raise GoogleDriveSheetNormalizationError("Google Sheets row bound exceeded")
            rendered_rows: list[list[str]] = []
            formulas: list[str] = []
            max_column = start_column
            for row_offset, raw_row in enumerate(raw_rows):
                row = _object(raw_row, "row")
                values = _list(row.get("values", []), "cell values")
                rendered: list[str] = []
                for column_offset, raw_cell in enumerate(values):
                    cells_scanned += 1
                    if cells_scanned > selected.max_cells_scanned:
                        raise GoogleDriveSheetNormalizationError(
                            "Google Sheets scanned cell bound exceeded"
                        )
                    coordinate = (sheet_id, start_row + row_offset, start_column + column_offset)
                    if coordinate in occupied:
                        raise GoogleDriveSheetNormalizationError(
                            "Google Sheets data ranges overlap"
                        )
                    occupied.add(coordinate)
                    cell = _object(raw_cell, "cell")
                    raw_value = cell.get("formattedValue")
                    if raw_value is not None and type(raw_value) is not str:
                        raise GoogleDriveSheetNormalizationError(
                            "Google Sheets formatted value is malformed"
                        )
                    formula = _formula(cell)
                    if (
                        raw_value is None
                        and formula is None
                        and ("effectiveValue" in cell or "userEnteredValue" in cell)
                    ):
                        raise GoogleDriveSheetNormalizationError(
                            "Google Sheets nonempty cell has no formatted value"
                        )
                    value = unicodedata.normalize("NFC", raw_value or formula or "")
                    if len(value) > selected.max_cell_characters:
                        raise GoogleDriveSheetNormalizationError(
                            "Google Sheets cell character bound exceeded"
                        )
                    if value:
                        nonempty_cells += 1
                        if nonempty_cells > selected.max_nonempty_cells:
                            raise GoogleDriveSheetNormalizationError(
                                "Google Sheets nonempty cell bound exceeded"
                            )
                    rendered.append(value)
                    if formula is not None:
                        address = _a1(start_row + row_offset, start_column + column_offset)
                        formulas.append(f"{address}={formula}")
                while rendered and not rendered[-1]:
                    rendered.pop()
                rendered_rows.append(rendered)
                if rendered:
                    max_column = max(max_column, start_column + len(rendered) - 1)
            first_nonempty = next((index for index, row in enumerate(rendered_rows) if row), None)
            if first_nonempty is None:
                continue
            last_nonempty = max(index for index, row in enumerate(rendered_rows) if row)
            rendered_rows = rendered_rows[first_nonempty : last_nonempty + 1]
            width = max(len(row) for row in rendered_rows)
            text = "\n".join(
                "\t".join([*row, *([""] * (width - len(row)))]) for row in rendered_rows
            )
            rendered_start_row = start_row + first_nonempty
            end_row = start_row + last_nonempty
            range_name = f"{_a1(rendered_start_row, start_column)}:{_a1(end_row, max_column)}"
            attributes = [
                ("google_sheets_a1_range", range_name),
                ("google_sheets_sheet_id", str(sheet_id)),
                ("google_sheets_sheet_title", sheet_title),
            ]
            if formulas:
                attributes.append(("google_sheets_formulas", "\n".join(formulas)))
            blocks.append(
                DocumentBlock(
                    kind=DocumentBlockKind.TABLE,
                    text=text,
                    native_block_id=(
                        f"google-sheets:sheet:{sheet_id}:grid:{data_index}:{range_name}"
                    ),
                    parent_native_block_id=f"google-sheets:sheet:{sheet_id}:title",
                    source_locator=f"{sheet_locator}&range={range_name}",
                    attributes=tuple(sorted(attributes)),
                )
            )

    structural_digest = _digest([block.model_dump(mode="json") for block in blocks])
    provisional = GoogleDriveSheetStructuralNormalizationV1.model_construct(
        manifest=trusted,
        response_digest=hashlib.sha256(raw_response).hexdigest(),
        title=title,
        locale=locale,
        time_zone=time_zone,
        blocks=tuple(blocks),
        nonempty_cell_count=nonempty_cells,
        structural_content_digest=structural_digest,
        normalization_digest="0" * 64,
    )
    return GoogleDriveSheetStructuralNormalizationV1(
        **{
            **provisional.model_dump(mode="python"),
            "normalization_digest": _normalization_digest(provisional),
        }
    )


def _formula(cell: dict[str, object]) -> str | None:
    entered = cell.get("userEnteredValue")
    if entered is None:
        return None
    value = _object(entered, "user-entered value").get("formulaValue")
    if value is None:
        return None
    return _text(value, "cell formula")


def _a1(row: int, column: int) -> str:
    number = column + 1
    letters = ""
    while number:
        number, remainder = divmod(number - 1, 26)
        letters = chr(ord("A") + remainder) + letters
    return f"{letters}{row + 1}"


def _json_object(raw: bytes) -> dict[str, object]:
    def unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise GoogleDriveSheetNormalizationError("Google Sheets response has duplicates")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=unique)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise GoogleDriveSheetNormalizationError(
            "Google Sheets response is malformed JSON"
        ) from error
    return _object(value, "response")


def _object(value: object, context: str) -> dict[str, object]:
    if type(value) is not dict or any(type(key) is not str for key in value):
        raise GoogleDriveSheetNormalizationError(f"Google Sheets {context} is malformed")
    return value


def _list(value: object, context: str) -> list[object]:
    if type(value) is not list:
        raise GoogleDriveSheetNormalizationError(f"Google Sheets {context} is malformed")
    return value


def _text(value: object, context: str) -> str:
    if type(value) is not str or not value.strip():
        raise GoogleDriveSheetNormalizationError(f"Google Sheets {context} is malformed")
    return unicodedata.normalize("NFC", value)


def _integer(value: object, context: str) -> int:
    if type(value) is not int:
        raise GoogleDriveSheetNormalizationError(f"Google Sheets {context} is malformed")
    return value


def _digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=True, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _normalization_digest(value: GoogleDriveSheetStructuralNormalizationV1) -> str:
    return _digest(value.model_dump(mode="json", exclude={"normalization_digest"}))
