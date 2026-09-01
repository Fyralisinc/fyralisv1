import copy
import hashlib
import json
from dataclasses import dataclass, replace
from datetime import datetime

from fyralis.foundation import (
    AccessLabel,
    AdmissionAccess,
    ContractConflict,
    EvidenceId,
    ObjectId,
    PropositionId,
    TenantId,
)
from fyralis.memory import (
    MemoryEdit,
    MemoryEditBatch,
    Remember,
    Replace,
    Retire,
    Support,
)


@dataclass(frozen=True)
class ReferenceEvidence:
    evidence_id: EvidenceId
    access: AccessLabel


@dataclass(frozen=True)
class ReferenceProposition:
    proposition_id: PropositionId
    tenant_id: TenantId
    meaning: str
    object_ids: frozenset[ObjectId]
    access: AccessLabel
    basis_evidence_ids: frozenset[EvidenceId]
    corroborating_evidence_ids: frozenset[EvidenceId]
    version: int
    created_at: datetime
    retired_at: datetime | None = None
    retirement_reason: str | None = None
    retirement_evidence_ids: frozenset[EvidenceId] = frozenset()
    superseded_by: PropositionId | None = None

    @property
    def is_current(self) -> bool:
        return self.retired_at is None and self.superseded_by is None


@dataclass(frozen=True)
class ReferenceAdmission:
    """Canonical resources authorized for one trusted bound apply."""

    evidence: dict[EvidenceId, ReferenceEvidence]
    objects: frozenset[ObjectId]


@dataclass(frozen=True)
class ReferenceCommit:
    command_id: str
    batch_digest: str
    created: tuple[PropositionId, ...]
    affected: tuple[PropositionId, ...]


class ReferenceMemory:
    """Small, deliberately independent state machine used as the Phase 0 oracle."""

    def __init__(self) -> None:
        self._propositions: dict[PropositionId, ReferenceProposition] = {}
        self._receipts: dict[str, ReferenceCommit] = {}

    @property
    def propositions(self) -> tuple[ReferenceProposition, ...]:
        return tuple(sorted(self._propositions.values(), key=lambda item: str(item.proposition_id)))

    def current(self, tenant_id: TenantId) -> tuple[ReferenceProposition, ...]:
        return tuple(
            item for item in self.propositions if item.tenant_id == tenant_id and item.is_current
        )

    def get(self, proposition_id: PropositionId) -> ReferenceProposition:
        try:
            return self._propositions[proposition_id]
        except KeyError as error:
            raise ContractConflict(f"unknown Proposition {proposition_id}") from error

    def seed(self, proposition: ReferenceProposition) -> None:
        if proposition.proposition_id in self._propositions:
            raise ContractConflict("seed Proposition already exists")
        self._propositions[proposition.proposition_id] = proposition

    def apply(
        self,
        *,
        tenant_id: TenantId,
        command_id: str,
        at: datetime,
        batch: MemoryEditBatch,
        admission: ReferenceAdmission,
    ) -> ReferenceCommit:
        digest = batch.digest()
        receipt = self._receipts.get(command_id)
        if receipt is not None:
            if receipt.batch_digest != digest:
                raise ContractConflict("command replay changed its action batch")
            return receipt

        staged = copy.deepcopy(self._propositions)
        created: list[PropositionId] = []
        affected: list[PropositionId] = []
        for edit in batch.canonical_edits():
            new_ids, touched = self._apply_one(staged, tenant_id, command_id, at, edit, admission)
            created.extend(new_ids)
            affected.extend(touched)

        receipt = ReferenceCommit(
            command_id=command_id,
            batch_digest=digest,
            created=tuple(sorted(created, key=str)),
            affected=tuple(sorted(set(affected), key=str)),
        )
        self._propositions = staged
        self._receipts[command_id] = receipt
        return receipt

    def _apply_one(
        self,
        state: dict[PropositionId, ReferenceProposition],
        tenant_id: TenantId,
        command_id: str,
        at: datetime,
        edit: MemoryEdit,
        admission: ReferenceAdmission,
    ) -> tuple[list[PropositionId], list[PropositionId]]:
        if isinstance(edit, Remember):
            evidence = _evidence(edit.basis_evidence_ids, tenant_id, admission)
            objects = _objects(edit.object_ids, admission)
            access = AdmissionAccess(labels=tuple(item.access for item in evidence)).derived_label()
            _reject_exact_duplicate(state, tenant_id, edit.meaning, objects, access)
            proposition_id = _new_id(command_id, edit)
            if proposition_id in state:
                raise ContractConflict("deterministic Proposition id collision")
            state[proposition_id] = ReferenceProposition(
                proposition_id=proposition_id,
                tenant_id=tenant_id,
                meaning=edit.meaning,
                object_ids=objects,
                access=access,
                basis_evidence_ids=frozenset(item.evidence_id for item in evidence),
                corroborating_evidence_ids=frozenset(),
                version=1,
                created_at=at,
            )
            return [proposition_id], [proposition_id]

        target_id = edit.target
        target = _current_target(state, target_id, tenant_id, edit.expected_target_version)
        if isinstance(edit, Support):
            evidence = _evidence(edit.corroborating_evidence_ids, tenant_id, admission)
            corroboration = target.corroborating_evidence_ids | frozenset(
                item.evidence_id for item in evidence
            )
            state[target_id] = replace(
                target, corroborating_evidence_ids=corroboration, version=target.version + 1
            )
            return [], [target_id]

        if isinstance(edit, Retire):
            evidence = _evidence(edit.reason_evidence_ids, tenant_id, admission)
            state[target_id] = replace(
                target,
                retired_at=at,
                retirement_reason=edit.reason,
                retirement_evidence_ids=frozenset(item.evidence_id for item in evidence),
                version=target.version + 1,
            )
            return [], [target_id]

        if isinstance(edit, Replace):
            evidence = _evidence(edit.basis_evidence_ids, tenant_id, admission)
            objects = _objects(edit.object_ids, admission)
            access = AdmissionAccess(labels=tuple(item.access for item in evidence)).derived_label()
            _reject_exact_duplicate(
                state,
                tenant_id,
                edit.meaning,
                objects,
                access,
                exclude=target_id,
            )
            proposition_id = _new_id(command_id, edit)
            if proposition_id in state:
                raise ContractConflict("deterministic Proposition id collision")
            state[proposition_id] = ReferenceProposition(
                proposition_id=proposition_id,
                tenant_id=tenant_id,
                meaning=edit.meaning,
                object_ids=objects,
                access=access,
                basis_evidence_ids=frozenset(item.evidence_id for item in evidence),
                corroborating_evidence_ids=frozenset(),
                version=1,
                created_at=at,
            )
            state[target_id] = replace(
                target, superseded_by=proposition_id, version=target.version + 1
            )
            return [proposition_id], [target_id, proposition_id]

        raise TypeError(f"unsupported edit {type(edit)!r}")


