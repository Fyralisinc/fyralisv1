"""Original typed capture → native Objects/Evidence → grounded company references."""

from datetime import timedelta

from fyralis.app.company_work_grounding import NativeCompanyWorkDirectory, NativeWorkAccount
from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.execution.grounding import CompanyReferenceResolver
from fyralis.foundation import AccessLabel, FrozenClock, SourceInstanceId
from fyralis.ingestion import (
    JiraIssueObservationPayloadV2,
    JiraSourceContainerClaimV2,
    JiraSourceSubjectClaimV2,
    JiraSourceUserV2,
    NormalizedObservationV2,
    RawObjectLineageV1,
    TrialSourceAuthorityAssertionV1,
)
from fyralis.ingestion.trial_adapter import adapt_trial_jira_evidence_v2, trial_source_descriptor_v2
from fyralis.objects import (
    AddAliasRequest,
    AddSourceReferenceRequest,
    ObjectKind,
    ObjectRegistry,
    RegisterObjectRequest,
    SourceReferenceInput,
)
from tests.tools.test_dispatch import NOW, P

JIRA = SourceInstanceId("native-company-jira")
SLACK = SourceInstanceId("native-company-slack")


def observation(issue="77", assignee="J1", *, updated=NOW):
    key = "F-" + issue
    revision = updated.isoformat(timespec="microseconds")
    return NormalizedObservationV2(
        authority_assertion=TrialSourceAuthorityAssertionV1(
            tenant_id=P.tenant_id,
            source_instance_id=JIRA,
            connector_installation_id="native-jira-capture",
            installation_generation=1,
        ),
        provider_item_id="jira:issue:" + issue,
        provider_revision_id=revision,
        immutable_event_id=f"jira:issue:{issue}:{revision}",
        payload=JiraIssueObservationPayloadV2(
            issue_id=issue,
            issue_key=key,
            project_id="10",
            summary="Auditor report",
            description="Obtain the current test report",
            issue_type="Task",
            status="In progress",
            status_category="indeterminate",
            priority=None,
            labels=(),
            reporter=None,
            assignee=JiraSourceUserV2(account_id=assignee, display_name="Rohan"),
            created_at=NOW,
            updated_at=updated,
            truncated=False,
        ),
        source_created_at=NOW,
        source_updated_at=updated,
        author_locator=None,
        source_locator="https://jira.fixture/browse/" + key,
        container_claim=JiraSourceContainerClaimV2(reference_value="10", display_name="Audit"),
        subject_claim=JiraSourceSubjectClaimV2(
            reference_value=issue, display_name=key + " Auditor report"
        ),
        attributes=(("jira_issue_key", key),),
        raw_objects=(
            RawObjectLineageV1(
                object_key="raw/" + "a" * 64 + ".json", content_digest="a" * 64, content_length=100
            ),
        ),
        normalizer_version="trial-jira-normalizer-v2",
    )


