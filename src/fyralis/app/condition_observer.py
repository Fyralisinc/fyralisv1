"""Installed native Evidence/checker adapters for neutral maintained conditions."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from fyralis.evidence import Evidence, EvidenceLedger
from fyralis.execution import (
    ConditionObservation,
    ConditionSourceReceipt,
    ConditionStatus,
    WorkInput,
    condition_input_key,
    condition_source_digest,
)
from fyralis.foundation import AccessLabel, PrincipalContext, SourceInstanceId
from fyralis.tools import ToolRef


@dataclass(frozen=True)
class ConditionSource:
    source_instance_id: SourceInstanceId
    source_item_key: str


@dataclass(frozen=True)
class ConditionReading:
    status: ConditionStatus
    reason_code: str
    complete: bool = True


@dataclass(frozen=True)
class ConditionProbe:
    """The installed verifier's native implementation; never a model-supplied callback."""

    subject_id: str
    check_key: str
    checker: ToolRef
    sources: tuple[ConditionSource, ...]
    evaluate: Callable[[tuple[Evidence, ...]], ConditionReading]

    def __post_init__(self) -> None:
        if not 1 <= len(self.sources) <= 32 or len(set(self.sources)) != len(self.sources):
            raise ValueError("A condition probe requires unique bounded installed source locations")


