"""Reviewed workflow evidence needs use the native inquiry and signed contact lifecycle."""

from __future__ import annotations

from collections.abc import Callable
from hashlib import sha256
from typing import TYPE_CHECKING, Any, cast

from fyralis.evidence import Evidence
from fyralis.foundation import (
    Clock,
    Contract,
    EvidenceId,
    ObjectId,
    PrincipalContext,
    PrincipalId,
    RunId,
    SourceInstanceId,
)
from fyralis.objects import ContextualBindEvidenceRequest, Mention
from fyralis.providers import decode_learning_effect
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import (
    CapabilityHumanQuestion,
    HumanInquiryNeed,
    HumanQuestionValue,
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningObservation,
    LearningSeedProposal,
    NativeLearningQuestion,
    ObjectLocalStateFormationContext,
    PostgresScientificLearningLoop,
    RunCapability,
    RunMode,
    ScientificLearningModel,
    SemanticRunRequest,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from fyralis.tools import canonical_json

if TYPE_CHECKING:
    from fyralis.app.capability_inquiries import HumanInquiryService
    from fyralis.app.company_work_installation import CompanyWorkInstallation
    from fyralis.app.compose import RuntimeApplication

ATTRIBUTE = "staff_workflow_evidence_need"


class EvidenceNeed(Contract):
    key: str
    company: ObjectId
    question: str
    resolution: str
    consequence: str
    recipient: PrincipalId | None = None
    actor: ObjectId | None = None
    resolved: bool

    def attributes(self, principal: PrincipalContext) -> tuple[tuple[str, str], ...]:
        return (
            (ATTRIBUTE, self.model_dump_json()),
            ("staff_workflow_evidence_need_key", self.key),
            ("staff_workflow_evidence_need_owner", str(principal.principal_id)),
        )

    def statement(self) -> str:
        statement = (
            "An accepted source now covers the evidence required by the inquiry. " + self.resolution
            if self.resolved
            else self.consequence
        )
        if self.actor and not self.resolved:
            statement += f" The reviewed workflow assigns this evidence to {self.actor}."
        return statement


def need_for(
    host: CompanyWorkInstallation,
    principal: PrincipalContext,
    *,
    key: tuple[object, ...],
    question: str,
    resolution: str,
    consequence: str,
    recipient: str | None,
    resolved: bool,
) -> EvidenceNeed:
    assert host.workflow_authoring_policy is not None and host.runtime is not None
    company = ObjectId(host.workflow_authoring_policy.provider_object_id)
    contact = None
    if recipient == str(principal.principal_id):
        contact = host.runtime.human_inquiries.contact_grant(principal, company)
        actor = contact.actor_object_id if contact is not None else None
    elif recipient and host.staff_questions:
        native_id = host.staff_questions.resource_id(recipient)
        choices = {
            ObjectId(ref.canonical_id)
            for candidate in host.references.candidates(principal)
            if (ref := candidate.reference).connection_id == host.connection_id
            and ref.native_kind == "staff_channel"
            and ref.native_id == native_id
            and ref.canonical_id is not None
            and host.references.current(principal, ref)
        }
        actor = next(iter(choices)) if len(choices) == 1 else None
    else:
        actor = None
    return EvidenceNeed(
        key=sha256(canonical_json(key).encode()).hexdigest(),
        company=company,
        question=question,
        resolution=resolution,
        consequence=consequence,
        recipient=PrincipalId(recipient) if recipient and actor else None,
        actor=actor,
        resolved=resolved,
    )


class WorkflowInquiryDecision:
    """Turn an already reviewed evidence need into the native typed investigation effect."""

    def __init__(self, need: EvidenceNeed | None, *, reply: Evidence | None = None):
        self.need, self.reply = need, reply

    def run_learning_pass_with_tools(
        self,
        discovery: LearningDiscoveryRequest,
        select: Callable[[LearningDiscoveryOutput], tuple[str, ...]],
        prepare: Callable[[str], NativeLearningQuestion],
        **_options: Any,
    ) -> None:
        target = discovery.human_need
        assert target is not None
        needs = set(target.source_entry_version_ids)
        inquiry = next(
            (
                item
                for item in discovery.resumable_investigations
                if item.investigation_id == target.resume_investigation_id
            ),
            None,
        )
        entries = {item.entry_version_id for item in discovery.frontier_entries}
        sources = tuple(sorted(needs & entries)) or (
            discovery.frontier_entries[0].entry_version_id,
        )
        (identifier,) = select(
            LearningDiscoveryOutput(
                seeds=(
                    LearningSeedProposal(
                        ordinal=1,
                        hypothesis=inquiry.question if inquiry else target.requested_outcome,
                        why_useful=target.materiality,
                        focus_object_ids=inquiry.focus_object_ids
                        if inquiry
                        else target.focus_object_ids,
                        source_entry_version_ids=sources,
                        resume_investigation_id=target.resume_investigation_id,
                    ),
                )
            )
        )
        tool = prepare(identifier)
        context = tool.current()
        entries_by_id = {
            item.entry_version_id: item
            for trajectory in context.trajectories
            for item in trajectory.entries
        }
        supports = [entries_by_id[i] for i in sorted(needs) if i in entries_by_id]
        if not supports:
            raise PermissionError("The reviewed evidence need has no authorized State support")
        observations = [
            LearningObservation(entry_version_id=item.entry_version_id, quote=item.statement)
            for item in supports
        ]
        if self.reply is not None and inquiry is None:
            payload: dict[str, Any] = {
                "decision": "no_candidate",
                "reason": "The signed reply arrived after source resolution.",
            }
        else:
            message = (
                "Signed employee report: " + self.reply.candidate.content
                if self.reply is not None
                else self.need.statement()
                if self.need
                else target.materiality
            )
            assert tool.explain is not None
            tool.explain(message)
            payload = {
                "decision": "resolve_investigation"
                if self.need and self.need.resolved
                else "investigation",
                "reason": message,
                "observations": [item.model_dump(mode="json") for item in observations],
            }
            if payload["decision"] == "investigation":
                if self.need is None:
                    assert inquiry is not None
                    next_needed = inquiry.next_needed or inquiry.resolution_need
                else:
                    next_needed = self.need.resolution
                payload.update(next_needed=next_needed, related_entry_version_ids=[])
                if self.need and not self.need.actor:
                    payload["next_needed"] += " Assign a responsible owner for this evidence."
                target_recipient = next(
                    (
                        item
                        for item in (context.question_recipients or ())
                        if self.need and item.object_id == self.need.actor
                    ),
                    None,
                )
                if self.need and self.reply is None and target_recipient:
                    routing = [
                        item.model_dump(mode="json")
                        for item in observations
                        if item.entry_version_id in target_recipient.state_entry_version_ids
                    ]
                    if routing:
                        payload["human_question"] = CapabilityHumanQuestion(
                            question=self.need.question,
                            condition=self.need.resolution,
                            recipient_object_id=target_recipient.object_id,
                            routing_reason="The reviewed workflow assigns this missing evidence to this owner.",
                            routing_observations=tuple(
                                LearningObservation.model_validate(row) for row in routing
                            ),
                            value=HumanQuestionValue(
                                expected_understanding=self.need.resolution,
                                why_it_matters=self.need.consequence,
                                why_ask_now="The accepted records do not supply the required evidence.",
                            ),
                        ).model_dump(mode="json")
                if inquiry is None:
                    assert tool.lookup_investigations is not None
                    tool.lookup_investigations(
                        {
                            "question": target.requested_outcome,
                            "resolution_need": payload["next_needed"],
                        }
                    )
                    payload["novelty_reason"] = (
                        "The reviewed workflow tracks this exact evidence obligation."
                    )
        current = tool.current()
        if current.capability_review_required and not current.capability_writes:
            payload["capability_review"] = {
                "disposition": "not_supported",
                "reason": "This accepted evidence need establishes a missing input for one record.",
                "observations": [observations[0].model_dump(mode="json")],
            }
        decoded, errors = decode_learning_effect({"result": payload}, current)
        if decoded is None:
            raise ValueError(f"Reviewed evidence need failed native validation: {errors}")
        settled = tool.submit(decoded)
        if settled.get("status") != "accepted":
            raise ValueError(f"Reviewed evidence need did not settle: {settled}")


def reviewed_loop(
    app: RuntimeApplication, model: WorkflowInquiryDecision, *, clock: Clock
) -> PostgresScientificLearningLoop:
    return PostgresScientificLearningLoop(
        app.connect,
        cast(ScientificLearningModel, model),
        app.object_states,
        app.learning,
        app.investigations,
        clock=clock,
        retrieval=app.retrieval,
        config=app.config,
    )


def _record_need_state(
    app: RuntimeApplication,
    principal: PrincipalContext,
    evidence: Evidence,
    subject: ObjectId,
    need: EvidenceNeed,
) -> str:
    key = "workflow-evidence-need:" + str(evidence.evidence_id)
    entry = key + ":1"
    run = RunId(key)
    text = need.statement()
    if need.actor and not need.resolved:
        content = evidence.candidate.content
        actor = str(need.actor)
        offset = content.find(actor)
        if offset < 0:
            raise PermissionError("The accepted workflow record does not name its configured owner")
        app.objects.bind(
            ContextualBindEvidenceRequest(
                tenant_id=principal.tenant_id,
                principal=principal,
                evidence_id=evidence.evidence_id,
                mention=Mention(text=actor, start=offset, end=offset + len(actor)),
                resolver_version="reviewed-workflow-evidence-owner-v1",
                selected_object_ids=(need.actor,),
                support_evidence_ids=(evidence.evidence_id,),
                expected_registry_version=app.objects.object_registry_version(principal.tenant_id),
            ),
            key + ":owner",
        )
    scope = app.retrieval.bootstrap(
        principal.tenant_id,
        principal,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=run,
            trigger_evidence_id=evidence.evidence_id,
            object_ids=(subject,),
        ),
    )
    (target,) = app.object_states.load(
        principal.tenant_id, principal, scope.snapshot, (subject,)
    ).targets
    head = (
        target.current
        if target.state_access_scope_digest == scope.snapshot.access_scope_digest
        else None
    )
    if head and entry in head.active_entry_version_ids:
        return entry
    dimension = "Workflow evidence need " + need.key
    predecessor = (
        next(
            (item for item in head.active_entries if item.dimension == dimension),
            None,
        )
        if head
        else None
    )
    obj = app.objects.get(principal.tenant_id, subject, principal)
    if obj is None:
        raise PermissionError("The reviewed record is unavailable")
    app.journal.begin_or_load(
        SemanticRunRequest(
            tenant_id=principal.tenant_id,
            semantic_run_id=run,
            principal=principal,
            mode=RunMode.ASSIMILATE,
            capabilities=frozenset({RunCapability.OBJECT_STATE}),
            context=scope,
        )
    )
    basis = (evidence.evidence_id,)
    grounded = (
        (subject,) if need.resolved or need.actor is None else tuple(sorted({subject, need.actor}))
    )
    mutation = make_object_local_state_entry_mutation(
        operation_ordinal=1,
        operation="revise" if predecessor else "add",
        dimension=dimension,
        entry_id=predecessor.entry_id if predecessor else key,
        entry_version=predecessor.entry_version + 1 if predecessor else 1,
        entry_version_id=entry,
        statement=text,
        basis_evidence_ids=basis,
        grounded_object_ids=grounded,
        predecessor_version_id=predecessor.entry_version_id if predecessor else None,
        close_disposition=None,
        close_reason=None,
    )
    app.object_states.apply_effects(
        principal.tenant_id,
        run,
        principal,
        (
            make_object_local_state_entry_effect(
                effect_ordinal=1,
                object_id=subject,
                expected_object_version=obj.object_version,
                expected_state_version=head.state_version if head else 0,
                expected_prior_effect_digest=head.effect_digest if head else None,
                supporting_evidence_ids=basis,
                grounded_object_ids=grounded,
                entry_mutations=(mutation,),
                active_entry_version_ids=tuple(
                    sorted(
                        {
                            *(head.active_entry_version_ids if head else ()),
                            entry,
                        }
                        - ({predecessor.entry_version_id} if predecessor else set())
                    )
                ),
                access_scope_digest=scope.snapshot.access_scope_digest,
                formation_context=ObjectLocalStateFormationContext(
                    turn_request_digest=sha256(evidence.candidate.content.encode()).hexdigest(),
                    model_evidence_ids=basis,
                    trigger_evidence_ids=basis,
                ),
            ),
        ),
    )
    return entry