def _new_id(command_id: str, edit: MemoryEdit) -> PropositionId:
    value = edit.model_dump(mode="json")
    for field in (
        "object_ids",
        "basis_evidence_ids",
        "corroborating_evidence_ids",
        "reason_evidence_ids",
    ):
        if field in value:
            value[field] = sorted(value[field])
    canonical = json.dumps(value, sort_keys=True, separators=(",", ":"))
    payload = f"{command_id}:{canonical}".encode()
    return PropositionId(f"p_{hashlib.sha256(payload).hexdigest()[:24]}")


def _evidence(
    evidence_ids: tuple[EvidenceId, ...], tenant_id: TenantId, admission: ReferenceAdmission
) -> tuple[ReferenceEvidence, ...]:
    result: list[ReferenceEvidence] = []
    for evidence_id in evidence_ids:
        try:
            item = admission.evidence[evidence_id]
        except KeyError as error:
            raise ContractConflict(f"Evidence {evidence_id} was not admitted") from error
        if item.access.tenant_id != tenant_id:
            raise ContractConflict("Evidence cannot cross tenant boundary")
        result.append(item)
    return tuple(result)


def _objects(
    object_ids: tuple[ObjectId, ...], admission: ReferenceAdmission
) -> frozenset[ObjectId]:
    result = frozenset(object_ids)
    missing = result - admission.objects
    if missing:
        missing_id = min(missing, key=str)
        raise ContractConflict(f"Object {missing_id} was not admitted")
    return result


def _current_target(
    state: dict[PropositionId, ReferenceProposition],
    target_id: PropositionId,
    tenant_id: TenantId,
    expected_version: int,
) -> ReferenceProposition:
    try:
        target = state[target_id]
    except KeyError as error:
        raise ContractConflict(f"unknown target {target_id}") from error
    if target.tenant_id != tenant_id:
        raise ContractConflict("target cannot cross tenant boundary")
    if not target.is_current:
        raise ContractConflict("target is not current")
    if target.version != expected_version:
        raise ContractConflict("target version is stale")
    return target


def _reject_exact_duplicate(
    state: dict[PropositionId, ReferenceProposition],
    tenant_id: TenantId,
    meaning: str,
    objects: frozenset[ObjectId],
    access: AccessLabel,
    *,
    exclude: PropositionId | None = None,
) -> None:
    normalized = " ".join(meaning.casefold().split())
    for item in state.values():
        if (
            item.tenant_id == tenant_id
            and item.proposition_id != exclude
            and item.is_current
            and " ".join(item.meaning.casefold().split()) == normalized
            and item.object_ids == objects
            and item.access == access
        ):
            raise ContractConflict("exact current Proposition already exists")
