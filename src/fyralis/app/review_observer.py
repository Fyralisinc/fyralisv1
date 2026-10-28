"""Explicit current-source observation; no remote calls or scheduler construction."""

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass

from fyralis.evidence import Evidence, EvidenceLedger
from fyralis.execution import ReviewObservation, WorkFrame, WorkInput, WorkService
from fyralis.execution.outcomes import MaintainedOutcome, OutcomeAssessment
from fyralis.foundation import AccessLabel, EvidenceId, PrincipalContext, SourceInstanceId


@dataclass(frozen=True)
class ReviewSource:
    finding_id: str
    source_instance_id: SourceInstanceId
    source_item_key: str
    # Host-installed projection from the actual provider/normalized document shape.
    decode: Callable[[Evidence], ReviewObservation]


class ReviewEvidenceObserver:
    def __init__(self, evidence: EvidenceLedger, work: WorkService):
        self.evidence, self.work = evidence, work

    def authorize_input(self, principal: PrincipalContext, item: WorkInput) -> bool:
        if item.kind != "evidence" or not item.key.startswith(
            ("observation:", "history:observation:")
        ):
            return False
        evidence = self.evidence.get(principal.tenant_id, EvidenceId(item.reference), principal)
        return (
            evidence is not None
            and item.version == evidence.stable_payload_digest
            and (
                item.content_json == self._content(evidence)
                and item.access == evidence.candidate.access
            )
        )

    def input_is_current(self, principal: PrincipalContext, item: WorkInput) -> bool:
        if not self.authorize_input(principal, item):
            return False
        if item.key.startswith("history:observation:"):
            return True  # Read custody only; historical input never asserts current readiness.
        payload = json.loads(item.content_json)
        head = self.evidence.head(
            principal.tenant_id,
            SourceInstanceId(payload["source_instance_id"]),
            payload["source_item_key"],
        )
        return head is not None and head.evidence_id == item.reference

    @staticmethod
    def _content(evidence: Evidence) -> str:
        return json.dumps(
            {
                "evidence_id": str(evidence.evidence_id),
                "source_instance_id": str(evidence.candidate.source_instance_id),
                "source_item_key": evidence.candidate.source_item_key,
                "payload_digest": evidence.stable_payload_digest,
            },
            sort_keys=True,
        )

    def poll(
        self, principal: PrincipalContext, work_id: str, sources: tuple[ReviewSource, ...]
    ) -> WorkFrame:
        frame = self.work.store.read(principal, work_id)
        mandate = frame.request.maintenance
        if not isinstance(mandate, MaintainedOutcome) or frame.status in {
            "completed",
            "cancelled",
            "failed",
            "needs_attention",
        }:
            return self.work.read(principal, work_id)
        now = self.work.runner.clock.now()
        if mandate.ends_at <= now:
            return self.work.read(principal, work_id)
        if len({s.finding_id for s in sources}) != len(sources) or any(
            s.finding_id not in mandate.finding_ids for s in sources
        ):
            raise ValueError("Observe each installed finding at most once within its mandate")
        previous = (
            {o.finding_id: o for o in frame.outcome.observations}
            if isinstance(frame.outcome, OutcomeAssessment)
            else {}
        )
        stored = {i.key: i for i in frame.inputs}
        observations, inputs = [], []
        for source in sources:
            old = previous.get(source.finding_id)
            key = "observation:" + source.finding_id
            head = self.evidence.head(
                principal.tenant_id, source.source_instance_id, source.source_item_key
            )
            evidence = (
                self.evidence.get(principal.tenant_id, head.evidence_id, principal)
                if head
                else None
            )
            if evidence is None:
                if old is not None and not old.complete and key not in stored:
                    continue
                observation = ReviewObservation(
                    finding_id=source.finding_id,
                    cursor=old.cursor + 1 if old else 1,
                    observed_at=now,
                    complete=False,
                    access=AccessLabel(
                        tenant_id=principal.tenant_id, required_compartments=principal.compartments
                    ),
                )
            else:
                item = WorkInput(
                    key=key,
                    kind="evidence",
                    reference=str(evidence.evidence_id),
                    version=evidence.stable_payload_digest,
                    content_json=self._content(evidence),
                    access=evidence.candidate.access,
                )
                if item == stored.get(key):
                    continue
                try:
                    decoded = source.decode(evidence)
                    if decoded.finding_id != source.finding_id:
                        raise ValueError("Source finding identity does not match its installation")
                except ValueError:
                    decoded = ReviewObservation(
                        finding_id=source.finding_id,
                        cursor=1,
                        observed_at=evidence.recorded_at,
                        complete=False,
                    )
                observation = decoded.model_copy(
                    update={
                        "finding_id": source.finding_id,
                        "cursor": old.cursor + 1 if old else 1,
                        "observed_at": evidence.recorded_at,
                        "access": evidence.candidate.access,
                    }
                )
                # Revalidate host output; malformed payloads must not become a ready condition.
                observation = ReviewObservation.model_validate_json(observation.model_dump_json())
                inputs.append(item)
            observations.append(observation)
        if not observations:
            return self.work.read(principal, work_id)
        payload = json.dumps([o.model_dump(mode="json") for o in observations], sort_keys=True)
        command = "source-observation:" + hashlib.sha256(payload.encode()).hexdigest()
        allowed = tuple(observations)
        return self.work.observe(
            principal,
            work_id,
            command_id=command,
            expected_version=frame.version,
            observations=allowed,
            inputs=tuple(inputs),
            authorize_observation=lambda p, o: p == principal and o in allowed,
        )
