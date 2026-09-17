import gzip
import json
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import pytest
from psycopg import Connection

from fyralis.app import compose_runtime
from fyralis.app.companyyear_bundle import dump_postgres_database, export_tenant_state
from fyralis.entity_resolution import (
    AmbiguityDispatchPolicy,
    EntityResolutionRuntimeActivation,
    EntityResolutionRuntimeConfig,
    EntityResolutionRuntimeDisposition,
    EntityResolutionRuntimeFaultInjector,
    EvidenceNotAccessible,
    LLMEntityResolutionCategory,
    LLMEntityResolutionOutput,
    LLMEntityResolutionRequest,
    ProcessEvidenceResolutionRequest,
    entity_resolution_runtime_job_id_for,
)
from fyralis.evidence import EvidenceCandidate, RevisionCapability
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId, TenantId
from fyralis.objects import (
    BindEvidenceRequest,
    BindingConflict,
    Mention,
    ObjectKind,
    RegisterObjectRequest,
    ResolutionKind,
    SourceReferenceInput,
)
from fyralis.providers import ScriptedProvider
from fyralis.semantic_loop import NoChange, SemanticFinalization, SemanticTurnResponse
from tests.evidence.conftest import candidate, source_descriptor


class _InjectedFailure(RuntimeError):
    pass


class _FailOnceAt(EntityResolutionRuntimeFaultInjector):
    def __init__(self, point: str) -> None:
        self._point = point
        self._failed = False

    def hit(self, point: str) -> None:
        if point == self._point and not self._failed:
            self._failed = True
            raise _InjectedFailure(point)


class _FirstCandidateAdjudicator:
    model_id = "runtime-test-adjudicator"
    model_version = "1"
    model_digest = "d" * 64

    def __init__(self) -> None:
        self.requests: list[LLMEntityResolutionRequest] = []

    def adjudicate(
        self,
        request: LLMEntityResolutionRequest,
    ) -> LLMEntityResolutionOutput:
        self.requests.append(request)
        return LLMEntityResolutionOutput(
            category=LLMEntityResolutionCategory.EXISTING_OBJECT,
            selected_local_candidate_id=request.candidates[0].local_candidate_id,
            possible_kinds=request.candidate_kinds,
            rationale="The single local candidate matches the misspelled mention.",
        )


def _principal(
    tenant: TenantId,
    *,
    compartments: frozenset[str] = frozenset(),
) -> PrincipalContext:
    return PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("er-runtime-test"),
        compartments=compartments,
        policy_version=1,
    )


def _config(
    activation: EntityResolutionRuntimeActivation,
) -> EntityResolutionRuntimeConfig:
    return EntityResolutionRuntimeConfig(
        activation_id=f"provider-free-{activation.value}",
        activation_version="1",
        activation=activation,
    )


def _no_change(reason: str) -> SemanticTurnResponse:
    return SemanticTurnResponse(
        finalization=SemanticFinalization(no_change=NoChange(reason=reason))
    )


@pytest.mark.postgres
def test_exact_only_runtime_prepares_external_candidate_and_preserves_rollback(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    config = _config(EntityResolutionRuntimeActivation.EXACT_ONLY)
    application = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        clock=FrozenClock(instant),
        entity_resolution_config=config,
    )
    assert application.entity_resolution is not None
    principal = _principal(tenant)
    application.evidence.register_source(
        source_descriptor(
            tenant,
            "runtime-docs",
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": "document"})
    )
    maya = application.objects.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
        ),
        "runtime-register-maya",
    ).object
    appended = application.evidence.append(
        candidate(
            tenant,
            "runtime-docs",
            "message-1",
            "1",
            content="Maya Chen joined.",
        ),
        "runtime-append-message-1",
    )
    request = ProcessEvidenceResolutionRequest(
        tenant_id=tenant,
        evidence_id=appended.evidence.evidence_id,
        principal=principal,
    )

    result = application.entity_resolution.runtime.process(request)
    replay = application.entity_resolution.runtime.process(request)

    maya_outcome = next(
        item
        for item in result.receipt.outcomes
        if item.disposition == EntityResolutionRuntimeDisposition.EXACT_LINKED
    )
    assert maya_outcome.object_ids == (maya.object_id,)
    assert replay.receipt == result.receipt
    assert replay.replayed is True
    assert application.entity_resolution.runtime_store.telemetry(tenant).exact_links == 1
    with pytest.raises(BindingConflict, match="require persisted ER explanation"):
        application.objects.bind(
            request=BindEvidenceRequest(
                tenant_id=tenant,
                evidence_id=appended.evidence.evidence_id,
                mention=Mention(text="Maya Chen", start=0, end=9),
                resolver_version="legacy-direct-v1",
                principal=principal,
            ),
            command_id="new-unexplained-runtime-bind",
        )


