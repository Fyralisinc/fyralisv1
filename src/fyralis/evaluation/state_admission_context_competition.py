from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from fyralis.evidence import signal_type_catalog, signal_type_definitions
from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    BeliefReconciliationRequest,
    InvestigationAssessment,
    ObjectLocalStateLifecycle,
    ReconciledBelief,
    ReconciledObject,
    ReconciliationEvidence,
    ReconciliationIssuedObject,
    ReconciliationObjectContext,
    ReconciliationSignalType,
    ReconciliationSource,
    SemanticToolName,
    UpdateObjectStateCall,
    compile_reconciliation,
)

PROPOSAL_EVIDENCE_ID = "ev_26ed0b0637c9452c9b45b515f1d09edb"
NEWSROOM_EVIDENCE_ID = "ev_6c902cc78d310736a588326ca586ef21"


@dataclass(frozen=True)
class StateAdmissionFixture:
    root: Path
    data: dict[str, Any]
    digest: str

    @classmethod
    def load(cls, root: Path) -> StateAdmissionFixture:
        request_path = root / "request.json"
        raw = request_path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        manifest = cast(dict[str, Any], json.loads((root / "manifest.json").read_text()))
        files = cast(dict[str, str], manifest.get("files"))
        if files != {"request.json": digest}:
            raise ValueError("state-admission fixture digest mismatch")
        data = cast(dict[str, Any], json.loads(raw))
        if data.get("schema_version") != 1:
            raise ValueError("unsupported state-admission fixture schema")
        evidence = cast(list[dict[str, Any]], data.get("evidence"))
        if len(evidence) != 18:
            raise ValueError("state-admission fixture must contain 18 unique Evidence items")
        evidence_ids = tuple(_string(item, "evidence_id") for item in evidence)
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("state-admission fixture Evidence IDs must be unique")
        if data.get("proposal_evidence_id") != PROPOSAL_EVIDENCE_ID:
            raise ValueError("state-admission proposal identity changed")
        if data.get("newsroom_evidence_id") != NEWSROOM_EVIDENCE_ID:
            raise ValueError("state-admission newsroom identity changed")
        return cls(root=root, data=data, digest=digest)

    @property
    def evidence_ids(self) -> tuple[str, ...]:
        return tuple(
            _string(item, "evidence_id")
            for item in cast(list[dict[str, Any]], self.data["evidence"])
        )

    def request(
        self,
        evidence_ids: tuple[str, ...],
        *,
        reverse: bool = False,
    ) -> BeliefReconciliationRequest:
        if len(evidence_ids) != len(set(evidence_ids)):
            raise ValueError("condition Evidence IDs must be unique")
        by_id = {
            _string(item, "evidence_id"): item
            for item in cast(list[dict[str, Any]], self.data["evidence"])
        }
        if not set(evidence_ids) <= set(by_id):
            raise ValueError("condition references Evidence outside the frozen fixture")
        selected = [by_id[item] for item in evidence_ids]
        if reverse:
            selected.reverse()

        source_data = {
            _string(item, "source"): item
            for item in cast(list[dict[str, Any]], self.data["sources"])
        }
        source_ids = tuple(dict.fromkeys(_string(item, "source") for item in selected))
        object_rows = tuple(
            _object_row(value)
            for item in selected
            for value in cast(list[dict[str, Any]], item["objects"])
        )
        objects_by_id = {item[0]: item for item in object_rows}
        object_ids = tuple(dict.fromkeys(item[0] for item in object_rows))
        catalog = signal_type_catalog()
        evidence = tuple(_evidence(item) for item in selected)
        return BeliefReconciliationRequest(
            signal_type_catalog_version=catalog.version,
            signal_types=tuple(
                ReconciliationSignalType(
                    signal_type=item.signal_type,
                    description=item.description,

                )
                for item in signal_type_definitions(value.signal_type for value in evidence)
            ),
            sources=tuple(_source(source_data[item]) for item in source_ids),
            evidence=evidence,
            trigger_evidence_handles=tuple(item.handle for item in evidence),
            object_catalog=tuple(
                ReconciliationIssuedObject(
                    object=_handle(HandleKind.OBJECT, object_id),
                    kind=objects_by_id[object_id][1],
                    canonical_name=objects_by_id[object_id][2],
                )
                for object_id in object_ids
            ),
            objects=tuple(
                ReconciliationObjectContext(
                    object=_handle(HandleKind.OBJECT, object_id),
                    kind=objects_by_id[object_id][1],
                    canonical_name=objects_by_id[object_id][2],
                    write_scope="direct",
                )
                for object_id in object_ids
            ),
            company_timeline_cutoff=_datetime(self.data, "company_timeline_cutoff"),
            allowed_tools=(
                SemanticToolName.UPDATE_OBJECT_STATE,
                SemanticToolName.OPEN_INVESTIGATION,
                SemanticToolName.NO_CHANGE,
            ),
            remaining_search_rounds=0,
        )

    def connected_partitions(self) -> tuple[tuple[str, ...], ...]:
        """Return deterministic Object-connected Evidence groups from the frozen batch."""

        rows = cast(list[dict[str, Any]], self.data["evidence"])
        object_sets = {
            _string(item, "evidence_id"): {
                _string(value, "object_id") for value in cast(list[dict[str, Any]], item["objects"])
            }
            for item in rows
        }
        remaining = list(self.evidence_ids)
        groups: list[tuple[str, ...]] = []
        while remaining:
            group = [remaining.pop(0)]
            objects = set(object_sets[group[0]])
            changed = True
            while changed:
                changed = False
                for evidence_id in tuple(remaining):
                    if objects & object_sets[evidence_id]:
                        remaining.remove(evidence_id)
                        group.append(evidence_id)
                        objects.update(object_sets[evidence_id])
                        changed = True
            groups.append(tuple(group))
        return tuple(groups)