def is_reviewed_workflow_question(
    service: HumanInquiryService,
    principal: PrincipalContext,
    need: HumanInquiryNeed,
    question_id: str,
) -> bool:
    # An ordinary Learning question can cite this same State. Only the workflow's own
    # durably issued command admits the provider-free reply interpretation.
    for entry in need.source_entry_version_ids:
        prefix, sep, token = entry.partition(":")
        if prefix != "workflow-evidence-need" or not sep:
            continue
        evidence = service._evidence.get(
            principal.tenant_id, EvidenceId(token.split(":")[0]), principal
        )
        if evidence is None:
            continue
        with service._connect() as connection:
            record = connection.execute(
                "SELECT a.attribute_value FROM evidence.document_revision_sections s "
                "JOIN evidence.document_revision_attributes a "
                "USING (tenant_id,source_instance_id,document_key,revision_key) "
                "WHERE s.tenant_id=%s AND s.evidence_id=%s AND a.attribute_key=%s",
                (str(principal.tenant_id), str(evidence.evidence_id), ATTRIBUTE),
            ).fetchone()
        if record:
            key = EvidenceNeed.model_validate_json(record[0]).key
            expected = service._review_run_id(principal, "workflow-need:" + key)
            if question_id.split(":seed:", 1)[0] == expected:
                return True
    return False