@pytest.mark.postgres
def test_runtime_uses_isolated_llm_without_creating_human_review(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    adjudicator = _FirstCandidateAdjudicator()
    application = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        clock=FrozenClock(instant),
        entity_resolution_config=_config(EntityResolutionRuntimeActivation.EXACT_ONLY),
        entity_resolution_adjudicator=adjudicator,
        entity_resolution_ambiguity_policy=AmbiguityDispatchPolicy(
            policy_id="immediate-test",
            policy_version="1",
            minimum_pending_count=1,
            maximum_oldest_age_seconds=300,
            maximum_batch_size=10,
        ),
    )
    assert application.entity_resolution is not None
    principal = _principal(tenant)
    application.evidence.register_source(
        source_descriptor(
            tenant,
            "runtime-llm-docs",
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": "document"})
    )
    target = application.objects.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
        ),
        "runtime-llm-register-maya",
    ).object
    evidence = application.evidence.append(
        candidate(
            tenant,
            "runtime-llm-docs",
            "misspelled-name",
            "1",
            content="Maya Chan joined.",
        ),
        "runtime-llm-evidence",
    ).evidence

    result = application.entity_resolution.runtime.process(
        ProcessEvidenceResolutionRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            principal=principal,
        )
    )

    assert len(adjudicator.requests) == 1
    assert adjudicator.requests[0].mention_text == "Maya Chan"
    assert result.receipt.outcomes[0].resolution_state.value == "resolved"
    assert result.receipt.outcomes[0].disposition == (
        EntityResolutionRuntimeDisposition.LLM_RESOLVED
    )
    assert result.receipt.outcomes[0].object_ids == (target.object_id,)
    with connection_factory() as connection:
        counts = connection.execute(
            """
            SELECT
                (SELECT count(*) FROM entity_resolution.review_cases),
                (SELECT count(*) FROM entity_resolution.ambiguity_cases),
                (SELECT count(*) FROM entity_resolution.ambiguity_attempts),
                (SELECT count(*) FROM entity_resolution.ambiguity_effects)
            """
        ).fetchone()
    assert counts == (0, 1, 1, 1)


