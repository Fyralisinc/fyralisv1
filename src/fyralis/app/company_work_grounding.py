"""Current native Objects/Evidence directory for bounded Jira → Slack work.

The original typed Jira observation is read from verified connector custody, then
matched byte-for-byte through the existing adapter digest against current Evidence.
No person is joined across providers by a name, and no prose is parsed as ownership.
"""

from collections.abc import Callable
from datetime import datetime, timedelta
from typing import Any, Literal

from psycopg import Connection
from pydantic import Field, model_validator

from fyralis.evidence import Evidence, EvidenceReader, SourceCatalog, stable_payload_digest
from fyralis.execution import CompanyReferenceCandidate, GroundedReference
from fyralis.foundation import (
    AccessLabel,
    Clock,
    Contract,
    EvidenceId,
    PrincipalContext,
    SourceInstanceId,
    SystemClock,
)
from fyralis.ingestion import (
    JiraIssueObservationPayloadV2,
    NormalizedObservationV2,
    adapt_trial_jira_evidence_v2,
)
from fyralis.objects import Object, ObjectKind, ObjectRegistry, SourceReferenceInput


class NativeWorkAccount(Contract):
    connection_id: str = Field(min_length=1, max_length=200)
    source_instance_id: SourceInstanceId
    provider: Literal["jira", "slack"]
    resource_ids: frozenset[str]
    project_ids: frozenset[str] = frozenset()
    # An explicit current host/company setting, not a preference inferred from chatter.
    direct_message_default: bool = False

    @model_validator(mode="after")
    def bounded(self) -> "NativeWorkAccount":
        if (
            not self.resource_ids
            or len(self.resource_ids) > 128
            or any(not item or len(item) > 200 for item in self.resource_ids)
        ):
            raise ValueError("Install a bounded nonempty native resource population")
        if self.provider == "jira" and not self.project_ids:
            raise ValueError("Jira grounding requires an explicit project population")
        return self


