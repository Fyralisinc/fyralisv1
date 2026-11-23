import hashlib
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

from psycopg import Connection

from fyralis.app.source_trial import (
    TrialCanonicalImportReceiptV3,
    TrialImportLimitsV1,
    TrialSourceImportError,
    _command,
    _retain_import_receipt,
)
from fyralis.connectors import JiraTrialObservationSpoolV2
from fyralis.evidence import Evidence, EvidenceLedger, stable_payload_digest
from fyralis.foundation import (
    AccessLabel,
    Clock,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    SystemClock,
    TenantId,
)
from fyralis.ingestion import (
    JiraIssueObservationPayloadV2,
    NormalizedObservationV2,
    TrustedSourceAuthorityV1,
    adapt_trial_jira_evidence_v2,
    derive_evidence_append_command_v1,
    trial_source_descriptor_v2,
)
from fyralis.objects import (
    BindEvidenceRequest,
    Mention,
    NativeIdentityClaim,
    ObjectKind,
    ObjectRegistry,
    ResolutionKind,
    SourceReferenceInput,
    admit_native_identity,
)

ConnectionFactory = Callable[[], Connection[Any]]


class JiraTrialSourceImporterV3:
    """Local Jira Evidence import with exact, source-scoped grounding only."""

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
        spool: JiraTrialObservationSpoolV2,
        receipt_path: Path,
        *,
        limits: TrialImportLimitsV1 | None = None,
    ) -> TrialCanonicalImportReceiptV3:
        selected = limits or TrialImportLimitsV1()
        manifest = spool.verified_manifest()
        observations = tuple(
            sorted(
                spool.read_verified(),
                key=lambda value: (
                    value.provider_item_id,
                    value.source_updated_at,
                    value.provider_revision_id,
                ),
            )
        )
        if not observations:
            raise TrialSourceImportError("Jira trial import requires a nonempty sealed spool")
        if len(observations) > selected.max_observations:
            raise TrialSourceImportError("trial observation bound exceeded")
        if len(observations) > selected.max_evidence:
            raise TrialSourceImportError("trial Evidence bound exceeded")
        tenant_id = manifest.authority.tenant_id
        source_instance_id = manifest.authority.source_instance_id
        if any(
            value.authority_assertion.tenant_id != tenant_id
            or value.authority_assertion.source_instance_id != source_instance_id
            for value in observations
        ):
            raise TrialSourceImportError("Jira spool observations cross trusted authority")

        access = AccessLabel(tenant_id=tenant_id)
        candidates = tuple(adapt_trial_jira_evidence_v2(value, access) for value in observations)
        trusted_authority = TrustedSourceAuthorityV1(
            active=True,
            tenant_id=tenant_id,
            source_instance_id=source_instance_id,
            connector_installation_id=manifest.authority.connector_installation_id,
            installation_generation=manifest.authority.installation_generation,
            source_type="jira",
        )
        ledger = EvidenceLedger(self._connect, clock=self._clock)
        objects = ObjectRegistry(self._connect, ledger, clock=self._clock)
        ledger.register_source(trial_source_descriptor_v2(observations[0]))
        principal = PrincipalContext(
            tenant_id=tenant_id,
            principal_id=PrincipalId("source-trial-jira-importer"),
            policy_version=1,
        )
        corpus = hashlib.sha256()
        for candidate in candidates:
            corpus.update(stable_payload_digest(candidate).encode())
        appended_items: list[tuple[NormalizedObservationV2, Evidence]] = []
        for observation, candidate in zip(observations, candidates, strict=True):
            append_command = derive_evidence_append_command_v1(trusted_authority, candidate)
            appended = ledger.append(candidate, str(append_command.command_id))
            appended_items.append((observation, appended.evidence))
            self._after_stage("evidence_appended")

        registered = self._register_objects(tuple(appended_items), principal, objects)

        def bind_item(item: tuple[NormalizedObservationV2, Evidence]) -> None:
            observation, evidence = item
            self._after_stage("evidence_binding_started")
            self._bind_observation(evidence, observation, principal, objects, registered)

        if selected.import_workers == 1:
            for item in appended_items:
                bind_item(item)
        else:
            with ThreadPoolExecutor(
                max_workers=min(selected.import_workers, len(appended_items)),
                thread_name_prefix="jira-trial-grounding",
            ) as pool:
                for start in range(0, len(appended_items), selected.import_workers):
                    batch = appended_items[start : start + selected.import_workers]
                    tuple(pool.map(bind_item, batch))
        evidence_ids = [str(evidence.evidence_id) for _, evidence in appended_items]

        pending, bindings, projects, issues, actors, historical, published = self._audit(
            tenant_id, tuple(evidence_ids)
        )
        issue_count = sum(
            isinstance(value.payload, JiraIssueObservationPayloadV2) for value in observations
        )
        comment_count = len(observations) - issue_count
        object_count = len(set(registered.values()))
        receipt = TrialCanonicalImportReceiptV3(
            tenant_id=tenant_id,
            source_instance_id=str(source_instance_id),
            observation_count=len(observations),
            issue_observation_count=issue_count,
            comment_observation_count=comment_count,
            evidence_count=len(observations),
            object_count=object_count,
            binding_count=bindings,
            container_binding_count=projects,
            issue_binding_count=issues,
            actor_binding_count=actors,
            entity_binding_count=0,
            restricted_comment_count=sum(
                item.startswith("restricted_comment:") for item in manifest.skips
            ),
            deferred_content_count=sum(item.startswith("deferred_") for item in manifest.skips),
            pending_routes=pending,
            historical_evidence_count=historical,
            published_evidence_count=published,
            evidence_ids=tuple(EvidenceId(value) for value in evidence_ids),
            planned_batches=(pending + selected.assimilation_batch_size - 1)
            // selected.assimilation_batch_size,
            assimilation_batch_size=selected.assimilation_batch_size,
            corpus_digest=corpus.hexdigest(),
        )
        return _retain_import_receipt(receipt_path, receipt)

    @staticmethod
    def _reference(
        observation: NormalizedObservationV2, namespace: str, value: str
    ) -> SourceReferenceInput:
        return SourceReferenceInput(
            source_instance_id=observation.authority_assertion.source_instance_id,
            namespace=namespace,
            value=value,
        )

    @classmethod
    def _claims(cls, observation: NormalizedObservationV2) -> tuple[NativeIdentityClaim, ...]:
        payload = observation.payload
        claims = [
            NativeIdentityClaim(
                kind=ObjectKind.PROJECT,
                canonical_name=observation.container_claim.display_name,
                source_reference=cls._reference(observation, "jira.project.id", payload.project_id),
            ),
            NativeIdentityClaim(
                kind=ObjectKind.OTHER,
                canonical_name=observation.subject_claim.display_name,
                source_reference=cls._reference(observation, "jira.issue.id", payload.issue_id),
                aliases=(payload.issue_key,),
                additional_references=(
                    cls._reference(observation, "jira.issue.key", payload.issue_key),
                ),
            ),
        ]
        actors = (
            (payload.reporter, payload.assignee)
            if isinstance(payload, JiraIssueObservationPayloadV2)
            else (payload.author,)
        )
        for actor in actors:
            if actor is None:
                continue
            locator = f"jira:user:{actor.account_id}"
            claims.append(
                NativeIdentityClaim(
                    kind=ObjectKind.PERSON,
                    canonical_name=actor.display_name,
                    source_reference=cls._reference(observation, "jira.user.id", actor.account_id),
                    aliases=(locator, actor.account_id),
                    additional_references=(cls._reference(observation, "author", locator),),
                )
            )
        return tuple(claims)

    def _register_objects(
        self,
        items: tuple[tuple[NormalizedObservationV2, Evidence], ...],
        principal: PrincipalContext,
        objects: ObjectRegistry,
    ) -> dict[tuple[str, str], ObjectId]:
        registered: dict[tuple[str, str], ObjectId] = {}
        for observation, evidence in items:
            proof = adapt_trial_jira_evidence_v2(observation, evidence.candidate.access)
            for claim in self._claims(observation):
                reference = claim.source_reference
                result = admit_native_identity(
                    objects,
                    evidence,
                    principal,
                    claim,
                    _command(
                        "jira-native-identity-v1",
                        [str(evidence.evidence_id), reference.namespace, reference.value],
                    ),
                    source_proof=proof,
                )
                registered[(reference.namespace, reference.value)] = result.object.object_id
        return registered

    def _bind_observation(
        self,
        evidence: Evidence,
        observation: NormalizedObservationV2,
        principal: PrincipalContext,
        objects: ObjectRegistry,
        registered: dict[tuple[str, str], ObjectId],
    ) -> None:
        payload = observation.payload
        bindings: list[tuple[str, str, str, str]] = [
            (
                "jira.project.id",
                payload.project_id,
                observation.container_claim.display_name,
                "trial-jira-project-source-reference-v1",
            ),
            (
                "jira.issue.id",
                payload.issue_id,
                observation.subject_claim.display_name,
                "trial-jira-issue-source-reference-v1",
            ),
        ]
        if isinstance(payload, JiraIssueObservationPayloadV2):
            bindings.extend(
                (
                    "jira.user.id",
                    actor.account_id,
                    f"jira:user:{actor.account_id}",
                    "trial-jira-actor-source-reference-v1",
                )
                for actor in (payload.reporter, payload.assignee)
                if actor is not None
            )
        elif payload.author is not None:
            bindings.append(
                (
                    "jira.user.id",
                    payload.author.account_id,
                    f"jira:user:{payload.author.account_id}",
                    "trial-jira-actor-source-reference-v1",
                )
            )
        search_from: dict[str, int] = {}
        for namespace, value, text, resolver in bindings:
            start = evidence.candidate.content.find(text, search_from.get(text, 0))
            if start < 0:
                raise TrialSourceImportError("exact Jira grounding mention is absent from Evidence")
            search_from[text] = start + len(text)
            reference = self._reference(observation, namespace, value)
            result = objects.bind(
                BindEvidenceRequest(
                    tenant_id=observation.authority_assertion.tenant_id,
                    evidence_id=evidence.evidence_id,
                    mention=Mention(text=text, start=start, end=start + len(text)),
                    resolver_version=resolver,
                    principal=principal,
                    source_reference=reference,
                ),
                _command(
                    "jira-bind-evidence-v3",
                    [str(evidence.evidence_id), namespace, value, start, start + len(text)],
                ),
            )
            expected = registered[(namespace, value)]
            if (
                result.binding.resolution_kind != ResolutionKind.RESOLVED
                or result.binding.object_ids != (expected,)
            ):
                raise TrialSourceImportError("Jira source identity did not resolve exactly")

    def _audit(
        self, tenant_id: TenantId, evidence_ids: tuple[str, ...]
    ) -> tuple[int, int, int, int, int, int, int]:
        with self._connect() as connection:
            rows = connection.execute(
                """
                SELECT route.status,
                       count(binding.binding_id) FILTER (
                           WHERE decision.resolution_kind = 'resolved'
                             AND decision.resolver_version IN (
                                 'trial-jira-project-source-reference-v1',
                                 'trial-jira-issue-source-reference-v1',
                                 'trial-jira-actor-source-reference-v1'
                             )
                       ) AS binding_count,
                       count(binding.binding_id) FILTER (
                           WHERE decision.resolver_version =
                                 'trial-jira-project-source-reference-v1'
                       ) AS project_count,
                       count(binding.binding_id) FILTER (
                           WHERE decision.resolver_version =
                                 'trial-jira-issue-source-reference-v1'
                       ) AS issue_count,
                       count(binding.binding_id) FILTER (
                           WHERE decision.resolver_version =
                                 'trial-jira-actor-source-reference-v1'
                       ) AS actor_count,
                       route.event_id,
                       (item.historical_no_semantic_route
                        AND item.revision_order IS NOT NULL
                        AND head.current_head_evidence_id <> item.evidence_id
                        AND head.current_head_revision_order > item.revision_order)
                           AS historical
                FROM evidence.items AS item
                JOIN evidence.source_items AS head
                  ON head.tenant_id=item.tenant_id
                 AND head.source_instance_id=item.source_instance_id
                 AND head.source_item_key=item.source_item_key
                LEFT JOIN evidence.route_outbox AS route
                  ON item.tenant_id=route.tenant_id AND item.evidence_id=route.evidence_id
                 AND route.reassessment_of_event_id IS NULL
                LEFT JOIN objects.current_evidence_bindings AS binding
                  ON binding.tenant_id = item.tenant_id
                 AND binding.evidence_id = item.evidence_id
                LEFT JOIN objects.evidence_binding_decisions AS decision
                  ON decision.tenant_id = binding.tenant_id
                 AND decision.binding_id = binding.binding_id
                WHERE item.tenant_id = %s AND item.evidence_id = ANY(%s)
                GROUP BY item.evidence_id, route.event_id, route.status,
                         item.historical_no_semantic_route,item.revision_order,
                         head.current_head_evidence_id,head.current_head_revision_order
                """,
                (str(tenant_id), list(evidence_ids)),
            ).fetchall()
        if len(rows) != len(evidence_ids):
            raise TrialSourceImportError("Jira audit does not cover exact imported Evidence")
        if any(
            int(row[2]) != 1 or int(row[3]) != 1
            or (row[5] is None and row[6] is not True)
            or (row[5] is not None and (row[0] not in {"pending", "published"}
                                      or row[6] is True))
            for row in rows
        ):
            raise TrialSourceImportError(
                "Jira Evidence requires exact Project/issue bindings and either a pending "
                "route or proven historical suppression"
            )
        return (
            sum(row[0] == "pending" for row in rows),
            sum(int(row[1]) for row in rows),
            sum(int(row[2]) for row in rows),
            sum(int(row[3]) for row in rows),
            sum(int(row[4]) for row in rows),
            sum(row[5] is None for row in rows),
            sum(row[0] == "published" for row in rows),
        )