@pytest.mark.postgres
def test_runtime_supersedes_legacy_binding_once_and_replays_mixed_history(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    legacy_application = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        clock=FrozenClock(instant),
    )
    legacy_application.evidence.register_source(
        source_descriptor(
            tenant,
            "runtime-mixed-history",
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": "document"})
    )
    maya = legacy_application.objects.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
        ),
        "runtime-mixed-register-maya",
    ).object
    appended = legacy_application.evidence.append(
        candidate(
            tenant,
            "runtime-mixed-history",
            "message-1",
            "1",
            content="Maya Chen joined.",
        ),
        "runtime-mixed-append",
    )
    mention = Mention(text="Maya Chen", start=0, end=9)
    legacy = legacy_application.objects.bind(
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=appended.evidence.evidence_id,
            mention=mention,
            resolver_version="legacy-exact-v1",
            principal=principal,
        ),
        "runtime-mixed-legacy-bind",
    ).binding
    assert legacy.resolution_kind == ResolutionKind.RESOLVED
    assert legacy.object_ids == (maya.object_id,)
    assert legacy.mention_observation_id is None

    configured = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        clock=FrozenClock(instant),
        entity_resolution_config=_config(EntityResolutionRuntimeActivation.EXACT_ONLY),
    )
    assert configured.entity_resolution is not None
    request = ProcessEvidenceResolutionRequest(
        tenant_id=tenant,
        evidence_id=appended.evidence.evidence_id,
        principal=principal,
    )

    first = configured.entity_resolution.runtime.process(request)
    replay = configured.entity_resolution.runtime.process(request)
    current = configured.objects.current_binding_for_mention(
        tenant,
        appended.evidence.evidence_id,
        mention,
        principal,
    )

    assert first.receipt.outcomes[0].object_ids == (maya.object_id,)
    assert replay.receipt == first.receipt
    assert replay.replayed is True
    assert current is not None
    assert current.binding_id == first.receipt.outcomes[0].binding_id
    assert current.supersedes_binding_id == legacy.binding_id
    assert current.mention_observation_id is not None


