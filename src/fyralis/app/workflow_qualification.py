"""Read configured independent labels against actual current native Work and file bytes."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Container
from typing import Annotated, Any, Literal, cast

from pydantic import Field, JsonValue, TypeAdapter, model_validator

from fyralis.connectors import (
    CSV,
    REPORT_INVOICE,
    InvoiceReport,
    InvoiceReportRow,
    extract_document,
    read_table,
)
from fyralis.evidence import Evidence
from fyralis.execution import (
    WorkflowDraft,
    WorkInput,
    completion_satisfied,
    decision_prompt,
)
from fyralis.foundation import Contract, EvidenceId, PrincipalContext
from fyralis.tools import ArtifactRef, canonical_json

Key = Annotated[str, Field(min_length=1, max_length=200)]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]


class WorkflowQualificationSource(Contract):
    evidence_id: EvidenceId
    payload_digest: Digest


class WorkflowExpectedArtifact(Contract):
    resource_id: Key
    artifact_id: Key
    format: Literal["csv", "json", "text", "document"]
    expected_json: Annotated[str, Field(max_length=1_048_576)]


class WorkflowAcceptedDecision(Contract):
    requirement_id: Key
    rubric: Annotated[str, Field(min_length=1, max_length=4000)]


class WorkflowQualificationCase(Contract):
    work_id: Key
    expected_artifacts: tuple[WorkflowExpectedArtifact, ...] = Field(default=(), max_length=24)
    invoice: ArtifactRef | None = Field(default=None, exclude_if=lambda value: value is None)
    invoice_as_of: str | None = Field(default=None, exclude_if=lambda value: value is None)
    accepted_decisions: tuple[WorkflowAcceptedDecision, ...] = Field(
        default=(), max_length=12, exclude_if=lambda value: not value
    )

    @model_validator(mode="after")
    def evidence_required(self) -> WorkflowQualificationCase:
        if not self.expected_artifacts and not self.accepted_decisions:
            raise ValueError(
                "Independent cases need objective labels or exact native human acceptance"
            )
        if len({a.requirement_id for a in self.accepted_decisions}) != len(self.accepted_decisions):
            raise ValueError("Each accepted requirement must appear once")
        if (self.invoice is None) != (self.invoice_as_of is None):
            raise ValueError("An invoice expectation pins both its source revision and cutoff")
        return self


class InvoiceRowDifference(Contract):
    line_id: Key
    expected: dict[str, JsonValue] | None
    actual: dict[str, JsonValue] | None


class InvoiceQualificationMismatch(ValueError):
    def __init__(self, differences: tuple[InvoiceRowDifference, ...]):
        self.differences = differences
        super().__init__("The trial report differs from the independent invoice expectation.")


def invoice_rows(rows: object) -> list[dict[str, JsonValue]]:
    parsed = TypeAdapter(list[InvoiceReportRow]).validate_json(canonical_json(rows))
    if len({row.line_id for row in parsed}) != len(parsed):
        raise ValueError("Invoice line IDs must be unique")
    return [row.model_dump(mode="json") for row in sorted(parsed, key=lambda row: row.line_id)]


def invoice_row_differences(expected: object, actual: object) -> tuple[InvoiceRowDifference, ...]:
    left = {str(row["line_id"]): row for row in invoice_rows(expected)}
    right = {str(row["line_id"]): row for row in invoice_rows(actual)}
    return tuple(
        InvoiceRowDifference(line_id=key, expected=left.get(key), actual=right.get(key))
        for key in sorted(left.keys() | right.keys())
        if left.get(key) != right.get(key)
    )


class WorkflowQualificationLabels(Contract):
    kind: Literal["workflow_qualification"]
    method_digest: Digest
    cases: tuple[WorkflowQualificationCase, ...] = Field(min_length=1, max_length=24)


def workflow_method_digest(draft: WorkflowDraft) -> str:
    """Retain all reusable meaning while allowing fresh proposal/source identities per case."""
    value = draft.model_dump(mode="json", exclude={"draft_id", "digest"})
    value["context"].pop("sources")
    return hashlib.sha256(canonical_json(value).encode()).hexdigest()


class WorkflowQualificationReader:
    def __init__(self, host: Any, sources: tuple[WorkflowQualificationSource, ...]):
        self.host, self.sources = host, sources

    def _json_source(self, principal: PrincipalContext, item: Any, *, current: bool) -> object:
        value = json.loads(item.candidate.content)
        if isinstance(value, dict) and "artifact" in value:
            artifact = ArtifactRef.model_validate_json(json.dumps(value["artifact"]))
            if artifact.media_type != "application/json":
                if current:
                    raise ValueError("Qualification labels must be a complete JSON document")
                return None
            if current and not self.host.artifacts.is_current(principal, artifact):
                raise ValueError(
                    "Qualification label artifact was superseded; review its replacement"
                )
            return json.loads(self.host.artifacts.read(principal, artifact))
        return value

    def _labels(
        self,
        principal: PrincipalContext,
        source: WorkflowQualificationSource,
        invoice_labels: WorkflowQualificationLabels | None,
    ) -> WorkflowQualificationLabels:
        item = self.host.evidence.get(principal.tenant_id, source.evidence_id, principal)
        if item is None or item.stable_payload_digest != source.payload_digest:
            raise PermissionError("Configured qualification labels are unavailable or changed")
        head = self.host.evidence.head(
            principal.tenant_id, item.candidate.source_instance_id, item.candidate.source_item_key
        )
        if head is None or head.evidence_id != source.evidence_id:
            raise ValueError(
                "Configured qualification labels were superseded; review their replacement"
            )
        value = self._json_source(principal, item, current=True)
        if isinstance(value, dict) and value.get("kind") == "workflow_invoice_qualification_case":
            if (
                invoice_labels is None
                or value.get("qualification_label_digest")
                != hashlib.sha256(
                    canonical_json(invoice_labels.model_dump(mode="json")).encode()
                ).hexdigest()
            ):
                raise ValueError("Signed qualification does not match its private invoice labels")
            return invoice_labels
        if isinstance(value, dict) and value.get("kind") == "workflow_qualification_case":
            value = value.get("qualification_labels")
        return WorkflowQualificationLabels.model_validate_json(canonical_json(value))

    def _case_evidence(
        self, principal: PrincipalContext, item: WorkInput, admitted_evidence: Container[str]
    ) -> Evidence:
        evidence = self.host.evidence.get(
            principal.tenant_id, EvidenceId(item.reference), principal
        )
        if evidence is not None:
            if item.key.startswith("preparation:"):
                # Directory inputs pin the evidence, object version and native binding together.
                # Their original issuer must validate the entire reference and its current grant.
                if (
                    item.reference not in admitted_evidence
                    and self.host.preparation.builder.input_is_current(principal, item)
                ):
                    return cast(Evidence, evidence)
            elif evidence.stable_payload_digest == item.version:
                return cast(Evidence, evidence)
        raise PermissionError("Qualification case native proposal/source custody is unavailable")

    def _case(
        self, principal: PrincipalContext, case: WorkflowQualificationCase, expected_method: str
    ) -> list[str]:
        work = self.host.work
        frame = work.read_saved(principal, case.work_id)
        if frame.status != "completed" or not completion_satisfied(
            frame, frame.completion_commands
        ):
            raise ValueError(
                f"Qualification case {case.work_id} has not completed its original checks"
            )
        if not all(work.input_is_current(principal, item) for item in frame.inputs):
            raise ValueError(f"Qualification case {case.work_id} has changed source inputs")
        invocations = {item.command_id: item for item in frame.invocations}
        for result in frame.results:
            if result.status != "completed" or result.command_id in frame.invalidated_commands:
                continue
            if result.command_id not in invocations or not work.runner.dispatcher.result_is_current(
                principal,
                invocations[result.command_id],
                result,
                resource_ids=frame.request.resource_ids,
            ):
                raise ValueError(f"Qualification case {case.work_id} has changed operation output")
        proposals = []
        refs = []
        decoded_proposals: set[str] = set()
        admitted_digests = {
            getattr(step, "draft_digest", None) for step in frame.request.step_bindings
        }
        admitted_evidence = {
            getattr(step, "draft_evidence_id", None) for step in frame.request.step_bindings
        }
        if (
            len(admitted_digests) != 1
            or None in admitted_digests
            or len(admitted_evidence) != 1
            or None in admitted_evidence
        ):
            raise ValueError("Qualification requires one exact natively admitted draft proposal")
        for value in frame.inputs:
            if value.kind != "evidence":
                continue
            evidence = self._case_evidence(principal, value, cast(set[str], admitted_evidence))
            refs.append(str(evidence.evidence_id))
            if value.reference not in admitted_evidence:
                continue  # Earlier proposals remain custody, not this case's admitted method.
            if value.reference in decoded_proposals:
                continue
            decoded_proposals.add(value.reference)
            try:
                data = self._json_source(principal, evidence, current=False)
            except json.JSONDecodeError:
                continue  # Ordinary source inputs are not necessarily generated proposal JSON.
            if isinstance(data, dict) and "generated_proposal" in data:
                data = data["generated_proposal"]
            if isinstance(data, dict) and data.get("format_version") == 1 and "preparation" in data:
                proposal = WorkflowDraft.model_validate_json(canonical_json(data))
                if proposal.digest not in admitted_digests:
                    raise ValueError(
                        "Qualification proposal differs from the actual admitted draft"
                    )
                proposals.append(proposal)
        if len(proposals) != 1 or workflow_method_digest(proposals[0]) != expected_method:
            raise ValueError(f"Qualification case {case.work_id} uses a different reviewed method")
        for acceptance in case.accepted_decisions:
            rule = next(
                (
                    r
                    for r in frame.request.decision_requirements
                    if r.key == acceptance.requirement_id and r.question == acceptance.rubric
                ),
                None,
            )
            if rule is None:
                raise ValueError(
                    "The independent acceptance rubric differs from the admitted decision"
                )
            receipts = [
                r
                for r in frame.decision_receipts
                if r.choice == "approve"
                and r.prompt.requirement_id == rule.key
                and r.actor_id == principal.principal_id
            ]
            accepted = False
            for receipt in receipts:
                action = receipt.prompt.action
                basis = frame.model_copy(
                    update={"pending": action, "active_step_key": receipt.prompt.step_key}
                )
                prompt = decision_prompt(basis, rule, receipt.decided_at)
                if (
                    prompt == receipt.prompt
                    and action in frame.invocations
                    and any(
                        r.command_id == action.command_id
                        and r.status == "completed"
                        and r.command_id not in frame.invalidated_commands
                        for r in frame.results
                    )
                ):
                    accepted = True
                    break
            if not accepted:
                raise ValueError(
                    "The independently named result has no matching native human acceptance"
                )
        outputs: dict[tuple[str, str], ArtifactRef] = {}
        for result in frame.results:
            if result.status != "completed" or result.command_id in frame.invalidated_commands:
                continue
            if case.invoice is not None:
                if result.tool != REPORT_INVOICE:
                    continue
                query = InvoiceReport.model_validate_json(
                    invocations[result.command_id].arguments_json
                )
                if query.as_of.isoformat() != case.invoice_as_of:
                    raise ValueError("The held-out report used a different approved cutoff")
            data = json.loads(result.data_json)
            for artifact in data.get("artifacts", []):
                ref = ArtifactRef.model_validate_json(canonical_json(artifact))
                outputs[(ref.resource_id, ref.artifact_id)] = ref
        seen = set()
        for expectation in case.expected_artifacts:
            key = (expectation.resource_id, expectation.artifact_id)
            if key in seen:
                raise ValueError("Each qualification output needs one independent expectation")
            seen.add(key)
            output = outputs.get(key)
            if output is None or not self.host.artifacts.is_current(principal, output):
                raise ValueError(
                    f"Qualification output {expectation.artifact_id} is absent or changed"
                )
            if (
                case.invoice is not None
                and case.invoice not in self.host.artifacts.manifest(principal, output).sources
            ):
                raise ValueError("The held-out report did not use the exact approved invoice")
            raw = self.host.artifacts.read(principal, output)
            if expectation.format == "csv":
                if output.media_type != CSV:
                    raise ValueError("CSV qualification requires the exact CSV output format")
                actual = read_table(raw, output.media_type)
            elif expectation.format == "json":
                if output.media_type != "application/json":
                    raise ValueError("JSON qualification requires the exact JSON output format")
                actual = json.loads(raw)
            elif expectation.format == "text":
                actual = raw.decode("utf-8")
            else:
                actual = extract_document(raw, output.media_type)
            expected: JsonValue = TypeAdapter(JsonValue).validate_json(expectation.expected_json)
            if case.invoice is not None:
                differences = invoice_row_differences(expected, actual)
                if differences:
                    raise InvoiceQualificationMismatch(differences)
            elif canonical_json(actual) != canonical_json(expected):
                raise ValueError(
                    f"Qualification output {expectation.artifact_id} differs from "
                    "independent full labels"
                )
        return refs

    def __call__(
        self,
        principal: PrincipalContext,
        frame: Any,
        *,
        invoice_labels: WorkflowQualificationLabels | None = None,
    ) -> dict[str, Any]:
        if frame.draft is None:
            raise ValueError("Review an exact method before independent qualification")
        if not self.sources:
            raise ValueError(
                "Independent qualification labels have not been installed for this scope"
            )
        method = workflow_method_digest(frame.draft)
        labels = [
            (source, self._labels(principal, source, invoice_labels)) for source in self.sources
        ]
        selected = [(source, label) for source, label in labels if label.method_digest == method]
        if not selected:
            raise ValueError("No configured independent labels match this exact reviewed method")
        cases = [case for _, label in selected for case in label.cases]
        if len({case.work_id for case in cases}) != len(cases):
            raise ValueError("Independent qualification case identities must be unique")
        if not any(case.work_id != frame.trial_work_id for case in cases):
            raise ValueError("Run at least one independent labelled case beyond the current trial")
        refs = [str(source.evidence_id) for source, _ in selected]
        for case in cases:
            refs.extend(self._case(principal, case, method))
        return {
            "valid": True,
            "case_ids": [case.work_id for case in cases],
            "source_refs": list(dict.fromkeys(refs)),
            "method_digest": method,
            "case_basis": [
                {
                    "work_id": case.work_id,
                    "objective_outputs": [e.artifact_id for e in case.expected_artifacts],
                    "human_acceptance": [
                        a.model_dump(mode="json") for a in case.accepted_decisions
                    ],
                }
                for case in cases
            ],
            "claim": "Supported on the listed independent cases and declared acceptance basis",
            "label_digest": hashlib.sha256(
                canonical_json(
                    [
                        [source.model_dump(mode="json"), label.model_dump(mode="json")]
                        for source, label in selected
                    ]
                ).encode()
            ).hexdigest(),
        }


def workflow_qualification_reader(
    host: Any, sources: tuple[WorkflowQualificationSource, ...]
) -> WorkflowQualificationReader:
    return WorkflowQualificationReader(host, sources)
