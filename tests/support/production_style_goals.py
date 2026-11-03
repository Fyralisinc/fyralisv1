"""Rich synthetic Goal data through native declaration, Question, Gap, Next and graph APIs.

This is deliberately authored demo support. It performs no transport/model/company call,
does not grant tools and never writes an invented release receipt or raw database row.
"""

from __future__ import annotations

import json
from pathlib import Path

from fyralis.app.goal_briefs import GoalBriefRefreshRequest, refresh_goal_brief
from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationGrant
from fyralis.app.goal_graph import GoalRelationWriteRequest, GoalRouteWriteRequest
from fyralis.foundation import ObjectId
from fyralis.objects import ObjectKind
from fyralis.semantic_loop import (
    AnswerCall,
    AnswerSegment,
    GoalGapAnswerDetails,
    GoalGapBrief,
    GoalGapCondition,
    GoalNextAction,
    GoalNextAnswer,
    GoalNextQuestion,
    GoalRelation,
    GoalRoute,
    SearchCall,
    SemanticTurnResponse,
)
from fyralis.semantic_loop.goal_gap import GoalGapIntervention
from fyralis.semantic_loop.goal_outcomes import GoalExpectationDraft
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object

SPECS = {
    "operating_review": {
        "title": "Prepare the Alpen operating review",
        "project": "Alpen operating review",
        "desired_state": (
            "Alpen's operating review has checked supplier, release, quality and customer evidence."
        ),
        "worker": "Preparer",
        "owner": "Preparer",
        "priority": "now",
        "position": (
            "The local operating packet is available, but release evidence and named "
            "approvals still need review. Preparer coordinates the six synthetic "
            "workstreams."
        ),
        "conditions": (
            (
                "Supplier evidence available",
                "satisfied",
                (
                    "The completed local supplier CSV contains five order lines with "
                    "accepted-quantity and due-date evidence; business review remains pending."
                ),
            ),
            (
                "Release evidence agrees",
                "blocked",
                "F-77 code identifies R3 while the current test record still names R2.",
            ),
            (
                "Accountable reviewers confirmed",
                "unknown",
                ("The release reviewer and onboarding owner have not accepted responsibility."),
            ),
            (
                "Operating review accepted",
                "unsatisfied",
                "Preparer has not accepted the complete operating packet.",
            ),
        ),
        "next": (
            "Review the release mismatch and the two overdue supplier lines before "
            "accepting the operating packet."
        ),
        "effect": (
            "Make the unresolved evidence and human decisions explicit before the operating review."
        ),
    },
    "supplier": {
        "title": "Review overdue supplier exceptions",
        "project": "Alpen supplier operations",
        "desired_state": (
            "Overdue supplier order exceptions are reconciled using accepted quantities"
            " and reviewed."
        ),
        "worker": "Priya Nair",
        "owner": "Preparer",
        "priority": "now",
        "position": (
            "PA has 6 kg and PE has 7 kg outstanding and overdue. PB is future-due; PC "
            "has no due date. Priya Nair prepares the local evidence and Preparer owns "
            "exception review."
        ),
        "conditions": (
            (
                "Accepted quantity governs completion",
                "satisfied",
                (
                    "The completed local supplier CSV uses accepted quantity, rather than "
                    "delivered quantity, to determine the outstanding amount."
                ),
            ),
            (
                "Due-date treatment is explicit",
                "satisfied",
                (
                    "Only past-due positive outstanding quantity is an exception; future and "
                    "unknown dates remain visible."
                ),
            ),
            (
                "Overdue exceptions reviewed",
                "unsatisfied",
                ("Preparer must review PA and PE; their combined outstanding amount is 13 kg."),
            ),
            (
                "Missing due date resolved",
                "unknown",
                "PC has 4 kg outstanding and no confirmed due date.",
            ),
        ),
        "next": (
            "Review PA and PE, then record whether to prioritize the overdue lines or "
            "resolve PC's missing due date first."
        ),
        "effect": (
            "Give the local exception list an explicit reviewed disposition without "
            "contacting a supplier."
        ),
        "authority": (
            "Within this synthetic fixture only, Preparer may choose past-due-first "
            "review or missing-date-first review. This grants no supplier message, "
            "purchase, capacity or delivery commitment."
        ),
    },
    "release": {
        "title": "Align F-77 release evidence",
        "project": "Alpen F-77 release",
        "desired_state": (
            "F-77 is ready for release review with matching code, test evidence and a "
            "named reviewer."
        ),
        "worker": "Leo Martin",
        "owner": "Preparer",
        "priority": "now",
        "position": (
            "Leo Martin maintains the local R3 code record. The available F-77 test "
            "record names R2 and the release reviewer is unconfirmed. Preparer "
            "coordinates the review choice; release is not approved."
        ),
        "conditions": (
            (
                "Code revision identified",
                "satisfied",
                "The local F-77 code record identifies revision R3.",
            ),
            (
                "Tests match the code",
                "blocked",
                "The current test record names R2; matching R3 evidence is required.",
            ),
            (
                "Reviewer accepts the handoff",
                "unknown",
                (
                    "The native reviewer field is missing. Preparer is the designated synthetic"
                    " reviewer, but an explicit Reviewer: Preparer reply is still required."
                ),
            ),
            (
                "Release packet reviewed",
                "unsatisfied",
                "The final R3 packet cannot be accepted until tests and reviewer agree.",
            ),
        ),
        "next": (
            "Prepare the current local F-77 evidence packet, request matching R3 tests "
            "and obtain the explicit Reviewer: Preparer reply."
        ),
        "effect": ("Resolve the exact missing reviewer and test evidence before release review."),
        "executable": True,
        "authority": (
            "Within this synthetic fixture only, Preparer may choose to review local R3"
            " evidence or hold the review. This is not permission to release, deploy, "
            "send a message or commit capacity."
        ),
    },
    "onboarding": {
        "title": "Complete the onboarding handoff",
        "project": "Alpen onboarding",
        "desired_state": (
            "New employees have complete source-linked onboarding guidance and a confirmed owner."
        ),
        "worker": "Ana",
        "owner": "Preparer",
        "priority": "next",
        "position": (
            "The local Word, PDF and Markdown handoffs preserve all 13 required clauses"
            " and name confirmed synthetic owner Ana. Preparer still needs the new "
            "employee's acknowledgement and access acceptance; local file completion is"
            " not business fulfillment."
        ),
        "conditions": (
            (
                "Original guidance preserved",
                "satisfied",
                "The controlled source contains all 13 required onboarding clauses.",
            ),
            (
                "Named owner confirmed",
                "satisfied",
                (
                    "The local synthetic handoff names confirmed owner Ana; this is not real "
                    "employee acceptance."
                ),
            ),
            (
                "All formats prepared",
                "satisfied",
                (
                    "The completed local Word, PDF and Markdown handoffs preserve all 13 "
                    "original clauses."
                ),
            ),
            (
                "Human delivery accepted",
                "unknown",
                (
                    "New employee acknowledgement has not been recorded; no real employee "
                    "delivery or acceptance is claimed."
                ),
            ),
            (
                "Access acceptance recorded",
                "unsatisfied",
                "The new employee has not confirmed required workspace access.",
            ),
        ),
        "next": (
            "Has the new employee acknowledged the 13-clause guidance and confirmed the"
            " required workspace access?"
        ),
        "effect": (
            "Separate verified local files and confirmed synthetic ownership from "
            "employee acknowledgement and access acceptance."
        ),
        "question": True,
    },
    "quality": {
        "title": "Review the operational quality checks",
        "project": "Alpen quality controls",
        "desired_state": (
            "The operating evidence passes independent checks and has a recorded quality review."
        ),
        "worker": "Maya Chen",
        "owner": "Preparer",
        "priority": "next",
        "position": (
            "Maya Chen owns the synthetic quality review. The local rules specify exact"
            " quantities, dates, source lineage and currentness. Preparer must make the"
            " exceptions visible; process-wide approval is not recorded."
        ),
        "conditions": (
            (
                "Quantity rules specified",
                "satisfied",
                ("Accepted quantities and exact ordered-minus-accepted arithmetic are specified."),
            ),
            (
                "Independent verification specified",
                "satisfied",
                (
                    "Native checks must verify complete original rows, units, status, lineage "
                    "and currentness."
                ),
            ),
            (
                "Human quality review recorded",
                "unsatisfied",
                "Maya Chen has not recorded a process-wide quality approval.",
            ),
            (
                "Unknowns disclosed",
                "unknown",
                "Missing dates, unconfirmed reviewers and ownership must remain explicit.",
            ),
        ),
        "next": (
            "Have Maya Chen review the accepted-quantity and date-boundary examples and"
            " record any remaining limitations."
        ),
        "effect": (
            "Separate native file correctness from human approval of the operating process."
        ),
    },
    "customer": {
        "title": "Prepare a grounded customer update",
        "project": "Alpen customer handoff",
        "desired_state": (
            "A customer update accurately reflects release readiness and contains no "
            "unsupported promise."
        ),
        "worker": "Ravi Shah",
        "owner": "Preparer",
        "priority": "next",
        "position": (
            "Ravi Shah owns the internal customer-update draft. Preparer supplies the "
            "release evidence. R3 tests and reviewer acceptance are unresolved, so no "
            "customer delivery date or release promise is approved."
        ),
        "conditions": (
            (
                "Internal drafter identified",
                "satisfied",
                "Ravi Shah owns preparation of the internal draft.",
            ),
            (
                "Release readiness supported",
                "blocked",
                "The F-77 R2/R3 test mismatch and reviewer gap prevent a readiness claim.",
            ),
            (
                "Commitment authorized",
                "unknown",
                "No customer delivery date, external send or release promise is approved.",
            ),
            (
                "Draft review completed",
                "unsatisfied",
                (
                    "Preparer and Ravi Shah must review the internal note before any later "
                    "delivery decision."
                ),
            ),
        ),
        "next": (
            "Prepare an internal customer note that names the R3 evidence gap and "
            "leaves delivery timing explicitly unknown."
        ),
        "effect": (
            "Make the customer discussion useful without fabricating readiness or commitments."
        ),
    },
}