@pytest.mark.postgres
def test_zero_seed_runtime_promotes_native_identity_without_seed_mapping(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    config = _config(EntityResolutionRuntimeActivation.QUALIFIED_ZERO_SEED)
    application = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        clock=FrozenClock(instant),
        entity_resolution_config=config,
    )
    assert application.entity_resolution is not None
    principal = _principal(tenant)
    application.evidence.register_source(
        source_descriptor(
            tenant,
            "runtime-slack",
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": "slack"})
    )
    appended = application.evidence.append(
        candidate(
            tenant,
            "runtime-slack",
            "message-1",
            "1",
            content="<@U999>",
        ),
        "runtime-append-slack-message",
    )

    result = application.entity_resolution.runtime.process(
        ProcessEvidenceResolutionRequest(
            tenant_id=tenant,
            evidence_id=appended.evidence.evidence_id,
            principal=principal,
        )
    )

    assert len(result.receipt.outcomes) == 1
    outcome = result.receipt.outcomes[0]
    assert outcome.disposition == EntityResolutionRuntimeDisposition.PROMOTED
    assert outcome.provisional_identity_id is not None
    assert len(outcome.object_ids) == 1
    resolved = application.objects.resolve_source_reference(
        tenant,
        SourceReferenceInput(
            source_instance_id=appended.evidence.candidate.source_instance_id,
            namespace="user_id",
            value="U999",
        ),
        principal,
    )
    assert resolved is not None
    assert (resolved.object_id,) == outcome.object_ids
    telemetry = application.entity_resolution.runtime_store.telemetry(tenant)
    assert telemetry.promotions == 1
    assert telemetry.running_jobs == 0


@pytest.mark.postgres
def test_zero_seed_runtime_resolves_verified_identity_across_apps(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    application = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        clock=FrozenClock(instant),
        entity_resolution_config=_config(
            EntityResolutionRuntimeActivation.QUALIFIED_ZERO_SEED
        ),
    )
    assert application.entity_resolution is not None
    principal = _principal(tenant)
    for source, source_type in (("company-slack", "slack"), ("company-github", "github")):
        application.evidence.register_source(
            source_descriptor(
                tenant,
                source,
                RevisionCapability.IMMUTABLE_EVENT,
            ).model_copy(update={"source_type": source_type})
        )

    slack_annotation = json.dumps(
        [
            {
                "namespace": "verified_email",
                "value": "maya.chen@acme.com",
                "surface": "<@U100>",
                "start": 0,
                "end": 7,
            }
        ],
        separators=(",", ":"),
    )
    github_annotation = slack_annotation.replace(
        '"surface":"<@U100>","start":0,"end":7',
        '"surface":"@maya","start":0,"end":5',
    )
    slack = candidate(
        tenant,
        "company-slack",
        "message-1",
        "1",
        content="<@U100> approved the launch.",
    ).model_copy(
        update={"attributes": (("identity_annotations.v1", slack_annotation),)}
    )
    github = candidate(
        tenant,
        "company-github",
        "pull-1",
        "1",
        content="@maya approved the pull request.",
    ).model_copy(
        update={"attributes": (("identity_annotations.v1", github_annotation),)}
    )

    outcomes = []
    for index, evidence_candidate in enumerate((slack, github), start=1):
        evidence = application.evidence.append(
            evidence_candidate,
            f"cross-app-append-{index}",
        ).evidence
        outcomes.append(
            application.entity_resolution.runtime.process(
                ProcessEvidenceResolutionRequest(
                    tenant_id=tenant,
                    evidence_id=evidence.evidence_id,
                    principal=principal,
                )
            ).receipt.outcomes[0]
        )

    assert outcomes[0].disposition == EntityResolutionRuntimeDisposition.PROMOTED
    assert outcomes[1].disposition == EntityResolutionRuntimeDisposition.EXACT_LINKED
    assert outcomes[0].object_ids == outcomes[1].object_ids
    resolved = application.objects.resolve_source_reference(
        tenant,
        SourceReferenceInput(
            source_instance_id="__tenant_identity__",
            namespace="verified_email",
            value="maya.chen@acme.com",
        ),
        principal,
    )
    assert resolved is not None
    assert (resolved.object_id,) == outcomes[0].object_ids


@pytest.mark.postgres
def test_verified_project_identity_outranks_weak_lexical_candidate(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    application = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        clock=FrozenClock(instant),
        entity_resolution_config=_config(
            EntityResolutionRuntimeActivation.QUALIFIED_ZERO_SEED
        ),
    )
    assert application.entity_resolution is not None
    principal = _principal(tenant)
    for source, source_type in (("company-jira", "jira"), ("company-github", "github")):
        application.evidence.register_source(
            source_descriptor(
                tenant,
                source,
                RevisionCapability.IMMUTABLE_EVENT,
            ).model_copy(update={"source_type": source_type})
        )
    lexical_candidate = application.objects.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PROJECT,
            canonical_name="Atlas",
        ),
        "register-unverified-atlas",
    ).object

    def annotated(
        source: str,
        item: str,
        content: str,
        surface: str,
    ) -> EvidenceCandidate:
        annotation = json.dumps(
            [
                {
                    "namespace": "verified_project_id",
                    "value": "acme/project-atlas",
                    "surface": surface,
                    "start": 0,
                    "end": len(surface),
                }
            ],
            separators=(",", ":"),
        )
        return candidate(tenant, source, item, "1", content=content).model_copy(
            update={"attributes": (("identity_annotations.v1", annotation),)}
        )

    outcomes = []
    for index, evidence_candidate in enumerate(
        (
            annotated("company-jira", "issue-1", "ATLAS-900 is ready.", "ATLAS-900"),
            annotated(
                "company-github",
                "repository-1",
                "acme/atlas released.",
                "acme/atlas",
            ),
        ),
        start=1,
    ):
        evidence = application.evidence.append(
            evidence_candidate,
            f"verified-project-append-{index}",
        ).evidence
        outcomes.append(
            application.entity_resolution.runtime.process(
                ProcessEvidenceResolutionRequest(
                    tenant_id=tenant,
                    evidence_id=evidence.evidence_id,
                    principal=principal,
                )
            ).receipt.outcomes[0]
        )

    assert outcomes[0].disposition == EntityResolutionRuntimeDisposition.PROMOTED
    assert outcomes[1].disposition == EntityResolutionRuntimeDisposition.EXACT_LINKED
    assert outcomes[0].object_ids == outcomes[1].object_ids
    assert outcomes[0].object_ids != (lexical_candidate.object_id,)