def native_directory(connect):
    clock = FrozenClock(NOW)
    evidence = EvidenceLedger(connect, clock=clock)
    objects = ObjectRegistry(connect, evidence, clock=clock)
    observations = [observation(), observation("88", "J2")]
    for value in observations:
        evidence.register_source(trial_source_descriptor_v2(value))
        evidence.append(
            adapt_trial_jira_evidence_v2(value, AccessLabel(tenant_id=P.tenant_id)),
            "append-" + value.provider_item_id,
        )
        objects.register(
            RegisterObjectRequest(
                tenant_id=P.tenant_id,
                kind=ObjectKind.OTHER,
                canonical_name="Finding F-" + value.payload.issue_id,
                source_reference=SourceReferenceInput(
                    source_instance_id=JIRA, namespace="jira.issue.id", value=value.payload.issue_id
                ),
            ),
            "case-" + value.payload.issue_id,
        )
    evidence.register_source(
        SourceDescriptor(
            tenant_id=P.tenant_id,
            source_instance_id=SLACK,
            descriptor_version=1,
            source_type="slack",
            semantic_role="native identity capture",
            authority_notes="Source-native IDs for the controlled directory",
            freshness_notes="Freshness is provided by a separate capture observation",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
    )
    identities = []
    for index, name in ((1, "Rohan Shah"), (2, "Rohan Patel")):
        native_user = "U" + str(index)
        person = objects.register(
            RegisterObjectRequest(
                tenant_id=P.tenant_id,
                kind=ObjectKind.PERSON,
                canonical_name=name,
                source_reference=SourceReferenceInput(
                    source_instance_id=JIRA, namespace="jira.user.id", value="J" + str(index)
                ),
            ),
            "person-" + str(index),
        ).object
        objects.add_alias(
            AddAliasRequest(tenant_id=P.tenant_id, object_id=person.object_id, alias="Rohan"),
            "alias-" + str(index),
        )
        objects.add_source_reference(
            AddSourceReferenceRequest(
                tenant_id=P.tenant_id,
                object_id=person.object_id,
                source_reference=SourceReferenceInput(
                    source_instance_id=SLACK, namespace="slack.user.id", value=native_user
                ),
            ),
            "slack-reference-" + str(index),
        )
        identity = evidence.append(
            EvidenceCandidate(
                tenant_id=P.tenant_id,
                source_instance_id=SLACK,
                source_item_key="slack:user:" + native_user,
                revision_key="captured-v1",
                kind=EvidenceKind.EVENT,
                content=f"Native user {native_user}: {name}",
                author_locator="slack:user:" + native_user,
                source_locator="slack://users/" + native_user,
                access=AccessLabel(tenant_id=P.tenant_id, required_compartments=P.compartments),
            ),
            "slack-identity-" + str(index),
        ).evidence
        identities.append(identity)
        # Native identity support associates this exact captured original with the
        # installed source reference; no display-name match creates the association.
        with connect() as conn:
            conn.execute(
                "INSERT INTO objects.identity_reference_support "
                "(tenant_id,source_reference_id,evidence_ids) "
                "SELECT tenant_id,source_reference_id,%s FROM objects.object_source_refs "
                "WHERE tenant_id=%s AND source_instance_id=%s "
                "AND reference_namespace='slack.user.id' AND reference_value=%s",
                ([str(identity.evidence_id)], str(P.tenant_id), str(SLACK), native_user),
            )
    accounts = [
        NativeWorkAccount(
            connection_id="jira",
            source_instance_id=JIRA,
            provider="jira",
            resource_ids=frozenset({"77", "88"}),
            project_ids=frozenset({"10"}),
        ),
        NativeWorkAccount(
            connection_id="slack",
            source_instance_id=SLACK,
            provider="slack",
            resource_ids=frozenset({"U1", "U2"}),
            direct_message_default=True,
        ),
    ]
    capture = {"at": NOW}
    directory = NativeCompanyWorkDirectory(
        connect,
        objects=objects,
        evidence=evidence,
        sources=evidence,
        accounts=lambda p: tuple(accounts),
        jira_observations=lambda p: tuple(observations),
        observed_at=lambda p, source, native: capture["at"],
        fresh_for=timedelta(minutes=10),
        clock=clock,
    )
    return directory, evidence, objects, observations, accounts, capture


def resolver(directory):
    return CompanyReferenceResolver(
        candidates=directory.candidates,
        current=directory.current,
        policy_id="get-current-audit-report",
        policy_version=1,
        kind="execute",
    )


def test_native_current_case_resolves_owner_to_exact_canonical_slack_identity(connection_factory):
    directory, _, _, _, _, _ = native_directory(connection_factory)
    result = resolver(directory)(
        P, "Get the F-77 report from Rohan", "Obtain current report", "execute"
    )
    assert result.status == "resolved"
    assert tuple(ref.native_id for ref in result.references) == ("77", "U1", "U1")
    assert result.references[2].native_kind == "slack_dm_recipient"
    assert all(directory.current(P, ref) for ref in result.references)
    explicit = resolver(directory)(
        P, "Ask Rohan Patel for the F-77 report", "Obtain report", "execute"
    )
    assert tuple(ref.native_id for ref in explicit.references) == ("77", "U2", "U2")


def test_native_stale_capture_and_source_access_do_not_invent_freshness(connection_factory):
    directory, _, _, _, _, capture = native_directory(connection_factory)
    ref = resolver(directory)(P, "Get F-77 from Rohan", "Obtain report", "execute").references[1]
    capture["at"] = NOW - timedelta(hours=1)
    assert not directory.current(P, ref)
    assert (
        resolver(directory)(P, "Get F-77 from Rohan", "Obtain report", "execute").status
        == "needs_clarification"
    )
    capture["at"] = NOW
    assert directory.current(P, ref)
    restricted = P.model_copy(update={"compartments": frozenset()})
    assert not directory.current(restricted, ref)
    assert all(item.reference.key == "case" for item in directory.candidates(restricted))


def test_native_original_observation_cannot_forge_assignee_or_cross_provider_merge(
    connection_factory,
):
    directory, _, _, observations, _, _ = native_directory(connection_factory)
    observations[0] = observations[0].model_copy(
        update={
            "payload": observations[0].payload.model_copy(
                update={"assignee": JiraSourceUserV2(account_id="J2", display_name="Rohan")}
            )
        }
    )
    result = resolver(directory)(P, "Get F-77 from Rohan", "Obtain report", "execute")
    assert result.status == "needs_clarification" and "case" in result.question


def test_native_head_advance_requires_new_original_and_rebinds_actual_owner(connection_factory):
    directory, evidence, _, observations, _, _ = native_directory(connection_factory)
    old = resolver(directory)(P, "Get F-77 from Rohan", "Obtain report", "execute")
    updated = observation(assignee="J2", updated=NOW + timedelta(minutes=1))
    evidence.append(
        adapt_trial_jira_evidence_v2(updated, AccessLabel(tenant_id=P.tenant_id)), "advance-case"
    )
    assert not directory.current(P, old.references[0])
    assert (
        resolver(directory)(P, "Get F-77 from Rohan", "Obtain report", "execute").status
        == "needs_clarification"
    )
    observations[0] = updated
    current = resolver(directory)(P, "Get F-77 from Rohan", "Obtain report", "execute")
    assert tuple(ref.native_id for ref in current.references) == ("77", "U2", "U2")