class ConditionEvidenceObserver:
    def __init__(
        self,
        evidence: EvidenceLedger,
        *,
        source_current: Callable[[PrincipalContext, Evidence], bool] | None = None,
        probes: tuple[ConditionProbe, ...] = (),
    ) -> None:
        self.evidence = evidence
        # Mutable local artifact adapters may add a physical-file check; no recapture here.
        self.source_current = source_current or (lambda p, e: True)
        self.probes = {self._probe_key(probe): probe for probe in probes}

    @staticmethod
    def _probe_key(probe: ConditionProbe | ConditionObservation) -> tuple[str, str, str, int]:
        return (probe.subject_id, probe.check_key, probe.checker.tool_id, probe.checker.version)

    @staticmethod
    def receipt(item: Evidence) -> ConditionSourceReceipt:
        candidate = item.candidate
        return ConditionSourceReceipt(
            evidence_id=item.evidence_id,
            payload_digest=item.stable_payload_digest,
            source_instance_id=candidate.source_instance_id,
            source_item_key=candidate.source_item_key,
            revision_key=candidate.revision_key,
            author_locator=candidate.author_locator,
            recorded_at=item.recorded_at,
            access=candidate.access,
        )

    def authorize_receipt(
        self, principal: PrincipalContext, receipt: ConditionSourceReceipt
    ) -> bool:
        item = self.evidence.get(principal.tenant_id, receipt.evidence_id, principal)
        return item is not None and self.receipt(item) == receipt

    def receipt_is_current(
        self, principal: PrincipalContext, receipt: ConditionSourceReceipt
    ) -> bool:
        if not self.authorize_receipt(principal, receipt):
            return False
        head = self.evidence.head(
            principal.tenant_id, receipt.source_instance_id, receipt.source_item_key
        )
        item = self.evidence.get(principal.tenant_id, receipt.evidence_id, principal)
        return (
            head is not None
            and head.evidence_id == receipt.evidence_id
            and item is not None
            and self.source_current(principal, item)
        )

    def read(
        self,
        principal: PrincipalContext,
        probe: ConditionProbe,
        previous: ConditionObservation | None = None,
    ) -> ConditionObservation:
        installed = self.probes.setdefault(self._probe_key(probe), probe)
        if installed != probe:
            raise ValueError("A condition checker installation cannot silently change")
        items: list[Evidence] = []
        for location in probe.sources:
            head = self.evidence.head(
                principal.tenant_id, location.source_instance_id, location.source_item_key
            )
            item = (
                self.evidence.get(principal.tenant_id, head.evidence_id, principal)
                if head
                else None
            )
            if item is None or not self.source_current(principal, item):
                items = []
                break
            items.append(item)
        receipts = tuple(self.receipt(item) for item in items)
        reading = ConditionReading("unknown", "source_unavailable", False)
        if len(items) == len(probe.sources):
            try:
                reading = probe.evaluate(tuple(items))
                if (
                    not isinstance(reading, ConditionReading)
                    or reading.status not in {"satisfied", "unsatisfied", "unknown"}
                    or type(reading.complete) is not bool
                ):
                    raise ValueError("Installed checker returned an invalid condition reading")
            except (ValueError, TypeError):
                reading = ConditionReading("unknown", "source_malformed", False)
        if any(not self.receipt_is_current(principal, receipt) for receipt in receipts):
            receipts = ()
            items = []
            reading = ConditionReading("unknown", "source_changed_during_check", False)
        labels = frozenset(c for receipt in receipts for c in receipt.access.required_compartments)
        # Missing evidence must not be refreshed to now or expose a prior source's metadata.
        observed_at = (
            min(
                item.candidate.source_updated_at
                or item.candidate.source_created_at
                or item.recorded_at
                for item in items
            )
            if items
            else previous.observed_at
            if previous is not None
            else datetime.min.replace(tzinfo=UTC)
        )
        result = ConditionObservation(
            subject_id=probe.subject_id,
            check_key=probe.check_key,
            checker=probe.checker,
            cursor=previous.cursor + 1 if previous else 1,
            observed_at=observed_at,
            complete=reading.complete,
            status=reading.status,
            reason_code=reading.reason_code,
            sources=receipts,
            source_vector_digest=condition_source_digest(receipts),
            access=AccessLabel(tenant_id=principal.tenant_id, required_compartments=labels),
        )
        if (
            previous is not None
            and result.model_copy(update={"cursor": previous.cursor}) == previous
        ):
            return previous
        return result

    def authorize_observation(
        self, principal: PrincipalContext, observation: ConditionObservation
    ) -> bool:
        probe = self.probes.get(self._probe_key(observation))
        if probe is None or probe.checker != observation.checker:
            return False
        if not observation.sources:
            # A failed capture makes no affirmative business assertion. Never require an
            # unavailable private source merely to report the absence of current proof.
            return (
                observation.status == "unknown"
                and not observation.complete
                and observation.reason_code in {"source_unavailable", "source_changed_during_check"}
            )
        if not self._authorize_custody(principal, observation):
            return False
        by_location = {(r.source_instance_id, r.source_item_key): r for r in observation.sources}
        items = tuple(
            self.evidence.get(
                principal.tenant_id,
                by_location[(s.source_instance_id, s.source_item_key)].evidence_id,
                principal,
            )
            for s in probe.sources
        )
        try:
            from typing import cast

            reading = probe.evaluate(cast(tuple[Evidence, ...], items))
            return (
                reading.status == observation.status
                and reading.complete == observation.complete
                and reading.reason_code == observation.reason_code
            )
        except (ValueError, TypeError, AttributeError):
            return observation.status == "unknown" and observation.reason_code == "source_malformed"

    def _authorize_custody(
        self, principal: PrincipalContext, observation: ConditionObservation
    ) -> bool:
        """Authorize frozen evidence without requiring a historical verdict to stay current."""
        probe = self.probes.get(self._probe_key(observation))
        if probe is None or not observation.sources:
            return False
        if {(r.source_instance_id, r.source_item_key) for r in observation.sources} != {
            (s.source_instance_id, s.source_item_key) for s in probe.sources
        } or not all(self.authorize_receipt(principal, r) for r in observation.sources):
            return False
        by_location = {(r.source_instance_id, r.source_item_key): r for r in observation.sources}
        items = tuple(
            self.evidence.get(
                principal.tenant_id,
                by_location[(s.source_instance_id, s.source_item_key)].evidence_id,
                principal,
            )
            for s in probe.sources
        )
        if any(item is None for item in items):
            return False
        labels = frozenset(
            label
            for receipt in observation.sources
            for label in receipt.access.required_compartments
        )
        return (
            observation.source_vector_digest == condition_source_digest(observation.sources)
            and observation.access
            == AccessLabel(tenant_id=principal.tenant_id, required_compartments=labels)
            and observation.observed_at
            == min(
                item.candidate.source_updated_at
                or item.candidate.source_created_at
                or item.recorded_at
                for item in items
                if item is not None
            )
        )

    def work_input(self, observation: ConditionObservation) -> WorkInput | None:
        if not observation.sources:
            return None
        return WorkInput(
            key=condition_input_key(observation.subject_id, observation.check_key),
            kind="evidence",
            reference=str(observation.sources[0].evidence_id),
            version=observation.source_vector_digest,
            content_json=observation.model_dump_json(),
            access=observation.access,
        )

    def authorize_input(self, principal: PrincipalContext, item: WorkInput) -> bool:
        if item.kind != "evidence" or not item.key.startswith(
            ("observation:", "history:observation:")
        ):
            return False
        try:
            observation = ConditionObservation.model_validate_json(item.content_json)
            return (
                bool(observation.sources)
                and item.reference == str(observation.sources[0].evidence_id)
                and item.version == observation.source_vector_digest
                and item.access == observation.access
                and self._authorize_custody(principal, observation)
            )
        except ValueError:
            return False

    def input_is_current(self, principal: PrincipalContext, item: WorkInput) -> bool:
        if not self.authorize_input(principal, item):
            return False
        if item.key.startswith("history:observation:"):
            return True
        observation = ConditionObservation.model_validate_json(item.content_json)
        return (
            item.key == condition_input_key(observation.subject_id, observation.check_key)
            and self.authorize_observation(principal, observation)
            and all(self.receipt_is_current(principal, receipt) for receipt in observation.sources)
        )