@pytest.mark.postgres
def test_zero_seed_runtime_contains_plain_name_and_records_no_mention(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    application = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        clock=FrozenClock(instant),
        entity_resolution_config=_config(
            EntityResolutionRuntimeActivation.QUALIFIED_ZERO_SEED
        ),
    )
    assert application.entity_resolution is not None
    principal = _principal(tenant)
    application.evidence.register_source(
        source_descriptor(
            tenant,
            "runtime-zero-seed-docs",
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": "document"})
    )
    named = application.evidence.append(
        candidate(
            tenant,
            "runtime-zero-seed-docs",
            "named",
            "1",
            content="Nora Vale joined.",
        ),
        "runtime-zero-seed-docs-named",
    ).evidence
    routine = application.evidence.append(
        candidate(
            tenant,
            "runtime-zero-seed-docs",
            "routine",
            "1",
            content="routine status remains unchanged.",
        ),
        "runtime-zero-seed-docs-routine",
    ).evidence

    named_result = application.entity_resolution.runtime.process(
        ProcessEvidenceResolutionRequest(
            tenant_id=tenant,
            evidence_id=named.evidence_id,
            principal=principal,
        )
    )
    routine_result = application.entity_resolution.runtime.process(
        ProcessEvidenceResolutionRequest(
            tenant_id=tenant,
            evidence_id=routine.evidence_id,
            principal=principal,
        )
    )

    assert named_result.receipt.outcomes[0].disposition == (
        EntityResolutionRuntimeDisposition.PROVISIONAL_OPEN
    )
    assert named_result.receipt.outcomes[0].object_ids == ()
    assert named_result.receipt.outcomes[0].provisional_identity_id is not None
    assert routine_result.receipt.outcomes == ()
    telemetry = application.entity_resolution.runtime_store.telemetry(tenant)
    assert telemetry.total_jobs == 2
    assert telemetry.total_observations == 1
    assert telemetry.open_provisionals == 1


@pytest.mark.postgres
def test_zero_seed_runtime_promotes_generic_project_after_independent_support(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    application = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        clock=FrozenClock(instant),
        entity_resolution_config=_config(
            EntityResolutionRuntimeActivation.QUALIFIED_ZERO_SEED
        ),
    )
    assert application.entity_resolution is not None
    principal = _principal(tenant)
    for source in ("project-docs-a", "project-docs-b"):
        application.evidence.register_source(
            source_descriptor(
                tenant,
                source,
                RevisionCapability.IMMUTABLE_EVENT,
            ).model_copy(update={"source_type": "document"})
        )

    outcomes = []
    for index, source in enumerate(
        ("project-docs-a", "project-docs-b", "project-docs-a"),
        start=1,
    ):
        evidence = application.evidence.append(
            candidate(
                tenant,
                source,
                f"nova-{index}",
                "1",
                content="Nova Bridge is blocked.",
            ),
            f"append-nova-{index}",
        ).evidence
        outcomes.append(
            application.entity_resolution.runtime.process(
                ProcessEvidenceResolutionRequest(
                    tenant_id=tenant,
                    evidence_id=evidence.evidence_id,
                    principal=principal,
                )
            ).receipt.outcomes[0]
        )

    assert [item.disposition for item in outcomes] == [
        EntityResolutionRuntimeDisposition.PROVISIONAL_OPEN,
        EntityResolutionRuntimeDisposition.PROVISIONAL_OPEN,
        EntityResolutionRuntimeDisposition.PROMOTED,
    ]
    assert outcomes[0].provisional_identity_id == outcomes[1].provisional_identity_id
    assert outcomes[1].provisional_identity_id == outcomes[2].provisional_identity_id
    assert len(outcomes[2].object_ids) == 1
    promoted = application.objects.get(tenant, outcomes[2].object_ids[0], principal)
    assert promoted is not None
    assert promoted.kind == ObjectKind.PROJECT
    assert promoted.canonical_name == "Nova Bridge"


@pytest.mark.postgres
def test_runtime_terminalizes_conflicting_review_constraints_as_rejected(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    principal = _principal(tenant)
    application = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        clock=FrozenClock(instant),
        entity_resolution_config=_config(
            EntityResolutionRuntimeActivation.QUALIFIED_CONTEXTUAL
        ),
    )
    assert application.entity_resolution is not None
    application.evidence.register_source(
        source_descriptor(
            tenant,
            "runtime-conflict-jira",
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": "jira"})
    )
    application.objects.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Wrongly Typed Account",
            source_reference=SourceReferenceInput(
                source_instance_id="runtime-conflict-jira",
                namespace="project_key",
                value="NOVA",
            ),
        ),
        "runtime-conflict-target",
    )
    evidence = application.evidence.append(
        candidate(
            tenant,
            "runtime-conflict-jira",
            "conflict",
            "1",
            content="NOVA-1 is blocked.",
        ),
        "runtime-conflict-evidence",
    ).evidence
    result = application.entity_resolution.runtime.process(
        ProcessEvidenceResolutionRequest(
            tenant_id=tenant,
            evidence_id=evidence.evidence_id,
            principal=principal,
        )
    )

    assert result.receipt.outcomes[0].disposition == (
        EntityResolutionRuntimeDisposition.REJECTED
    )
    assert result.receipt.outcomes[0].object_ids == ()
    current = application.objects.current_binding_for_mention(
        tenant,
        evidence.evidence_id,
        Mention(text="NOVA-1", start=0, end=6),
        principal,
    )
    assert current is not None
    assert current.resolution_kind == ResolutionKind.UNRESOLVED
    assert application.entity_resolution.runtime_store.telemetry(tenant).rejected == 1


