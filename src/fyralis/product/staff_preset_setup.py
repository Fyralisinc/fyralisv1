"""Guide staff through the exact accepted originals of an installed routine."""

import csv
import io
from collections.abc import Mapping
from typing import Literal

from pydantic import Field

from fyralis.app.company_work_installation import UploadIntent
from fyralis.app.jagadamba_staff_presets import PRESETS
from fyralis.app.staff_case_activation import ReviewPending
from fyralis.app.staff_cases import STAFF_PRESET_PREFIX, accepted_staff_case_source
from fyralis.app.staff_preset_runtime import PresetSource
from fyralis.connectors.operations.local_formats import CSV, read_table_with_rows
from fyralis.execution.preparation_contracts import CapabilityBindingRef
from fyralis.foundation import Contract
from fyralis.product.staff_cases import Key, _issue_preview
from fyralis.tools import ArtifactRef, ToolInvocation, ToolRef, canonical_json

_UPLOAD = ToolRef(tool_id="artifact.upload", version=1)
_EFFECTS = {
    "collections": (
        "Open a case when an invoice is at least 15 days late and more than NPR 100,000 "
        "remains overdue after matching posted allocations. Ask Sales for the promised amounts "
        "and dates. Finance postings determine payment progress."
    ),
    "orders": (
        "Open a case for unfulfilled demand. Ask Sales for the original order and Finance for "
        "credit clearance. Signed acceptances establish fulfilled quantities."
    ),
    "lost_sales": (
        "Open a case when the latest volume falls below 75% of the six-month baseline. Ask Sales "
        "for the dealer's explanation and Commercial for an approved response. Use later posted "
        "volume to check recovery."
    ),
    "dispatch": (
        "Open a case for shipped bags without signed acceptance. Ask Dispatch and Receiving for "
        "the carrier's account, signed receipts and any disputed quantities."
    ),
    "management": (
        "Open an electricity cost investigation using meter bills and posted production. Ask "
        "Finance, Production and Engineering for the inputs and explanation."
    ),
    "daily": (
        "Open a shortage case when ledger stock exceeds physical count at the same cutoff. "
        "Ask Stores to explain the difference and provide signed movements."
    ),
}
_COLLECTION_EXPORTS = {
    "aged-bills.csv": "Aged invoices",
    "bank-allocations.csv": "Posted bank allocations",
}


class ExportSample(Contract):
    row: int
    cells: dict[str, str]


class SetupExport(PresetSource):
    key: Key
    label: str
    columns: tuple[str, ...]
    status: Literal["missing", "unavailable", "invalid", "ready"]
    reference: ArtifactRef | None = None
    revision: int | None = None
    row_count: int | None = None
    sample: ExportSample | None = None
    detail: str | None = None
    can_import: bool


class SetupRecipient(Contract):
    role: str
    principal_id: Key
    name: str | None = None
    question: str


class StaffPresetSetup(Contract):
    title: str
    method: CapabilityBindingRef
    sources: tuple[SetupExport, ...]
    can_review: bool
    recipients: tuple[SetupRecipient, ...] = ()
    channel: Literal["web", "simulated_whatsapp"] | None = None
    effect: str | None = None


class PresetSetupReviewRequest(Contract):
    request_id: Key
    method: CapabilityBindingRef
    sources: dict[Key, ArtifactRef] = Field(min_length=1, max_length=8)


def authorize_preset_setup(cases, principal, preset: str) -> None:
    if cases.presets is None or cases.host.saved_reads_only:
        raise PermissionError("This installation does not allow routine setup.")
    cases.authoring.operator(principal, "author")
    cases.authoring.operator(principal, "use")
    authoring_id = STAFF_PRESET_PREFIX + preset
    cases.presets.pin(authoring_id)
    cases.presets._authorize(principal, authoring_id)
    readable = cases.host.artifact_read_resources(principal, "preview")
    if (
        not {source.resource_id for source in cases.presets._inputs(authoring_id).sources.values()}
        <= readable
    ):
        raise PermissionError("Routine setup requires read access to the exact configured exports.")