def process_workflow_evidence_needs(
    installation: CompanyWorkInstallation,
    app: RuntimeApplication,
    principal: PrincipalContext,
    source: SourceInstanceId,
) -> None:
    """Only one authorized poller can advance a reviewed workflow source at a time."""
    if installation.staff_cases is None or app.human_inquiry_worker is None:
        return
    lock = canonical_json(
        ("workflow-evidence-need", principal.tenant_id, principal.principal_id, source)
    )
    with app.connect() as connection, connection.transaction():
        (claimed,) = cast(
            tuple[Any, ...],
            connection.execute(
                "SELECT pg_try_advisory_xact_lock(hashtextextended(%s,0))",
                (lock,),
            ).fetchone(),
        )
        if not claimed:
            return
        candidates = connection.execute(
            """
            SELECT DISTINCT ON (k.attribute_value)
                k.attribute_value, a.attribute_value, s.evidence_id, sub.attribute_value
            FROM evidence.document_heads d
            JOIN evidence.document_revision_attributes a
              ON (a.tenant_id,a.source_instance_id,a.document_key,a.revision_key)
               = (d.tenant_id,d.source_instance_id,d.document_key,d.current_revision_key)
            JOIN evidence.document_revision_attributes k
              ON (k.tenant_id,k.source_instance_id,k.document_key,k.revision_key)
               = (a.tenant_id,a.source_instance_id,a.document_key,a.revision_key)
            JOIN evidence.document_revision_attributes owner
              ON (owner.tenant_id,owner.source_instance_id,owner.document_key,owner.revision_key)
               = (a.tenant_id,a.source_instance_id,a.document_key,a.revision_key)
            JOIN evidence.document_revision_attributes sub
              ON (sub.tenant_id,sub.source_instance_id,sub.document_key,sub.revision_key)
               = (a.tenant_id,a.source_instance_id,a.document_key,a.revision_key)
            JOIN evidence.document_revision_sections s
              ON (s.tenant_id,s.source_instance_id,s.document_key,s.revision_key)
               = (a.tenant_id,a.source_instance_id,a.document_key,a.revision_key)
            WHERE d.tenant_id=%s AND d.source_instance_id=%s AND a.attribute_key=%s
              AND k.attribute_key='staff_workflow_evidence_need_key'
              AND sub.attribute_key='staff_subscription_id'
              AND owner.attribute_key='staff_workflow_evidence_need_owner' AND owner.attribute_value=%s
            ORDER BY k.attribute_value,d.catalog_version DESC,s.evidence_id
            """,
            (str(principal.tenant_id), str(source), ATTRIBUTE, str(principal.principal_id)),
        ).fetchall()
        _advance_workflow_evidence_needs(installation, app, principal, candidates)