@pytest.mark.postgres
def test_qualified_contextual_runtime_links_only_after_independent_support(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    application = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        clock=FrozenClock(instant),
        entity_resolution_config=_config(
            EntityResolutionRuntimeActivation.QUALIFIED_CONTEXTUAL
        ),
    )
    assert application.entity_resolution is not None
    principal = _principal(tenant)
    maya = application.objects.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
        ),
        "runtime-context-register-maya",
    ).object
    for source in ("runtime-context-a", "runtime-context-b", "runtime-context-current"):
        application.evidence.register_source(
            source_descriptor(
                tenant,
                source,
                RevisionCapability.IMMUTABLE_EVENT,
            ).model_copy(update={"source_type": "document"})
        )
    for source in ("runtime-context-a", "runtime-context-b"):
        support = application.evidence.append(
            candidate(
                tenant,
                source,
                "support",
                "1",
                content="Maya Chen approved the Atlas budget.",
            ),
            f"runtime-context-append-{source}",
        ).evidence
        application.entity_resolution.runtime.process(
            ProcessEvidenceResolutionRequest(
                tenant_id=tenant,
                evidence_id=support.evidence_id,
                principal=principal,
            )
        )
    current = application.evidence.append(
        candidate(
            tenant,
            "runtime-context-current",
            "current",
            "1",
            content="M. Chen approved the Atlas budget.",
        ),
        "runtime-context-append-current",
    ).evidence

    result = application.entity_resolution.runtime.process(
        ProcessEvidenceResolutionRequest(
            tenant_id=tenant,
            evidence_id=current.evidence_id,
            principal=principal,
        )
    )

    abbreviated = next(
        item
        for item in result.receipt.outcomes
        if item.disposition == EntityResolutionRuntimeDisposition.CONTEXTUAL_LINKED
    )
    assert abbreviated.object_ids == (maya.object_id,)
    assert abbreviated.candidate_set_id is not None
    assert abbreviated.shadow_receipt_id is not None


