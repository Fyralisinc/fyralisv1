import hashlib
import json
import os
import tempfile
from collections import deque
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Annotated, Any, Literal

from psycopg import Connection
from pydantic import AwareDatetime, Field, model_validator

from fyralis.connectors import (
    TrialObservationSpool,
    TrialObservationSpoolManifestV1,
    normalize_document,
)
from fyralis.evidence import Evidence, EvidenceLedger
from fyralis.foundation import (
    AccessLabel,
    Clock,
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    SystemClock,
    TenantId,
)
from fyralis.ingestion import (
    NormalizedObservationV1,
    NotionDocumentObservationPayloadV1,
    SlackMessageObservationPayloadV1,
    adapt_trial_notion_document_v1,
    adapt_trial_slack_evidence_v1,
    observation_identity_digest_v1,
    trial_source_descriptor_v1,
)
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    ResolutionKind,
    SourceReferenceInput,
)
from fyralis.workflows import DocumentRouteCoordinator

ConnectionFactory = Callable[[], Connection[Any]]
Sha256Hex = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
TrialSourceTypeV1 = Literal["slack", "notion"]


class TrialSourceImportError(RuntimeError):
    pass


class TrialImportLimitsV1(Contract):
    max_observations: Annotated[int, Field(ge=1, le=10_000_000)] = 2_000_000
    max_evidence: Annotated[int, Field(ge=1, le=20_000_000)] = 5_000_000
    cohort_size: Annotated[int, Field(ge=1, le=10_000)] = 25
    assimilation_batch_size: Annotated[int, Field(ge=1, le=100)] = 10
    import_workers: Annotated[int, Field(ge=1, le=32)] = 1

    @model_validator(mode="after")
    def cohort_fits_evidence_bound(self) -> "TrialImportLimitsV1":
        if self.cohort_size > self.max_evidence:
            raise ValueError("trial cohort cannot exceed the Evidence bound")
        return self


class TrialSpoolInputV1(Contract):
    source_type: TrialSourceTypeV1
    source_instance_id: str
    capture_digest: Sha256Hex
    spool_digest: Sha256Hex
    observation_count: Annotated[int, Field(ge=1)]


class TrialSourceImportSummaryV1(Contract):
    source_type: TrialSourceTypeV1
    source_instance_id: str
    observation_count: Annotated[int, Field(ge=1)]
    evidence_count: Annotated[int, Field(ge=1)]
    evidence_characters: Annotated[int, Field(ge=1)]
    evidence_utf8_bytes: Annotated[int, Field(ge=1)]
    earliest_source_at: AwareDatetime
    latest_source_at: AwareDatetime


class TrialCohortMemberV1(Contract):
    source_type: TrialSourceTypeV1
    evidence_id: EvidenceId
    evidence_sequence: Annotated[int, Field(ge=1)]
    source_updated_at: AwareDatetime | None


class TrialCanonicalImportReceiptV1(Contract):
    schema_version: Literal["trial-canonical-import-v1"] = "trial-canonical-import-v1"
    tenant_id: TenantId
    inputs: tuple[TrialSpoolInputV1, ...]
    observation_count: Annotated[int, Field(ge=1)]
    evidence_count: Annotated[int, Field(ge=1)]
    object_count: Annotated[int, Field(ge=1)]
    binding_count: Annotated[int, Field(ge=1)]
    released_document_routes: Annotated[int, Field(ge=0)]
    pending_routes: Annotated[int, Field(ge=1)]
    planned_batches: Annotated[int, Field(ge=1)]
    assimilation_batch_size: Annotated[int, Field(ge=1, le=100)]
    evidence_characters: Annotated[int, Field(ge=1)]
    evidence_utf8_bytes: Annotated[int, Field(ge=1)]
    trigger_token_upper_bound: Annotated[int, Field(ge=1)]
    source_summaries: tuple[TrialSourceImportSummaryV1, ...]
    cohort: tuple[TrialCohortMemberV1, ...]
    skip_accounting: tuple[str, ...]
    truncation_accounting: tuple[str, ...]
    corpus_digest: Sha256Hex

    @model_validator(mode="after")
    def counts_are_coherent(self) -> "TrialCanonicalImportReceiptV1":
        if self.binding_count != self.evidence_count or self.pending_routes != self.evidence_count:
            raise ValueError("trial import requires one binding and pending route per Evidence")
        if sum(item.observation_count for item in self.source_summaries) != self.observation_count:
            raise ValueError("trial source observation counts do not add up")
        if sum(item.evidence_count for item in self.source_summaries) != self.evidence_count:
            raise ValueError("trial source Evidence counts do not add up")
        if len(self.cohort) > self.evidence_count:
            raise ValueError("trial cohort cannot exceed imported Evidence")
        return self


