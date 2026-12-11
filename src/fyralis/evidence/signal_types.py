from __future__ import annotations

import hashlib
import re
from collections.abc import Iterable
from enum import StrEnum
from functools import cache
from importlib.resources import files
from typing import Annotated

from pydantic import Field, model_validator

from fyralis.foundation import Contract, SourceInstanceId

NonEmpty = Annotated[str, Field(min_length=1)]
_CATALOG_RESOURCE = "signal_types.md"
_VERSION = re.compile(r"^Catalog-Version: `([a-z0-9][a-z0-9._-]*)`$")
_HEADING = re.compile(r"^## `([a-z0-9][a-z0-9._-]*)`$")
_EPISTEMIC_CEILING = re.compile(r"^Epistemic-Ceiling: `(attributed_report|governing_fact)`$")
_KEY = re.compile(r"^[a-z0-9][a-z0-9._-]*$")


class SignalTypeCatalogError(ValueError):
    """The governed signal-type catalog is malformed or incomplete."""


class SignalTypeEpistemicCeiling(StrEnum):
    """Strongest single-record State claim a native signal type can establish."""

    ATTRIBUTED_REPORT = "attributed_report"
    GOVERNING_FACT = "governing_fact"


class SignalTypeDefinition(Contract):
    signal_type: NonEmpty
    description: Annotated[str, Field(min_length=1, max_length=1_000)]
    epistemic_ceiling: SignalTypeEpistemicCeiling = SignalTypeEpistemicCeiling.ATTRIBUTED_REPORT

    @model_validator(mode="after")
    def valid_key(self) -> SignalTypeDefinition:
        if _KEY.fullmatch(self.signal_type) is None:
            raise ValueError("signal-type key has an invalid format")
        return self