@pytest.mark.postgres
def test_runtime_recovers_component_receipts_and_rechecks_evidence_access(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    config = _config(EntityResolutionRuntimeActivation.EXACT_ONLY)
    fault = _FailOnceAt("after_runtime_exact_binding")
    application = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        clock=FrozenClock(instant),
        entity_resolution_config=config,
        entity_resolution_fault_injector=fault,
    )
    assert application.entity_resolution is not None
    authorized = _principal(tenant, compartments=frozenset({"secret"}))
    application.evidence.register_source(
        source_descriptor(
            tenant,
            "runtime-private",
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": "document"})
    )
    application.objects.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Nora Vale",
        ),
        "runtime-register-nora",
    )
    appended = application.evidence.append(
        candidate(
            tenant,
            "runtime-private",
            "private-1",
            "1",
            content="Nora Vale joined.",
            compartments=frozenset({"secret"}),
        ),
        "runtime-append-private",
    )
    request = ProcessEvidenceResolutionRequest(
        tenant_id=tenant,
        evidence_id=appended.evidence.evidence_id,
        principal=authorized,
    )

    with pytest.raises(_InjectedFailure, match="after_runtime_exact_binding"):
        application.entity_resolution.runtime.process(request)
    assert application.entity_resolution.runtime_store.telemetry(tenant).running_jobs == 1

    recovered = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        clock=FrozenClock(instant),
        entity_resolution_config=config,
    )
    assert recovered.entity_resolution is not None
    result = recovered.entity_resolution.runtime.process(request)
    assert result.receipt.outcomes[0].disposition == (
        EntityResolutionRuntimeDisposition.EXACT_LINKED
    )
    assert recovered.entity_resolution.runtime_store.telemetry(tenant).running_jobs == 0

    job_id = entity_resolution_runtime_job_id_for(
        tenant,
        appended.evidence.evidence_id,
        config.activation_id,
        config.activation_version,
    )
    unauthorized = _principal(tenant)
    assert recovered.entity_resolution.runtime_store.get_receipt(
        tenant,
        job_id,
        unauthorized,
    ) is None
    with pytest.raises(EvidenceNotAccessible, match="not visible"):
        recovered.entity_resolution.runtime.process(
            request.model_copy(update={"principal": unauthorized})
        )


