import hashlib
import json
from pathlib import Path
from typing import Any

from fyralis.app.source_trial import (
    ConnectionFactory,
    TrialCanonicalImportReceiptV4,
    TrialImportLimitsV1,
    TrialSourceImportError,
    _atomic_receipt,
    _command,
    _github_access_authority_digest,
    _validated_github_authority,
)
from fyralis.connectors import NormalizationOutputKindV1, NormalizationOutputV1
from fyralis.evidence import Evidence, EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import (
    Clock,
    EvidenceId,
    PrincipalContext,
    PrincipalId,
    SystemClock,
    TenantId,
)
from fyralis.ingestion import (
    EvidenceStoredPendingGroundingV1,
    IngestionCoordinator,
    NormalizedDeliveryV1,
    TrustedGitHubAuthorityV1,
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


class _TrialGroundingEvidenceReader:
    """Compatibility reader until TODO-20260930-094 retires the trial grounder."""

    def __init__(self, ledger: EvidenceLedger) -> None:
        self._ledger = ledger

    def get(
        self, tenant_id: TenantId, evidence_id: EvidenceId, principal: PrincipalContext
    ) -> Evidence | None:
        return self._ledger.get_for_grounding(tenant_id, evidence_id, principal)

    def get_many(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> tuple[Evidence, ...]:
        return tuple(
            item
            for evidence_id in dict.fromkeys(evidence_ids)
            if (item := self.get(tenant_id, evidence_id, principal)) is not None
        )

    def visible_ids(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> frozenset[EvidenceId]:
        return frozenset(
            item.evidence_id for item in self.get_many(tenant_id, evidence_ids, principal)
        )

    def source_locators(
        self, tenant_id: TenantId, evidence_ids: tuple[EvidenceId, ...], principal: PrincipalContext
    ) -> dict[EvidenceId, str]:
        return {
            item.evidence_id: item.candidate.source_locator
            for item in self.get_many(tenant_id, evidence_ids, principal)
        }

    def through_sequence(
        self, tenant_id: TenantId, maximum_sequence: int, principal: PrincipalContext
    ) -> tuple[Evidence, ...]:
        return self._ledger.through_sequence(tenant_id, maximum_sequence, principal)


class GitHubTrialGrounderV1:
    """Resolve exact GitHub IDs and promote only currently authorized routes."""

    def __init__(self, connect: ConnectionFactory, *, clock: Clock | None = None) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()

    def run(self, authority: TrustedGitHubAuthorityV1) -> int:
        authority = _validated_github_authority(authority)
        installation = authority.installation
        if installation.source_type != "github" or not installation.active:
            return self._park_source(authority)
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT work.grounding_work_id, work.route_event_id, work.evidence_id,
                       work.primary_object_claim, work.arrival_access_assertion,
                       work.connector_installation_id, work.installation_generation,
                       item.content, item.author_locator, item.access_compartments
                FROM ingestion.grounding_readiness_work AS work
                JOIN evidence.items AS item
                  ON item.tenant_id = work.tenant_id
                 AND item.evidence_id = work.evidence_id
                WHERE work.tenant_id = %s
                  AND work.source_instance_id = %s
                  AND work.source_grounding_policy_version = 'github-repository-v1'
                ORDER BY item.evidence_sequence
                """,
                (str(installation.tenant_id), str(installation.source_instance_id)),
            ).fetchall()
        ledger = EvidenceLedger(self._connect, clock=self._clock)
        objects = ObjectRegistry(
            self._connect, _TrialGroundingEvidenceReader(ledger), clock=self._clock
        )
        promoted = 0
        for row in rows:
            if (
                str(row[5]) != installation.connector_installation_id
                or int(row[6]) != installation.installation_generation
            ):
                self._set_readiness(
                    str(installation.tenant_id), str(row[0]), str(row[1]), ready=False
                )
                continue
            claim = row[3]
            if (
                not isinstance(claim, dict)
                or claim.get("reference_namespace") != "github.repository.id"
            ):
                raise TrialSourceImportError(
                    "GitHub grounding work has an invalid Repository claim"
                )
            repository_id = int(str(claim.get("reference_value")))
            accepted = next(
                (
                    item.access
                    for item in authority.accepted_repository_access
                    if item.repository_id == repository_id
                ),
                None,
            )
            arrival = row[4]
            expected_compartments = (
                None if accepted is None else tuple(sorted(accepted.required_compartments))
            )
            if (
                repository_id not in authority.allowed_repository_ids
                or accepted is None
                or accepted.tenant_id != installation.tenant_id
                or not isinstance(arrival, dict)
                or arrival.get("tenant_id") != str(installation.tenant_id)
                or tuple(arrival.get("required_compartments", ())) != expected_compartments
                or tuple(row[9]) != expected_compartments
            ):
                self._set_readiness(
                    str(installation.tenant_id), str(row[0]), str(row[1]), ready=False
                )
                continue
            principal = PrincipalContext(
                tenant_id=installation.tenant_id,
                principal_id=PrincipalId("source-trial-github-grounder"),
                compartments=accepted.required_compartments,
                policy_version=1,
            )
            repository_reference = SourceReferenceInput(
                source_instance_id=installation.source_instance_id,
                namespace="github.repository.id",
                value=str(repository_id),
            )
            repository = objects.register(
                RegisterObjectRequest(
                    tenant_id=installation.tenant_id,
                    kind=ObjectKind.REPOSITORY,
                    canonical_name=f"GitHub Repository {repository_id}",
                    source_reference=repository_reference,
                ),
                _command(
                    "github-register-repository-v1",
                    [
                        str(installation.tenant_id),
                        str(installation.source_instance_id),
                        repository_id,
                    ],
                ),
            ).object
            content = str(row[7])
            evidence_id = str(row[2])
            repository_text = f"Repository ID: {repository_id}"
            self._bind_exact(
                objects,
                principal,
                evidence_id,
                content,
                repository_text,
                repository_reference,
                str(repository.object_id),
                "trial-github-repository-source-reference-v1",
            )
            author = None if row[8] is None else str(row[8])
            if author is not None:
                prefix = "github:user:"
                if not author.startswith(prefix) or not author[len(prefix) :].isdigit():
                    raise TrialSourceImportError("GitHub Evidence has an invalid actor locator")
                actor_id = author[len(prefix) :]
                actor_reference = SourceReferenceInput(
                    source_instance_id=installation.source_instance_id,
                    namespace="github.user.id",
                    value=actor_id,
                )
                actor = objects.register(
                    RegisterObjectRequest(
                        tenant_id=installation.tenant_id,
                        kind=ObjectKind.PERSON,
                        canonical_name=f"GitHub user {actor_id}",
                        source_reference=actor_reference,
                    ),
                    _command(
                        "github-register-actor-v1",
                        [
                            str(installation.tenant_id),
                            str(installation.source_instance_id),
                            actor_id,
                        ],
                    ),
                ).object
                self._bind_exact(
                    objects,
                    principal,
                    evidence_id,
                    content,
                    author,
                    actor_reference,
                    str(actor.object_id),
                    "trial-github-actor-source-reference-v1",
                )
            self._set_readiness(str(installation.tenant_id), str(row[0]), str(row[1]), ready=True)
            promoted += 1
        return promoted

    def _park_source(self, authority: TrustedGitHubAuthorityV1) -> int:
        installation = authority.installation
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT work.grounding_work_id, work.route_event_id
                FROM ingestion.grounding_readiness_work AS work
                WHERE work.tenant_id = %s
                  AND work.source_instance_id = %s
                  AND work.source_grounding_policy_version = 'github-repository-v1'
                """,
                (str(installation.tenant_id), str(installation.source_instance_id)),
            ).fetchall()
        for work_id, route_id in rows:
            self._set_readiness(
                str(installation.tenant_id), str(work_id), str(route_id), ready=False
            )
        return 0

    def _set_readiness(self, tenant_id: str, work_id: str, route_id: str, *, ready: bool) -> None:
        state = "READY_FOR_THINK" if ready else "ACCESS_PARKED"
        decision = "READY_FOR_THINK" if ready else None
        with self._connect() as connection, connection.transaction():
            work = connection.execute(
                """
                SELECT work.route_event_id, work.evidence_id, item.access_compartments
                FROM ingestion.grounding_readiness_work AS work
                JOIN evidence.items AS item
                  ON item.tenant_id = work.tenant_id
                 AND item.evidence_id = work.evidence_id
                WHERE work.tenant_id = %s AND work.grounding_work_id = %s
                FOR UPDATE OF work
                """,
                (tenant_id, work_id),
            ).fetchone()
            if work is None or str(work[0]) != route_id:
                raise TrialSourceImportError("GitHub grounding work disappeared")
            connection.execute(
                """
                UPDATE ingestion.grounding_readiness_work
                SET current_state = %s
                WHERE tenant_id = %s AND grounding_work_id = %s
                """,
                (state, tenant_id, work_id),
            )
            connection.execute(
                """
                UPDATE evidence.route_readiness
                SET current_decision = %s, updated_at = %s
                WHERE tenant_id = %s AND route_event_id = %s
                  AND readiness_policy = 'source_ingestion_v1'
                """,
                (decision, self._clock.now(), tenant_id, route_id),
            )
            now = self._clock.now()
            evidence_id = str(work[1])
            compartments = sorted(str(value) for value in work[2])
            principal_id = "source-trial-github-grounder" if ready else None
            principal_digest = (
                hashlib.sha256(
                    json.dumps(
                        {
                            "tenant_id": tenant_id,
                            "principal_id": principal_id,
                            "compartments": compartments,
                            "policy_version": 1,
                        },
                        sort_keys=True,
                        separators=(",", ":"),
                    ).encode()
                ).hexdigest()
                if ready
                else None
            )
            snapshot = {
                "reason": "legacy_trial_grounder_compatibility",
                "todo": "TODO-20260930-094",
                "required_compartments": compartments if ready else [],
            }
            authorization_id = hashlib.sha256(
                json.dumps(
                    {
                        "tenant_id": tenant_id,
                        "work_id": work_id,
                        "route_id": route_id,
                        "ready": ready,
                        "snapshot": snapshot,
                    },
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode()
            ).hexdigest()
            connection.execute(
                """
                INSERT INTO evidence.route_authorization_decisions (
                    tenant_id, authorization_decision_id, route_event_id,
                    grounding_work_id, decision, principal_id,
                    principal_policy_version, principal_digest, authority_snapshot, decided_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (tenant_id, authorization_decision_id) DO NOTHING
                """,
                (
                    tenant_id,
                    authorization_id,
                    route_id,
                    work_id,
                    state,
                    principal_id,
                    1 if ready else None,
                    principal_digest,
                    json.dumps(snapshot, sort_keys=True),
                    now,
                ),
            )
            connection.execute(
                """
                INSERT INTO evidence.route_authorization_heads (
                    tenant_id, route_event_id, authorization_decision_id, authorized,
                    principal_id, principal_policy_version, principal_digest, updated_at
                ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (tenant_id, route_event_id) DO UPDATE
                SET authorization_decision_id = EXCLUDED.authorization_decision_id,
                    authorized = EXCLUDED.authorized,
                    principal_id = EXCLUDED.principal_id,
                    principal_policy_version = EXCLUDED.principal_policy_version,
                    principal_digest = EXCLUDED.principal_digest,
                    updated_at = EXCLUDED.updated_at
                """,
                (
                    tenant_id,
                    route_id,
                    authorization_id,
                    ready,
                    principal_id,
                    1 if ready else None,
                    principal_digest,
                    now,
                ),
            )
            connection.execute(
                """
                UPDATE evidence.evidence_authorization_heads
                SET authorized = %s, required_compartments = %s,
                    principal_id = %s, principal_policy_version = %s,
                    principal_digest = %s, authority_snapshot = %s, updated_at = %s
                WHERE tenant_id = %s AND evidence_id = %s
                """,
                (
                    ready,
                    compartments if ready else [],
                    principal_id,
                    1 if ready else None,
                    principal_digest,
                    json.dumps(snapshot, sort_keys=True),
                    now,
                    tenant_id,
                    evidence_id,
                ),
            )

    @staticmethod
    def _bind_exact(
        objects: ObjectRegistry,
        principal: PrincipalContext,
        evidence_id: str,
        content: str,
        text: str,
        reference: SourceReferenceInput,
        expected_object_id: str,
        resolver_version: str,
    ) -> None:
        start = content.find(text)
        if start < 0:
            raise TrialSourceImportError("exact GitHub grounding mention is absent from Evidence")
        result = objects.bind(
            BindEvidenceRequest(
                tenant_id=principal.tenant_id,
                evidence_id=EvidenceId(evidence_id),
                mention=Mention(text=text, start=start, end=start + len(text)),
                resolver_version=resolver_version,
                principal=principal,
                source_reference=reference,
            ),
            _command(
                "github-bind-evidence-v1",
                [evidence_id, reference.namespace, reference.value, start, start + len(text)],
            ),
        )
        if result.binding.resolution_kind is not ResolutionKind.RESOLVED or tuple(
            map(str, result.binding.object_ids)
        ) != (expected_object_id,):
            raise TrialSourceImportError("GitHub source identity did not resolve exactly")


class GitHubTrialImporterV1:
    """Local normalized GitHub import through the guarded canonical coordinator."""

    def __init__(self, connect: ConnectionFactory, *, clock: Clock | None = None) -> None:
        self._connect = connect
        self._clock = clock or SystemClock()

    def run(
        self,
        outputs: tuple[NormalizationOutputV1, ...],
        *,
        authority: TrustedGitHubAuthorityV1,
        active_descriptor: SourceDescriptor,
        receipt_path: Path,
        limits: TrialImportLimitsV1 | None = None,
    ) -> TrialCanonicalImportReceiptV4:
        authority = _validated_github_authority(authority)
        if type(active_descriptor) is not SourceDescriptor:
            raise TrialSourceImportError("GitHub source descriptor has an invalid runtime type")
        try:
            active_descriptor = SourceDescriptor.model_validate(
                active_descriptor.model_dump(mode="python"), strict=True
            )
        except ValueError as error:
            raise TrialSourceImportError("GitHub source descriptor is invalid") from error
        installation = authority.installation
        if (
            active_descriptor.tenant_id != installation.tenant_id
            or active_descriptor.source_instance_id != installation.source_instance_id
            or active_descriptor.source_type != "github"
            or active_descriptor.revision_capability
            is not RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER
        ):
            raise TrialSourceImportError("GitHub source descriptor does not match authority")
        selected = limits or TrialImportLimitsV1()
        if type(outputs) is not tuple or len(outputs) > selected.max_observations:
            raise TrialSourceImportError("GitHub import requires a bounded exact output tuple")
        if len(outputs) > selected.max_evidence:
            raise TrialSourceImportError("GitHub import Evidence bound exceeded")
        if any(item.kind is not NormalizationOutputKindV1.NORMALIZED_ENVELOPE for item in outputs):
            raise TrialSourceImportError("GitHub import accepts only normalized envelopes")
        ledger = EvidenceLedger(self._connect, clock=self._clock)
        ledger.register_source(active_descriptor)
        coordinator = IngestionCoordinator(
            self._connect,
            ledger,
            clock=self._clock.now,
            accepted_normalizer_version="github-work-v2",
            source_grounding_policy_version="github-repository-v1",
        )
        corpus = hashlib.sha256()
        capture = hashlib.sha256()
        for item in outputs:
            capture.update(hashlib.sha256(item.payload).digest())
        cluster_id = f"github-direct-local-{capture.hexdigest()[:24]}"
        outcomes: list[EvidenceStoredPendingGroundingV1] = []
        for offset, item in enumerate(outputs):
            result = coordinator.coordinate_github_v1(
                NormalizedDeliveryV1(
                    cluster_id=cluster_id,
                    stream_name=item.stream_name,
                    partition=0,
                    offset=offset,
                    envelope_bytes=item.payload,
                ),
                authority=authority,
                active_descriptor=active_descriptor,
            )
            if not isinstance(result, EvidenceStoredPendingGroundingV1):
                raise TrialSourceImportError("GitHub import did not produce pending grounding")
            corpus.update(result.candidate_digest.encode())
            outcomes.append(result)
        if outputs:
            GitHubTrialGrounderV1(self._connect, clock=self._clock).run(authority)
        evidence_ids = tuple(str(item.evidence_id) for item in outcomes)
        audit: dict[str, Any] = (
            self._audit(authority, evidence_ids)
            if evidence_ids
            else {
                "object_count": 0,
                "binding_count": 0,
                "repository_binding_count": 0,
                "actor_binding_count": 0,
                "ready_routes": 0,
            }
        )
        repository_ids = (
            tuple(sorted(audit["repository_ids"]))
            if evidence_ids
            else tuple(sorted(authority.allowed_repository_ids))
        )
        required_compartments = (
            tuple(sorted(audit["required_compartments"]))
            if evidence_ids
            else tuple(
                sorted(
                    compartment
                    for item in authority.accepted_repository_access
                    for compartment in item.access.required_compartments
                )
            )
        )
        receipt = TrialCanonicalImportReceiptV4(
            tenant_id=authority.installation.tenant_id,
            source_instance_id=str(authority.installation.source_instance_id),
            connector_installation_id=authority.installation.connector_installation_id,
            installation_generation=authority.installation.installation_generation,
            repository_ids=repository_ids,
            required_compartments=required_compartments,
            access_authority_digest=_github_access_authority_digest(authority, repository_ids),
            evidence_count=len(outcomes),
            object_count=audit["object_count"],
            binding_count=audit["binding_count"],
            repository_binding_count=audit["repository_binding_count"],
            actor_binding_count=audit["actor_binding_count"],
            ready_routes=audit["ready_routes"],
            planned_batches=(len(outcomes) + selected.assimilation_batch_size - 1)
            // selected.assimilation_batch_size,
            assimilation_batch_size=selected.assimilation_batch_size,
            corpus_digest=corpus.hexdigest(),
        )
        _atomic_receipt(receipt_path, receipt)
        return receipt

    def _audit(
        self, authority: TrustedGitHubAuthorityV1, evidence_ids: tuple[str, ...]
    ) -> dict[str, Any]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT item.evidence_id, item.access_compartments,
                       work.captured_primary_reference,
                       readiness.current_decision,
                       count(binding.binding_id) FILTER (
                           WHERE decision.resolution_kind = 'resolved'
                       ),
                       count(binding.binding_id) FILTER (
                           WHERE decision.resolver_version =
                                 'trial-github-repository-source-reference-v1'
                       ),
                       count(binding.binding_id) FILTER (
                           WHERE decision.resolver_version =
                                 'trial-github-actor-source-reference-v1'
                       )
                FROM evidence.items AS item
                JOIN evidence.route_outbox AS route
                  ON route.tenant_id = item.tenant_id AND route.evidence_id = item.evidence_id
                JOIN ingestion.grounding_readiness_work AS work
                  ON work.tenant_id = route.tenant_id AND work.route_event_id = route.event_id
                JOIN evidence.route_readiness AS readiness
                  ON readiness.tenant_id = route.tenant_id
                 AND readiness.route_event_id = route.event_id
                LEFT JOIN objects.current_evidence_bindings AS binding
                  ON binding.tenant_id = item.tenant_id AND binding.evidence_id = item.evidence_id
                LEFT JOIN objects.evidence_binding_decisions AS decision
                  ON decision.tenant_id = binding.tenant_id
                 AND decision.binding_id = binding.binding_id
                WHERE item.tenant_id = %s AND item.evidence_id = ANY(%s::text[])
                GROUP BY item.evidence_id, item.access_compartments,
                         work.captured_primary_reference, readiness.current_decision
                """,
                (str(authority.installation.tenant_id), list(evidence_ids)),
            ).fetchall()
            object_count = connection.execute(
                """
                SELECT count(DISTINCT binding_object.object_id)
                FROM objects.current_evidence_bindings AS binding
                JOIN objects.evidence_binding_decisions AS decision
                  ON decision.tenant_id = binding.tenant_id
                 AND decision.binding_id = binding.binding_id
                JOIN objects.evidence_binding_objects AS binding_object
                  ON binding_object.tenant_id = decision.tenant_id
                 AND binding_object.binding_id = decision.binding_id
                WHERE binding.tenant_id = %s
                  AND binding.evidence_id = ANY(%s::text[])
                  AND decision.resolution_kind = 'resolved'
                  AND decision.resolver_version IN (
                      'trial-github-repository-source-reference-v1',
                      'trial-github-actor-source-reference-v1'
                  )
                """,
                (
                    str(authority.installation.tenant_id),
                    list(evidence_ids),
                ),
            ).fetchone()
        if len(rows) != len(evidence_ids):
            raise TrialSourceImportError("GitHub import audit does not cover every Evidence")
        if object_count is None:
            raise TrialSourceImportError("GitHub Object audit returned no row")
        if any(str(row[3]) != "READY_FOR_THINK" or int(row[5]) != 1 for row in rows):
            raise TrialSourceImportError("GitHub Evidence is not exactly grounded and ready")
        return {
            "object_count": int(object_count[0]),
            "binding_count": sum(int(row[4]) for row in rows),
            "repository_binding_count": sum(int(row[5]) for row in rows),
            "actor_binding_count": sum(int(row[6]) for row in rows),
            "ready_routes": sum(str(row[3]) == "READY_FOR_THINK" for row in rows),
            "repository_ids": {int(row[2]) for row in rows},
            "required_compartments": {str(compartment) for row in rows for compartment in row[1]},
        }