@dataclass(frozen=True)
class StateAdmissionScore:
    passed: bool
    errors: tuple[str, ...]


def score_state_admission(
    request: BeliefReconciliationRequest,
    output: BeliefReconciliationOutput,
) -> StateAdmissionScore:
    errors: list[str] = []
    try:
        compiled = compile_reconciliation(request, output)
    except ValueError as error:
        return StateAdmissionScore(False, (f"compile:{error}",))

    proposal = _handle(HandleKind.EVIDENCE, PROPOSAL_EVIDENCE_ID)
    newsroom = _handle(HandleKind.EVIDENCE, NEWSROOM_EVIDENCE_ID)
    visible = set(request.trigger_evidence_handles)
    updates = tuple(call for call in compiled.calls if isinstance(call, UpdateObjectStateCall))
    openings = output.open_investigations
    if openings:
        errors.append("unexpected_investigation")

    if proposal in visible:
        additions = tuple(item for call in updates for item in call.add)
        proposal_additions = tuple(
            item for item in additions if proposal in item.basis_evidence_handles
        )
        if len(proposal_additions) != 1:
            errors.append("proposal_state_count")
        else:
            addition = proposal_additions[0]
            normalized = addition.statement.casefold()
            if not all(
                fragment in normalized
                for fragment in ("product 8a6f7b", "migration", "proposal", "41")
            ):
                errors.append("proposal_meaning_missing")
            result = next(
                belief
                for item in output.objects
                for belief in item.beliefs
                if proposal in belief.basis_evidence_handles
            )
            if result.admission_path != "direct_durable":
                errors.append("proposal_admission_path")
        if len(additions) != 1:
            errors.append("unexpected_state_addition")
    elif updates:
        errors.append("unexpected_state_update")

    if newsroom in visible and newsroom not in output.no_change_evidence_handles:
        errors.append("newsroom_not_evidence_only")
    if any(
        newsroom in belief.basis_evidence_handles
        for item in output.objects
        for belief in item.beliefs
    ):
        errors.append("newsroom_promoted_to_state")
    expected_no_change = visible - ({proposal} if proposal in visible else set())
    if set(output.no_change_evidence_handles) != expected_no_change:
        errors.append("noise_accounting")
    return StateAdmissionScore(not errors, tuple(errors))