def _advance_workflow_evidence_needs(
    installation: CompanyWorkInstallation,
    app: RuntimeApplication,
    principal: PrincipalContext,
    candidates: list[tuple[str, str, str, str]],
) -> None:
    from fyralis.app.staff_case_monitor import admissions_paused

    cases = installation.staff_cases
    assert cases is not None
    service = app.human_inquiries
    # A new need can share the recipient of a question settled by the same import.
    # Settle known needs first so native duplicate-contact protection can admit the next one.
    reviewed = sorted(
        (
            (key, EvidenceNeed.model_validate_json(raw), identifier, subscription)
            for key, raw, identifier, subscription in candidates
        ),
        key=lambda item: not item[1].resolved,
    )
    for key, need, identifier, subscription in reviewed:
        if key != need.key or service.contact_grant(principal, need.company) is None:
            continue
        with cases._db(principal) as connection:
            spec, pin, paused = cases._subscription(connection, principal, subscription)
            if (
                paused
                or spec.ends_at <= installation.clock.now()
                or admissions_paused(
                    connection,
                    cases._owner(principal),
                    subscription,
                )
            ):
                continue
            cases._binding(principal, spec, pin)
        evidence = app.evidence.get(principal.tenant_id, EvidenceId(identifier), principal)
        if evidence is None:
            continue
        if need.recipient is not None and need.actor is not None and not need.resolved:
            recipient = principal.model_copy(update={"principal_id": need.recipient})
            grant = service.contact_grant(recipient, need.company)
            if (
                grant is None
                or grant.actor_object_id != need.actor
                or app.evidence.get(
                    principal.tenant_id,
                    EvidenceId(identifier),
                    recipient,
                )
                is None
            ):
                continue  # A restricted source can qualify later when its reviewed grant is restored.
        start = "workflow-need:" + key
        run = service._review_run_id(principal, start)
        with app.connect() as connection:
            issued = connection.execute(
                "SELECT terminal_outcome FROM semantic_runs.learning_seeds WHERE tenant_id=%s "
                "AND learning_run_id=%s AND status='completed'",
                (str(principal.tenant_id), str(run)),
            ).fetchone()
        inquiry = (
            issued[0]["investigation_ids"][0] if issued and issued[0]["investigation_ids"] else None
        )
        if need.resolved and (
            inquiry is None
            or inquiry
            not in app.investigations.current_open_ids(
                principal,
                (inquiry,),
            )
        ):
            continue
        if not need.resolved and inquiry is not None:
            # A crash can leave the canonical inquiry committed before its inbox projection.
            with app.connect() as connection:
                if (
                    connection.execute(
                        "SELECT 1 FROM semantic_runs.human_requests WHERE tenant_id=%s AND learning_run_id=%s",
                        (str(principal.tenant_id), str(run)),
                    ).fetchone()
                    is not None
                    or need.actor is None
                ):
                    continue
            saved = service._saved_requests(principal, run)
            if saved is not None and saved[0].human_need is not None:
                service.review(
                    principal,
                    saved[0].human_need,
                    start,
                    loop=reviewed_loop(
                        app, WorkflowInquiryDecision(need), clock=installation.clock
                    ),
                )
            continue
        with app.connect() as connection:
            sides = connection.execute(
                "SELECT DISTINCT o.object_id FROM objects.current_evidence_bindings b "
                "JOIN objects.evidence_binding_objects bo USING (tenant_id,binding_id) "
                "JOIN objects.objects o ON (o.tenant_id,o.object_id)=(bo.tenant_id,bo.object_id) "
                "WHERE b.tenant_id=%s AND b.evidence_id=%s AND o.object_kind='document'",
                (str(principal.tenant_id), identifier),
            ).fetchall()
        if len(sides) != 1:
            continue
        subject = ObjectId(sides[0][0])
        entry = _record_need_state(app, principal, evidence, subject, need)
        service.review(
            principal,
            HumanInquiryNeed(
                report_owner_object_id=need.company,
                requested_outcome=need.question,
                materiality=need.consequence,
                source_entry_version_ids=(entry,),
                focus_object_ids=(subject,),
                workflow_evidence_need_key=need.key,
                resume_investigation_id=inquiry,
            ),
            start + ":resolved:" + identifier if need.resolved else start,
            loop=reviewed_loop(app, WorkflowInquiryDecision(need), clock=installation.clock),
        )