@dataclass
class _MutableSourceSummary:
    source_type: TrialSourceTypeV1
    source_instance_id: str
    observation_count: int = 0
    evidence_count: int = 0
    evidence_characters: int = 0
    evidence_utf8_bytes: int = 0
    earliest_source_at: datetime | None = None
    latest_source_at: datetime | None = None


@dataclass(frozen=True)
class _ImportTask:
    observation: NormalizedObservationV1
    reference: SourceReferenceInput
    object_id: ObjectId


@dataclass(frozen=True)
class _ImportResult:
    observation: NormalizedObservationV1
    evidence: tuple[Evidence, ...]
    document_route_id: str | None


def _digest(value: object) -> str:
    raw = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return hashlib.sha256(raw).hexdigest()


def _command(kind: str, value: object) -> str:
    return f"source-trial-v1-{kind}-{_digest(value)[:32]}"


def _atomic_receipt(path: Path, receipt: TrialCanonicalImportReceiptV1) -> None:
    raw = (
        json.dumps(
            receipt.model_dump(mode="json"),
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        + "\n"
    ).encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(0o700)
    if path.exists():
        if path.read_bytes() != raw:
            raise TrialSourceImportError("trial import receipt path contains different bytes")
        return
    descriptor, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
        path.chmod(0o600)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


def _source_instant(value: NormalizedObservationV1) -> datetime:
    instant = value.source_updated_at or value.source_created_at
    if instant is None:
        raise TrialSourceImportError("trial observation has no source time")
    return instant


def _bounded_parallel_results(
    tasks: Iterable[_ImportTask],
    worker: Callable[[_ImportTask], _ImportResult],
    workers: int,
) -> Iterator[_ImportResult]:
    if workers == 1:
        for task in tasks:
            yield worker(task)
        return
    iterator = iter(tasks)
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="source-trial-import") as pool:
        pending: deque[Future[_ImportResult]] = deque()
        for _ in range(workers * 2):
            try:
                pending.append(pool.submit(worker, next(iterator)))
            except StopIteration:
                break
        while pending:
            yield pending.popleft().result()
            with suppress(StopIteration):
                pending.append(pool.submit(worker, next(iterator)))