class _GoalOnlyModel:
    def __init__(self, delegate, metadata):
        self.delegate, self.metadata = delegate, metadata
        self.responses = 0
        self.last_error = None

    def deliberate(self, request):
        try:
            return self._respond(request)
        except Exception as error:
            self.last_error = error
            raise

    def _respond(self, request):
        if not request.allow_goal_gap and request.goal_next_context is None:
            return self.delegate.deliberate(request)
        text = request.context.trigger.question or ""
        selected = [
            (text.index(spec["desired_state"]), key)
            for key, spec in SPECS.items()
            if spec["desired_state"] in text
        ]
        if not selected:
            raise ValueError("No authored synthetic assessment exists for this changed Goal")
        key = min(selected)[1]
        spec = SPECS[key]
        sources = [
            *request.context.visible_evidence,
            *(e for page in request.search_results for e in page.results.visible_evidence),
        ]
        source = next((e for e in sources if e.content == self.metadata["source_texts"][key]), None)
        if source is None:
            if "search_memory" not in {str(tool) for tool in request.allowed_tools}:
                raise ValueError("The synthetic Goal original was not delivered within scope")
            return SemanticTurnResponse(
                calls=(SearchCall(questions=("DEMO-GOAL-" + key + " " + spec["project"],)),)
            )
        self.responses += 1
        objects = {
            o.canonical_name: o.handle
            for context in (request.context, *(r.results for r in request.search_results))
            for o in context.resolved_objects
        }
        actor = objects.get(self.metadata["actor_name"])
        owner = objects.get(spec["worker"])
        conditions = tuple(
            GoalGapCondition(
                label=label,
                summary=summary,
                status=status,
                basis_evidence=(source.handle,),
                interventions=(
                    GoalGapIntervention(
                        person=actor,
                        kind="confirm" if status == "unknown" else "act",
                        reason=summary,
                        action=spec["next"],
                        intended_effect=spec["effect"],
                        priority=spec["priority"],
                        priority_reason=(
                            "The synthetic operating note requests this review; "
                            "no real deadline is asserted."
                        ),
                        basis_evidence=(source.handle,),
                    ),
                )
                if actor is not None and status != "satisfied"
                else (),
            )
            for label, status, summary in spec["conditions"]
        )
        proposal = None
        if request.goal_next_context is not None:
            focus = tuple(h for h in (actor or owner,) if h is not None)
            if spec.get("question"):
                if not focus:
                    raise ValueError("Synthetic Next requires its issued actor")
                recommendation = GoalNextQuestion(
                    purpose="factual",
                    question=spec["next"],
                    rationale=spec["position"],
                    materiality=spec["effect"],
                    resolution_need=(
                        "An explicit local reply supported by the matching current evidence."
                    ),
                    focus_objects=focus,
                    basis_evidence=(source.handle,),
                    novelty_reason=(
                        "This is an unanswered need in the controlled synthetic scenario."
                    ),
                )
            else:
                execution = next(
                    (
                        ref
                        for ref in request.goal_next_context.execution_bindings
                        if key == "release"
                        and ref.model_dump(mode="json") == self.metadata["release_execution"]
                    ),
                    None,
                )
                recommendation = GoalNextAction(
                    execution=execution,
                    statement=spec["next"],
                    intended_effect=spec["effect"],
                    rationale=spec["position"],
                    constraints=(
                        "Synthetic local recommendation only; no external send, release, purchase "
                        "or commitment."
                    ),
                    subject_handles=focus,
                    state_entry_version_ids=(),
                    capability_entry_version_ids=(),
                    basis_evidence=(source.handle,),
                    target_condition_ids=tuple(
                        c.condition_id
                        for c in request.goal_next_context.gap_conditions
                        if c.status != "satisfied"
                    ),
                    expectation=GoalExpectationDraft(
                        parent_effect=spec["effect"],
                        observation_basis=(
                            "A separately recorded local review, with unresolved limits retained."
                        ),
                        evaluation_horizon=None,
                    ),
                )
            proposal = GoalNextAnswer(status="ready", recommendation=recommendation)
        return SemanticTurnResponse(
            calls=(
                AnswerCall(
                    segments=(
                        AnswerSegment(
                            text=spec["position"]
                            + " "
                            + " ".join(item[2] for item in spec["conditions"]),
                            factual=True,
                            citation_handles=(source.handle,),
                        ),
                    ),
                    coverage_statement=(
                        "Authored synthetic demo originals only; company APIs and live models are "
                        "disconnected."
                    ),
                    goal_gap=GoalGapAnswerDetails(
                        brief=GoalGapBrief(
                            title=spec["title"],
                            position=spec["position"],
                            basis_evidence=(source.handle,),
                        ),
                        conditions=conditions,
                    )
                    if request.allow_goal_gap
                    else None,
                    goal_next=proposal,
                ),
            )
        )