def _upload_resources(host, principal) -> frozenset[str]:
    if host.saved_reads_only:
        return frozenset()
    return frozenset(
        resource
        for tool in host.dispatcher.discover(principal, refs=frozenset({_UPLOAD}))
        for resource in tool.resource_ids
    )


def _mapped_columns(preset, sources: Mapping[str, PresetSource]) -> dict[str, tuple[str, ...]]:
    # The installed checks declare the mapping even before any original is present.
    # These placeholders are used only to read those declarations.
    refs = {
        key: ArtifactRef(
            **source.model_dump(), logical_revision=1, sha256="0" * 64, media_type=CSV, byte_count=0
        )
        for key, source in sources.items()
    }
    primary, opening, settlement, supplemental = preset.checks(refs)
    columns: dict[ArtifactRef, dict[str, None]] = {ref: {} for ref in refs.values()}
    for check in (opening, primary, settlement, *supplemental):
        for operand in check.sources:
            fields = (
                *operand.keys,
                operand.value,
                *operand.where,
                *(predicate.column for predicate in operand.where_numeric),
                operand.row_id,
                operand.multiply_by,
                operand.unit,
            )
            columns[operand.source].update(dict.fromkeys(field for field in fields if field))
    return {key: tuple(columns[ref]) for key, ref in refs.items()}


def _can_import(host, principal, resource_id: str, artifact_id: str, revision: int | None) -> bool:
    intent = UploadIntent(
        resource_id=resource_id,
        artifact_id=artifact_id,
        sha256="0" * 64,
        byte_count=0,
        media_type=CSV,
        expected_revision=revision,
    )
    try:
        host.dispatcher.reauthorize(
            principal,
            ToolInvocation(
                tool=_UPLOAD,
                command_id="review-export-import",
                arguments_json=intent.model_dump_json(),
            ),
        )
    except PermissionError:
        return False
    return True


def _export_view(host, principal, key, source, columns, may_upload):
    store = host.artifacts
    details = {
        **source.model_dump(),
        "key": key,
        "label": _COLLECTION_EXPORTS.get(key, key),
        "columns": columns,
    }
    try:
        head = store.head(principal, source.resource_id, source.artifact_id)
    except PermissionError:
        return SetupExport(**details, status="unavailable", can_import=False)
    revision = head.logical_revision if head else None
    can_import = may_upload and _can_import(
        host, principal, source.resource_id, source.artifact_id, revision
    )
    if head is None:
        return SetupExport(**details, status="missing", can_import=can_import)
    details = {**details, "revision": revision, "can_import": can_import}
    try:
        accepted = accepted_staff_case_source(host, principal, head)
        raw = store.read(principal, accepted)
    except PermissionError:
        return SetupExport(**details, status="unavailable")

    try:
        if accepted.media_type != CSV:
            raise ValueError("Export this input as CSV.")
        rows = read_table_with_rows(raw, accepted.media_type)
        headers = (
            rows[0][1].keys()
            if rows
            else next(csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline="")), ())
        )
        missing = tuple(field for field in columns if field not in headers)
        if missing:
            raise ValueError("Required columns are missing: " + ", ".join(missing) + ".")
    except (ValueError, csv.Error) as error:
        return SetupExport(**details, reference=accepted, status="invalid", detail=str(error)[:500])
    sample = None
    if rows:
        row, record = rows[0]
        sample = ExportSample(
            row=row,
            cells={
                field: str(record[field])[:240] if record[field] is not None else ""
                for field in columns
            },
        )
    return SetupExport(
        **details, reference=accepted, status="ready", row_count=len(rows), sample=sample
    )