class TrialSourceImporterV1:
    """Local-only canonical import; it never composes a model or Think worker."""

    def __init__(
        self,
        connect: ConnectionFactory,
        *,
        clock: Clock | None = None,
        after_stage: Callable[[str], None] | None = None,
    ) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()
        self._after_stage = after_stage or (lambda _: None)

    def run(
        self,
        spools: tuple[TrialObservationSpool, ...],
        receipt_path: Path,
        *,
        limits: TrialImportLimitsV1 | None = None,
    ) -> TrialCanonicalImportReceiptV1:
        selected = limits or TrialImportLimitsV1()
        ordered, inputs, tenant_id, summaries, expected_evidence = self._preflight(spools, selected)
        evidence = EvidenceLedger(self._connect, clock=self._clock)
        objects = ObjectRegistry(self._connect, evidence, clock=self._clock)
        principal = PrincipalContext(
            tenant_id=tenant_id,
            principal_id=PrincipalId("source-trial-importer"),
            policy_version=1,
        )
        access = AccessLabel(tenant_id=tenant_id)
        containers = self._register_sources_and_containers(
            ordered,
            tenant_id,
            evidence,
            objects,
        )
        corpus = hashlib.sha256()
        evidence_count = 0
        expected_document_routes: set[str] = set()
        cohort_candidates: dict[str, list[TrialCohortMemberV1]] = {}

        tasks = self._import_tasks(ordered, containers)

        def worker(task: _ImportTask) -> _ImportResult:
            return self._import_one(task, access, principal, evidence, objects)

        for imported in _bounded_parallel_results(tasks, worker, selected.import_workers):
            value = imported.observation
            if imported.document_route_id is not None:
                expected_document_routes.add(imported.document_route_id)
            for item in imported.evidence:
                corpus.update(item.stable_payload_digest.encode())
                evidence_count += 1
                candidates = cohort_candidates.setdefault(value.source_type, [])
                if len(candidates) < selected.cohort_size:
                    candidates.append(
                        TrialCohortMemberV1(
                            source_type=value.source_type,
                            evidence_id=item.evidence_id,
                            evidence_sequence=item.evidence_sequence,
                            source_updated_at=item.candidate.source_updated_at,
                        )
                    )
        if evidence_count != expected_evidence:
            raise TrialSourceImportError("canonical Evidence count differs from preflight")
        self._release_document_routes(tenant_id, expected_document_routes, evidence)
        pending_routes, binding_count = self._audit_ready_import(tenant_id, evidence_count)
        cohort = self._cohort(cohort_candidates, selected.cohort_size)
        source_summaries = tuple(self._freeze_summary(item) for item in summaries.values())
        receipt = TrialCanonicalImportReceiptV1(
            tenant_id=tenant_id,
            inputs=inputs,
            observation_count=sum(item.observation_count for item in inputs),
            evidence_count=evidence_count,
            object_count=len(containers),
            binding_count=binding_count,
            released_document_routes=len(expected_document_routes),
            pending_routes=pending_routes,
            planned_batches=(pending_routes + selected.assimilation_batch_size - 1)
            // selected.assimilation_batch_size,
            assimilation_batch_size=selected.assimilation_batch_size,
            evidence_characters=sum(item.evidence_characters for item in source_summaries),
            evidence_utf8_bytes=sum(item.evidence_utf8_bytes for item in source_summaries),
            trigger_token_upper_bound=sum(item.evidence_utf8_bytes for item in source_summaries),
            source_summaries=source_summaries,
            cohort=cohort,
            skip_accounting=tuple(
                sorted(
                    f"{manifest.source_type}:{item}"
                    for _, manifest in ordered
                    for item in manifest.skips
                )
            ),
            truncation_accounting=tuple(
                sorted(
                    f"{manifest.source_type}:{item}"
                    for _, manifest in ordered
                    for item in manifest.truncations
                )
            ),
            corpus_digest=corpus.hexdigest(),
        )
        _atomic_receipt(receipt_path, receipt)
        return receipt

    def _preflight(
        self,
        spools: tuple[TrialObservationSpool, ...],
        limits: TrialImportLimitsV1,
    ) -> tuple[
        tuple[tuple[TrialObservationSpool, TrialObservationSpoolManifestV1], ...],
        tuple[TrialSpoolInputV1, ...],
        TenantId,
        dict[str, _MutableSourceSummary],
        int,
    ]:
        if not spools:
            raise TrialSourceImportError("trial import requires at least one sealed spool")
        ordered = tuple(
            sorted(
                ((spool, spool.verified_manifest()) for spool in spools),
                key=lambda item: (
                    str(item[1].authority.source_instance_id),
                    item[1].capture_digest,
                ),
            )
        )
        if len({item[1].capture_digest for item in ordered}) != len(ordered):
            raise TrialSourceImportError("trial import contains a duplicate capture")
        tenants = {item[1].authority.tenant_id for item in ordered}
        if len(tenants) != 1:
            raise TrialSourceImportError("trial import cannot cross tenants")
        tenant_id = next(iter(tenants))
        observation_count = sum(item[1].record_count for item in ordered)
        if observation_count > limits.max_observations:
            raise TrialSourceImportError("trial observation bound exceeded")
        summaries: dict[str, _MutableSourceSummary] = {}
        evidence_count = 0
        for spool, manifest in ordered:
            if manifest.record_count == 0 or manifest.source_type not in {"slack", "notion"}:
                raise TrialSourceImportError("trial spool is empty or has an unsupported source")
            source_key = str(manifest.authority.source_instance_id)
            summary = _MutableSourceSummary(manifest.source_type, source_key)
            if source_key in summaries:
                raise TrialSourceImportError("trial import repeats a source instance")
            summaries[source_key] = summary
            for value in spool.iter_verified():
                if value.source_type != manifest.source_type:
                    raise TrialSourceImportError("trial observation source does not match spool")
                instant = _source_instant(value)
                summary.observation_count += 1
                summary.earliest_source_at = (
                    instant
                    if summary.earliest_source_at is None
                    else min(summary.earliest_source_at, instant)
                )
                summary.latest_source_at = (
                    instant
                    if summary.latest_source_at is None
                    else max(summary.latest_source_at, instant)
                )
                access = AccessLabel(tenant_id=tenant_id)
                if isinstance(value.payload, SlackMessageObservationPayloadV1):
                    contents: tuple[str, ...] = (
                        adapt_trial_slack_evidence_v1(value, access).content,
                    )
                elif isinstance(value.payload, NotionDocumentObservationPayloadV1):
                    normalized = normalize_document(adapt_trial_notion_document_v1(value, access))
                    contents = tuple(section.content for section in normalized.sections)
                else:
                    raise TrialSourceImportError("unsupported trial observation payload")
                summary.evidence_count += len(contents)
                summary.evidence_characters += sum(len(content) for content in contents)
                summary.evidence_utf8_bytes += sum(len(content.encode()) for content in contents)
                evidence_count += len(contents)
                if evidence_count > limits.max_evidence:
                    raise TrialSourceImportError("trial Evidence bound exceeded")
        inputs = tuple(
            TrialSpoolInputV1(
                source_type=manifest.source_type,
                source_instance_id=str(manifest.authority.source_instance_id),
                capture_digest=manifest.capture_digest,
                spool_digest=manifest.spool_digest,
                observation_count=manifest.record_count,
            )
            for _, manifest in ordered
        )
        return ordered, inputs, tenant_id, summaries, evidence_count

    def _register_sources_and_containers(
        self,
        ordered: tuple[tuple[TrialObservationSpool, TrialObservationSpoolManifestV1], ...],
        tenant_id: TenantId,
        evidence: EvidenceLedger,
        objects: ObjectRegistry,
    ) -> dict[tuple[str, str, str], ObjectId]:
        registered_sources: set[str] = set()
        containers: dict[tuple[str, str, str], ObjectId] = {}
        for spool, _manifest in ordered:
            for value in spool.iter_verified():
                descriptor = trial_source_descriptor_v1(value)
                source_key = str(descriptor.source_instance_id)
                if source_key not in registered_sources:
                    evidence.register_source(descriptor)
                    registered_sources.add(source_key)
                reference = self._reference(value)
                key = (source_key, reference.namespace, reference.value)
                if key in containers:
                    continue
                mutation = objects.register(
                    RegisterObjectRequest(
                        tenant_id=tenant_id,
                        kind=ObjectKind(value.container_claim.object_kind),
                        canonical_name=value.container_claim.display_name,
                        source_reference=reference,
                    ),
                    _command("register-object", key),
                )
                containers[key] = mutation.object.object_id
        return containers

    def _import_tasks(
        self,
        ordered: tuple[tuple[TrialObservationSpool, TrialObservationSpoolManifestV1], ...],
        containers: dict[tuple[str, str, str], ObjectId],
    ) -> Iterator[_ImportTask]:
        for spool, manifest in ordered:
            source_key = str(manifest.authority.source_instance_id)
            for value in spool.iter_verified():
                reference = self._reference(value)
                key = (source_key, reference.namespace, reference.value)
                object_id = containers.get(key)
                if object_id is None:
                    raise TrialSourceImportError("trial source container was not registered")
                yield _ImportTask(value, reference, object_id)

    def _import_one(
        self,
        task: _ImportTask,
        access: AccessLabel,
        principal: PrincipalContext,
        evidence: EvidenceLedger,
        objects: ObjectRegistry,
    ) -> _ImportResult:
        value = task.observation
        identity = observation_identity_digest_v1(value)
        document_route_id: str | None = None
        imported: tuple[Evidence, ...]
        if isinstance(value.payload, SlackMessageObservationPayloadV1):
            result = evidence.append(
                adapt_trial_slack_evidence_v1(value, access),
                _command("append-evidence", identity),
            )
            imported = (result.evidence,)
        elif isinstance(value.payload, NotionDocumentObservationPayloadV1):
            normalized = normalize_document(adapt_trial_notion_document_v1(value, access))
            document = evidence.append_document_revision(
                normalized,
                _command("append-document", identity),
            )
            imported = document.inserted_evidence
            document_route_id = document.route_event_id
        else:
            raise TrialSourceImportError("unsupported trial observation payload")
        self._after_stage("evidence_appended")
        for item in imported:
            self._bind(item, value, task.reference, task.object_id, principal, objects)
        return _ImportResult(value, imported, document_route_id)

    @staticmethod
    def _reference(value: NormalizedObservationV1) -> SourceReferenceInput:
        return SourceReferenceInput(
            source_instance_id=value.authority_assertion.source_instance_id,
            namespace=value.container_claim.reference_namespace,
            value=value.container_claim.reference_value,
        )

    @staticmethod
    def _bind(
        evidence: Evidence,
        observation: NormalizedObservationV1,
        reference: SourceReferenceInput,
        object_id: ObjectId,
        principal: PrincipalContext,
        objects: ObjectRegistry,
    ) -> None:
        name = observation.container_claim.display_name
        start = evidence.candidate.content.find(name)
        if start < 0:
            raise TrialSourceImportError("source-container name is absent from Evidence content")
        result = objects.bind(
            BindEvidenceRequest(
                tenant_id=observation.authority_assertion.tenant_id,
                evidence_id=evidence.evidence_id,
                mention=Mention(text=name, start=start, end=start + len(name)),
                resolver_version="trial-source-reference-v1",
                principal=principal,
                source_reference=reference,
            ),
            _command("bind-evidence", str(evidence.evidence_id)),
        )
        if result.binding.resolution_kind != ResolutionKind.RESOLVED or tuple(
            map(str, result.binding.object_ids)
        ) != (str(object_id),):
            raise TrialSourceImportError("source-reference binding did not resolve exactly")

    def _release_document_routes(
        self,
        tenant_id: TenantId,
        expected: set[str],
        evidence: EvidenceLedger,
    ) -> None:
        if not expected:
            return
        with self._connect() as connection:
            rows = connection.execute(
                "SELECT event_id FROM evidence.document_route_outbox WHERE tenant_id = %s",
                (str(tenant_id),),
            ).fetchall()
        if {str(row[0]) for row in rows} != expected:
            raise TrialSourceImportError("database contains an unexpected document route")
        coordinator = DocumentRouteCoordinator(evidence, clock=self._clock)
        while coordinator.run_once(tenant_id, "source-trial-document-release", limit=100):
            pass

    def _audit_ready_import(self, tenant_id: TenantId, expected: int) -> tuple[int, int]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT route.status, binding.binding_id, decision.resolution_kind
                FROM evidence.route_outbox AS route
                LEFT JOIN objects.current_evidence_bindings AS binding
                  ON binding.tenant_id = route.tenant_id
                 AND binding.evidence_id = route.evidence_id
                LEFT JOIN objects.evidence_binding_decisions AS decision
                  ON decision.tenant_id = binding.tenant_id
                 AND decision.binding_id = binding.binding_id
                WHERE route.tenant_id = %s
                """,
                (str(tenant_id),),
            ).fetchall()
        if len(rows) != expected:
            raise TrialSourceImportError("canonical route count differs from imported Evidence")
        if any(row[0] != "pending" or row[1] is None or row[2] != "resolved" for row in rows):
            raise TrialSourceImportError("trial Evidence is not pending with an exact binding")
        return len(rows), len(rows)

    @staticmethod
    def _cohort(
        values: dict[str, list[TrialCohortMemberV1]], limit: int
    ) -> tuple[TrialCohortMemberV1, ...]:
        queues = {key: list(items) for key, items in sorted(values.items())}
        result: list[TrialCohortMemberV1] = []
        while len(result) < limit and any(queues.values()):
            for key in queues:
                if queues[key] and len(result) < limit:
                    result.append(queues[key].pop(0))
        return tuple(result)

    @staticmethod
    def _freeze_summary(value: _MutableSourceSummary) -> TrialSourceImportSummaryV1:
        if value.earliest_source_at is None or value.latest_source_at is None:
            raise TrialSourceImportError("trial source summary is empty")
        return TrialSourceImportSummaryV1(
            source_type=value.source_type,
            source_instance_id=value.source_instance_id,
            observation_count=value.observation_count,
            evidence_count=value.evidence_count,
            evidence_characters=value.evidence_characters,
            evidence_utf8_bytes=value.evidence_utf8_bytes,
            earliest_source_at=value.earliest_source_at,
            latest_source_at=value.latest_source_at,
        )