def _configure(runtime, principal, metadata, *, read_only):
    owners = frozenset(metadata["owner_ids"])

    def allowed(actor, goal):
        return (
            actor == principal
            and str(goal.tenant_id) == metadata["tenant_id"]
            and str(goal.owner_object_id) in owners
        )

    runtime.goal_declarations._authorizer = lambda actor, owner: (
        GoalDeclarationGrant(actor_object_id=ObjectId(metadata["actor_id"]))
        if not read_only and actor == principal and str(owner) in owners
        else None
    )
    runtime.goal_gaps._reader_authorizer = allowed
    runtime.goal_gaps._authorizer = None if read_only else allowed
    runtime.goal_next._authorizer = None if read_only else allowed
    runtime.goal_graphs._reader_authorizer = allowed
    runtime.goal_graphs._authorizer = None if read_only else allowed
    prior = runtime.semantic_loop._model
    if isinstance(prior, _GoalOnlyModel):
        prior.metadata = metadata
    else:
        runtime.semantic_loop._model = _GoalOnlyModel(prior, metadata)


def install_production_style_goals(
    runtime, host, principal, seed, directory: Path, *, read_only=False
):
    "Install only this demo scope; saved installation never reseeds human changes."
    path = directory / "production-style-goals.json"
    if path.exists():
        final_path = directory / "production-style-goals-final.json"
        metadata = json.loads((final_path if final_path.exists() else path).read_text())
        if metadata["tenant_id"] != str(principal.tenant_id) or metadata["principal_id"] != str(
            principal.principal_id
        ):
            raise PermissionError("The rich demo belongs to its original synthetic scope")
        _configure(runtime, principal, metadata, read_only=read_only)
        return metadata
    if read_only:
        raise ValueError("A read-only rich demo requires saved installation metadata")
    directory.mkdir(parents=True, exist_ok=True)
    names = {"Preparer": seed.actor}
    for name in sorted({spec["worker"] for spec in SPECS.values()} - {"Preparer"}):
        names[name] = register_object(
            runtime.objects,
            principal.tenant_id,
            name,
            "rich-demo:person:" + name,
            kind=ObjectKind.PERSON,
        )
    projects = {
        key: register_object(
            runtime.objects,
            principal.tenant_id,
            spec["project"],
            "rich-demo:project:" + key,
            kind=ObjectKind.PROJECT,
        )
        for key, spec in SPECS.items()
    }
    metadata = {
        "format_version": 1,
        "tenant_id": str(principal.tenant_id),
        "principal_id": str(principal.principal_id),
        "actor_id": str(seed.actor.object_id),
        "actor_name": seed.actor.canonical_name,
        "people": {name: str(person.object_id) for name, person in names.items()},
        "owner_ids": sorted({str(names[spec["owner"]].object_id) for spec in SPECS.values()}),
        "goal_ids": {},
        "goal_titles": {key: spec["title"] for key, spec in SPECS.items()},
        "source_ids": {},
        "next_run_ids": {},
        "release_execution": next(
            (
                {
                    "capability": binding.capability.model_dump(mode="json"),
                    "binding_version": binding.version,
                }
                for binding in seed.bindings
                if any(step.tool.tool_id == "fixture.release.verify" for step in binding.step_tools)
            ),
            None,
        ),
        "source_texts": {},
        "source_summaries": {key: spec["position"] for key, spec in SPECS.items()},
        "home_cards": [],
        "project_ids": {key: str(project.object_id) for key, project in projects.items()},
        "meaning": (
            "Synthetic company stories and authored assessment/Next; no live model or "
            "company calls."
        ),
    }
    _configure(runtime, principal, metadata, read_only=False)
    for key, spec in SPECS.items():
        text = (
            f"SYNTHETIC DEMO-GOAL-{key}. Company: {seed.company.canonical_name}. "
            f"Project: {spec['project']}. Desired outcome: {spec['desired_state']} "
            f"Preparer coordinates this synthetic workstream and is an explicit participant. "
            f"{spec['worker']} is the named local counterpart. "
            f"Priority: {spec['priority']}. {spec['position']} "
            "Current demo status: "
            f"{'blocked' if key in {'operating_review', 'release', 'customer'} else 'moving'}. "
            + " ".join(summary for _, _, summary in spec["conditions"])
            + f" Next requested move: {spec['next']} Intended effect: {spec['effect']} "
            + spec.get(
                "authority",
                (
                    "Preparer may coordinate local demo review only; no external authority or "
                    "commitment is granted."
                ),
            )
            + (
                " All names, records and relationships are fictional demo data; no real "
                "employee acceptance is implied."
            )
        )
        source = commit_evidence(
            runtime.evidence,
            principal.tenant_id,
            source="production-style-demo-goals",
            item=key,
            content=text,
            compartments=principal.compartments,
            author="synthetic:alpen-demo",
            source_created_at=host.clock.now(),
            attributes=(("demo_scope", "production-style"), ("goal_key", key)),
        )
        bound = tuple(
            {
                item.object_id: item
                for item in (seed.company, projects[key], seed.actor, names[spec["worker"]])
            }.values()
        )
        bind_objects(runtime.objects, source, bound, principal)
        metadata["source_ids"][key] = str(source.evidence_id)
        metadata["source_texts"][key] = text
        metadata["home_cards"].append(
            {
                "key": key,
                "desired_state": spec["desired_state"],
                "source_query": "DEMO-GOAL-" + key,
                "title": spec["title"],
                "relationship": "You coordinate this synthetic workstream.",
                "priority": spec["priority"],
                "priority_reason": (
                    "The controlled operating note requests this review; no real deadline is "
                    "asserted."
                ),
                "status": "blocked"
                if key in {"operating_review", "release", "customer"}
                else "moving",
                "position": spec["position"],
                "next_move": spec["next"],
                "next_reason": spec["effect"],
                "relationship_quote": (
                    "Preparer coordinates this synthetic workstream and is an explicit participant."
                ),
                "priority_quote": f"Priority: {spec['priority']}.",
                "status_quote": spec["position"],
                "next_quote": spec["next"],
            }
        )
        declared = runtime.goal_declarations.create(
            principal,
            CreateGoalRequest(
                command_id="rich-demo:goal:" + key,
                owner_object_id=names[spec["owner"]].object_id,
                desired_state=spec["desired_state"],
                grounded_object_ids=(
                    projects[key].object_id,
                    seed.actor.object_id,
                    seed.company.object_id,
                ),
            ),
        )
        metadata["goal_ids"][key] = declared.goal.goal_id
    for child in ("supplier", "release", "onboarding", "quality", "customer"):
        runtime.goal_graphs.write_relation(
            principal,
            GoalRelationWriteRequest(
                command_id="rich-demo:operating-review:" + child,
                expected_version=0,
                relation=GoalRelation(
                    relation_id="rich-demo:operating-review:" + child,
                    parent_goal_id=metadata["goal_ids"]["operating_review"],
                    child_goal_id=metadata["goal_ids"][child],
                    relation_type="contributes_to",
                    rationale=(
                        "Declared synthetic operating-review planning; not proof of business "
                        "completion."
                    ),
                ),
            ),
        )
    runtime.goal_graphs.write_relation(
        principal,
        GoalRelationWriteRequest(
            command_id="rich-demo:customer-needs-release",
            expected_version=0,
            relation=GoalRelation(
                relation_id="rich-demo:customer-needs-release",
                parent_goal_id=metadata["goal_ids"]["customer"],
                child_goal_id=metadata["goal_ids"]["release"],
                relation_type="required_for",
                rationale="A supported release-readiness claim requires matching release evidence.",
            ),
        ),
    )
    runtime.goal_graphs.write_route(
        principal,
        GoalRouteWriteRequest(
            command_id="rich-demo:operating-route",
            expected_version=0,
            route=GoalRoute(
                route_id="rich-demo:operating-route",
                parent_goal_id=metadata["goal_ids"]["operating_review"],
                description=(
                    "Review original supplier exceptions, align release evidence, confirm "
                    "onboarding ownership and disclose customer limits."
                ),
                rationale=(
                    "A declared local planning route with separate human decisions and no "
                    "external execution."
                ),
                status="active",
                requirement_goal_ids=tuple(
                    metadata["goal_ids"][key] for key in ("supplier", "release", "onboarding")
                ),
            ),
        ),
    )
    for key, goal_id in metadata["goal_ids"].items():
        goal = runtime.goal_gaps.get(principal, goal_id, include_connections=False).goal
        try:
            result = refresh_goal_brief(
                runtime.goal_gaps,
                runtime.goal_next,
                principal,
                goal_id,
                GoalBriefRefreshRequest(
                    command_id="rich-demo:brief:" + key,
                    expected_goal_version_id=goal.version_id,
                ),
            )
        except Exception:
            error = runtime.semantic_loop._model.last_error
            if error is not None:
                raise error from None
            raise
        if result.refresh.status != "completed" or result.next_status != "completed":
            raise ValueError(f"Synthetic native Goal publication did not complete: {key}: {result}")
        metadata["next_run_ids"][key] = result.next_run_id
    path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n")
    # Only this in-memory first installation can perform the later setup pass.
    # Persisted/read-only startup must never silently refresh a human's Goals.
    return {**metadata, "_fresh_goal_setup": True}


