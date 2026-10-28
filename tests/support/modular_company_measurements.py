"""Independent later-case measurements from actual native work and saved file bytes.

The logical fixture clock dates source observations. SQL clocks measure elapsed app work;
these two clocks are deliberately never compared. Reads/reopen perform no tool execution.
"""

import json
from datetime import datetime, timedelta
from decimal import Decimal, InvalidOperation

from fyralis.app.condition_observer import ConditionSource
from fyralis.app.improvement import (
    AdoptionFact,
    EvaluationManifest,
    EvaluationSources,
    ImprovementService,
    NativeMeasurement,
    ProgramVersion,
)
from fyralis.connectors import read_table
from fyralis.evidence import EvidenceCandidate, EvidenceKind, RevisionCapability, SourceDescriptor
from fyralis.foundation import AccessLabel, EvidenceId, SourceInstanceId
from fyralis.semantic_loop import CapabilityReference
from fyralis.tools import ArtifactOutput, ArtifactRef

SOURCE = SourceInstanceId("fixture:modular:later-measurements")
MANUAL_CONTROLS = ("cancel", "pause", "resume", "reply", "steer", "reconcile")


def _saved(host, p, item):
    head = host.evidence.head(p.tenant_id, SOURCE, item)
    return host.evidence.get(p.tenant_id, head.evidence_id, p) if head else None


