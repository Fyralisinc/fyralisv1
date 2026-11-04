"""A finite supplier-report outcome, checked against all three current native files."""

import hashlib
import json
from datetime import timedelta

from fyralis.app import ConditionProbe, ConditionReading, ConditionSource
from fyralis.execution import WorkDecision, WorkWait
from fyralis.tools import ArtifactOutput, ArtifactRef, ToolInvocation, ToolRef, canonical_json

REPORT = "supplier-maintained-exceptions"


def install_supplier_condition(host, p):
    source = host.artifact_source("company-files")
    checker = ToolRef(tool_id="table.verify_reconciliation", version=1)

    def physical_current(principal, evidence):
        if evidence.candidate.source_instance_id != source:
            return host._source_current(principal, evidence)
        try:
            ref = ArtifactRef.model_validate(json.loads(evidence.candidate.content)["artifact"])
            host.artifacts.read(principal, ref)
            head = host.artifacts.head(principal, ref.resource_id, ref.artifact_id)
            if head is None or (head.logical_revision, head.sha256) != (
                ref.logical_revision,
                ref.sha256,
            ):
                return False
            manifest = host.artifacts.manifest(principal, ref)
            if manifest.imported_path:
                raw = host.artifacts.location(
                    principal, ref.resource_id, manifest.imported_path
                ).read_bytes()
                return hashlib.sha256(raw).hexdigest() == ref.sha256
            return True
        except (PermissionError, KeyError, ValueError, OSError):
            return False

    def evaluate(items):
        refs = [
            ArtifactRef.model_validate(json.loads(e.candidate.content)["artifact"]).model_copy(
                update={
                    "evidence_id": str(e.evidence_id),
                    "payload_digest": e.stable_payload_digest,
                }
            )
            for e in items
        ]
        args = {
            "request": {
                "orders": refs[0].model_dump(mode="json"),
                "receipts": refs[1].model_dump(mode="json"),
                "as_of": host.clock.now().isoformat(),
                "output_id": REPORT,
                "output_format": "xlsx",
                "overdue_only": True,
            },
            "report": refs[2].model_dump(mode="json"),
            "report_sheet": "Results",
        }
        result = host.dispatcher.invoke(
            p,
            ToolInvocation(
                command_id="condition-check:"
                + hashlib.sha256(canonical_json(args).encode()).hexdigest(),
                tool=checker,
                arguments_json=canonical_json(args),
            ),
        )
        if result.status != "completed":
            return ConditionReading("unknown", "report_check_unavailable", False)
        valid = json.loads(result.data_json)["valid"]
        return ConditionReading(
            "satisfied" if valid else "unsatisfied",
            "independent_report_verified" if valid else "report_requires_refresh",
        )

    probe = ConditionProbe(
        subject_id="company-files",
        check_key="reconciliation",
        checker=checker,
        sources=tuple(
            ConditionSource(source, name)
            for name in ("purchase-orders.csv", "goods-receipts.csv", REPORT)
        ),
        evaluate=evaluate,
    )
    # This checker deliberately reads the current report as well as its upstream
    # inputs. Old lineage is a verified mismatch, rather than an unavailable input.
    host.probes = (probe,)
    host.observer.probes = {host.observer._probe_key(probe): probe}
    host.observer.source_current = physical_current


class MaintainedSupplierModel:
    def __init__(self, base):
        self.base, self.calls, self.now = base, base.calls, base.now

    @property
    def procedures(self):
        return self.base.procedures

    def install(self, seeded, abilities):
        return self.base.install(seeded, abilities)

    def next(self, context):
        frame = context.frame
        ability = self.procedures[frame.request.capability_id]
        maintained = ability.key == "supplier" and frame.request.maintenance is not None
        if (
            maintained
            and any(
                r.status == "completed" and r.tool.tool_id == "table.reconcile"
                for r in frame.results
            )
            and frame.outcome is not None
            and frame.outcome.condition == "unknown"
            and not frame.plan_needs_revision
        ):
            self.calls.append((frame.request.command_id, frame.model_calls))
            return WorkDecision(
                kind="wait",
                step_key=frame.request.step_bindings[0].key,
                wait=WorkWait(
                    key="supplier-source-review:" + str(frame.version),
                    reason="external_event",
                    question=(
                        "Current source coverage is unavailable or stale. "
                        "Waiting within the original mandate."
                    ),
                    expires_at=min(frame.request.deadline, self.now + timedelta(minutes=90)),
                ),
            )
        decision = self.base.next(context)
        if not maintained or decision.invocation is None:
            return decision
        name = decision.invocation.tool.tool_id
        args = json.loads(decision.invocation.arguments_json)
        if name == "table.reconcile":
            previous = [
                r for r in frame.results if r.tool.tool_id == name and r.status == "completed"
            ]
            args["output_id"] = REPORT
            args["expected_revision"] = (
                ArtifactOutput.model_validate_json(previous[-1].data_json)
                .artifacts[0]
                .logical_revision
                if previous
                else None
            )
        elif name == "table.verify_reconciliation":
            args["request"]["output_id"] = REPORT
        return decision.model_copy(
            update={
                "invocation": decision.invocation.model_copy(
                    update={"arguments_json": canonical_json(args)}
                )
            }
        )


def wrap_maintained_model(base):
    return MaintainedSupplierModel(base)