class SignalTypeCatalog(Contract):
    version: NonEmpty
    digest: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    definitions: Annotated[tuple[SignalTypeDefinition, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def unique_definitions(self) -> SignalTypeCatalog:
        keys = tuple(item.signal_type for item in self.definitions)
        if len(keys) != len(set(keys)):
            raise ValueError("signal-type catalog keys must be unique")
        return self


_BUILTIN_SIGNAL_TYPES = {
    "fyralis:human-inquiry-answers:v1": "human_inquiry_answer.event.content",
    "fyralis:staff-collections-case:v1": "staff_workflow_record.document.reconciliation",
    "fyralis:staff-workflow-record:v1": "staff_workflow_record.document.reconciliation",
    "fyralis:human-company-demonstrations:v1": "human_demonstration.event.content",
    "fyralis:human-feedback:v1": "human_feedback.event.content",
    "fyralis:human-goal-declarations:v1": "human_goal_declaration.event.content",
    "fyralis:human-goal-clarifications:v1": "human_goal_clarification.event.content",
    "fyralis:human-capability-clarifications:v1": "human_capability_clarification.event.content",
    "fyralis:human-capability-operations:v1": "human_capability_operation.event.content",
}


def resolve_native_signal_type(
    source_instance_id: SourceInstanceId,
    attributes: tuple[tuple[str, str], ...],
    *,
    source_type: str | None = None,
    document_key: str | None = None,
) -> str | None:
    """Project built-in v1 canonical formats without changing immutable Evidence payloads."""
    values = tuple(value for key, value in attributes if key == "native_signal_type")
    if len(values) > 1:
        raise ValueError("Evidence has duplicate native signal types")
    if values:
        return values[0]
    builtin = _BUILTIN_SIGNAL_TYPES.get(str(source_instance_id))
    if builtin is not None:
        return builtin
    if source_type == "local_artifact" and re.fullmatch(
        r"fyralis:workspace:[a-f0-9]{32}", source_instance_id
    ):
        return "workspace.artifact.custody"
    # Document writers intentionally preserve immutable Evidence bytes. Resolve only
    # a governed native document format from its authorized descriptor and catalog
    # membership; arbitrary source IDs or similarly named unregistered documents do
    # not acquire a meaning. This adds no storage write or source permission.
    if source_type is None or document_key is None:
        return None
    formats = {
        "gmail": ((r"gmail:message:v1:[a-f0-9]{64}", "gmail.message.document"),),
        "fireflies": (
            (r"fireflies:meeting:.+", "fireflies.transcript.sentences"),
            (r"fireflies:analysis:.+", "fireflies.analysis.content"),
        ),
        "google_calendar": (
            (r"google-calendar:event-copy:v1:[a-f0-9]{64}", "google_calendar.event.snapshot"),
        ),
        "google_drive": ((r"google-drive:file:.+", "google_drive.file.content"),),
        "notion": ((r"notion:page:.+", "notion.page.blocks"),),
    }
    return next(
        (
            key
            for pattern, key in formats.get(source_type, ())
            if re.fullmatch(pattern, document_key)
        ),
        None,
    )


def native_signal_type_key(source_key: str, object_type: str, content_path: str) -> str:
    """Name the exact native content projection admitted as one Evidence item."""

    components = tuple(item.strip().casefold() for item in (source_key, object_type, content_path))
    if any(not item for item in components):
        raise SignalTypeCatalogError("signal-type key components must be non-empty")
    key = ".".join(components)
    if _KEY.fullmatch(key) is None:
        raise SignalTypeCatalogError(f"invalid native signal-type key {key!r}")
    return key


@cache
def signal_type_catalog() -> SignalTypeCatalog:
    resource = files("fyralis.evidence").joinpath(_CATALOG_RESOURCE)
    raw = resource.read_bytes()
    return _parse_catalog(raw)


def signal_type_description(signal_type: str) -> str:
    by_key = {item.signal_type: item.description for item in signal_type_catalog().definitions}
    try:
        return by_key[signal_type]
    except KeyError:
        raise SignalTypeCatalogError(f"unknown signal type {signal_type!r}") from None


def signal_type_epistemic_ceiling(signal_type: str) -> SignalTypeEpistemicCeiling:
    by_key = {
        item.signal_type: item.epistemic_ceiling for item in signal_type_catalog().definitions
    }
    try:
        return by_key[signal_type]
    except KeyError:
        raise SignalTypeCatalogError(f"unknown signal type {signal_type!r}") from None


def signal_type_definitions(signal_types: Iterable[str]) -> tuple[SignalTypeDefinition, ...]:
    keys = tuple(sorted(set(signal_types)))
    by_key = {item.signal_type: item for item in signal_type_catalog().definitions}
    try:
        return tuple(by_key[signal_type] for signal_type in keys)
    except KeyError as error:
        raise SignalTypeCatalogError(f"unknown signal type {error.args[0]!r}") from None


def _parse_catalog(raw: bytes) -> SignalTypeCatalog:
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError:
        raise SignalTypeCatalogError("signal-type catalog must be UTF-8") from None
    version: str | None = None
    definitions: list[SignalTypeDefinition] = []
    active_key: str | None = None
    active_lines: list[str] = []
    active_ceiling = SignalTypeEpistemicCeiling.ATTRIBUTED_REPORT
    active_ceiling_declared = False

    def finish_definition() -> None:
        nonlocal active_key, active_lines, active_ceiling, active_ceiling_declared

        if active_key is None:
            return
        description = " ".join(line.strip() for line in active_lines if line.strip())
        if not description:
            raise SignalTypeCatalogError(f"signal type {active_key!r} lacks a description")
        definitions.append(
            SignalTypeDefinition(
                signal_type=active_key,
                description=description,
                epistemic_ceiling=active_ceiling,
            )
        )
        active_key = None
        active_lines = []
        active_ceiling = SignalTypeEpistemicCeiling.ATTRIBUTED_REPORT
        active_ceiling_declared = False

    for line in text.splitlines():
        if match := _VERSION.fullmatch(line):
            if version is not None:
                raise SignalTypeCatalogError("signal-type catalog has multiple versions")
            version = match.group(1)
            continue
        if line.startswith("## "):
            match = _HEADING.fullmatch(line)
            if match is None:
                raise SignalTypeCatalogError(f"invalid signal-type heading {line!r}")
            finish_definition()
            active_key = match.group(1)
            continue
        if match := _EPISTEMIC_CEILING.fullmatch(line):
            if active_key is None:
                raise SignalTypeCatalogError("epistemic ceiling must follow a signal-type heading")
            if active_ceiling_declared:
                raise SignalTypeCatalogError(
                    f"signal type {active_key!r} has multiple epistemic ceilings"
                )
            active_ceiling = SignalTypeEpistemicCeiling(match.group(1))
            active_ceiling_declared = True
            continue
        if active_key is not None:
            active_lines.append(line)
    finish_definition()

    if version is None:
        raise SignalTypeCatalogError("signal-type catalog lacks Catalog-Version")
    try:
        return SignalTypeCatalog(
            version=version,
            digest=hashlib.sha256(raw).hexdigest(),
            definitions=tuple(definitions),
        )
    except ValueError as error:
        raise SignalTypeCatalogError(str(error)) from error