def read_preset_setup(cases, principal, preset: str) -> StaffPresetSetup:
    if cases.presets is None or cases.host.saved_reads_only:
        raise PermissionError("This installation does not allow routine setup.")
    runtime = cases.presets
    authoring_id = STAFF_PRESET_PREFIX + preset
    definition = runtime._definition(authoring_id)
    config = runtime._inputs(authoring_id)
    try:
        authorize_preset_setup(cases, principal, preset)
        can_review = True
    except PermissionError:
        can_review = False
    readable = cases.host.artifact_read_resources(principal, "preview")
    writable = _upload_resources(cases.host, principal) & readable
    if not can_review and not any(
        source.resource_id in writable for source in config.sources.values()
    ):
        raise PermissionError("Routine setup requires current review or source-import access.")
    columns = _mapped_columns(definition, config.sources)
    sources = tuple(
        _export_view(
            cases.host, principal, key, source, columns[key], source.resource_id in writable
        )
        for key, source in config.sources.items()
        if source.resource_id in (readable if can_review else writable)
    )
    if not sources or (can_review and len(sources) != len(config.sources)):
        raise PermissionError("Routine setup requires read access to the exact configured exports.")
    if not can_review and not any(source.can_import for source in sources):
        raise PermissionError("Routine setup requires current access to import an exact source.")
    mailbox = cases.host.staff_questions
    names = (
        {
            ref.native_id: ref.name
            for ref in cases.host.workflow_resource_references(
                principal, cases.authoring._tools(principal)
            )
            if ref.reference_kind == "staff_channel"
            and ref.connection_id == cases.host.connection_id
        }
        if can_review
        else {}
    )
    return StaffPresetSetup(
        title=definition.label,
        method=runtime.pin(authoring_id),
        sources=sources,
        can_review=can_review,
        recipients=tuple(
            SetupRecipient(
                role=role,
                principal_id=config.staff[role],
                name=names.get(mailbox.resource_id(config.staff[role])),
                question=question,
            )
            for role, question in definition.staff_questions
        )
        if can_review
        else (),
        channel=getattr(mailbox, "channel", "simulated_whatsapp") if can_review else None,
        effect=_EFFECTS[preset] if can_review else None,
    )


def authorize_importer_setup(
    installation, principal, preset: str, configured_sources: Mapping[str, PresetSource]
) -> dict[str, PresetSource]:
    definition = PRESETS.get(preset)
    if definition is None or set(configured_sources) != set(definition.sources):
        raise PermissionError("This installation does not offer source import for the routine.")
    writable = _upload_resources(installation, principal) & installation.artifact_read_resources(
        principal, "preview"
    )
    authorized = {
        key: source
        for key, source in configured_sources.items()
        if source.resource_id in writable
        and _can_import(installation, principal, source.resource_id, source.artifact_id, None)
    }
    if not authorized:
        raise PermissionError("Routine setup requires current access to import an exact source.")
    return authorized


def read_importer_setup(
    installation, principal, preset: str, configured_sources: Mapping[str, PresetSource]
) -> StaffPresetSetup:
    authorized = authorize_importer_setup(installation, principal, preset, configured_sources)
    definition = PRESETS[preset]
    columns = _mapped_columns(definition, configured_sources)
    sources = tuple(
        source
        for key, binding in authorized.items()
        if (
            source := _export_view(installation, principal, key, binding, columns[key], True)
        ).can_import
    )
    if not sources:
        raise PermissionError("Routine setup requires current access to import an exact source.")
    return StaffPresetSetup(
        title=definition.label,
        method=CapabilityBindingRef(
            capability_id=STAFF_PRESET_PREFIX + preset,
            capability_version=definition.version,
            binding_version=definition.version,
        ),
        sources=sources,
        can_review=False,
    )


def review_preset_setup(cases, reviews, principal, preset: str, body: bytes):
    authorize_preset_setup(cases, principal, preset)
    request = PresetSetupReviewRequest.model_validate_json(body)
    setup = read_preset_setup(cases, principal, preset)
    if request.method != setup.method:
        raise ReviewPending("The installed routine changed. Refresh the accepted exports.")
    for source in setup.sources:
        if source.status != "ready":
            raise ValueError(source.detail or f"Import an accepted {source.label} export first.")
    current = {source.key: source.reference for source in setup.sources}
    if request.sources != current:
        raise ReviewPending(
            "An accepted export changed. Refresh the exports and review the new version."
        )
    return _issue_preview(
        cases,
        reviews,
        principal,
        "guided:" + request.request_id,
        setup.method.capability_id,
        canonical_json(request.model_dump(mode="json", exclude={"request_id"})),
        lambda: cases.presets._plan(setup.method.capability_id, request.sources),
    )