def finalize_production_style_goals(
    runtime, host, principal, seed, context, directory: Path, *, read_only=False
):
    """Refresh authored setup after local Work captures its last original Evidence.

    Original assessment/Next/Work origins stay immutable. This is a separate,
    one-time demo setup stage, never an automatic saved-runtime repair.
    """
    path = directory / "production-style-goals-final.json"
    if (
        context["tenant_id"] != str(principal.tenant_id)
        or context["principal_id"] != str(principal.principal_id)
        or context["actor_id"] != str(seed.actor.object_id)
    ):
        raise PermissionError("The rich demo belongs to its original synthetic scope")
    if path.exists():
        metadata = json.loads(path.read_text())
        if (
            metadata["tenant_id"] != context["tenant_id"]
            or metadata["principal_id"] != context["principal_id"]
            or metadata["goal_ids"] != context["goal_ids"]
        ):
            raise PermissionError("Saved final Goal setup belongs to another synthetic scope")
        _configure(runtime, principal, metadata, read_only=read_only)
        return metadata
    if read_only or not context.get("_fresh_goal_setup"):
        return context

    # Preflight every Goal before issuing any command. A real human revision
    # makes this fixture stage inapplicable rather than becoming authored prose.
    goals = {}
    for key, goal_id in context["goal_ids"].items():
        goal = runtime.goal_gaps.get(principal, goal_id, include_connections=False).goal
        original = runtime.goal_next.read(principal, goal_id, context["next_run_ids"][key])
        if (
            goal.version_id != original.goal_version_id
            or goal.status != "active"
            or goal.desired_state != SPECS[key]["desired_state"]
        ):
            raise ValueError("Human Goal changes prevent demo setup finalization: " + key)
        goals[key] = goal

    metadata = {key: value for key, value in context.items() if key != "_fresh_goal_setup"}
    metadata["initial_next_run_ids"] = dict(context["next_run_ids"])
    metadata["next_run_ids"] = dict(context["next_run_ids"])
    metadata["final_assessment_ids"] = {}
    _configure(runtime, principal, metadata, read_only=False)
    for key, goal in goals.items():
        result = refresh_goal_brief(
            runtime.goal_gaps,
            runtime.goal_next,
            principal,
            goal.goal_id,
            GoalBriefRefreshRequest(
                command_id="rich-demo:final-brief:" + key,
                expected_goal_version_id=goal.version_id,
            ),
        )
        if result.refresh.status != "completed" or result.next_status != "completed":
            raise ValueError(f"Final synthetic Goal publication did not complete: {key}: {result}")
        metadata["next_run_ids"][key] = result.next_run_id
        metadata["final_assessment_ids"][key] = result.refresh.assessment_id

    # Re-read all six after the whole pass, not only the most recent release.
    for key, goal_id in metadata["goal_ids"].items():
        view = runtime.goal_gaps.get(principal, goal_id, include_connections=False)
        next_run = runtime.goal_next.read(principal, goal_id, metadata["next_run_ids"][key])
        if (
            view.current_gap.freshness != "current"
            or view.current_gap.assessment_id != metadata["final_assessment_ids"][key]
            or next_run.freshness != "current"
            or next_run.gap_assessment_id != view.current_gap.assessment_id
        ):
            raise ValueError("Final Goal/Next inputs are not current: " + key)
    path.write_text(json.dumps(metadata, indent=2, sort_keys=True) + "\n")
    return metadata
