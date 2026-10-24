"""Source-backed Alpen review checks over current authorized native Evidence.

The host installs source locations and decoders. The tool accepts only a case ID;
agent-authored proof payloads cannot establish execution or reviewer acceptance.
This verifies captured source consistency and an explicit review checklist. It does
not establish live provider freshness or the security adequacy of a fix.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Literal, cast

from pydantic import Field, model_validator

from fyralis.evidence import Evidence, EvidenceLedger
from fyralis.foundation import AccessLabel, Contract, EvidenceId, PrincipalContext, SourceInstanceId
from fyralis.tools import ToolBinding, ToolContext, ToolRef, ToolRejected, ToolResource

Text = Annotated[str, Field(min_length=1, max_length=500)]
CheckIds = Annotated[tuple[Text, ...], Field(min_length=1, max_length=100)]
Status = Literal["satisfied", "unsatisfied", "unknown"]
Role = Literal["finding", "test", "packet", "review"]


class ReviewFindingFact(Contract):
    finding_id: Text
    repository: Text
    fix_revision: Text
    checklist_id: Text
    required_checks: CheckIds

    @model_validator(mode="after")
    def unique_checks(self) -> "ReviewFindingFact":
        if len(set(self.required_checks)) != len(self.required_checks):
            raise ValueError("Checklist requirements must be unique")
        return self


class ReviewTestFact(Contract):
    finding_id: Text
    repository: Text
    executed_revision: Text
    execution_id: Text
    result: Literal["passed", "failed", "not_run"]
    passed_checks: tuple[Text, ...] = ()


class ReviewPacketFact(Contract):
    finding_id: Text
    repository: Text
    fix_revision: Text
    checklist_id: Text
    evidence_ids: Annotated[tuple[EvidenceId, ...], Field(min_length=1, max_length=100)]
    covered_checks: tuple[Text, ...]

    @model_validator(mode="after")
    def unique_references(self) -> "ReviewPacketFact":
        if len(set(self.evidence_ids)) != len(self.evidence_ids):
            raise ValueError("Packet references must be unique")
        return self


class ReviewDispositionFact(Contract):
    finding_id: Text
    repository: Text
    reviewed_revision: Text
    packet_evidence_id: EvidenceId
    disposition: Literal["accepted", "changes_requested", "pending"]


@dataclass(frozen=True)
class ReviewEvidenceSource:
    """Host-selected authoritative source for this role, never a model proof object.

    In particular, the execution binding must point to captured actual CI/job
    results and the review binding to attributed reviewer disposition. This
    checker does not authenticate arbitrary source text as an execution record.
    """

    source_instance_id: SourceInstanceId
    source_item_key: str
    decode: Callable[[Evidence], Contract]


@dataclass(frozen=True)
class ReviewCaseSources:
    case_id: str
    finding_id: str
    repository: str
    reviewer_author_locator: str
    finding: ReviewEvidenceSource
    test: ReviewEvidenceSource
    packet: ReviewEvidenceSource
    review: ReviewEvidenceSource | None = None

    def __post_init__(self) -> None:
        if not all((self.case_id, self.finding_id, self.repository, self.reviewer_author_locator)):
            raise ValueError(
                "Review case needs exact case, finding, repository and reviewer identities"
            )
        sources = [self.finding, self.test, self.packet, *([self.review] if self.review else [])]
        keys = [(s.source_instance_id, s.source_item_key) for s in sources]
        if len(set(keys)) != len(keys):
            raise ValueError("Distinct review facts require distinct source item bindings")


class ReviewRequirementResult(Contract):
    key: Literal["finding_identity", "current_execution", "current_packet", "reviewer_acceptance"]
    status: Status
    reason: str


class ReviewSourceReceipt(Contract):
    role: Role
    evidence_id: EvidenceId
    payload_digest: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    source_instance_id: SourceInstanceId
    source_item_key: str
    author_locator: str | None
    recorded_at: datetime
    access: AccessLabel


class ReviewVerificationResult(Contract):
    resource_id: str
    finding_id: str
    repository: str
    fix_revision: str | None = None
    executed_revision: str | None = None
    test_artifact_id: str | None = None
    accepted_revision: str | None = None
    acceptance_source_id: str | None = None
    readiness: Status
    acceptance: Status
    adequacy: Literal["not_assessed"] = "not_assessed"
    basis: Literal["captured_source_heads"] = "captured_source_heads"
    requirements: tuple[ReviewRequirementResult, ...]
    sources: tuple[ReviewSourceReceipt, ...]
    access: AccessLabel


class ReviewVerifyInput(Contract):
    resource_id: Text


class ReviewSourceReadInput(ReviewVerifyInput):
    role: Role


class ReviewSourceRead(Contract):
    resource_id: str
    role: Role
    status: Literal["available", "unknown"]
    source: ReviewSourceReceipt | None = None
    fact_json: str | None = None


class ReviewVerifier:
    def __init__(self, evidence: EvidenceLedger, cases: Mapping[str, ReviewCaseSources]):
        self.evidence = evidence
        self.cases = dict(cases)
        if any(key != case.case_id for key, case in self.cases.items()):
            raise ValueError("Installed review case keys must equal their exact case IDs")

    @staticmethod
    def _bindings(case: ReviewCaseSources) -> tuple[tuple[Role, ReviewEvidenceSource], ...]:
        sources: tuple[tuple[Role, ReviewEvidenceSource], ...] = (
            ("finding", case.finding),
            ("test", case.test),
            ("packet", case.packet),
        )
        return (*sources, ("review", case.review)) if case.review is not None else sources

    def authorize_receipt(
        self, principal: PrincipalContext, case_id: str, receipt: ReviewSourceReceipt
    ) -> bool:
        """Reauthorize original custody; a newer head does not erase historical access."""
        case = self.cases.get(case_id)
        if case is None:
            return False
        source = dict(self._bindings(case)).get(receipt.role)
        if source is None or (
            source.source_instance_id != receipt.source_instance_id
            or source.source_item_key != receipt.source_item_key
        ):
            return False
        evidence = self.evidence.get(principal.tenant_id, receipt.evidence_id, principal)
        return evidence is not None and (
            evidence.stable_payload_digest == receipt.payload_digest
            and evidence.candidate.source_instance_id == receipt.source_instance_id
            and evidence.candidate.source_item_key == receipt.source_item_key
            and evidence.candidate.author_locator == receipt.author_locator
            and evidence.recorded_at == receipt.recorded_at
            and evidence.candidate.access == receipt.access
        )

    def receipt_is_current(
        self, principal: PrincipalContext, case_id: str, receipt: ReviewSourceReceipt
    ) -> bool:
        if not self.authorize_receipt(principal, case_id, receipt):
            return False
        head = self.evidence.head(
            principal.tenant_id, receipt.source_instance_id, receipt.source_item_key
        )
        return head is not None and head.evidence_id == receipt.evidence_id

    def _read(self, principal: PrincipalContext, source: ReviewEvidenceSource) -> Evidence | None:
        head = self.evidence.head(
            principal.tenant_id, source.source_instance_id, source.source_item_key
        )
        if head is None:
            return None
        value = self.evidence.get(principal.tenant_id, head.evidence_id, principal)
        if value is not None and (
            value.candidate.source_instance_id != source.source_instance_id
            or value.candidate.source_item_key != source.source_item_key
        ):
            raise ValueError("Native Evidence did not match its installed source location")
        return value

    @staticmethod
    def _aggregate(requirements: tuple[ReviewRequirementResult, ...]) -> Status:
        if any(item.status == "unsatisfied" for item in requirements):
            return "unsatisfied"
        return (
            "satisfied" if all(item.status == "satisfied" for item in requirements) else "unknown"
        )

    def verify(self, principal: PrincipalContext, case_id: str) -> ReviewVerificationResult:
        case = self.cases.get(case_id)
        if case is None:
            raise ToolRejected("review_case_not_installed", "Choose an installed review case ID.")
        bindings = self._bindings(case)
        observed = {role: self._read(principal, source) for role, source in bindings}
        expected_types: dict[Role, type[Contract]] = {
            "finding": ReviewFindingFact,
            "test": ReviewTestFact,
            "packet": ReviewPacketFact,
            "review": ReviewDispositionFact,
        }
        facts: dict[Role, Contract] = {}
        for role, source in bindings:
            evidence = observed[role]
            if evidence is None:
                continue
            try:
                decoded = source.decode(evidence)
                if type(decoded) is not expected_types[role]:
                    raise ValueError("Installed decoder returned the wrong fact type")
                facts[role] = expected_types[role].model_validate_json(decoded.model_dump_json())
            except (ValueError, TypeError):
                continue  # Malformed source shape cannot establish an outcome.
        finding = cast(ReviewFindingFact | None, facts.get("finding"))
        execution = cast(ReviewTestFact | None, facts.get("test"))
        packet = cast(ReviewPacketFact | None, facts.get("packet"))
        review = cast(ReviewDispositionFact | None, facts.get("review"))

        def check(key: str, passed: bool | None, reason: str) -> ReviewRequirementResult:
            return ReviewRequirementResult.model_validate(
                {
                    "key": key,
                    "status": "unknown"
                    if passed is None
                    else "satisfied"
                    if passed
                    else "unsatisfied",
                    "reason": reason,
                }
            )

        identity = check(
            "finding_identity",
            None
            if finding is None
            else finding.finding_id == case.finding_id and finding.repository == case.repository,
            "Current finding must match the installed finding and repository.",
        )
        execution_check = check(
            "current_execution",
            None
            if finding is None or execution is None
            else identity.status == "satisfied"
            and execution.finding_id == case.finding_id
            and execution.repository == case.repository
            and execution.executed_revision == finding.fix_revision
            and execution.result == "passed"
            and set(finding.required_checks) <= set(execution.passed_checks),
            "An actual passed execution must cover the current fix and required checks.",
        )
        expected_ids = {
            ev.evidence_id
            for ev in (observed.get("finding"), observed.get("test"))
            if ev is not None
        }
        packet_check = check(
            "current_packet",
            None
            if finding is None or packet is None or len(expected_ids) != 2
            else identity.status == "satisfied"
            and packet.finding_id == case.finding_id
            and packet.repository == case.repository
            and packet.fix_revision == finding.fix_revision
            and packet.checklist_id == finding.checklist_id
            and set(finding.required_checks) <= set(packet.covered_checks)
            and set(packet.evidence_ids) == expected_ids,
            "Packet must use the current checklist and exact current finding/execution Evidence.",
        )
        readiness_checks = (identity, execution_check, packet_check)
        readiness = self._aggregate(readiness_checks)
        review_ev, packet_ev = observed.get("review"), observed.get("packet")
        acceptance_check = check(
            "reviewer_acceptance",
            None
            if finding is None
            or review is None
            or review_ev is None
            or packet_ev is None
            or readiness == "unknown"
            else readiness == "satisfied"
            and review.finding_id == case.finding_id
            and review.repository == case.repository
            and review.reviewed_revision == finding.fix_revision
            and review.packet_evidence_id == packet_ev.evidence_id
            and review.disposition == "accepted"
            and review_ev.candidate.author_locator == case.reviewer_author_locator,
            "Acceptance requires the installed reviewer author, current revision and exact packet.",
        )
        receipts = tuple(
            ReviewSourceReceipt(
                role=role,
                evidence_id=ev.evidence_id,
                payload_digest=ev.stable_payload_digest,
                source_instance_id=ev.candidate.source_instance_id,
                source_item_key=ev.candidate.source_item_key,
                author_locator=ev.candidate.author_locator,
                recorded_at=ev.recorded_at,
                access=ev.candidate.access,
            )
            for role, _ in bindings
            if (ev := observed[role]) is not None
        )
        # Re-read native authorization and each current head after decoding/verification.
        # Source change or withdrawal invalidates this attempt, including its receipts.
        for role, source in bindings:
            if self._read(principal, source) != observed[role]:
                return ReviewVerificationResult(
                    resource_id=case_id,
                    finding_id=case.finding_id,
                    repository=case.repository,
                    readiness="unknown",
                    acceptance="unknown",
                    sources=(),
                    requirements=tuple(
                        check(key, None, "Source changed or access was withdrawn; retry.")
                        for key in (
                            "finding_identity",
                            "current_execution",
                            "current_packet",
                            "reviewer_acceptance",
                        )
                    ),
                    access=AccessLabel(tenant_id=principal.tenant_id),
                )
        access = AccessLabel(
            tenant_id=principal.tenant_id,
            required_compartments=frozenset().union(
                *(receipt.access.required_compartments for receipt in receipts)
            ),
        )
        return ReviewVerificationResult(
            resource_id=case_id,
            finding_id=case.finding_id,
            repository=case.repository,
            fix_revision=finding.fix_revision
            if finding and identity.status == "satisfied"
            else None,
            executed_revision=execution.executed_revision if execution else None,
            test_artifact_id=execution.execution_id if execution else None,
            accepted_revision=review.reviewed_revision
            if review and acceptance_check.status == "satisfied"
            else None,
            acceptance_source_id=str(review_ev.evidence_id)
            if review_ev and acceptance_check.status == "satisfied"
            else None,
            readiness=readiness,
            acceptance=acceptance_check.status,
            requirements=(*readiness_checks, acceptance_check),
            sources=receipts,
            access=access,
        )

    def binding(self, connection_id: str, labels: Mapping[str, AccessLabel]) -> ToolBinding:
        installed = dict(labels)

        def resolve(context: ToolContext, value: Contract) -> tuple[ToolResource, ...]:
            resource = cast(ReviewVerifyInput, value).resource_id
            if resource not in installed or resource not in self.cases:
                raise ToolRejected(
                    "review_case_not_installed", "Choose an installed review case ID."
                )
            return (
                ToolResource(
                    connection_id=connection_id,
                    resource_id=resource,
                    role="input",
                    label=installed[resource],
                ),
            )

        def invoke(context: ToolContext, value: Contract) -> ReviewVerificationResult:
            result = self.verify(context.principal, cast(ReviewVerifyInput, value).resource_id)
            label = installed[result.resource_id]
            if result.access.tenant_id != label.tenant_id or not (
                result.access.required_compartments <= label.required_compartments
            ):
                raise ToolRejected(
                    "review_source_scope_changed",
                    "Install a case scope covering its current sources.",
                )
            return result

        def authorized(context: ToolContext, value: Contract, output: Contract) -> bool:
            args, result = cast(ReviewVerifyInput, value), cast(ReviewVerificationResult, output)
            return result.resource_id == args.resource_id and all(
                self.authorize_receipt(context.principal, args.resource_id, receipt)
                for receipt in result.sources
            )

        def current(context: ToolContext, value: Contract, output: Contract) -> bool:
            args, result = cast(ReviewVerifyInput, value), cast(ReviewVerificationResult, output)
            return all(
                self.receipt_is_current(context.principal, args.resource_id, receipt)
                for receipt in result.sources
            )

        return ToolBinding(
            ToolRef(tool_id="alpen.review.verify", version=1),
            "Verify current captured finding, execution, packet and actual reviewer evidence",
            "read",
            connection_id,
            ReviewVerifyInput,
            ReviewVerificationResult,
            resolve,
            invoke,
            authorize_output=authorized,
            output_is_current=current,
        )

    def source_binding(self, connection_id: str, labels: Mapping[str, AccessLabel]) -> ToolBinding:
        """Read one current typed fact within an installed case; no caller-authored source ID."""
        installed = dict(labels)

        def resolve(context: ToolContext, value: Contract) -> tuple[ToolResource, ...]:
            resource = cast(ReviewSourceReadInput, value).resource_id
            if resource not in installed or resource not in self.cases:
                raise ToolRejected("review_case_not_installed", "Choose an installed review case.")
            return (
                ToolResource(
                    connection_id=connection_id,
                    resource_id=resource,
                    role="input",
                    label=installed[resource],
                ),
            )

        def invoke(context: ToolContext, value: Contract) -> ReviewSourceRead:
            args = cast(ReviewSourceReadInput, value)
            source = dict(self._bindings(self.cases[args.resource_id])).get(args.role)
            unknown = ReviewSourceRead(
                resource_id=args.resource_id, role=args.role, status="unknown"
            )
            if source is None:
                return unknown
            evidence = self._read(context.principal, source)
            if evidence is None:
                return unknown
            label = installed[args.resource_id]
            if evidence.candidate.access.tenant_id != label.tenant_id or not (
                evidence.candidate.access.required_compartments <= label.required_compartments
            ):
                raise ToolRejected(
                    "review_source_scope_changed", "Install a case scope covering its sources."
                )
            shapes: dict[Role, type[Contract]] = {
                "finding": ReviewFindingFact,
                "test": ReviewTestFact,
                "packet": ReviewPacketFact,
                "review": ReviewDispositionFact,
            }
            try:
                decoded = source.decode(evidence)
                if type(decoded) is not shapes[args.role]:
                    return unknown
                fact = shapes[args.role].model_validate_json(decoded.model_dump_json())
            except (ValueError, TypeError):
                return unknown
            if len(fact.model_dump_json().encode()) > 64_000:
                raise ToolRejected("source_too_large", "Use a bounded normalized review fact.")
            if self._read(context.principal, source) != evidence:
                return unknown
            return ReviewSourceRead(
                resource_id=args.resource_id,
                role=args.role,
                status="available",
                source=ReviewSourceReceipt(
                    role=args.role,
                    evidence_id=evidence.evidence_id,
                    payload_digest=evidence.stable_payload_digest,
                    source_instance_id=evidence.candidate.source_instance_id,
                    source_item_key=evidence.candidate.source_item_key,
                    author_locator=evidence.candidate.author_locator,
                    recorded_at=evidence.recorded_at,
                    access=evidence.candidate.access,
                ),
                fact_json=fact.model_dump_json(),
            )

        def authorized(context: ToolContext, value: Contract, output: Contract) -> bool:
            args, result = cast(ReviewSourceReadInput, value), cast(ReviewSourceRead, output)
            if result.resource_id != args.resource_id or result.role != args.role:
                return False
            if result.status == "unknown":
                return result.source is None and result.fact_json is None
            return (
                result.source is not None
                and result.source.role == args.role
                and result.fact_json is not None
                and self.authorize_receipt(context.principal, args.resource_id, result.source)
            )

        def current(context: ToolContext, value: Contract, output: Contract) -> bool:
            args, result = cast(ReviewSourceReadInput, value), cast(ReviewSourceRead, output)
            return result.source is None or self.receipt_is_current(
                context.principal, args.resource_id, result.source
            )

        return ToolBinding(
            ToolRef(tool_id="alpen.review.source.read", version=1),
            "Read one current source-backed finding, test, packet or reviewer fact",
            "read",
            connection_id,
            ReviewSourceReadInput,
            ReviewSourceRead,
            resolve,
            invoke,
            authorize_output=authorized,
            output_is_current=current,
        )
