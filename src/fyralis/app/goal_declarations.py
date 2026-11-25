"""Authenticated explicit Goal declarations, atomically recorded without model inference."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import timedelta
from typing import Annotated, Any, cast

from psycopg import Connection
from pydantic import Field, TypeAdapter, model_validator

from fyralis.evidence import (
    EvidenceCandidate,
    EvidenceCommandConflict,
    EvidenceKind,
    EvidenceLedger,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import (
    AccessLabel,
    Clock,
    Contract,
    EvidenceId,
    HandleKind,
    ObjectId,
    PrincipalContext,
    RunHandle,
    RunId,
    SourceInstanceId,
    SystemClock,
)
from fyralis.objects import (
    AddSourceReferenceRequest,
    ContextualBindEvidenceRequest,
    EvidenceNotAccessible,
    Mention,
    ObjectAccessDenied,
    ObjectKind,
    ObjectRegistry,
    SourceReferenceInput,
)
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval, make_run_handle
from fyralis.semantic_loop import (
    AdmissionContext,
    GoalDisposition,
    GoalOperation,
    GoalStoreConflict,
    GoalSuccessCriterion,
    GoalUpdateCall,
    GoalVersion,
    IssuedEvidence,
    IssuedObject,
    PostgresGoalStore,
    PostgresRunJournal,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticRunOutcome,
    SemanticRunRequest,
    TriggerAccounting,
    TriggerSemanticDisposition,
    admit_goal_declaration,
    goal_digest,
)


class CreateGoalRequest(Contract):
    command_id: Annotated[str, Field(min_length=1, max_length=200)]
    owner_object_id: ObjectId
    desired_state: Annotated[str, Field(min_length=1, max_length=4000)]
    grounded_object_ids: Annotated[tuple[ObjectId, ...], Field(max_length=8)] = ()
    success_criteria: tuple[GoalSuccessCriterion, ...] = Field(
        default=(), max_length=8, exclude_if=lambda values: not values
    )

    @model_validator(mode="after")
    def meaningful(self) -> "CreateGoalRequest":
        if not self.command_id.strip() or not self.desired_state.strip():
            raise ValueError("Goal declaration and command ID must not be blank")
        if len(self.grounded_object_ids) != len(set(self.grounded_object_ids)):
            raise ValueError("Goal grounding must contain unique Objects")
        return self


class ReviseGoalRequest(Contract):
    command_id: Annotated[str, Field(min_length=1, max_length=200)]
    goal_id: Annotated[str, Field(min_length=1)]
    expected_version_id: Annotated[str, Field(min_length=1)]
    desired_state: Annotated[str, Field(min_length=1, max_length=4000)]
    grounded_object_ids: Annotated[tuple[ObjectId, ...], Field(max_length=8)] | None = None
    success_criteria: (
        Annotated[tuple[GoalSuccessCriterion, ...], Field(min_length=1, max_length=8)] | None
    ) = None

    @model_validator(mode="after")
    def meaningful(self) -> "ReviseGoalRequest":
        if not self.command_id.strip() or not self.desired_state.strip():
            raise ValueError("Goal revision and command ID must not be blank")
        if self.grounded_object_ids is not None and len(set(self.grounded_object_ids)) != len(
            self.grounded_object_ids
        ):
            raise ValueError("Goal grounding must contain unique Objects")
        return self


class GoalDeclarationGrant(Contract):
    """Server-owned, owner-specific permission and authenticated human attribution."""

    actor_object_id: ObjectId
    required_compartments: frozenset[str] = frozenset()


GoalDeclarationAuthorizer = Callable[[PrincipalContext, ObjectId], GoalDeclarationGrant | None]


class GoalDeclarationReceipt(Contract):
    goal: GoalVersion
    evidence_id: EvidenceId
    semantic_run_id: RunId
    replayed: bool = False


class GoalDeclarationDenied(PermissionError):
    pass


class GoalDeclarationConflict(ValueError):
    pass


class GoalDeclarationService:
    def __init__(
        self,
        connect: Callable[[], Connection[Any]],
        *,
        authorizer: GoalDeclarationAuthorizer | None = None,
        clock: Clock | None = None,
    ) -> None:
        self._connect = connect
        self._authorizer = authorizer
        self._clock = clock or SystemClock()

    def _authorize(self, principal: PrincipalContext, owner: ObjectId) -> GoalDeclarationGrant:
        grant = None if self._authorizer is None else self._authorizer(principal, owner)
        if grant is None or not grant.required_compartments <= principal.compartments:
            raise GoalDeclarationDenied("Goal declaration is not authorized")
        return grant

    def create(
        self, principal: PrincipalContext, request: CreateGoalRequest
    ) -> GoalDeclarationReceipt:
        grant = self._authorize(principal, request.owner_object_id)
        try:
            with self._connect() as connection, connection.transaction():
                connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")

                @contextmanager
                def borrowed() -> Iterator[Connection[Any]]:
                    yield connection

                # Existing repositories use context-managed factories; borrowing prevents inner
                # operations from committing/closing the owning transaction.
                result = self._create(cast(Any, borrowed), principal, request, grant)
                if self._authorize(principal, request.owner_object_id) != grant:
                    raise GoalDeclarationDenied("Goal declaration permission changed")
                return result
        except (EvidenceNotAccessible, ObjectAccessDenied) as error:
            raise GoalDeclarationDenied("Goal declaration Objects are not accessible") from error
        except (EvidenceCommandConflict, GoalStoreConflict) as error:
            raise GoalDeclarationConflict(
                "Goal declaration conflicts with its durable command"
            ) from error

    def create_in_transaction(
        self,
        connection: Connection[Any],
        principal: PrincipalContext,
        request: CreateGoalRequest,
    ) -> GoalDeclarationReceipt:
        """Create with a caller-owned origin write; never commits the caller's transaction."""
        grant = self._authorize(principal, request.owner_object_id)

        @contextmanager
        def borrowed() -> Iterator[Connection[Any]]:
            yield connection

        result = self._create(cast(Any, borrowed), principal, request, grant)
        if self._authorize(principal, request.owner_object_id) != grant:
            raise GoalDeclarationDenied("Goal declaration permission changed")
        return result

    def revise(
        self,
        principal: PrincipalContext,
        request: ReviseGoalRequest,
    ) -> GoalDeclarationReceipt:
        """Explicit new intent under the owner's grant; expected version prevents lost updates."""
        try:
            with self._connect() as connection, connection.transaction():
                connection.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")

                @contextmanager
                def borrowed() -> Iterator[Connection[Any]]:
                    yield connection

                connect = cast(Any, borrowed)
                store = PostgresGoalStore(connect, clock=self._clock)
                run_id = RunId(
                    "goal-revision:"
                    + goal_digest(
                        [
                            str(principal.tenant_id),
                            str(principal.principal_id),
                            request.command_id,
                        ]
                    )[:32]
                )
                prior = store.receipt_for_run(principal.tenant_id, principal, run_id)
                if prior is not None:
                    if len(prior.versions) != 1 or prior.versions[0].goal_id != request.goal_id:
                        raise GoalDeclarationConflict(
                            "Goal revision command belongs to another Goal"
                        )
                    previous = prior.versions[0]
                else:
                    context = PostgresRetrieval(connect, clock=self._clock).bootstrap(
                        principal.tenant_id,
                        principal,
                        BootstrapRequest(
                            mode=BootstrapMode.ANSWER,
                            scope_id=run_id,
                            question="Authorize explicit Goal revision.",
                        ),
                        in_write_transaction=True,
                    )
                    selected = store.load(
                        principal.tenant_id,
                        principal,
                        context.snapshot,
                        goal_ids=(request.goal_id,),
                    )
                    if len(selected.goals) != 1:
                        raise GoalDeclarationDenied("Goal is absent or inaccessible")
                    previous = selected.goals[0]
                    if (
                        previous.version_id != request.expected_version_id
                        or previous.status != "active"
                    ):
                        raise GoalDeclarationConflict(
                            "Goal revision requires the current active version"
                        )
                grant = self._authorize(principal, previous.owner_object_id)
                normalized = CreateGoalRequest(
                    command_id=request.command_id,
                    owner_object_id=previous.owner_object_id,
                    desired_state=request.desired_state,
                    success_criteria=request.success_criteria or previous.success_criteria,
                    grounded_object_ids=(
                        request.grounded_object_ids
                        if request.grounded_object_ids is not None
                        else tuple(
                            oid
                            for oid in previous.grounded_object_ids
                            if oid != previous.owner_object_id
                        )
                    ),
                )
                result = self._create(
                    connect,
                    principal,
                    normalized,
                    grant,
                    revision=previous,
                    revision_request=request,
                )
                if self._authorize(principal, previous.owner_object_id) != grant:
                    raise GoalDeclarationDenied("Goal revision permission changed")
                return result
        except (EvidenceNotAccessible, ObjectAccessDenied) as error:
            raise GoalDeclarationDenied("Goal revision Objects are not accessible") from error
        except (EvidenceCommandConflict, GoalStoreConflict) as error:
            raise GoalDeclarationConflict(
                "Goal revision conflicts with its durable command"
            ) from error

    def _create(
        self,
        connect: Any,
        principal: PrincipalContext,
        request: CreateGoalRequest,
        grant: GoalDeclarationGrant,
        *,
        revision: GoalVersion | None = None,
        revision_request: ReviseGoalRequest | None = None,
    ) -> GoalDeclarationReceipt:
        ledger = EvidenceLedger(connect, clock=self._clock)
        objects = ObjectRegistry(connect, ledger, clock=self._clock)
        store = PostgresGoalStore(connect, clock=self._clock)
        journal = PostgresRunJournal(connect, clock=self._clock)
        retrieval = PostgresRetrieval(connect, clock=self._clock)
        tenant = principal.tenant_id
        grounded = tuple(sorted({request.owner_object_id, *request.grounded_object_ids}, key=str))
        selected = tuple(sorted({grant.actor_object_id, *grounded}, key=str))
        canonical = {oid: objects.get(tenant, oid, principal) for oid in selected}
        if any(obj is None or obj.object_id != oid for oid, obj in canonical.items()):
            raise GoalDeclarationDenied("Goal declaration Objects are not accessible")
        selected_objects = {oid: obj for oid, obj in canonical.items() if obj is not None}
        actor = selected_objects[grant.actor_object_id]
        assert actor is not None
        if actor.kind != ObjectKind.PERSON:
            raise GoalDeclarationDenied("Goal declarations require an authenticated Person")
        if (
            selected_objects[request.owner_object_id].kind == ObjectKind.PERSON
            and request.owner_object_id != grant.actor_object_id
        ):
            raise GoalDeclarationDenied(
                "Personal Goal requires its owner's authenticated declaration"
            )
        command = ("goal-revision:" if revision is not None else "goal-declaration:") + goal_digest(
            [str(tenant), str(principal.principal_id), request.command_id]
        )[:32]
        run_id = RunId(command)
        goal_id = (
            revision.goal_id
            if revision is not None
            else "goal:" + goal_digest([str(tenant), str(run_id), 1])[:32]
        )
        prior = store.receipt_for_run(tenant, principal, run_id)
        source_id = SourceInstanceId("fyralis:human-goal-declarations:v1")
        descriptor = SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=source_id,
            descriptor_version=1,
            source_type="human_goal_declaration",
            semantic_role="explicit desired outcome",
            authority_notes="Authenticated human declaration; no claim that the outcome is true.",
            freshness_notes="Immutable declaration event; Goal versions carry later lifecycle.",
            revision_capability=RevisionCapability.IMMUTABLE_EVENT,
        )
        ledger.register_source(descriptor)
        # IDs are explicit selection metadata, not inferred mentions. No mutable names or caller
        # timestamps enter the original payload, so retries survive renames and clock changes.
        content = (
            request.desired_state + "\n\nDeclared owner Object: " + str(request.owner_object_id)
        )
        if request.success_criteria:
            content += (
                "\n\nDeclared success criteria:\n"
                + TypeAdapter(tuple[GoalSuccessCriterion, ...])
                .dump_json(request.success_criteria)
                .decode()
            )
        if revision_request is not None:
            content += "\nExplicit revision of Goal: " + revision_request.goal_id
            content += "\nPrevious Goal version: " + revision_request.expected_version_id
        content += "\nDeclared by Person Object: " + str(grant.actor_object_id)
        content += "\nSelected Object IDs:\n" + "\n".join(str(oid) for oid in selected)
        candidate = EvidenceCandidate(
            tenant_id=tenant,
            source_instance_id=source_id,
            source_item_key=command,
            revision_key="declaration-v1",
            kind=EvidenceKind.EVENT,
            content=content,
            author_locator="person-object:" + str(grant.actor_object_id),
            source_locator="fyralis://goal-declarations/" + command,
            access=AccessLabel(
                tenant_id=tenant,
                required_compartments=principal.compartments | grant.required_compartments,
            ),
            attributes=(
                ("declaration_request_digest", goal_digest(revision_request or request)),
                ("authenticated_principal_id", str(principal.principal_id)),
                ("declarer_object_id", str(grant.actor_object_id)),
                ("owner_object_id", str(request.owner_object_id)),
                ("desired_state", request.desired_state),
            ),
        )
        evidence = ledger.append_for_identity(candidate, command).evidence
        if prior is not None:
            if len(prior.versions) != 1 or prior.versions[0].supporting_evidence_ids != (
                evidence.evidence_id,
            ):
                raise GoalDeclarationConflict("Goal declaration command receipt differs")
            return GoalDeclarationReceipt(
                goal=prior.versions[0],
                evidence_id=evidence.evidence_id,
                semantic_run_id=run_id,
                replayed=True,
            )
        objects.add_source_reference(
            AddSourceReferenceRequest(
                tenant_id=tenant,
                object_id=grant.actor_object_id,
                source_reference=SourceReferenceInput(
                    source_instance_id=source_id,
                    namespace="author",
                    value="person-object:" + str(grant.actor_object_id),
                ),
            ),
            command + ":author",
        )
        bindings = []
        for oid in selected:
            start = content.rindex(str(oid))
            binding = objects.bind(
                ContextualBindEvidenceRequest(
                    tenant_id=tenant,
                    evidence_id=evidence.evidence_id,
                    mention=Mention(text=str(oid), start=start, end=start + len(str(oid))),
                    resolver_version="explicit-goal-selection-v1",
                    principal=principal,
                    selected_object_ids=(oid,),
                    support_evidence_ids=(evidence.evidence_id,),
                    expected_registry_version=objects.object_registry_version(tenant),
                ),
                command + ":bind:" + str(oid),
            )
            bindings.append(binding.binding.binding_id)
        context = retrieval.bootstrap(
            tenant,
            principal,
            BootstrapRequest(
                mode=BootstrapMode.ASSIMILATION,
                scope_id=run_id,
                trigger_evidence_id=evidence.evidence_id,
            ),
            in_write_transaction=True,
        )

        def handle(kind: HandleKind, value: str) -> RunHandle:
            return make_run_handle(tenant, context.snapshot, kind, value)

        evidence_handle = handle(HandleKind.EVIDENCE, str(evidence.evidence_id))
        admission = AdmissionContext(
            tenant_id=tenant,
            semantic_run_id=run_id,
            principal=principal,
            object_registry_version=context.snapshot.object_cutoff_version,
            current_binding_ids=tuple(bindings),
            evidence=(
                IssuedEvidence(
                    handle=evidence_handle,
                    evidence_id=evidence.evidence_id,
                    bound_object_ids=selected,
                    author_object_id=grant.actor_object_id,
                ),
            ),
            objects=tuple(
                IssuedObject(
                    handle=handle(HandleKind.OBJECT, str(oid)),
                    object_id=oid,
                    kind=selected_objects[oid].kind,
                )
                for oid in selected
            ),
            trigger_evidence_handles=(evidence_handle,),
        )
        if revision is None:
            operation = admit_goal_declaration(
                GoalUpdateCall(
                    operation="add",
                    owner=handle(HandleKind.OBJECT, str(request.owner_object_id)),
                    desired_state=request.desired_state,
                    grounded_objects=tuple(handle(HandleKind.OBJECT, str(oid)) for oid in grounded),
                    basis_evidence=(evidence_handle,),
                    reason="Explicit authenticated human declaration.",
                ),
                admission,
            )
        else:
            operation = GoalOperation(
                goal_id=revision.goal_id,
                operation="revise",
                ordinal=1,
                expected_version=revision.version,
                owner_object_id=revision.owner_object_id,
                desired_state=request.desired_state,
                grounded_object_ids=grounded,
                operation_evidence_ids=(evidence.evidence_id,),
                supporting_evidence_ids=(evidence.evidence_id,),
                reason="Explicit authenticated revision of desired outcome.",
                access_scope_digest=context.snapshot.access_scope_digest,
            )
        if request.success_criteria:
            operation = GoalOperation.model_validate(
                operation.model_dump() | {"success_criteria": request.success_criteria}
            )
        frozen_goals = store.load(tenant, principal, context.snapshot, goal_ids=(goal_id,))
        run_request = SemanticRunRequest(
            tenant_id=tenant,
            semantic_run_id=run_id,
            principal=principal,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
            context=context,
            config=SemanticExecutionConfig(
                provider_id="external-goal-declaration", model_version="human-v1"
            ),
        )
        journal.begin_or_load(run_request)
        with journal.claim(run_request) as lease:
            journal.record_goal_context(run_request, lease, frozen_goals)
            journal.record_goal_disposition(
                run_request,
                lease,
                GoalDisposition(
                    operations=(operation,),
                    scope_object_ids=grounded,
                    trigger_evidence_ids=(evidence.evidence_id,),
                    visibility_evidence_ids=(evidence.evidence_id,),
                ),
            )
            if self._authorize(principal, request.owner_object_id) != grant:
                raise GoalDeclarationDenied("Goal declaration permission changed")
            receipt = store.apply(
                tenant,
                run_id,
                principal,
                (operation,),
                expected_publication_sequence=frozen_goals.publication_sequence,
                explicit_criteria=True,
            )
            journal.mark_terminal(
                run_request,
                lease,
                SemanticRunOutcome(
                    tenant_id=tenant,
                    semantic_run_id=run_id,
                    mode=RunMode.ASSIMILATE,
                    disposition=SemanticDisposition.COMPLETED_WITH_WRITES,
                    semantic_calls=0,
                    searches=0,
                    repairs=0,
                    goal_receipt=receipt,
                    trigger_accounting=(
                        TriggerAccounting(
                            evidence_id=evidence.evidence_id,
                            disposition=TriggerSemanticDisposition.CONTRIBUTED,
                        ),
                    ),
                ),
            )
        events = ledger.claim_identity_sources(
            tenant, (evidence.evidence_id,), command, self._clock.now() + timedelta(minutes=1)
        )
        if len(events) != 1:
            raise GoalDeclarationConflict("Goal declaration source route cannot be acknowledged")
        ledger.acknowledge_outbox(tenant, events[0].event_id, command)
        return GoalDeclarationReceipt(
            goal=receipt.versions[0], evidence_id=evidence.evidence_id, semantic_run_id=run_id
        )