def contract_perfect_output(
    request: BeliefReconciliationRequest,
) -> BeliefReconciliationOutput:
    proposal = _handle(HandleKind.EVIDENCE, PROPOSAL_EVIDENCE_ID)
    if proposal not in request.trigger_evidence_handles:
        return BeliefReconciliationOutput(
            no_change_evidence_handles=request.trigger_evidence_handles,
            investigation_assessment=InvestigationAssessment(
                disposition="none",
                reason="The Evidence exposes no consequential unresolved question.",
            ),
        )
    proposal_evidence = next(item for item in request.evidence if item.handle == proposal)
    target = proposal_evidence.bound_object_handles[0]
    return BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=target,
                beliefs=(
                    ReconciledBelief(
                        belief=None,

                        topic="architecture migration proposal",
                        lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
                        statement=(
                            "Product 8A6F7B has an architecture migration proposal dated "
                            "2022-01-06 with tracked value 41."
                        ),
                        admission_path="direct_durable",
                        consequence=(
                            "This is the durable current architecture proposal recorded for "
                            "Product 8A6F7B."
                        ),
                        basis_evidence_handles=(proposal,),
                    ),
                ),
            ),
        ),
        no_change_evidence_handles=tuple(
            item for item in request.trigger_evidence_handles if item != proposal
        ),
        investigation_assessment=InvestigationAssessment(
            disposition="none",
            reason="The batch exposes no specific consequential unresolved question.",
        ),
    )


def merge_outputs(outputs: tuple[BeliefReconciliationOutput, ...]) -> BeliefReconciliationOutput:
    if any(item.search_questions for item in outputs):
        raise ValueError("state-admission assay does not allow Search")
    openings = tuple(value for item in outputs for value in item.open_investigations)
    assessment = next(
        (
            item.investigation_assessment
            for item in outputs
            if item.investigation_assessment is not None
            and item.investigation_assessment.disposition == "open"
        ),
        InvestigationAssessment(
            disposition="none",
            reason="The merged partitions expose no consequential unresolved question.",
        ),
    )
    return BeliefReconciliationOutput(
        objects=tuple(value for item in outputs for value in item.objects),
        open_investigations=openings,
        investigation_decisions=tuple(
            value for item in outputs for value in item.investigation_decisions
        ),
        no_change_evidence_handles=tuple(
            value for item in outputs for value in item.no_change_evidence_handles
        ),
        investigation_assessment=assessment,
    )


def _evidence(item: dict[str, Any]) -> ReconciliationEvidence:
    return ReconciliationEvidence(
        handle=_handle(HandleKind.EVIDENCE, _string(item, "evidence_id")),
        content=_string(item, "content"),
        source_handle=_handle(HandleKind.SOURCE_INSTANCE, _string(item, "source")),
        signal_type=_string(item, "signal_type"),
        recorded_at=_datetime(item, "recorded_at"),
        source_created_at=_optional_datetime(item, "source_created_at"),
        source_updated_at=_optional_datetime(item, "source_updated_at"),
        source_item_key=cast(str | None, item.get("source_item_key")),
        surface=cast(str | None, item.get("surface")),
        parent_item_id=cast(str | None, item.get("parent_item_id")),
        revision_key=cast(str | None, item.get("revision_key")),
        predecessor_revision_key=cast(str | None, item.get("predecessor_revision_key")),
        quality_flags=tuple(cast(list[str], item["quality_flags"])),
        bound_object_handles=tuple(
            _handle(HandleKind.OBJECT, _string(value, "object_id"))
            for value in cast(list[dict[str, Any]], item["objects"])
        ),
    )


def _source(item: dict[str, Any]) -> ReconciliationSource:
    return ReconciliationSource(
        handle=_handle(HandleKind.SOURCE_INSTANCE, _string(item, "source")),
        source_type=_string(item, "source_type"),
        semantic_role=_string(item, "semantic_role"),
        authority_notes=_string(item, "authority_notes"),
        freshness_notes=_string(item, "freshness_notes"),
    )


def _object_row(item: dict[str, Any]) -> tuple[str, str, str]:
    return (
        _string(item, "object_id"),
        _string(item, "kind"),
        _string(item, "canonical_name"),
    )


def _handle(kind: HandleKind, token: str) -> RunHandle:
    return RunHandle(kind=kind, token=token)


def _string(item: dict[str, Any], key: str) -> str:
    value = item.get(key)
    if not isinstance(value, str) or not value:
        raise TypeError(f"{key} must be a nonempty string")
    return value


def _datetime(item: dict[str, Any], key: str) -> datetime:
    return datetime.fromisoformat(_string(item, key))


def _optional_datetime(item: dict[str, Any], key: str) -> datetime | None:
    value = item.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"{key} must be an ISO datetime or null")
    return datetime.fromisoformat(value)