def freeze_supplier_evaluation(host, p, *, seeded, reopen=False):
    """Freeze before source uploads; reopen reads the exact original native manifest."""
    saved = _saved(host, p, "manifest")
    if saved is not None:
        return EvaluationManifest.model_validate_json(saved.candidate.content), saved
    if reopen:
        raise ValueError("The original frozen native evaluation manifest is unavailable")
    supplier = seeded.records[0]
    baseline = ProgramVersion(
        capability_id=supplier.capability_id, capability_version=1, binding_version=1
    )
    manifest = EvaluationManifest(
        evaluation_id="supplier-policy-adoption",
        proposal_reference=str(seeded.demonstrations[0]),
        baseline=baseline,
        candidate=baseline.model_copy(update={"capability_version": 2}),
        case_ids=("PO700", "PO800"),
        excluded_case_ids=("PO100", "PO200", "PO300", "PO400", "PO500", "PO600"),
        primary_metric="correctness",
        frozen_at=host.clock.now(),
        window_start=host.clock.now(),
        window_end=host.clock.now() + timedelta(hours=1),
    )
    host.evidence.register_source(
        SourceDescriptor(
            tenant_id=p.tenant_id,
            source_instance_id=SOURCE,
            descriptor_version=1,
            source_type="native_measurement",
            semantic_role="Controlled later matched company procedure cases",
            authority_notes="Exact native work and saved-byte oracle; no economics claim",
            freshness_notes="Historical measurements retain exact inputs and current custody",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    evidence = host.evidence.append(
        EvidenceCandidate(
            tenant_id=p.tenant_id,
            source_instance_id=SOURCE,
            source_item_key="manifest",
            revision_key="r1",
            kind=EvidenceKind.EVENT,
            content=manifest.model_dump_json(),
            source_locator="native-fixture-measurement:manifest",
            author_locator="fixture:predeclared-evaluation",
            access=AccessLabel(tenant_id=p.tenant_id),
        ),
        "later-measurement:manifest",
    ).evidence
    return manifest, evidence


def _base(ref):
    return ref.model_copy(update={"evidence_id": None, "payload_digest": None})


def _decimal(value):
    try:
        number = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("A measurement quantity must be a finite decimal") from exc
    if not number.is_finite() or number < 0:
        raise ValueError("A measurement quantity must be a nonnegative finite decimal")
    return number


def _instant(value):
    instant = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    if instant.tzinfo is None:
        raise ValueError("Measurement dates require an explicit timezone")
    return instant


def _supplier_oracle(case, orders, receipts, rows, as_of):
    """Whole-row coverage + quantity arithmetic + independently fixed overdue-only policy."""
    if len(orders) != 1 or str(orders[0].get("order_id")) != case:
        raise ValueError("Use the exact predeclared one-order measurement case")
    order = orders[0]
    key = (case, str(order["line_id"]))
    ordered = _decimal(order["ordered_quantity"])
    total = Decimal(0)
    identities = set()
    for receipt in receipts:
        identity = str(receipt["receipt_id"])
        if identity in identities or not identity:
            raise ValueError("Measurement receipts must have unique identities")
        identities.add(identity)
        if (
            (str(receipt["order_id"]), str(receipt["line_id"])) != key
            or receipt["unit"] != order["unit"]
            or receipt.get("disposition", "accepted") != "accepted"
        ):
            raise ValueError("Every measurement receipt must link the exact order, line and unit")
        total += _decimal(receipt["received_quantity"])
    if ordered != 60 or total != 40:
        raise ValueError("Held-out measurement cases require ordered60 and received40")
    due = _instant(order["due_at"])
    when = _instant(as_of)
    overdue = due < when
    if overdue != (case == "PO800"):
        raise ValueError("PO700 must be future due and PO800 overdue at the actual run clock")
    if len(rows) != 1:
        return False
    row = rows[0]
    try:
        return (
            (str(row["order_id"]), str(row["line_id"])) == key
            and _decimal(row["ordered"]) == ordered
            and _decimal(row["received"]) == total
            and _decimal(row["outstanding"]) == ordered - total
            and row["unit"] == order["unit"]
            and row["status"] == ("overdue" if overdue else "pending")
            and str(row["exception"]).casefold() == str(overdue).casefold()
        )
    except (KeyError, TypeError, ValueError):
        return False


def install_supplier_measurements(host, p, *, manifest, pairs, reopen=False):
    """Read exact native Ask works and historical files; reopen only reconstructs facts."""
    original = _saved(host, p, "manifest")
    if (
        original is None
        or EvaluationManifest.model_validate_json(original.candidate.content) != manifest
    ):
        raise ValueError("The exact evaluation must have been frozen before the measured work")
    if set(pairs) != set(manifest.case_ids) or any(
        set(sides) != {"before", "after"} for sides in pairs.values()
    ):
        raise ValueError("Use before/after pairs for the exact predeclared independent later cases")
    case_for_work = {}
    for case, sides in pairs.items():
        for side, work_id in sides.items():
            if not isinstance(work_id, str) or not work_id or work_id in case_for_work:
                raise ValueError("Each measurement requires a different exact native work ID")
            case_for_work[work_id] = (case, side)

    def adoption(principal, version):
        if version != manifest.candidate:
            return False
        try:
            binding = host.execution.read(
                principal,
                CapabilityReference(
                    capability_id=version.capability_id, version=version.capability_version
                ),
                version.binding_version,
            )
            return (
                binding.capability.capability_id == version.capability_id
                and binding.capability.version == version.capability_version
                and binding.version == version.binding_version
            )
        except (PermissionError, ValueError, KeyError):
            return False

    matched_inputs = {}

    def measurement(principal, work_id):
        case, side = case_for_work[work_id]
        frame = host.work.read(principal, work_id)
        if frame.status != "completed":
            raise PermissionError("A measured native Ask run must have completed")
        version = ProgramVersion(
            capability_id=frame.request.capability_id,
            capability_version=frame.request.capability_version,
            binding_version=frame.request.execution_binding_version,
        )
        if version != (manifest.baseline if side == "before" else manifest.candidate):
            raise ValueError("The measured work must use its exact baseline/candidate binding")
        invocations = [
            i
            for i in frame.invocations
            if i.tool.tool_id == "table.reconcile"
            and i.command_id not in frame.invalidated_commands
        ]
        if not invocations:
            raise ValueError("The measured work has no valid native reconciliation")
        invocation = invocations[-1]
        results = [
            r
            for r in frame.results
            if r.command_id == invocation.command_id and r.status == "completed"
        ]
        if len(results) != 1:
            raise ValueError("The measured native reconciliation must have one completed result")
        result = results[0]
        args = json.loads(invocation.arguments_json)
        orders_ref, receipts_ref = (
            ArtifactRef.model_validate(args[name]) for name in ("orders", "receipts")
        )
        matched_inputs[work_id] = (
            orders_ref.sha256,
            orders_ref.media_type,
            args.get("orders_sheet"),
            receipts_ref.sha256,
            receipts_ref.media_type,
            args.get("receipts_sheet"),
            _instant(args["as_of"]),
        )
        outputs = ArtifactOutput.model_validate_json(result.data_json)
        if len(outputs.artifacts) != 1:
            raise ValueError("The measured result must contain the exact single XLSX report")
        report_ref = outputs.artifacts[0]
        if (
            report_ref.media_type
            != "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        ):
            raise ValueError("Read back the actual saved XLSX measurement report")
        report_manifest = host.artifacts.manifest(principal, report_ref)
        if tuple(map(_base, report_manifest.sources)) != (_base(orders_ref), _base(receipts_ref)):
            raise ValueError("The report must pin both exact measured source artifacts")
        orders = read_table(
            host.artifacts.read(principal, orders_ref),
            orders_ref.media_type,
            args.get("orders_sheet"),
        )
        receipts = read_table(
            host.artifacts.read(principal, receipts_ref),
            receipts_ref.media_type,
            args.get("receipts_sheet"),
        )
        rows = read_table(
            host.artifacts.read(principal, report_ref), report_ref.media_type, "Results"
        )
        correct = _supplier_oracle(case, orders, receipts, rows, args["as_of"])
        source_evidence = []
        for ref in (orders_ref, receipts_ref):
            if ref.evidence_id is None:
                raise ValueError("Measured inputs require their original native upload Evidence")
            evidence = host.evidence.get(
                principal.tenant_id, EvidenceId(ref.evidence_id), principal
            )
            if (
                evidence is None
                or evidence.stable_payload_digest != ref.payload_digest
                or evidence.evidence_sequence <= original.evidence_sequence
                or evidence.recorded_at < original.recorded_at
                or ArtifactRef.model_validate(json.loads(evidence.candidate.content)["artifact"])
                != _base(ref)
            ):
                raise ValueError(
                    "Freeze the native evaluation before uploading either measured input"
                )
            source_evidence.append(evidence)
        tenant_actor = (str(principal.tenant_id), str(principal.principal_id))
        with host.connect() as conn:
            work_row = conn.execute(
                "SELECT created_at FROM tool_execution.work "
                "WHERE tenant_id=%s AND principal_id=%s AND work_id=%s",
                (*tenant_actor, work_id),
            ).fetchone()
            completion = conn.execute(
                "SELECT MIN(happened_at) FROM tool_execution.work_events "
                "WHERE tenant_id=%s AND principal_id=%s AND work_id=%s "
                "AND frame_json::jsonb->>'status'='completed'",
                (*tenant_actor, work_id),
            ).fetchone()[0]
            upload_rows = conn.execute(
                "SELECT command_id,output_json,created_at,updated_at FROM tool_execution.actions "
                "WHERE tenant_id=%s AND principal_id=%s AND status='confirmed' "
                "AND intent_json::jsonb#>>'{tool,tool_id}'='artifact.upload'",
                tenant_actor,
            ).fetchall()
            asks = conn.execute(
                "SELECT created_at FROM semantic_runs.product_ask_requests WHERE tenant_id=%s "
                "AND question_request->>'question_run_id'=%s "
                "AND question_request#>>'{principal,principal_id}'=%s AND status='completed' "
                "AND message_receipt#>>'{work,request,command_id}'=%s",
                (tenant_actor[0], work_id, tenant_actor[1], work_id),
            ).fetchall()
            controls = conn.execute(
                "SELECT intent_json FROM tool_execution.work_commands "
                "WHERE tenant_id=%s AND principal_id=%s AND work_id=%s",
                (*tenant_actor, work_id),
            ).fetchall()
            binding_row = conn.execute(
                "SELECT created_at FROM tool_execution.capability_bindings "
                "WHERE tenant_id=%s AND principal_id=%s AND capability_id=%s "
                "AND capability_version=%s AND binding_version=%s",
                (
                    *tenant_actor,
                    version.capability_id,
                    version.capability_version,
                    version.binding_version,
                ),
            ).fetchone()
        uploads = []
        for ref, evidence in zip((orders_ref, receipts_ref), source_evidence, strict=True):
            matching = [
                row
                for row in upload_rows
                if any(
                    _base(saved) == _base(ref) and saved.evidence_id == str(evidence.evidence_id)
                    for saved in ArtifactOutput.model_validate_json(row[1]).artifacts
                )
            ]
            if len(matching) != 1:
                raise ValueError("Each exact input must have one confirmed native upload action")
            native = json.loads(evidence.candidate.content)
            if (
                native.get("native_command") != matching[0][0]
                or native.get("native_principal") != tenant_actor[1]
            ):
                raise ValueError(
                    "The original input Evidence must belong to its confirmed native upload"
                )
            uploads.append(matching[0])
        if (
            len({row[0] for row in uploads}) != 2
            or len(asks) != 1
            or work_row is None
            or completion is None
            or binding_row is None
            or not all(row[2] <= row[3] <= asks[0][0] for row in uploads)
            or not binding_row[0] <= asks[0][0] <= work_row[0] <= completion
        ):
            raise ValueError(
                "Use two original app uploads followed by one exact native Ask and completed work"
            )
        # Sequence custody proves freeze-before-uploads. Native timestamps prove upload/Ask/work
        # ordering; we never compare SQL wall clock against the deliberately frozen fixture clock.
        observed = max(r.observed_at for r in frame.results if r.status == "completed")
        if any(item.recorded_at > observed for item in source_evidence):
            raise ValueError(
                "The saved work observation precedes its original input source custody"
            )
        manual = sum(json.loads(row[0]).get("kind") in MANUAL_CONTROLS for row in controls)
        return NativeMeasurement(
            work_id=work_id,
            case_id=case,
            version=version,
            correct=correct,
            manual_actions=3 + manual,
            elapsed_seconds=(completion - min(row[2] for row in uploads)).total_seconds(),
            measured_at=observed,
        )

    measurements = {work_id: measurement(p, work_id) for work_id in case_for_work}
    if any(matched_inputs[s["before"]] != matched_inputs[s["after"]] for s in pairs.values()):
        raise ValueError(
            "Compare baseline and candidate on the exact same source bytes and as-of time"
        )
    # A native candidate execution proves adoption existed by its first observed tool result.
    # Exact binding timestamps above prove publication preceded Ask; no economic causality asserted.
    adopted_at = min(
        min(
            r.observed_at
            for r in host.work.read(p, sides["after"]).results
            if r.status == "completed"
        )
        for sides in pairs.values()
    )
    values = {
        "adoption": AdoptionFact(
            version=manifest.candidate,
            adopted=adoption(p, manifest.candidate),
            adopted_at=adopted_at,
        )
    }
    for case, sides in pairs.items():
        for side, work_id in sides.items():
            values[side + ":" + case] = measurements[work_id]

    def publish(item, value):
        saved = _saved(host, p, item)
        if saved is not None:
            if type(value).model_validate_json(saved.candidate.content) != value:
                raise ValueError(
                    "The original immutable native measurement differs from recomputed facts"
                )
        elif reopen:
            raise ValueError("Readonly reopen requires every original native measurement fact")
        else:
            host.evidence.append(
                EvidenceCandidate(
                    tenant_id=p.tenant_id,
                    source_instance_id=SOURCE,
                    source_item_key=item,
                    revision_key="r1",
                    kind=EvidenceKind.EVENT,
                    content=value.model_dump_json(),
                    source_locator="native-fixture-measurement:" + item,
                    author_locator="fixture:independent-native-oracle",
                    access=AccessLabel(tenant_id=p.tenant_id),
                ),
                "later-measurement:" + item,
            )
        return ConditionSource(SOURCE, item)

    sources = {item: publish(item, value) for item, value in values.items()}
    host.improvement = ImprovementService(
        host.evidence,
        evaluations={
            manifest.evaluation_id: (
                manifest,
                EvaluationSources(
                    sources["adoption"],
                    {case: sources["before:" + case] for case in manifest.case_ids},
                    {case: sources["after:" + case] for case in manifest.case_ids},
                ),
            )
        },
        read_adoption=adoption,
        read_measurement=measurement,
        clock=host.clock,
    )
    return host.improvement.read(p, manifest.evaluation_id)