class NativeCompanyWorkDirectory:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        objects: ObjectRegistry,
        evidence: EvidenceReader,
        sources: SourceCatalog,
        accounts: Callable[[PrincipalContext], tuple[NativeWorkAccount, ...]],
        jira_observations: Callable[[PrincipalContext], tuple[NormalizedObservationV2, ...]],
        observed_at: Callable[[PrincipalContext, SourceInstanceId, str], datetime | None],
        fresh_for: timedelta,
        clock: Clock | None = None,
    ):
        if fresh_for <= timedelta(0):
            raise ValueError("Native provider observation freshness must be positive")
        self.connect, self.objects, self.evidence, self.sources = (
            connect,
            objects,
            evidence,
            sources,
        )
        self.accounts, self.jira_observations, self.observed_at = (
            accounts,
            jira_observations,
            observed_at,
        )
        self.fresh_for, self.clock = fresh_for, clock or SystemClock()

    def _current_source(
        self,
        principal: PrincipalContext,
        evidence: Evidence,
        account: NativeWorkAccount,
        native_id: str,
    ) -> bool:
        candidate = evidence.candidate
        if (
            candidate.source_instance_id != account.source_instance_id
            or native_id not in account.resource_ids
        ):
            return False
        head = self.sources.head(
            principal.tenant_id, candidate.source_instance_id, candidate.source_item_key
        )
        observed = self.observed_at(principal, account.source_instance_id, native_id)
        now = self.clock.now()
        return (
            head is not None
            and head.evidence_id == evidence.evidence_id
            and observed is not None
            and observed.tzinfo is not None
            and observed <= now
            and now - observed <= self.fresh_for
        )

    @staticmethod
    def _reference(
        principal: PrincipalContext,
        key: str,
        kind: str,
        native_id: str,
        account: NativeWorkAccount,
        obj: Object,
        evidence: Evidence,
    ) -> GroundedReference:
        return GroundedReference(
            key=key,
            connection_id=account.connection_id,
            native_kind=kind,
            native_id=native_id,
            canonical_id=str(obj.object_id),
            revision=evidence.candidate.revision_key,
            source_reference=str(evidence.evidence_id),
            source_version=f"{evidence.stable_payload_digest}:{obj.object_version}",
            # Object labels/aliases may have several native supporting sources. This
            # deliberately conservative label covers every source read for this actor.
            access=AccessLabel(
                tenant_id=principal.tenant_id, required_compartments=principal.compartments
            ),
        )

    def candidates(self, principal: PrincipalContext) -> tuple[CompanyReferenceCandidate, ...]:
        accounts = self.accounts(principal)
        if len(accounts) > 16 or len({a.source_instance_id for a in accounts}) != len(accounts):
            raise ValueError("Native source installations must be bounded and unambiguous")
        observations = self.jira_observations(principal)
        if len(observations) > 64:
            raise ValueError("Narrow the current Jira case population before grounding")
        result: list[CompanyReferenceCandidate] = []
        ownership: dict[str, set[str]] = {}
        for observation in observations:
            payload = observation.payload
            if not isinstance(payload, JiraIssueObservationPayloadV2) or payload.truncated:
                continue
            account = next(
                (
                    a
                    for a in accounts
                    if a.provider == "jira"
                    and a.source_instance_id == observation.authority_assertion.source_instance_id
                    and payload.project_id in a.project_ids
                    and payload.issue_id in a.resource_ids
                ),
                None,
            )
            if account is None or observation.authority_assertion.tenant_id != principal.tenant_id:
                continue
            head = self.sources.head(
                principal.tenant_id, account.source_instance_id, observation.provider_item_id
            )
            original = (
                self.evidence.get(principal.tenant_id, head.evidence_id, principal)
                if head
                else None
            )
            if original is None or not self._current_source(
                principal, original, account, payload.issue_id
            ):
                continue
            # Other capture contracts need their own exact adapter, never a prose fallback.
            if original.candidate.access.required_compartments:
                continue
            adapted = adapt_trial_jira_evidence_v2(observation, original.candidate.access)
            if stable_payload_digest(adapted) != original.stable_payload_digest:
                continue
            case = self.objects.resolve_source_reference(
                principal.tenant_id,
                SourceReferenceInput(
                    source_instance_id=account.source_instance_id,
                    namespace="jira.issue.id",
                    value=payload.issue_id,
                ),
                principal,
            )
            if case is None:
                continue
            result.append(
                CompanyReferenceCandidate(
                    reference=self._reference(
                        principal, "case", "jira_issue", payload.issue_id, account, case, original
                    ),
                    aliases=tuple(
                        dict.fromkeys((payload.issue_key, case.canonical_name, *case.aliases))
                    )[:24],
                )
            )
            if payload.assignee is not None:
                person = self.objects.resolve_source_reference(
                    principal.tenant_id,
                    SourceReferenceInput(
                        source_instance_id=account.source_instance_id,
                        namespace="jira.user.id",
                        value=payload.assignee.account_id,
                    ),
                    principal,
                )
                if person is not None and person.kind == ObjectKind.PERSON:
                    ownership.setdefault(str(person.object_id), set()).update(
                        (payload.issue_id, str(case.object_id))
                    )
        for account in accounts:
            if account.provider == "slack":
                result.extend(self._people(principal, account, ownership))
        if len(result) > 256:
            raise ValueError("Native company candidates exceed the grounding bound")
        return tuple(result)

    def _people(
        self,
        principal: PrincipalContext,
        account: NativeWorkAccount,
        ownership: dict[str, set[str]],
    ) -> tuple[CompanyReferenceCandidate, ...]:
        # Metadata only; each result goes through the native source-reference reader and
        # authorized original Evidence reads before any label or native ID is returned.
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT r.reference_value,s.evidence_ids FROM objects.object_source_refs r "
                "JOIN objects.identity_reference_support s USING(tenant_id,source_reference_id) "
                "WHERE r.tenant_id=%s AND r.source_instance_id=%s "
                "AND r.reference_namespace='slack.user.id' AND r.reference_value=ANY(%s) "
                "ORDER BY r.reference_value LIMIT 129",
                (
                    str(principal.tenant_id),
                    str(account.source_instance_id),
                    sorted(account.resource_ids),
                ),
            ).fetchall()
        result: list[CompanyReferenceCandidate] = []
        for native_id, supporting_ids in rows:
            person = self.objects.resolve_source_reference(
                principal.tenant_id,
                SourceReferenceInput(
                    source_instance_id=account.source_instance_id,
                    namespace="slack.user.id",
                    value=native_id,
                ),
                principal,
            )
            if person is None or person.kind != ObjectKind.PERSON:
                continue
            supporting = self.evidence.get_many(
                principal.tenant_id, tuple(EvidenceId(e) for e in supporting_ids), principal
            )
            original = next(
                (
                    item
                    for item in supporting
                    if item.candidate.source_instance_id == account.source_instance_id
                    and self._current_source(principal, item, account, native_id)
                ),
                None,
            )
            if original is None:
                continue
            person_ref = self._reference(
                principal, "person", "slack_user", native_id, account, person, original
            )
            result.append(
                CompanyReferenceCandidate(
                    reference=person_ref,
                    aliases=tuple(dict.fromkeys((person.canonical_name, *person.aliases)))[:24],
                    context_ids=frozenset(ownership.get(str(person.object_id), ())),
                    is_default=bool(ownership.get(str(person.object_id))),
                )
            )
            result.append(
                CompanyReferenceCandidate(
                    reference=person_ref.model_copy(
                        update={"key": "destination", "native_kind": "slack_dm_recipient"}
                    ),
                    aliases=("Slack", "Slack DM", "direct message"),
                    context_ids=frozenset({native_id, str(person.object_id)}),
                    is_default=account.direct_message_default,
                )
            )
        return tuple(result)

    def current(self, principal: PrincipalContext, ref: GroundedReference) -> bool:
        original = self.evidence.get(
            principal.tenant_id, EvidenceId(ref.source_reference), principal
        )
        if original is None:
            return False
        accounts = [
            account
            for account in self.accounts(principal)
            if account.connection_id == ref.connection_id
            and account.source_instance_id == original.candidate.source_instance_id
        ]
        if len(accounts) != 1:
            return False
        account = accounts[0]
        if not self._current_source(principal, original, account, ref.native_id):
            return False
        namespace = {
            "jira_issue": "jira.issue.id",
            "slack_user": "slack.user.id",
            "slack_dm_recipient": "slack.user.id",
        }.get(ref.native_kind)
        if namespace is None:
            return False
        obj = self.objects.resolve_source_reference(
            principal.tenant_id,
            SourceReferenceInput(
                source_instance_id=account.source_instance_id,
                namespace=namespace,
                value=ref.native_id,
            ),
            principal,
        )
        return (
            obj is not None
            and self._reference(
                principal, ref.key, ref.native_kind, ref.native_id, account, obj, original
            )
            == ref
        )