@pytest.mark.postgres
def test_assimilation_claim_runs_er_before_provider_free_semantics(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    provider = ScriptedProvider((_no_change("provider-free ER ordering proof"),))
    config = _config(EntityResolutionRuntimeActivation.EXACT_ONLY)
    application = compose_runtime(
        connection_factory,
        provider,
        clock=FrozenClock(instant),
        entity_resolution_config=config,
    )
    assert application.entity_resolution is not None
    principal = _principal(tenant)
    application.evidence.register_source(
        source_descriptor(
            tenant,
            "runtime-assimilation",
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": "document"})
    )
    appended = application.evidence.append(
        candidate(
            tenant,
            "runtime-assimilation",
            "message-1",
            "1",
            content="Routine update.",
        ),
        "runtime-assimilation-append",
    )

    results = application.assimilation.run_once(
        tenant,
        principal,
        "runtime-assimilation-worker",
        limit=1,
    )

    assert len(results) == 1
    assert results[0].acknowledged is True
    job_id = entity_resolution_runtime_job_id_for(
        tenant,
        appended.evidence.evidence_id,
        config.activation_id,
        config.activation_version,
    )
    assert application.entity_resolution.runtime_store.get_receipt(
        tenant,
        job_id,
        principal,
    ) is not None
    assert len(provider.requests) == 1


@pytest.mark.postgres
def test_runtime_concurrency_and_source_revision_routing_are_replay_safe(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant: datetime,
    tenant: TenantId,
) -> None:
    config = _config(EntityResolutionRuntimeActivation.EXACT_ONLY)
    application = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        clock=FrozenClock(instant),
        entity_resolution_config=config,
    )
    assert application.entity_resolution is not None
    principal = _principal(tenant)
    application.evidence.register_source(
        source_descriptor(tenant, "runtime-revision").model_copy(
            update={"source_type": "document"}
        )
    )
    application.objects.register(
        RegisterObjectRequest(
            tenant_id=tenant,
            kind=ObjectKind.PERSON,
            canonical_name="Maya Chen",
        ),
        "runtime-revision-register-maya",
    )
    initial = application.evidence.append(
        candidate(
            tenant,
            "runtime-revision",
            "status",
            "1",
            order=1,
            content="Maya Chen joined.",
        ),
        "runtime-revision-append-1",
    )
    initial_request = ProcessEvidenceResolutionRequest(
        tenant_id=tenant,
        evidence_id=initial.evidence.evidence_id,
        principal=principal,
    )

    with ThreadPoolExecutor(max_workers=2) as pool:
        concurrent = tuple(
            pool.map(
                application.entity_resolution.runtime.process,
                (initial_request,) * 2,
            )
        )

    assert concurrent[0].receipt == concurrent[1].receipt
    revised = application.evidence.append(
        candidate(
            tenant,
            "runtime-revision",
            "status",
            "2",
            order=2,
            predecessor="1",
            content="Maya Chen signed off.",
        ),
        "runtime-revision-append-2",
    )
    scope = application.reconciliation.route_evidence_once(
        tenant,
        principal,
        "runtime-revision-worker",
    )

    assert scope is not None
    revised_job_id = entity_resolution_runtime_job_id_for(
        tenant,
        revised.evidence.evidence_id,
        config.activation_id,
        config.activation_version,
    )
    assert application.entity_resolution.runtime_store.get_receipt(
        tenant,
        revised_job_id,
        principal,
    ) is not None
    telemetry = application.entity_resolution.runtime_store.telemetry(tenant)
    assert telemetry.total_jobs == 2
    assert telemetry.running_jobs == 0


@pytest.mark.postgres
def test_reordered_zero_seed_batch_is_portable_and_database_preserved(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant: datetime,
    tenant: TenantId,
    tmp_path: Path,
) -> None:
    config = _config(EntityResolutionRuntimeActivation.QUALIFIED_ZERO_SEED)
    application = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        clock=FrozenClock(instant),
        entity_resolution_config=config,
    )
    assert application.entity_resolution is not None
    principal = _principal(tenant)
    application.evidence.register_source(
        source_descriptor(
            tenant,
            "runtime-scale-slack",
            RevisionCapability.IMMUTABLE_EVENT,
        ).model_copy(update={"source_type": "slack"})
    )
    appended = tuple(
        application.evidence.append(
            candidate(
                tenant,
                "runtime-scale-slack",
                f"message-{ordinal:02d}",
                "1",
                content=f"<@U{ordinal:03d}>",
            ),
            f"runtime-scale-append-{ordinal:02d}",
        ).evidence
        for ordinal in range(1, 13)
    )

    results = tuple(
        application.entity_resolution.runtime.process(
            ProcessEvidenceResolutionRequest(
                tenant_id=tenant,
                evidence_id=evidence.evidence_id,
                principal=principal,
            )
        )
        for evidence in reversed(appended)
    )

    assert all(
        result.receipt.outcomes[0].disposition
        == EntityResolutionRuntimeDisposition.PROMOTED
        for result in results
    )
    telemetry = application.entity_resolution.runtime_store.telemetry(tenant)
    assert telemetry.total_jobs == 12
    assert telemetry.promotions == 12
    export_path = tmp_path / "er-runtime.jsonl.gz"
    portable = export_tenant_state(connection_factory, tenant, export_path)
    assert portable.table_rows["entity_resolution.runtime_jobs"] == 12
    with gzip.open(export_path, "rt", encoding="utf-8") as stream:
        exported = tuple(json.loads(line) for line in stream)
    assert sum(
        item.get("schema") == "entity_resolution"
        and item.get("table") == "runtime_jobs"
        for item in exported
    ) == 12
    snapshot = dump_postgres_database(
        postgres_database_url,
        tmp_path / "er-runtime.dump",
    )
    assert snapshot.bytes > 0
