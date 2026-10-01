"""Explicit fresh-source shared conversation; ordinary ingestion defaults are unchanged."""

import copy
import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from functools import partial
from time import monotonic
from typing import Any, Protocol, TypeVar, cast
from uuid import uuid4

from pydantic import ValidationError

from fyralis.app.compose import RuntimeApplication
from fyralis.app.shared_identity import SharedIdentitySource
from fyralis.evidence import EvidenceRouteEvent
from fyralis.foundation import EvidenceId, HandleKind, ObjectId, PrincipalContext, RunHandle
from fyralis.objects import (
    IdentityCandidate,
    IdentityContext,
    IdentityModelOutput,
    IdentityOutput,
    IdentityProposal,
    IdentitySupport,
    IdentityValidationError,
    ObjectKind,
    normalize_alias,
)
from fyralis.providers import (
    IdentityBatchDecisions,
    IdentityBatchLookup,
    IdentityWireBatchDecisions,
    compact_identity_context,
)
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    ContextBundle,
    RetrievalBudget,
    RetrievalBudgetExceeded,
    RetrievalSnapshot,
    SearchRequest,
    anchors_from_contexts,
    make_run_handle,
)
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    GoalLookupExecutor,
    GoalLookupReceipt,
    InlineSearchExecutor,
    InlineSearchQuestions,
    InlineSearchResult,
    InvestigationLookupModel,
    LocalProposalRepairError,
    ObjectLocalStateEntryHandle,
    PreparedGoalLookupResult,
    PreparedIdentityContext,
    PriorSearch,
    RunCapability,
    RunMode,
    SemanticDisposition,
    SemanticExecutionConfig,
    SemanticHostDefect,
    SemanticModelPreflightError,
    SemanticRunLeaseLost,
    SemanticRunRequest,
    SemanticTurnRequest,
    SemanticTurnResponse,
    ToolRejection,
    compact_search_results,
    compile_reconciliation,
    reconciliation_request,
    verify_goal_lookup_receipt,
)
from fyralis.workflows import (
    AssimilationBatch,
    AssimilationBatchWorkResult,
    AssimilationStatus,
    SharedIdentitySessions,
)

_IdentitySupportEnvelope = TypeVar(
    "_IdentitySupportEnvelope",
    IdentityBatchDecisions,
    IdentityWireBatchDecisions,
    IdentityModelOutput,
)


class SharedBatchModel(Protocol):
    def reconcile_identity_batch(
        self,
        request: SemanticTurnRequest,
        sources: list[dict[str, Any]],
        execute_search: InlineSearchExecutor,
        apply_batch: Callable[
            [IdentityBatchDecisions | IdentityWireBatchDecisions], dict[str, Any]
        ],
        lookup_batch: Callable[[IdentityBatchLookup], dict[str, Any]],
        current_turn: Callable[[], SemanticTurnRequest],
        lookup_investigations: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        lookup_goals: GoalLookupExecutor | None = None,
        state_checkpoint: Callable[[dict[str, Any]], None] | None = None,
        restored_state: dict[str, Any] | None = None,
    ) -> BeliefReconciliationOutput: ...


def _digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def _link_initial_candidates(
    card: dict[str, Any],
    by_selector: dict[str, dict[str, Any]],
    issued_handles: dict[str, str],
) -> None:
    """Define each source-local selector once; use the global Object catalog when issued."""
    card["candidate_links"] = [
        {"selector": selector, "object": issued_handles[selector]}
        if selector in issued_handles
        else choice
        for selector, choice in by_selector.items()
    ]
    for field in ("initial_exact_candidates", "initial_affiliation_candidates"):
        if field in card:
            card[field] = [choice["selector"] for choice in card[field]]
    for source_card in (card["trigger"], *card["context"]):
        if "author_candidate" in source_card:
            source_card["author_candidate"] = source_card["author_candidate"]["selector"]
        for prior in source_card.get("prior_bindings", ()):
            prior["candidates"] = [choice["selector"] for choice in prior["candidates"]]


class _IdentityTargetErrors(IdentityValidationError):
    def __init__(self, issues: list[dict[str, Any]]) -> None:
        super().__init__("identity target is not an issued source-specific selector")
        self.issues = issues


class _AtomicJointRejected(ValueError):
    def __init__(self, feedback: dict[str, Any]) -> None:
        super().__init__(str(feedback.get("error", "joint decision rejected")))
        self.feedback = feedback


def _canonical_repair_feedback(turn: SemanticTurnRequest) -> dict[str, Any]:
    """Return the runtime's actionable rejection instead of hiding its repair scope."""
    scope = turn.repair_scope
    if scope is None:
        raise SemanticHostDefect("atomic_joint_unexpected_runtime_continuation")
    return {
        "code": "canonical_semantic_repair",
        "path": "response",
        "issues": [issue.code for issue in scope.issues],
        "invalid_calls": [
            {"ordinal": ordinal, "call": call.model_dump(mode="json")}
            for ordinal, call in zip(scope.original_ordinals, scope.invalid_calls, strict=True)
        ],
    }


def _localize_semantic_feedback(
    feedback: dict[str, Any],
    response: SemanticTurnResponse,
    normalized: dict[str, Any],
    proposal: dict[str, Any],
    lookup_investigations: Callable[[dict[str, Any]], dict[str, Any]],
) -> dict[str, Any]:
    """Map rejected canonical call ordinals to original joint-proposal rows.

    Only a complete, unambiguous map enables row review. The canonical validator
    still checks the assembled proposal; unsupported scopes use full repair.
    """
    for diagnostic in feedback.get("errors", []):
        try:
            rejection = json.loads(diagnostic)
        except (ValueError, TypeError):
            continue
        if isinstance(rejection, dict) and rejection.get("issues"):
            issues = rejection["issues"]
            targets = []
            for issue in issues:
                parts = issue.get("path", "").split("/")
                if (
                    len(parts) >= 4
                    and parts[1:3] == ["response", "goal_updates"]
                    and parts[3].isdigit()
                ):
                    index = int(parts[3])
                    if index < len(proposal.get("response", {}).get("goal_updates", [])):
                        goal_target = {"path": "/".join(parts[:4]), "kind": "goal_row"}
                        if goal_target not in targets:
                            targets.append(goal_target)
            return {
                **feedback,
                "issues": issues,
                "targets": targets,
                "errors": [issue["message"] for issue in issues],
            }
    ordinals: list[int] = []
    if feedback.get("code") == "canonical_semantic_repair":
        ordinals = [item["ordinal"] for item in feedback.get("invalid_calls", [])]
    elif feedback.get("code") == "canonical_admission_rejected":
        errors = feedback.get("errors", [])
        if len(errors) == 1:
            match = re.fullmatch(r"semantic_repair\[([0-9,]+)\]\|.+", errors[0])
            if match:
                ordinals = [int(value) for value in match.group(1).split(",")]
    if not ordinals or len(set(ordinals)) != len(ordinals):
        return feedback
    bound = normalized.get("response", {})
    raw = proposal.get("response", {})
    if not isinstance(bound, dict) or not isinstance(raw, dict):
        return feedback
    keys = ("objects", "goal_updates", "open_investigations", "investigation_decisions")
    if any(
        not isinstance(bound.get(key, []), list)
        or not isinstance(raw.get(key, []), list)
        or len(bound.get(key, [])) != len(raw.get(key, []))
        for key in keys
    ):
        return feedback
    calls = response.calls
    rows: dict[str, list[dict[str, int]]] = {
        "object_sections": [],
        "goal_rows": [],
        "opening_rows": [],
        "decision_rows": [],
    }
    for ordinal in ordinals:
        if ordinal < 1 or ordinal > len(calls):
            return feedback
        call = calls[ordinal - 1]
        tool = call.tool
        if tool == "update_object_state":
            matches = [
                index
                for index, item in enumerate(bound.get("objects", []))
                if item.get("object") == cast(Any, call).object.token
            ]
            if len(matches) != 1:
                return feedback
            target, index = "object_sections", matches[0]
        elif tool in {"update_goal", "open_investigation"}:
            key = "goal_updates" if tool == "update_goal" else "open_investigations"
            target = "goal_rows" if tool == "update_goal" else "opening_rows"
            positions = [i for i, item in enumerate(calls) if item.tool == tool]
            index = positions.index(ordinal - 1)
            if len(positions) != len(bound.get(key, [])):
                return feedback
        elif tool in {"continue_investigation", "resolve_investigation", "reject_investigation"}:
            matches = [
                index
                for index, item in enumerate(bound.get("investigation_decisions", []))
                if item.get("investigation") == cast(Any, call).investigation.token
            ]
            if len(matches) != 1:
                return feedback
            target, index = "decision_rows", matches[0]
        else:
            return feedback
        row = {"index": index}
        if row not in rows[target]:
            rows[target].append(row)
    candidate_context = []
    for row in rows["opening_rows"]:
        opening = bound["open_investigations"][row["index"]]
        try:
            result = lookup_investigations(
                {
                    "question": opening["question"],
                    "resolution_need": opening["resolution_need"],
                    "focus_objects": opening["focus_objects"],
                    "limit": 50,
                }
            )
        except (ValueError, KeyError, TypeError):
            return feedback
        if result.get("next_offset") is not None:
            return feedback
        candidate_context.append({"index": row["index"], "items": result["items"]})
    return {**feedback, "semantic_rows": rows, "investigation_candidates": candidate_context}


def _validation_targets(error: Exception, proposal: dict[str, Any]) -> list[dict[str, str]]:
    """Keep a validator's exact existing row path when it supplied one."""
    from fyralis.providers import joint_repair_target_value as target_value

    paths: list[dict[str, str]] = []
    if isinstance(error, ValidationError):
        for issue in error.errors():
            loc = tuple(issue["loc"])
            if loc[:1] == ("response",):
                loc = loc[1:]
            if len(loc) >= 5 and loc[:1] == ("sources",) and isinstance(loc[1], int):
                if loc[2:4] == ("decisions", "proposals") and isinstance(loc[4], int):
                    paths.append(
                        {
                            "path": (
                                f"/identity_batch/sources/{loc[1]}/decisions/proposals/{loc[4]}"
                            ),
                            "kind": "identity_proposal",
                        }
                    )
            elif len(loc) >= 2 and loc[:1] == ("objects",) and isinstance(loc[1], int):
                if len(loc) >= 4 and loc[2] == "beliefs" and isinstance(loc[3], int):
                    paths.append(
                        {
                            "path": f"/response/objects/{loc[1]}/beliefs/{loc[3]}",
                            "kind": "state_belief",
                        }
                    )
                elif len(loc) >= 4 and loc[2] == "remove" and isinstance(loc[3], int):
                    paths.append(
                        {
                            "path": f"/response/objects/{loc[1]}/remove/{loc[3]}",
                            "kind": "state_remove",
                        }
                    )
                elif len(loc) >= 3 and loc[2] == "object":
                    paths.append(
                        {
                            "path": f"/response/objects/{loc[1]}/object",
                            "kind": "object_owner",
                        }
                    )
                else:
                    paths.append({"path": f"/response/objects/{loc[1]}", "kind": "object_row"})
            elif len(loc) >= 2 and loc[0] == "goal_updates" and isinstance(loc[1], int):
                paths.append({"path": f"/response/goal_updates/{loc[1]}", "kind": "goal_row"})
            elif len(loc) >= 2 and loc[0] == "open_investigations" and isinstance(loc[1], int):
                paths.append(
                    {
                        "path": f"/response/open_investigations/{loc[1]}",
                        "kind": "opening_row",
                    }
                )
            elif len(loc) >= 2 and loc[0] == "investigation_decisions" and isinstance(loc[1], int):
                paths.append(
                    {
                        "path": f"/response/investigation_decisions/{loc[1]}",
                        "kind": "investigation_decision_row",
                    }
                )
            elif loc[:1] == ("investigation_assessment",):
                paths.append(
                    {
                        "path": "/response/investigation_assessment",
                        "kind": "investigation_assessment",
                    }
                )
    elif isinstance(getattr(error, "path", None), str) and isinstance(
        getattr(error, "kind", None), str
    ):
        paths.append({"path": getattr(error, "path", ""), "kind": getattr(error, "kind", "")})
    selected: list[dict[str, str]] = []
    for target in paths:
        try:
            target_value(proposal, target["path"])
        except ValueError:
            continue
        if target not in selected:
            selected.append(target)
    return selected


def _identity_issue_targets(
    issues: list[dict[str, Any]], proposal: dict[str, Any]
) -> list[dict[str, str]]:
    from fyralis.providers import joint_repair_target_value as target_value

    targets: list[dict[str, str]] = []
    for issue in issues:
        path = issue.get("path")
        if (
            not isinstance(path, list)
            or len(path) < 6
            or path[:2] != ["identity_batch", "sources"]
            or path[3:5] != ["decisions", "proposals"]
            or type(path[2]) is not int
            or type(path[5]) is not int
        ):
            return []
        kind = "identity_proposal"
        selected = {
            "path": f"/identity_batch/sources/{path[2]}/decisions/proposals/{path[5]}",
            "kind": kind,
        }
        try:
            target_value(proposal, selected["path"])
        except ValueError:
            return []
        if selected not in targets:
            targets.append(selected)
    return targets


def _has_local_joint_review(feedback: dict[str, Any]) -> bool:
    if feedback.get("targets") or feedback.get("semantic_rows"):
        return True
    code = feedback.get("code")
    if code == "new_context_requires_review":
        return True
    if code == "identity_rejected":
        return bool(feedback.get("issues"))
    return False


def _identity_target_cards(
    targets: list[dict[str, str]], proposal: dict[str, Any], cards: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    identity = proposal.get("identity_batch")
    sources = identity.get("sources", []) if isinstance(identity, dict) else []
    selected: set[str] = set()
    for target in targets:
        match = re.match(r"^/identity_batch/sources/(\d+)/", target["path"])
        if match is not None and int(match[1]) < len(sources):
            source = sources[int(match[1])]
            if isinstance(source, dict) and isinstance(source.get("source"), str):
                selected.add(source["source"])
    return [card for card in cards if card.get("source") in selected]


def _complete_investigation_review_ids(
    proposal: dict[str, Any],
    catalog: dict[str, Any],
    lookup: Callable[[dict[str, Any]], dict[str, Any]],
) -> None:
    """Attach lookup coverage already delivered in the complete first-call catalog.

    The model still supplies the novelty explanation or an explicit reuse choice.
    Canonical admission independently reruns the scoped lookup and checks both.
    """
    if not catalog.get("complete"):
        return
    issued_ids = {item["investigation_id"] for item in catalog["items"]}
    for opening in proposal.get("response", {}).get("open_investigations", []):
        if not isinstance(opening, dict):
            continue
        question = opening.get("question")
        resolution_need = opening.get("resolution_need")
        if not isinstance(question, str) or not isinstance(resolution_need, str):
            continue
        result = lookup(
            {
                "question": question,
                "resolution_need": resolution_need,
                "focus_objects": opening.get("focus_objects", []),
                "limit": 50,
            }
        )
        if result.get("next_offset") is not None:
            raise SemanticHostDefect(
                "investigation_catalog_changed: scoped lookup exceeds complete issued catalog; "
                f"next_offset={result['next_offset']}; issued_count={len(issued_ids)}"
            )
        try:
            reviewed_ids = [item["investigation_id"] for item in result["items"]]
        except (KeyError, TypeError) as error:
            raise SemanticHostDefect("investigation_lookup_contract_invalid") from error
        if not set(reviewed_ids) <= issued_ids:
            raise SemanticHostDefect(
                "investigation_catalog_changed: scoped lookup returned unissued IDs; "
                f"unissued_ids={sorted(set(reviewed_ids) - issued_ids)}; "
                f"issued_count={len(issued_ids)}; lookup_count={len(reviewed_ids)}"
            )
        opening["reviewed_investigation_ids"] = reviewed_ids


class SharedIdentityBatchRunner:
    """One bounded provider session followed by the real semantic admission pipeline.

    A caller stages sources with append_for_identity first. Accepted identities are replayed,
    never regenerated. This entry point intentionally handles only held ASSIMILATE routes.
    """

    def __init__(
        self,
        app: RuntimeApplication,
        model: SharedBatchModel,
        config: SemanticExecutionConfig,
        *,
        fault: Callable[[str], None] | None = None,
        phase_sink: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        if app.identities is None:
            raise ValueError("shared identity service is required")
        self.app, self.model = app, model
        # Retrieval composition (including vector model) belongs to the actual application.
        # Caller budgets may differ, but cannot erase that dependency from saved fingerprints.
        self.config = config.model_copy(update={"retrieval_version": app.config.retrieval_version})
        self.identity_selectors = bool(getattr(model, "supports_identity_selectors", False))
        self.atomic_joint = self.identity_selectors and bool(
            getattr(model, "supports_atomic_joint_submission", False)
        )
        self.sessions = SharedIdentitySessions(app.connect)
        self.fault = fault or (lambda _: None)
        self.phase_sink = phase_sink

    @contextmanager
    def measure(self, phase: str) -> Iterator[None]:
        started = monotonic()
        succeeded = False
        try:
            yield
            succeeded = True
        finally:
            finished = monotonic()
            if self.phase_sink is not None:
                with suppress(Exception):
                    self.phase_sink(
                        {
                            "phase": phase,
                            "started_monotonic": started,
                            "finished_monotonic": finished,
                            "wall_seconds": finished - started,
                            "succeeded": succeeded,
                            "timing": "inclusive",
                        }
                    )

    def _authorize_goal_replay(self, batch: AssimilationBatch, principal: PrincipalContext) -> None:
        outcome = batch.terminal_outcome
        if outcome is None:
            return
        snapshot = batch.current_attempt.retrieval_snapshot
        if snapshot is None:
            raise ValueError("Goal receipt is missing its authorization snapshot")
        for receipt in self.app.journal.goal_lookup_receipts(
            batch.tenant_id, outcome.semantic_run_id
        ):
            verify_goal_lookup_receipt(
                self.app.goals, batch.tenant_id, principal, snapshot, receipt
            )
        if outcome.goal_receipt is None:
            return
        versions = outcome.goal_receipt.versions
        visible = self.app.goals.load(
            batch.tenant_id,
            principal,
            snapshot,
            goal_ids=tuple(v.goal_id for v in versions),
            publication_sequence=max(v.publication_sequence for v in versions),
        )
        if {v.version_id for v in visible.goals} != {v.version_id for v in versions}:
            raise ValueError("Goal receipt support is no longer visible")

    def run(
        self,
        principal: PrincipalContext,
        sources: tuple[EvidenceId, ...],
        *,
        route_event_ids: tuple[str, ...] | None = None,
    ) -> AssimilationBatchWorkResult:
        maximum = 8 if route_event_ids is None else 100
        if not 1 <= len(sources) <= maximum or len(set(sources)) != len(sources):
            raise ValueError(f"one to {maximum} distinct sources required")
        if route_event_ids is not None and (
            len(route_event_ids) != len(sources) or len(set(route_event_ids)) != len(sources)
        ):
            raise ValueError("frozen routes must exactly cover the requested sources")
        tenant = principal.tenant_id
        spec: dict[str, Any] = {
            "principal": principal.model_dump(mode="json"),
            "sources": list(sources),
            "config": self.config.model_dump(mode="json"),
            "contract": "shared-identity-batch-v27-source-decisions"
            if self.atomic_joint
            else "shared-identity-batch-v21-full-wire-host-fixes"
            if self.identity_selectors
            else "shared-identity-batch-v1",
        }
        if RunCapability.GOAL in self.app.normal_write_capabilities:
            spec["goal_contract"] = "goal-v1"
        if route_event_ids is not None:
            spec["frozen_route_event_ids"] = list(route_event_ids)
        previous = self.sessions.find(tenant, spec)
        if previous is not None:
            batch = self.app.assimilation_batches.get_batch(tenant, previous)
            assert batch is not None
            # Authorize even a receipt-only replay.
            if any(self.app.evidence.get(tenant, source, principal) is None for source in sources):
                raise ValueError("shared source no longer visible")
            if batch.status in {
                AssimilationStatus.COMPLETE,
                AssimilationStatus.FAILED,
            } and self.app.evidence.outbox_batch_published(
                tenant, tuple(m.event_id for m in batch.members)
            ):
                self._authorize_goal_replay(batch, principal)
                return AssimilationBatchWorkResult(batch=batch, acknowledged=True, replayed=True)
        owner = f"shared:{uuid4()}"
        until = datetime.now(UTC) + self.app.workflow_lease_duration
        if not self.app.assimilation_batches.claim_tenant(tenant, owner, until):
            raise ValueError("tenant assimilation is already owned")

        def renew_ownership() -> None:
            self.app.database_scope.renew_owned(self.app.workflow_lease_duration)

        events: tuple[EvidenceRouteEvent, ...] = ()
        batch = None
        try:
            with self.app.database_scope.owned(str(tenant), owner):
                events = (
                    self.app.evidence.claim_identity_sources(tenant, sources, owner, until)
                    if route_event_ids is None
                    else self.app.evidence.claim_outbox_events(
                        tenant, route_event_ids, owner, until
                    )
                )
                if {event.evidence_id for event in events} != set(sources):
                    if route_event_ids is None:
                        raise ValueError(
                            "shared batch requires fresh held sources for this capability selection"
                        )
                    raise ValueError("claimed frozen routes differ from requested sources")
                if len(events) != len(sources):
                    raise ValueError(
                        "shared batch requires fresh held sources for this capability selection"
                    )
                # Submission order can differ from route order when timestamps tie.
                # Keep the caller spec for replay lookup; execute canonical frozen membership.
                events = tuple(sorted(events, key=lambda event: (event.created_at, event.event_id)))
                sources = tuple(event.evidence_id for event in events)
                if previous is not None:
                    self.app.assimilation_batches.continue_interrupted(tenant, previous)
                batch = self.app.assimilation_batches.begin_or_load(
                    events,
                    principal,
                    self.config,
                    2,
                    policy_id=spec["contract"],
                    target_size=len(sources),
                )
                if batch.status in {AssimilationStatus.COMPLETE, AssimilationStatus.FAILED}:
                    self.app.evidence.acknowledge_outbox_batch(
                        tenant, tuple(e.event_id for e in events), owner
                    )
                    self._authorize_goal_replay(batch, principal)
                    return AssimilationBatchWorkResult(
                        batch=batch, acknowledged=True, replayed=True
                    )
                if tuple(m.evidence_id for m in batch.members) != sources:
                    raise ValueError("shared source order differs from frozen batch")
                bootstrap = BootstrapRequest(
                    mode=BootstrapMode.ASSIMILATION,
                    scope_id=batch.current_attempt.semantic_run_id,
                    trigger_evidence_ids=sources,
                    budget=RetrievalBudget(
                        max_results=10, max_characters=self.config.bootstrap_max_characters
                    ),
                )
                saved = self.sessions.load(tenant, batch.batch_id)
                initial = None
                if saved is None:
                    initial = self.app.retrieval.bootstrap(tenant, principal, bootstrap)
                    saved = self.sessions.begin(
                        tenant, batch.batch_id, spec, initial.snapshot.model_dump(mode="json")
                    )
                snapshot = RetrievalSnapshot.model_validate_json(json.dumps(saved["snapshot"]))
                if snapshot.scope_id != bootstrap.scope_id:
                    raise ValueError(
                        "Shared semantic attempt is terminal. Start a reviewed retry; "
                        "original receipts are preserved."
                    )
                session = _BatchSession(
                    self,
                    principal,
                    sources,
                    batch.batch_id,
                    bootstrap,
                    snapshot,
                    saved,
                    initial_context=initial,
                )

                if saved["final"] is None:
                    session.restore_prefix()
                    initial_contexts: dict[str, IdentityContext] = {}
                    affiliation_candidates: dict[str, tuple[IdentityCandidate, ...]] = {}
                    seeded_ids: list[ObjectId] = []
                    if self.identity_selectors:
                        assert self.app.identities is not None
                        visible_names = self.app.identities.visible_exact_names(tenant, principal)
                        for ref, source in session.refs.items():
                            context = self.app.identities.preview_exact_source_names(
                                tenant,
                                principal,
                                source,
                                as_of_sequence=session.snapshot.evidence_cutoff_sequence,
                                visible_names=visible_names,
                            )
                            # Email domains are cheap affiliation hints, never identity
                            # bindings or evidence that the speaker speaks for the company.
                            domain_stems = {
                                domain.split(".", 1)[0].casefold()
                                for domain in re.findall(
                                    r"[\w.+-]+@([\w.-]+\.[a-zA-Z]{2,})",
                                    context.trigger.text,
                                )
                            }
                            affiliation_names = tuple(
                                name
                                for name in visible_names
                                if len(name) >= 6
                                and re.sub(r"[^a-z0-9]", "", name.casefold()) in domain_stems
                            )[:8]
                            affiliation = (
                                tuple(
                                    candidate
                                    for candidate in self.app.identities.preview_compact(
                                        tenant,
                                        principal,
                                        source,
                                        names=affiliation_names,
                                        as_of_sequence=session.snapshot.evidence_cutoff_sequence,
                                        exact_names_only=True,
                                    ).candidates
                                    if candidate.kind == ObjectKind.ORGANIZATION
                                )
                                if affiliation_names
                                else ()
                            )
                            affiliation_candidates[ref] = affiliation
                            if affiliation:
                                context = context.model_copy(
                                    update={
                                        "candidates": tuple(
                                            {
                                                candidate.object_id: candidate
                                                for candidate in (
                                                    *context.candidates,
                                                    *affiliation,
                                                )
                                            }.values()
                                        )
                                    }
                                )
                            initial_contexts[ref] = context
                            linked = [
                                identifier
                                for hint in (context.trigger, *context.context)
                                for identifier in (
                                    *((hint.author_object_id,) if hint.author_object_id else ()),
                                    *(
                                        identifier
                                        for prior in hint.prior_bindings
                                        if prior.status == "resolved"
                                        for identifier in prior.object_ids
                                    ),
                                )
                            ]
                            for identifier in (
                                *(candidate.object_id for candidate in affiliation),
                                *linked,
                                *(c.object_id for c in context.candidates),
                            ):
                                if identifier not in seeded_ids:
                                    seeded_ids.append(identifier)
                        if seeded_ids:
                            session.bootstrap = session.bootstrap.model_copy(
                                update={
                                    "object_ids": tuple(
                                        dict.fromkeys((*session.bootstrap.object_ids, *seeded_ids))
                                    )
                                }
                            )
                            session._bootstrap_context = None
                            session.save_recovery()
                    turn = session.turn()
                    projected = reconciliation_request(turn, identity_pending=True)
                    evidence = projected.model_dump(mode="json")["evidence"]
                    catalog_handles = {item.object.token for item in projected.object_catalog}
                    cards = []
                    assert self.app.identities is not None
                    for ref, source in session.refs.items():
                        context = initial_contexts.get(ref) or self.app.identities.preview_compact(
                            tenant,
                            principal,
                            source,
                            names=() if self.identity_selectors else None,
                            as_of_sequence=session.snapshot.evidence_cutoff_sequence,
                        )
                        initial_exact = (
                            tuple(
                                c
                                for c in context.candidates
                                if c.object_id in seeded_ids
                                and c.object_id
                                not in {
                                    candidate.object_id
                                    for candidate in affiliation_candidates.get(ref, ())
                                }
                            )
                            if ref in initial_contexts
                            else ()
                        )
                        if ref in initial_contexts:
                            context = context.model_copy(
                                update={
                                    "candidates": tuple(
                                        {
                                            c.object_id: c
                                            for c in (
                                                *initial_exact,
                                                *affiliation_candidates.get(ref, ()),
                                            )
                                        }.values()
                                    )
                                }
                            )
                        hint_candidates = list(context.candidates)
                        if self.identity_selectors:
                            known = {candidate.object_id for candidate in hint_candidates}
                            hinted: list[ObjectId] = []
                            for source_hint in (context.trigger, *context.context):
                                references = []
                                if source_hint.author_object_id is not None:
                                    references.append(source_hint.author_object_id)
                                for prior in source_hint.prior_bindings:
                                    if prior.status == "resolved":
                                        references.extend(prior.object_ids)
                                for identifier in references:
                                    if identifier not in known:
                                        hinted.append(identifier)
                                        known.add(identifier)
                            if hinted:
                                explicit = self.app.identities.preview_compact(
                                    tenant,
                                    principal,
                                    source,
                                    candidate_ids=tuple(hinted[:64]),
                                    as_of_sequence=snapshot.evidence_cutoff_sequence,
                                )
                                hint_candidates = [*explicit.candidates, *hint_candidates]
                        # Initial native context contains source facts and exact prior/native
                        # hints, never a source-wide lexical candidate page.
                        prompt_context = context.model_copy(
                            update={
                                "candidates": (),
                                "candidate_coverage_complete": False,
                                "checked_candidate_names": (),
                            }
                        )
                        card = compact_identity_context(prompt_context, evidence)
                        if self.identity_selectors:
                            for field in (
                                "candidates",
                                "candidate_coverage_complete",
                                "checked_candidate_names",
                            ):
                                card.pop(field, None)
                        session.issued_evidence.update(
                            str(s.evidence_id) for s in (context.trigger, *context.context)
                        )
                        # Exact source hints are already visible and can be used without
                        # publishing the broad lexical candidate page.
                        hinted_ids = []
                        for source_hint in (context.trigger, *context.context):
                            if source_hint.author_object_id is not None:
                                hinted_ids.append(source_hint.author_object_id)
                            for prior in source_hint.prior_bindings:
                                if prior.status == "resolved":
                                    hinted_ids.extend(prior.object_ids)
                        if self.identity_selectors:
                            hint_cards = session.offer_candidates(ref, hint_candidates)
                        else:
                            session.issue(hinted_ids)
                        card.update(
                            source=ref,
                            accepted=ref in session.accepted,
                            pending_decisions=session.pending.get(ref),
                            pending_issue=session.issues.get(ref),
                            withdrawal_reason=session.withdrawals.get(ref),
                            **(
                                {
                                    "accepted_local_references": [
                                        f"{ref}/{local}" for local in session.mappings.get(ref, {})
                                    ]
                                }
                                if self.identity_selectors
                                else {"local_to_object_ids": session.mappings.get(ref, {})}
                            ),
                        )
                        if self.identity_selectors:
                            by_object = {
                                str(candidate.object_id): choice["selector"]
                                for candidate, choice in zip(
                                    hint_candidates, hint_cards, strict=True
                                )
                            }
                            by_selector = {choice["selector"]: choice for choice in hint_cards}
                            if ref in initial_contexts:
                                card["initial_exact_candidates"] = [
                                    by_selector[by_object[str(candidate.object_id)]]
                                    for candidate in initial_exact
                                ]
                                card["initial_exact_lookup_complete"] = False
                                card["initial_affiliation_candidates"] = [
                                    by_selector[by_object[str(candidate.object_id)]]
                                    for candidate in affiliation_candidates.get(ref, ())
                                ]
                            for source_card in (card["trigger"], *card["context"]):
                                author = source_card.pop("author_object_id", None)
                                if author is not None:
                                    selector = by_object.get(str(author))
                                    if selector is not None:
                                        source_card["author_candidate"] = by_selector[selector]
                                for prior in source_card.get("prior_bindings", []):
                                    ids = prior.pop("object_ids", [])
                                    prior["candidates"] = [
                                        by_selector[by_object[str(identifier)]]
                                        for identifier in ids
                                        if str(identifier) in by_object
                                    ]
                                    prior["unissued_referent_count"] = len(ids) - len(
                                        prior["candidates"]
                                    )
                            if self.atomic_joint:
                                linked_handles = {
                                    selector: handle
                                    for selector, object_id in session.candidate_selectors[
                                        ref
                                    ].items()
                                    if (
                                        handle := make_run_handle(
                                            tenant,
                                            session.snapshot,
                                            HandleKind.OBJECT,
                                            object_id,
                                        ).token
                                    )
                                    in catalog_handles
                                }
                                _link_initial_candidates(card, by_selector, linked_handles)
                        cards.append(card)
                    session.fence()

                    def guarded(callback: Callable[..., Any]) -> Callable[..., Any]:
                        def invoke(*args: Any, **kwargs: Any) -> Any:
                            # Host sleep advances the database clock while pausing the
                            # local provider deadline. MCP callbacks run on worker threads,
                            # so restore ownership there before renewing or touching storage.
                            with self.app.database_scope.owned(str(tenant), owner):
                                renew_ownership()
                                try:
                                    return callback(*args, **kwargs)
                                except SemanticRunLeaseLost as error:
                                    raise SemanticHostDefect(
                                        "shared_worker_ownership_lost"
                                    ) from error
                                except RetrievalBudgetExceeded as error:
                                    raise SemanticHostDefect(
                                        "mandatory_context_budget_exceeded"
                                    ) from error

                        return invoke

                    options: dict[str, Any] = {}
                    if (
                        isinstance(self.model, InvestigationLookupModel)
                        and self.model.supports_investigation_lookup
                    ):
                        options["lookup_investigations"] = guarded(session.lookup_investigations)
                    if getattr(self.model, "supports_proposal_validation", False):
                        options["validate_proposal"] = guarded(session.validate_proposal)
                    if getattr(self.model, "supports_state_checkpoint", False):
                        options.update(
                            state_checkpoint=guarded(session.checkpoint_state),
                            restored_state=session.state_draft,
                        )
                    if getattr(self.model, "supports_goal_lookup", False):
                        options["lookup_goals"] = guarded(session.lookup_goals)
                    renew_ownership()
                    if self.atomic_joint:
                        return self._run_atomic_native(
                            session,
                            cards,
                            batch,
                            events,
                            owner,
                            guarded,
                            renew_ownership,
                            prepared_turn=turn,
                        )
                    output = self.model.reconcile_identity_batch(
                        turn,
                        cards,
                        guarded(session.search),
                        guarded(session.apply),
                        guarded(session.lookup),
                        guarded(session.turn),
                        **options,
                    )
                    renew_ownership()
                    if not session.ready:
                        empty_decisions = (
                            IdentityWireBatchDecisions(sources=(), finish=True)
                            if self.identity_selectors
                            else IdentityBatchDecisions(sources=(), finish=True)
                        )
                        result = session.apply(empty_decisions)
                        if not result.get("state_ready"):
                            raise ValueError(f"identity incomplete: {result}")
                    final = {
                        "snapshot": session.snapshot.model_dump(mode="json"),
                        "output": output.model_dump(mode="json"),
                    }
                    compile_reconciliation(reconciliation_request(session.turn()), output)
                    self.sessions.record_final(tenant, batch.batch_id, final)
                else:
                    final = saved["final"]
                session.snapshot = RetrievalSnapshot.model_validate_json(
                    json.dumps(final["snapshot"])
                )
                request = session.request()
                output = BeliefReconciliationOutput.model_validate_json(json.dumps(final["output"]))
                self.app.assimilation_batches.record_snapshot(
                    tenant,
                    batch.batch_id,
                    request.semantic_run_id,
                    request.context.snapshot,
                )
                with self.app.semantic_loop.conversation(request) as conversation:
                    if conversation.turn is not None:
                        response = compile_reconciliation(
                            reconciliation_request(conversation.turn.current_turn()), output
                        )
                        conversation.accept(response)
                    outcome = self.app.semantic_loop.finish_conversation(conversation)
                self.fault("after_state_commit")
                if outcome.disposition == SemanticDisposition.FAILED_RETRYABLE:
                    # This frozen shared semantic session is terminal. A new semantic
                    # attempt needs an explicit reassessment, not relabelled session bytes.
                    batch = self.app.assimilation_batches.record_exhausted(
                        tenant,
                        batch.batch_id,
                        outcome.semantic_run_id,
                        outcome.error_code or "shared_semantic_reassessment_required",
                        outcome=outcome,
                    )
                else:
                    batch = self.app.assimilation_batches.record_outcome(
                        tenant, batch.batch_id, outcome
                    )
                self.fault("after_batch_receipt")
                if batch.status not in {AssimilationStatus.COMPLETE, AssimilationStatus.FAILED}:
                    return AssimilationBatchWorkResult(batch=batch, acknowledged=False)
                self.app.evidence.acknowledge_outbox_batch(
                    tenant, tuple(e.event_id for e in events), owner
                )
                return AssimilationBatchWorkResult(
                    batch=batch, acknowledged=True, replayed=outcome.replayed
                )
        except SemanticRunLeaseLost:
            # The new owner is solely responsible for recovery. Never settle its work.
            raise
        except Exception as error:
            if batch is not None:
                # An external provider/tool wait can outlive the prior deadline. Reclaim
                # only the still-owned lease so cleanup can durably record the interruption;
                # renew_owned refuses to cross a replacement owner's claim.
                with self.app.database_scope.owned(str(tenant), owner):
                    renew_ownership()
                    current = self.app.assimilation_batches.get_batch(tenant, batch.batch_id)
                    if current is not None and current.status == AssimilationStatus.RUNNING:
                        code = type(error).__name__
                        ownership_interruption = (
                            isinstance(error, SemanticHostDefect)
                            and str(error) == "shared_worker_ownership_lost"
                        )
                        if ownership_interruption:
                            self.app.assimilation_batches.record_retryable_error(
                                tenant,
                                batch.batch_id,
                                batch.current_attempt.semantic_run_id,
                                "shared_worker_ownership_lost",
                            )
                        elif isinstance(
                            error,
                            (
                                RetrievalBudgetExceeded,
                                SemanticHostDefect,
                                SemanticModelPreflightError,
                            ),
                        ):
                            self.app.assimilation_batches.record_exhausted(
                                tenant, batch.batch_id, batch.current_attempt.semantic_run_id, code
                            )
                        else:
                            self.app.assimilation_batches.record_retryable_error(
                                tenant, batch.batch_id, batch.current_attempt.semantic_run_id, code
                            )
            raise
        finally:
            if events:
                self.app.evidence.release_outbox_batch(
                    tenant, tuple(e.event_id for e in events), owner
                )
            self.app.assimilation_batches.release_tenant(tenant, owner)

    def _run_atomic_native(
        self,
        session: "_BatchSession",
        cards: list[dict[str, Any]],
        batch: AssimilationBatch,
        events: tuple[EvidenceRouteEvent, ...],
        owner: str,
        guarded: Callable[[Callable[..., Any]], Callable[..., Any]],
        renew_ownership: Callable[[], None],
        *,
        prepared_turn: SemanticTurnRequest,
    ) -> AssimilationBatchWorkResult:
        """Interpret outside the transaction; publish the accepted joint decision once."""
        from fyralis.providers import (
            parse_belief_reconciliation_response as _parse_belief_reconciliation_response,
        )
        from fyralis.semantic_loop import question_review, resolve_initial_state

        propose = getattr(self.model, "propose_atomic_joint_batch", None)
        if propose is None:
            raise SemanticModelPreflightError("atomic_joint_provider_unavailable")
        selector_digest = _digest(
            {card["source"]: card.get("candidate_links", ()) for card in cards}
        )
        tenant = session.tenant
        initial_investigation_catalog = self.app.semantic_loop.initial_investigation_catalog(
            session.request()
        )
        max_attempts = 3
        prepared_initial: SemanticTurnRequest | None = prepared_turn
        for attempt in range(max_attempts):
            draft = session.state_draft or {}
            completed_attempts = int(draft.get("attempt", 0))
            reviewed_state_ids = set(draft.get("reviewed_state_ids", []))
            reviewed_goal_ids = set(draft.get("reviewed_goal_ids", []))
            prior_feedback = draft.get("feedback") or {}
            if prior_feedback.get("code") == "new_context_requires_review":
                reviewed_state_ids.update(
                    item["belief"]["token"] for item in prior_feedback.get("new_state", [])
                )
                reviewed_goal_ids.update(
                    item["handle"]["token"] for item in prior_feedback.get("new_goals", [])
                )
            if (
                draft.get("atomic_joint_status") == "rejected"
                and completed_attempts >= max_attempts
            ):
                raise ValueError("atomic joint proposal exhausted its repair allowance")
            if draft.get("atomic_joint_status") == "rejected" and attempt < completed_attempts:
                continue
            if draft.get("atomic_joint_status") == "candidate" and attempt + 1 < completed_attempts:
                continue
            if (
                draft.get("atomic_joint_status") == "candidate"
                and draft.get("attempt") == attempt + 1
            ):
                proposal = draft["proposal"]
            else:
                feedback = draft.get("feedback") if attempt else None
                # The initial cards and first provider request belong to one preparation.
                # Later repair attempts always prepare a fresh authorized view.
                initial_turn = prepared_initial if prepared_initial is not None else session.turn()
                prepared_initial = None
                session._delivered_turn = initial_turn
                review = getattr(self.model, "review_atomic_joint_proposal", None)
                if feedback is not None and _has_local_joint_review(feedback) and callable(review):
                    try:
                        proposal = review(initial_turn, draft["proposal"], feedback)
                    except LocalProposalRepairError as error:
                        session.state_draft = {
                            **draft,
                            "atomic_joint_status": "rejected",
                            "attempt": attempt + 1,
                            "feedback": {
                                **feedback,
                                "repair_validation": {
                                    "code": "local_repair_invalid",
                                    "message": str(error),
                                    "next_action": (
                                        "Correct only the requested edits; keep the saved proposal "
                                        "and scope."
                                    ),
                                },
                            },
                        }
                        session.save_recovery()
                        if attempt + 1 == max_attempts:
                            raise
                        continue
                    renew_ownership()
                    if proposal is None:
                        session.state_draft = {
                            **draft,
                            "atomic_joint_status": "rejected",
                            "attempt": attempt + 1,
                            "feedback": {
                                **feedback,
                                "code": "proposal_review_requires_full_repair",
                            },
                        }
                        session.save_recovery()
                        if attempt + 1 == max_attempts:
                            raise ValueError("atomic joint proposal exhausted its repair allowance")
                        continue
                else:
                    proposal = propose(
                        initial_turn,
                        cards,
                        guarded(session.search),
                        guarded(session.lookup),
                        guarded(session.turn),
                        lookup_investigations=guarded(session.lookup_investigations),
                        initial_investigation_catalog=initial_investigation_catalog,
                        lookup_goals=guarded(session.lookup_goals),
                        repair_feedback=feedback,
                        **(
                            {"read_document_sections": guarded(session.read_document_sections)}
                            if getattr(self.model, "supports_document_section_reads", False)
                            else {}
                        ),
                        **(
                            {"resolve_and_read": guarded(session.resolve_and_read)}
                            if getattr(self.model, "supports_batched_identity_context", False)
                            else {}
                        ),
                        **(
                            {
                                "read_evidence_contents": guarded(session.read_evidence_contents),
                                "passage_vectors": (
                                    guarded(session.embed_passage_texts)
                                    if self.app.object_states.semantic_search_enabled
                                    else None
                                ),
                            }
                            if getattr(self.model, "supports_narrow_evidence_reads", False)
                            else {}
                        ),
                    )
                renew_ownership()
                if not isinstance(proposal, dict):
                    raise ValueError("atomic joint provider returned no proposal")
                if (
                    proposal.get("identity_batch") is None
                    and session.provisional_identity is not None
                ):
                    proposal = {**proposal, "identity_batch": session.provisional_identity}
                session.state_draft = {
                    "atomic_joint_status": "candidate",
                    "attempt": attempt + 1,
                    "proposal": proposal,
                    "selector_digest": selector_digest,
                    "reviewed_state_ids": sorted(reviewed_state_ids),
                    "reviewed_goal_ids": sorted(reviewed_goal_ids),
                }
                session.save_recovery()
            prepared_initial = None
            initial_context = reconciliation_request(
                session._delivered_turn or prepared_turn, identity_pending=True
            )
            seen_state = {
                belief.belief.token for item in initial_context.objects for belief in item.beliefs
            }
            seen_state.update(reviewed_state_ids)
            seen_state.update(session.resolved_review_handles["state"])
            seen_goals = {item.handle.token for item in initial_context.goals}
            seen_goals.update(reviewed_goal_ids)
            seen_goals.update(session.resolved_review_handles["goals"])
            if draft.get("selector_digest", selector_digest) != selector_digest:
                raise ValueError("issued atomic selector view changed across replay")
            try:
                with (
                    self.measure("publication"),
                    self.app.database_scope.publication(repeatable_read=True),
                ):
                    try:
                        raw_identity = proposal.get("identity_batch")
                        identity = (
                            IdentityWireBatchDecisions(sources=(), finish=True)
                            if raw_identity is None
                            else IdentityWireBatchDecisions.model_validate_json(
                                json.dumps(raw_identity)
                            )
                        )
                    except (ValueError, TypeError) as error:
                        targets = _validation_targets(error, proposal)
                        raise _AtomicJointRejected(
                            {
                                "code": "identity_wire_invalid",
                                "path": "identity_batch",
                                "error": str(error),
                                "targets": targets,
                                "source_cards": _identity_target_cards(targets, proposal, cards),
                            }
                        ) from error
                    with self.measure("resolution_reuse_check"):
                        cached_resolution = session.reusable_resolution(identity)
                    with self.measure("identity_admission"):
                        result = session.apply(identity)
                    if not result.get("state_ready"):
                        targets = _identity_issue_targets(result.get("issues", []), proposal)
                        raise _AtomicJointRejected(
                            {
                                "code": "identity_rejected",
                                "path": "identity_batch",
                                **result,
                                "targets": targets,
                                "source_cards": _identity_target_cards(targets, proposal, cards),
                            }
                        )
                    turn = (
                        session.adopt_resolution(cached_resolution, result)
                        if cached_resolution is not None
                        else None
                    )
                    if turn is None:
                        turn = session.turn()
                    assert session._prepared_context is not None
                    after_identity = reconciliation_request(turn)
                    new_state = [
                        {"object": item.object.token, **belief.model_dump(mode="json")}
                        for item in after_identity.objects
                        for belief in item.beliefs
                        if belief.belief.token not in seen_state
                    ]
                    new_goals = [
                        item.model_dump(mode="json")
                        for item in after_identity.goals
                        if item.handle.token not in seen_goals
                    ]
                    if new_state or new_goals:
                        raise _AtomicJointRejected(
                            {
                                "code": "new_context_requires_review",
                                "path": "response",
                                "new_state": new_state,
                                "new_goals": new_goals,
                            }
                        )
                    try:
                        bound = json.loads(
                            resolve_initial_state(json.loads(json.dumps(proposal)), result, turn)
                        )
                        normalized = question_review.normalize(bound, reconciliation_request(turn))
                        _complete_investigation_review_ids(
                            normalized,
                            initial_investigation_catalog,
                            partial(
                                self.app.semantic_loop.lookup_investigations,
                                session._prepared_context.request,
                                prepared=session._prepared_context,
                            ),
                        )
                        normalized.pop("identity_batch")
                        output = _parse_belief_reconciliation_response(
                            reconciliation_request(turn), json.dumps(normalized).encode()
                        )
                        response = compile_reconciliation(reconciliation_request(turn), output)
                        if response.goal_rejection is not None:
                            issues = [
                                item.model_dump(mode="json")
                                for item in response.goal_rejection.issues
                            ]
                            targets = []
                            for issue in issues:
                                parts = issue["path"].split("/")
                                if len(parts) >= 4 and parts[3].isdigit():
                                    target = {"path": "/".join(parts[:4]), "kind": "goal_row"}
                                    if target not in targets:
                                        targets.append(target)
                            raise _AtomicJointRejected(
                                {
                                    "code": "goal_proposal_invalid",
                                    "issues": issues,
                                    "errors": [item["message"] for item in issues],
                                    "targets": targets,
                                }
                            )
                    except _AtomicJointRejected:
                        raise
                    except (ValueError, TypeError, KeyError) as error:
                        raise _AtomicJointRejected(
                            {
                                "code": "joint_response_invalid",
                                "path": "response",
                                "error": str(error),
                                "targets": _validation_targets(error, proposal),
                            }
                        ) from error
                    assert session._prepared_context is not None
                    with self.measure("admission_validation"):
                        errors = self.app.semantic_loop.validate_prepared_identity_proposal(
                            session._prepared_context, response
                        )
                    if errors:
                        validation_feedback: dict[str, Any] = {
                            "code": "canonical_admission_rejected",
                            "path": "response",
                            "errors": errors,
                        }
                        validation_feedback = _localize_semantic_feedback(
                            validation_feedback,
                            response,
                            normalized,
                            proposal,
                            session.lookup_investigations,
                        )
                        raise _AtomicJointRejected(validation_feedback)
                    request = session._prepared_context.request
                    self.app.assimilation_batches.record_snapshot(
                        tenant, batch.batch_id, request.semantic_run_id, request.context.snapshot
                    )
                    with self.app.semantic_loop.conversation(
                        request, prepared=session._prepared_context
                    ) as conversation:
                        if conversation.turn is not None:
                            conversation.accept(response)
                        if conversation.turn is not None:
                            raise _AtomicJointRejected(
                                _localize_semantic_feedback(
                                    _canonical_repair_feedback(conversation.turn.request),
                                    response,
                                    normalized,
                                    proposal,
                                    session.lookup_investigations,
                                )
                            )
                        outcome = conversation.outcome
                    assert outcome is not None
                    if (
                        outcome.disposition
                        in {
                            SemanticDisposition.FAILED_RETRYABLE,
                            SemanticDisposition.FAILED_TERMINAL,
                        }
                        or outcome.goal_rejection is not None
                    ):
                        rejection = outcome.error_code or (
                            outcome.goal_rejection.error_code
                            if outcome.goal_rejection is not None
                            else None
                        )
                        if rejection is None:
                            raise SemanticHostDefect("atomic_joint_outcome_diagnostic_missing")
                        targets = []
                        goal_issues = (
                            [
                                issue.model_dump(mode="json")
                                for issue in outcome.goal_rejection.issues
                            ]
                            if outcome.goal_rejection is not None
                            else []
                        )
                        for issue in goal_issues:
                            parts = issue["path"].split("/")
                            if (
                                len(parts) >= 4
                                and parts[1:3] == ["response", "goal_updates"]
                                and parts[3].isdigit()
                            ):
                                index = int(parts[3])
                                if index < len(
                                    proposal.get("response", {}).get("goal_updates", [])
                                ):
                                    item = {"path": "/".join(parts[:4]), "kind": "goal_row"}
                                    if item not in targets:
                                        targets.append(item)
                        if (
                            not targets
                            and outcome.goal_rejection is not None
                            and len(proposal.get("response", {}).get("goal_updates", [])) == 1
                        ):
                            targets = [{"path": "/response/goal_updates/0", "kind": "goal_row"}]
                        raise _AtomicJointRejected(
                            {
                                "code": "semantic_outcome_rejected",
                                "issues": goal_issues,
                                "path": "response",
                                "error": rejection,
                                "targets": targets,
                            }
                        )
                    self.fault("after_state_commit")
                    self.sessions.record_final(
                        tenant,
                        batch.batch_id,
                        {
                            "snapshot": session.snapshot.model_dump(mode="json"),
                            "output": output.model_dump(mode="json"),
                            "contract": "atomic-joint-v1",
                            "selector_digest": selector_digest,
                            "proposal_digest": _digest(normalized),
                        },
                    )
                    batch = self.app.assimilation_batches.record_outcome(
                        tenant, batch.batch_id, outcome
                    )
                    self.fault("after_batch_receipt")
                    self.app.evidence.acknowledge_outbox_batch(
                        tenant, tuple(item.event_id for item in events), owner
                    )
                return AssimilationBatchWorkResult(
                    batch=batch, acknowledged=True, replayed=outcome.replayed
                )
            except _AtomicJointRejected as error:
                saved = self.sessions.load(tenant, batch.batch_id)
                assert saved is not None
                snapshot = RetrievalSnapshot.model_validate_json(json.dumps(saved["snapshot"]))
                session = _BatchSession(
                    self,
                    session.principal,
                    tuple(session.refs.values()),
                    session.batch_id,
                    session.bootstrap,
                    snapshot,
                    saved,
                )
                session.restore_prefix()
                if error.feedback.get("code") == "new_context_requires_review":
                    reviewed_state_ids.update(
                        item["belief"]["token"] for item in error.feedback.get("new_state", [])
                    )
                    reviewed_goal_ids.update(
                        item["handle"]["token"] for item in error.feedback.get("new_goals", [])
                    )
                session.state_draft = {
                    "atomic_joint_status": "rejected",
                    "attempt": attempt + 1,
                    "proposal": proposal,
                    "selector_digest": selector_digest,
                    "feedback": error.feedback,
                    "reviewed_state_ids": sorted(reviewed_state_ids),
                    "reviewed_goal_ids": sorted(reviewed_goal_ids),
                }
                session.save_recovery()
                if attempt + 1 == max_attempts:
                    raise ValueError(
                        f"atomic joint proposal rejected after two repairs: {error.feedback}"
                    ) from error
        raise AssertionError("unreachable atomic joint attempt")


@dataclass(frozen=True)
class _ResolvedPreparation:
    inputs: str
    canonical_stamp: str
    identity: IdentityWireBatchDecisions
    result: dict[str, Any]
    prepared: PreparedIdentityContext


class _PreviewComplete(Exception):
    """Roll back temporary identity effects after their context was prepared."""


class _BatchSession:
    def __init__(
        self,
        runner: SharedIdentityBatchRunner,
        principal: PrincipalContext,
        sources: tuple[EvidenceId, ...],
        batch_id: str,
        bootstrap: BootstrapRequest,
        snapshot: RetrievalSnapshot,
        saved: dict[str, Any],
        *,
        initial_context: ContextBundle | None = None,
    ) -> None:
        self.runner, self.app, self.principal = runner, runner.app, principal
        self.tenant, self.batch_id, self.bootstrap = principal.tenant_id, batch_id, bootstrap
        self.snapshot = snapshot
        self._bootstrap_context = initial_context
        self._prepared_context: PreparedIdentityContext | None = None
        self._context_preparation: tuple[str, PreparedIdentityContext] | None = None
        self._delivered_turn: SemanticTurnRequest | None = None
        # Delivery metadata only, never an authorization cache. A recovered model
        # conversation issues a fresh turn before Search can use this bookkeeping.
        self._issued_turn_evidence_handles: tuple[RunHandle, ...] = ()
        # Delivery coverage only. Lookup still freshly reads candidates and reauthorizes
        # frozen members; recovery starts without an issued model view.
        self._issued_lookup_context: tuple[RetrievalSnapshot, tuple[ObjectId, ...], int] | None = (
            None
        )
        self.refs = {f"S{i}": s for i, s in enumerate(sources, 1)}
        self.accepted: dict[str, SharedIdentitySource] = {}
        self.mappings: dict[str, dict[str, str]] = {}
        self.lookups: dict[str, list[str]] = saved["lookups"]
        self.searches = [PriorSearch.model_validate_json(json.dumps(s)) for s in saved["searches"]]
        self.ready = False
        recovery = saved.get("recovery", {})
        self.bootstrap = self.bootstrap.model_copy(
            update={
                "object_ids": tuple(
                    dict.fromkeys(
                        (
                            *self.bootstrap.object_ids,
                            *(ObjectId(i) for i in recovery.get("state_context_object_ids", ())),
                        )
                    )
                )
            }
        )
        if self.bootstrap.object_ids != bootstrap.object_ids:
            self._bootstrap_context = None
        self.goal_lookups = tuple(
            GoalLookupReceipt.model_validate_json(json.dumps(item))
            for item in recovery.get("goal_lookups", ())
        )
        self.state_draft: dict[str, Any] | None = recovery.get("state_draft")
        self.provisional_identity: dict[str, Any] | None = recovery.get("provisional_identity")
        self._resolved_preparation: _ResolvedPreparation | None = None
        self.resolved_review_handles: dict[str, list[str]] = recovery.get(
            "resolved_review_handles", {"state": [], "goals": []}
        )
        self.pending: dict[str, dict[str, Any]] = recovery.get("pending", {})
        self.corrections: list[dict[str, str]] = recovery.get("corrections", [])
        self.withdrawals: dict[str, str] = recovery.get("withdrawals", {})
        self.issued: set[str] = set(recovery.get("issued", ()))
        self.candidate_selectors: dict[str, dict[str, str]] = recovery.get(
            "candidate_selectors", {}
        )
        self.lookup_seen: dict[str, list[str]] = recovery.get("lookup_seen", {})
        self.issues: dict[str, str] = recovery.get("issues", {})
        self.issued_evidence: set[str] = set(recovery.get("issued_evidence", ()))
        self.document_read_evidence_ids: set[str] = set(
            recovery.get("document_read_evidence_ids", ())
        )
        self.retained_state_entry_handles: list[str] = list(
            recovery.get("retained_state_entry_handles", ())
        )

    def save_recovery(self) -> None:
        self.runner.sessions.record_recovery(
            self.tenant,
            self.batch_id,
            {
                "goal_lookups": [item.model_dump(mode="json") for item in self.goal_lookups],
                "state_draft": self.state_draft,
                "provisional_identity": self.provisional_identity,
                "resolved_review_handles": self.resolved_review_handles,
                "pending": self.pending,
                "corrections": self.corrections,
                "issues": self.issues,
                "withdrawals": self.withdrawals,
                "issued": sorted(self.issued),
                "candidate_selectors": self.candidate_selectors,
                "lookup_seen": self.lookup_seen,
                "issued_evidence": sorted(self.issued_evidence),
                "document_read_evidence_ids": sorted(self.document_read_evidence_ids),
                "retained_state_entry_handles": self.retained_state_entry_handles,
                "state_context_object_ids": list(map(str, self.bootstrap.object_ids)),
            },
        )

    def _resolution_inputs(self) -> str:
        return _digest(
            {
                "principal": self.principal.model_dump(mode="json"),
                "config": self.runner.config.model_dump(mode="json"),
                "sources": self.refs,
                "snapshot": self.snapshot.model_dump(mode="json"),
                "bootstrap": self.bootstrap.model_dump(mode="json"),
                "searches": [s.model_dump(mode="json") for s in self.searches],
                "goals": [g.model_dump(mode="json") for g in self.goal_lookups],
                "retained": self.retained_state_entry_handles,
                "selectors": self.candidate_selectors,
                "lookups": self.lookups,
                "issued": sorted(self.issued),
                "evidence": sorted(self.issued_evidence),
                "document_reads": sorted(self.document_read_evidence_ids),
            }
        )

    def _preview_copy(self) -> "_BatchSession":
        # A shallow session copy shares runtime services, not mutable proposal state.
        shadow = copy.copy(self)
        for key, value in self.__dict__.items():
            if isinstance(value, (dict, list, set)) and key != "accepted":
                setattr(shadow, key, copy.deepcopy(value))
        shadow.accepted = dict(self.accepted)
        shadow.provisional_identity = None
        shadow._resolved_preparation = None
        shadow._prepared_context = None
        shadow._context_preparation = None
        return shadow

    def _committed_goal_lookups(self) -> tuple[GoalLookupReceipt, ...]:
        """Keep the valid receipt prefix after replacing a tentative identity plan."""
        scoped = {
            str(object_id)
            for receipt in self.goal_lookups
            for object_id in (
                *receipt.snapshot.object_ids,
                *receipt.snapshot.owner_object_ids,
            )
        }
        if not scoped:
            return self.goal_lookups
        with self.app.connect() as connection:
            committed = {
                row[0]
                for row in connection.execute(
                    "SELECT object_id FROM objects.objects "
                    "WHERE tenant_id=%s AND object_id=ANY(%s::text[]) "
                    "AND created_registry_version<=%s",
                    (str(self.tenant), sorted(scoped), self.snapshot.object_cutoff_version),
                ).fetchall()
            }
        kept: list[GoalLookupReceipt] = []
        for receipt in self.goal_lookups:
            if not all(
                str(object_id) in committed
                for object_id in (
                    *receipt.snapshot.object_ids,
                    *receipt.snapshot.owner_object_ids,
                )
            ):
                break
            kept.append(receipt)
        return tuple(kept)

    def resolve_and_read(
        self, batch: IdentityWireBatchDecisions
    ) -> tuple[dict[str, Any], SemanticTurnRequest | None]:
        """Prepare all tentative identities together; publish none of their effects."""
        if not batch.finish:
            raise ValueError("resolve_and_read requires finish:true and the complete identity plan")
        self.fence()
        identity_replaced = (
            self.provisional_identity is not None
            and self.provisional_identity != batch.model_dump(mode="json")
        )
        cached = self._resolved_preparation
        self._resolved_preparation = None
        self.provisional_identity = None
        shadow = self._preview_copy()
        if identity_replaced:
            shadow.goal_lookups = self._committed_goal_lookups()
        result: dict[str, Any] = {}
        prepared = None
        stamp = ""
        with self.runner.measure("resolve_and_read"):
            try:
                with self.app.database_scope.publication(repeatable_read=True):
                    stamp = self.app.database_scope.canonical_read_stamp(str(self.tenant))
                    result = shadow.apply(batch)
                    if result.get("state_ready"):
                        if (
                            cached is not None
                            and cached.identity == batch
                            and cached.result == result
                            and cached.canonical_stamp == stamp
                            and cached.prepared.request.context.snapshot == shadow.snapshot
                        ):
                            # The same tentative writes were reconstructed. Rebind only
                            # after checking canonical state, identity result and scope.
                            shadow._context_preparation = (
                                self.app.database_scope.canonical_read_stamp(str(self.tenant)),
                                cached.prepared,
                            )
                        shadow.turn()
                        prepared = shadow._prepared_context
                    raise _PreviewComplete()
            except _PreviewComplete:
                pass
        if prepared is None:
            # Only candidate orientation survives a rejection, never tentative identity effects.
            self.goal_lookups = shadow.goal_lookups
            self.candidate_selectors = shadow.candidate_selectors
            self.lookups = shadow.lookups
            self.save_recovery()
            return result, None
        self.retained_state_entry_handles = [
            h.token for h in prepared.request.retained_state_entry_handles
        ]
        self.goal_lookups = shadow.goal_lookups
        self._resolved_preparation = _ResolvedPreparation(
            self._resolution_inputs(), stamp, batch, result, prepared
        )
        self.provisional_identity = batch.model_dump(mode="json")
        projected = reconciliation_request(prepared.turn, identity_pending=True)
        self.resolved_review_handles = {
            "state": [b.belief.token for o in projected.objects for b in o.beliefs],
            "goals": [g.handle.token for g in projected.goals],
        }
        self._delivered_turn = prepared.turn
        self._issued_turn_evidence_handles = prepared.turn.model_evidence_handles
        self.save_recovery()
        return {"status": "prepared", "published": False}, prepared.turn

    def reusable_resolution(
        self, identity: IdentityWireBatchDecisions
    ) -> _ResolvedPreparation | None:
        cached = self._resolved_preparation
        if (
            cached is None
            or cached.identity != identity
            or cached.inputs != self._resolution_inputs()
        ):
            return None
        if cached.canonical_stamp != self.app.database_scope.canonical_read_stamp(str(self.tenant)):
            return None
        return cached

    def adopt_resolution(
        self, cached: _ResolvedPreparation, result: dict[str, Any]
    ) -> SemanticTurnRequest | None:
        if result != cached.result or self.snapshot != cached.prepared.request.context.snapshot:
            return None
        with self.runner.measure("prepared_context_reuse"):
            prepared = replace(
                cached.prepared, transaction=self.app.database_scope.publication_token
            )
            self._prepared_context = prepared
            self._bootstrap_context = prepared.request.context
            self.retained_state_entry_handles = [
                h.token for h in prepared.request.retained_state_entry_handles
            ]
            self._delivered_turn = prepared.turn
            self.save_recovery()
            return prepared.turn

    def checkpoint_state(self, value: dict[str, Any]) -> None:
        self.fence()
        self.state_draft = value
        self.save_recovery()

    def issue(self, identifiers: Any) -> None:
        self.issued.update(str(identifier) for identifier in identifiers)
        self.save_recovery()

    def offer_candidates(
        self,
        ref: str,
        candidates: tuple[IdentityCandidate, ...] | list[IdentityCandidate],
        *,
        lookup_names: tuple[str, ...] = (),
    ) -> list[dict[str, Any]]:
        issued = self.candidate_selectors.setdefault(ref, {})
        reverse = {target: selector for selector, target in issued.items()}
        queried = {normalize_alias(name) for name in lookup_names}
        cards = []
        for candidate in candidates:
            target = str(candidate.object_id)
            selector = reverse.get(target)
            if selector is None:
                selector = f"{ref}/C{len(issued) + 1}"
                issued[selector] = target
                reverse[target] = selector
            card = {
                "selector": selector,
                "name": candidate.name,
                "kind": candidate.kind.value,
            }
            matched_alias = next(
                (alias for alias in candidate.aliases if normalize_alias(alias) in queried), None
            )
            if matched_alias is not None:
                card["matched_alias"] = matched_alias
            cards.append(card)
            self.issued.add(target)
        self.save_recovery()
        return cards

    def _convert_wire(self, batch: IdentityWireBatchDecisions) -> IdentityBatchDecisions:
        rows = []
        catalog_handles: set[str] | None = None
        for source_index, item in enumerate(batch.sources):
            source_id = self.refs.get(item.source)
            if source_id is None:
                raise IdentityValidationError("identity source selector was not issued")
            if self.app.evidence.get(self.tenant, source_id, self.principal) is None:
                raise IdentityValidationError("identity source is no longer visible")
            proposals = []
            issued = self.candidate_selectors.get(item.source, {})
            created_here = {
                proposal.local_id
                for proposal in item.decisions.proposals
                if proposal.action == "create" and proposal.local_id is not None
            }
            for proposal_index, proposal in enumerate(item.decisions.proposals):
                if (
                    proposal.action == "create"
                    and proposal.local_id is not None
                    and "/" in proposal.local_id
                    and not proposal.local_id.startswith(f"{item.source}/")
                ):
                    raise IdentityValidationError(
                        "creation local reference must belong to its source"
                    )
                targets = []
                for target_index, target in enumerate(proposal.targets):
                    if target in issued:
                        targets.append(issued[target])
                    elif target in created_here and target.startswith(f"{item.source}/"):
                        targets.append(target[len(item.source) + 1 :])
                    elif re.fullmatch(r"S[1-9][0-9]*/N[\w-]+", target) or re.fullmatch(
                        r"N[\w-]+", target
                    ):
                        targets.append(target)
                    else:
                        if target.startswith("h_"):
                            if catalog_handles is None:
                                catalog_handles = {
                                    entry.object.token
                                    for entry in reconciliation_request(
                                        self.turn(), identity_pending=True
                                    ).object_catalog
                                }
                            if target in catalog_handles:
                                candidate = next(
                                    (
                                        object_id
                                        for object_id in issued.values()
                                        if make_run_handle(
                                            self.tenant,
                                            self.snapshot,
                                            HandleKind.OBJECT,
                                            object_id,
                                        ).token
                                        == target
                                    ),
                                    None,
                                )
                                if candidate is not None:
                                    targets.append(candidate)
                                    continue
                        raise _IdentityTargetErrors(
                            [
                                {
                                    "source": item.source,
                                    "path": [
                                        "identity_batch",
                                        "sources",
                                        source_index,
                                        "decisions",
                                        "proposals",
                                        proposal_index,
                                        "targets",
                                        target_index,
                                    ],
                                    "target": target,
                                    "error": "target is not an issued candidate for this source",
                                    "instruction": "Choose an issued selector for this source or "
                                    "an Object handle linked to one of its issued candidates.",
                                }
                            ]
                        )
                proposals.append(
                    {
                        **proposal.model_dump(mode="json"),
                        "local_id": (
                            proposal.local_id[len(item.source) + 1 :]
                            if proposal.action == "create"
                            and proposal.local_id is not None
                            and proposal.local_id.startswith(f"{item.source}/")
                            else proposal.local_id
                        ),
                        "targets": targets,
                    }
                )
            rows.append(
                {
                    "source": item.source,
                    "decisions": {"proposals": proposals},
                    "withdrawal_reason": item.withdrawal_reason,
                }
            )
        converted = IdentityBatchDecisions.model_validate_json(
            json.dumps({"sources": rows, "finish": batch.finish})
        )
        return converted

    def _anchored_wire_output(
        self,
        ref: str,
        decisions: IdentityModelOutput,
        raw: dict[str, Any],
    ) -> IdentityOutput:
        evidence = self.app.evidence.get(self.tenant, self.refs[ref], self.principal)
        if evidence is None:
            raise IdentityValidationError("identity source is no longer visible")
        proposals = []
        for proposal in decisions.proposals:
            fields = proposal.model_dump(exclude={"mention"})
            fields["support"] = tuple(
                dict.fromkeys(
                    (
                        IdentitySupport(evidence_id=self.refs[ref]),
                        *proposal.support,
                    )
                )
            )
            proposals.append(IdentityProposal(**fields))
        return IdentityOutput(
            proposals=tuple(proposals),
            model_response_json=json.dumps(raw, sort_keys=True),
        )

    def command(self, ref: str) -> str:
        return f"shared:{self.batch_id}:{ref}"

    def validate_proposal(self, response: SemanticTurnResponse) -> tuple[str, ...]:
        with self.runner.measure("admission_validation"):
            if not self.ready and not (self.runner.identity_selectors):
                return (
                    "identity_not_ready: apply identity decisions and restage with issued handles",
                )
            return self.runner.app.semantic_loop.validate_identity_proposal(
                self.request(), response
            )

    def fence(self) -> None:
        if (
            self.app.objects.object_registry_version(self.tenant)
            != self.snapshot.object_cutoff_version
        ):
            raise IdentityValidationError(
                "shared identity registry fence changed; unrelated writes are not admitted"
            )

    def advance(self, ref: str, source: SharedIdentitySource) -> None:
        assert self.app.identities is not None and source.result is not None
        checkpoint = self.app.identities.checkpoint(self.tenant, self.principal, source.command)
        if (checkpoint.object_before, checkpoint.binding_before) != (
            self.snapshot.object_cutoff_version,
            self.snapshot.binding_cutoff_sequence,
        ):
            raise IdentityValidationError("identity checkpoint is not the frozen accepted prefix")
        self.snapshot = self.snapshot.model_copy(
            update={
                "object_cutoff_version": checkpoint.object_after,
                "binding_cutoff_sequence": checkpoint.binding_after,
            }
        )
        self.accepted[ref] = source
        output = source.accepted_output
        assert output is not None
        names = [
            p.local_id for p in output.proposals if p.action == "create" and p.local_id is not None
        ]
        mapping = self.mappings.setdefault(ref, {})
        for local, target in zip(names, source.result.created_object_ids, strict=True):
            if local in mapping and mapping[local] != target:
                raise IdentityValidationError("identity local reference changed its issued Object")
            mapping[local] = target
        self.pending.pop(ref, None)
        self.issues.pop(ref, None)
        self.issued.update(str(identifier) for identifier in source.result.created_object_ids)

    def restore_prefix(self) -> None:
        assert self.app.identities is not None
        for ref, source in self.refs.items():
            try:
                self.app.identities.checkpoint(self.tenant, self.principal, self.command(ref))
            except IdentityValidationError:
                break
            prepared = SharedIdentitySource(
                self.app.identities,
                self.principal,
                source,
                self.command(ref),
                as_of_sequence=self.snapshot.evidence_cutoff_sequence,
                on_demand_candidates=self.runner.identity_selectors,
            )
            self.advance(ref, prepared)
        self.ready = len(self.accepted) == len(self.refs)
        for correction in self.corrections:
            try:
                self.app.identities.checkpoint(self.tenant, self.principal, correction["command"])
            except IdentityValidationError:
                break  # Intent was saved, but this correction has not committed yet.
            ref = correction["source"]
            prepared = SharedIdentitySource(
                self.app.identities,
                self.principal,
                self.refs[ref],
                correction["command"],
                as_of_sequence=self.snapshot.evidence_cutoff_sequence,
                on_demand_candidates=self.runner.identity_selectors,
            )
            self.advance(ref, prepared)
        self.fence()
        self.save_recovery()

    def check_creation_names(
        self, ref: str, source: SharedIdentitySource, decisions: IdentityModelOutput
    ) -> dict[str, Any] | None:
        """Issue exact collisions before either initial or later creation."""
        assert self.app.identities is not None
        # A broad lookup can be truncated by related names. Check each proposed
        # creation's exact name at the source cutoff before applying identity.
        # Only a newly discovered collision needs another model judgment.
        for name in dict.fromkeys(
            p.name for p in decisions.proposals if p.action == "create" and p.name
        ):
            previously_issued = (
                set(self.candidate_selectors.get(ref, {}).values())
                if self.runner.identity_selectors
                else set(self.issued)
                - {
                    object_id
                    for mapping in self.mappings.values()
                    for object_id in mapping.values()
                }
            )
            # The sparse path checks exact collisions without broad-name
            # overflow. Legacy batches retain their broader alias guard,
            # including Objects created earlier in this same batch.
            exact = source.lookup((name,), exact_names_only=self.runner.identity_selectors)
            self.runner.sessions.record_lookup(self.tenant, self.batch_id, ref, (name,))
            self.lookups[ref] = list(dict.fromkeys((*self.lookups.get(ref, []), name)))
            found = self.app.identities.preview_compact(
                self.tenant,
                self.principal,
                self.refs[ref],
                names=(name,),
                as_of_sequence=self.snapshot.evidence_cutoff_sequence,
                exact_names_only=self.runner.identity_selectors,
            )
            self.fence()
            unseen = tuple(
                candidate
                for candidate in found.candidates
                if normalize_alias(name)
                in {
                    normalize_alias(candidate.name),
                    *(normalize_alias(alias) for alias in candidate.aliases),
                }
                if str(candidate.object_id) not in previously_issued
            )
            if unseen or exact["status"] == "partial":
                lookup_label = "exact-name" if self.runner.identity_selectors else "novelty"
                self.issue(c.object_id for c in unseen)
                self.runner.fault("after_identity_rejection")
                return {
                    "status": "rejected",
                    "unfinished_source": ref,
                    "error": (
                        f"{lookup_label} lookup remains incomplete; retain uncertainty"
                        if exact["status"] == "partial"
                        else f"{lookup_label} lookup found candidates; review them and "
                        "resubmit a match, distinct creation, or unresolved decision"
                    ),
                    "name": name,
                    "candidates": self.offer_candidates(ref, unseen)
                    if self.runner.identity_selectors
                    else [c.model_dump(mode="json", exclude={"evidence"}) for c in unseen],
                    "accepted": list(self.accepted),
                    "pending_decisions": self.pending.get(ref),
                    "state_ready": False,
                    "local_to_object_ids": self.mappings,
                }
        return None

    def correct_wire(
        self,
        ref: str,
        decisions: IdentityModelOutput,
        raw: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Append source discovery/correction; accepted receipts remain immutable."""
        assert self.app.identities is not None
        if not self.ready:
            raise IdentityValidationError("finish initial identity before correcting bindings")
        decisions = self._resolve_issued_identity_support(decisions)
        decisions = self.translate(decisions)
        output = self._anchored_wire_output(ref, decisions, raw)
        accepted_output = self.accepted[ref].accepted_output
        if accepted_output is not None and output.proposals == accepted_output.proposals:
            return None
        locals_created = {
            proposal.local_id
            for proposal in decisions.proposals
            if proposal.action == "create" and proposal.local_id is not None
        }
        if locals_created & self.mappings.get(ref, {}).keys():
            raise IdentityValidationError("new identity creation reused an issued local reference")
        self.fence()
        command = None
        if self.corrections:
            last = self.corrections[-1]
            try:
                self.app.identities.checkpoint(self.tenant, self.principal, last["command"])
            except IdentityValidationError:
                if last["source"] != ref:
                    raise IdentityValidationError(
                        "finish the pending source correction first"
                    ) from None
                command = last["command"]
        if command is None:
            command = f"shared:{self.batch_id}:correction:{len(self.corrections) + 1}:{ref}"
            self.corrections.append({"source": ref, "command": command})
            self.save_recovery()  # Record command membership before its atomic commit.
        source = SharedIdentitySource(
            self.app.identities,
            self.principal,
            self.refs[ref],
            command,
            as_of_sequence=self.snapshot.evidence_cutoff_sequence,
            expected_registry_version=self.snapshot.object_cutoff_version,
            on_demand_candidates=self.runner.identity_selectors,
        )
        creation_issue = self.check_creation_names(ref, source, decisions)
        if creation_issue is not None:
            return creation_issue
        issued = (
            set(self.refs.values())
            | self.issued_evidence
            | {e for s in self.searches for e in s.replay.evidence_ids}
        )
        requested = tuple(
            dict.fromkeys(
                support.evidence_id
                for proposal in decisions.proposals
                for support in proposal.support
                if support.evidence_id != source.source
            )
        )
        if not set(requested) <= issued:
            raise IdentityValidationError("identity correction support was not issued")
        if requested:
            source.extend(requested)
        targets = {target for proposal in decisions.proposals for target in proposal.targets}
        if not targets <= self.issued | locals_created:
            raise IdentityValidationError("identity correction target was not issued")
        issued_targets = targets & self.issued
        if issued_targets:
            source.context = self.app.identities.issue_prepared_objects(
                self.tenant,
                self.principal,
                source.source,
                command,
                tuple(ObjectId(target) for target in sorted(issued_targets)),
            )
        source.apply_anchored(output)
        source = SharedIdentitySource(
            self.app.identities,
            self.principal,
            self.refs[ref],
            command,
            as_of_sequence=self.snapshot.evidence_cutoff_sequence,
            on_demand_candidates=self.runner.identity_selectors,
        )
        self.advance(ref, source)
        self.runner.fault("after_identity_correction")
        self.save_recovery()
        return None

    def request(self) -> SemanticRunRequest:
        context = self._bootstrap_context
        if context is None or context.snapshot != self.snapshot:
            context = self.app.retrieval.bootstrap(
                self.tenant,
                self.principal,
                self.bootstrap.model_copy(update={"snapshot": self.snapshot}),
                in_write_transaction=self.app.database_scope.in_publication,
            )
            self._bootstrap_context = context
        else:
            # Reauthorize exact frozen members without rerunning candidate search/ranking.
            # Never reuse an authorization decision, including after document revocation.
            self.app.retrieval.expose(self.tenant, self.principal, context)
        if self.document_read_evidence_ids:
            hydration = self.app.retrieval.hydrate_evidence(
                self.tenant,
                self.principal,
                self.snapshot,
                tuple(EvidenceId(value) for value in sorted(self.document_read_evidence_ids)),
            )

            def merged(old: tuple[Any, ...], new: tuple[Any, ...]) -> tuple[Any, ...]:
                return tuple({item.handle: item for item in (*old, *new)}.values())

            context = ContextBundle.model_validate(
                {
                    **dict(context),
                    "visible_evidence": merged(context.visible_evidence, hydration.evidence),
                    "resolved_objects": merged(context.resolved_objects, hydration.objects),
                    "source_context": merged(context.source_context, hydration.sources),
                }
            )
        seeds = []
        for seed in self.searches:
            if seed.request.snapshot == self.snapshot:
                seeds.append(seed)
                continue
            # Membership and original receipt remain frozen. Rehydrate those exact members
            # at our accepted identity checkpoint; this does not rerank or discover new results.
            coverage = seed.replay.retrieval_coverage.model_copy(
                update={
                    "object_cutoff_version": self.snapshot.object_cutoff_version,
                    "binding_cutoff_sequence": self.snapshot.binding_cutoff_sequence,
                    "omissions": (
                        *seed.replay.retrieval_coverage.omissions,
                        "Exact prior Search members rehydrated after identity; "
                        "new bindings were not searched.",
                    ),
                }
            )
            seeds.append(
                seed.model_copy(
                    update={
                        "request": seed.request.model_copy(update={"snapshot": self.snapshot}),
                        "replay": seed.replay.model_copy(update={"retrieval_coverage": coverage}),
                    }
                )
            )
        return SemanticRunRequest(
            tenant_id=self.tenant,
            semantic_run_id=self.snapshot.scope_id,
            principal=self.principal,
            mode=RunMode.ASSIMILATE,
            capabilities=self.app.normal_write_capabilities,
            context=context,
            config=self.runner.config,
            prior_searches=tuple(seeds),
            document_read_evidence_handles=tuple(
                make_run_handle(self.tenant, self.snapshot, HandleKind.EVIDENCE, value)
                for value in sorted(self.document_read_evidence_ids)
            ),
            prior_goal_lookups=self.goal_lookups,
            retained_state_entry_handles=tuple(
                ObjectLocalStateEntryHandle(token=token)
                for token in self.retained_state_entry_handles
            ),
            direct_state_object_ids=(
                self.bootstrap.object_ids if self.runner.identity_selectors else ()
            ),
        )

    def _prepare_current_context(self) -> tuple[str, PreparedIdentityContext]:
        """Prepare/reuse inside one short transaction; never cache an authority decision."""
        with self.runner.measure("context_freshness_check"):
            request = self.request()  # Includes current snapshot/access checks.
            stamp = self.app.database_scope.canonical_read_stamp(str(self.tenant))
        cached = self._context_preparation
        if cached is not None and cached[0] == stamp:
            with self.runner.measure("context_incremental_reuse"):
                prepared = self.app.semantic_loop.advance_identity_context(
                    request,
                    replace(cached[1], transaction=self.app.database_scope.publication_token),
                )
                if prepared is not None:
                    return stamp, prepared
        with self.runner.measure("context_preparation"):
            return stamp, self.app.semantic_loop.prepare_identity_context(request)

    def turn(self) -> SemanticTurnRequest:
        if self.provisional_identity is not None and not self.ready:
            # Saved Goal scopes can name tentative Objects. Reconstruct those identities
            # before reauthorizing their receipts, including after process recovery.
            _, turn = self.resolve_and_read(
                IdentityWireBatchDecisions.model_validate_json(
                    json.dumps(self.provisional_identity)
                )
            )
            if turn is None:
                raise IdentityValidationError("provisional identity could not restore read context")
            return turn
        previous = self.retained_state_entry_handles
        try:
            with self.app.database_scope.publication(repeatable_read=True):
                stamp, prepared = self._prepare_current_context()
                request, turn = prepared.request, prepared.turn
                retained = [handle.token for handle in request.retained_state_entry_handles]
                if retained != previous:
                    # The transaction must finish before advancing the delivered cache.
                    self.retained_state_entry_handles = retained
                    self.save_recovery()
        except BaseException:
            self.retained_state_entry_handles = previous
            raise
        self._prepared_context = prepared
        self._context_preparation = (stamp, prepared)
        self._delivered_turn = turn
        self._issued_turn_evidence_handles = turn.model_evidence_handles
        self._issued_lookup_context = (
            self.snapshot,
            self.bootstrap.object_ids,
            len(self.searches),
        )
        return turn

    def read_document_sections(
        self, handles: tuple[str, ...]
    ) -> tuple[dict[str, Any], SemanticTurnRequest]:
        """Issue adjacent sections as context without adding batch triggers or Search rounds."""
        self.fence()
        issued = {handle.token: handle for handle in self._issued_turn_evidence_handles}
        if (
            not 1 <= len(handles) <= 8
            or len(set(handles)) != len(handles)
            or any(h not in issued for h in handles)
        ):
            raise ValueError("document reads require one to eight unique issued Evidence handles")
        neighbors = self.app.retrieval.document_neighbor_ids(
            self.tenant,
            self.principal,
            self.snapshot,
            tuple(issued[h] for h in handles),
        )
        additions = {str(value) for values in neighbors.values() for value in values}
        self.document_read_evidence_ids.update(additions)
        self.issued_evidence.update(additions)
        # Recovery stores membership, never text or an authorization decision.
        self.save_recovery()
        turn = self.turn()
        return {
            "sections": [
                {
                    "evidence": handle,
                    "adjacent_evidence": [
                        make_run_handle(
                            self.tenant, self.snapshot, HandleKind.EVIDENCE, str(value)
                        ).token
                        for value in neighbors[handle]
                    ],
                    "status": "available"
                    if neighbors[handle]
                    else "no_authorized_adjacent_section",
                }
                for handle in handles
            ]
        }, turn

    def read_evidence_contents(self, handles: tuple[str, ...]) -> dict[str, str]:
        with self.runner.measure("evidence_read"):
            """Read issued Evidence and visible Goal support; authorize each requested source."""
            self.fence()
            issued = {handle.token: handle for handle in self._issued_turn_evidence_handles}
            if self._delivered_turn is not None:
                for goal in self._delivered_turn.goals:
                    issued.update((handle.token, handle) for handle in goal.basis_evidence)
                lookups = list(self._delivered_turn.goal_lookup_results)
                while lookups:
                    lookup = lookups.pop()
                    lookups.extend(lookup.get("results", []))
                    for field in ("goals", "history"):
                        for goal in lookup.get(field, []):
                            if isinstance(goal, dict):
                                for value in goal.get("basis_evidence", []):
                                    handle = RunHandle.model_validate_json(json.dumps(value))
                                    issued[handle.token] = handle
            if (
                not 1 <= len(handles) <= 8
                or len(handles) != len(set(handles))
                or any(handle not in issued for handle in handles)
            ):
                raise ValueError("Evidence read requires one to eight unique issued handles")
            hydration = self.app.retrieval.hydrate_evidence_handles(
                self.tenant,
                self.principal,
                self.snapshot,
                tuple(issued[handle] for handle in handles),
            )
            from fyralis.semantic_loop import escape_reserved_citations

            return {
                item.handle.token: escape_reserved_citations(item.content)
                for item in hydration.evidence
            }

    def embed_passage_texts(self, texts: tuple[str, ...]) -> tuple[tuple[float, ...], ...]:
        """Rank already-authorized operation-local passages through the existing cache."""
        self.fence()
        return self.app.object_states.embed_context_texts(self.tenant, texts)

    def lookup(self, lookup: IdentityBatchLookup) -> dict[str, Any]:
        with self.runner.measure("identity_lookup"):
            self.fence()
            assert self.app.identities is not None
            result = []
            if any(item.source not in self.refs for item in lookup.sources):
                raise ValueError("lookup source was not issued")
            operations = [
                partial(
                    self.app.identities.preview_compact,
                    self.tenant,
                    self.principal,
                    self.refs[item.source],
                    names=(name,),
                    exclude_candidate_ids=tuple(
                        ObjectId(i) for i in self.lookup_seen.get(item.source, [])
                    ),
                    as_of_sequence=self.snapshot.evidence_cutoff_sequence,
                )
                for item in lookup.sources
                for name in item.names
            ]
            previews = iter(
                self.app.database_scope.parallel_reads(operations)
                if len(operations) > 1
                else [operation() for operation in operations]
            )
            for item in lookup.sources:
                if item.source not in self.refs:
                    raise ValueError("lookup source was not issued")
                self.runner.sessions.record_lookup(
                    self.tenant, self.batch_id, item.source, item.names
                )
                self.lookups[item.source] = list(
                    dict.fromkeys((*self.lookups.get(item.source, []), *item.names))
                )
                # Novelty is name-scoped. A broad name must not erase a narrow name's check.
                candidates: dict[ObjectId, IdentityCandidate] = {}
                checked_names: list[str] = []
                for _name in item.names:
                    context = next(previews)
                    candidates.update((c.object_id, c) for c in context.candidates)
                    checked_names.extend(context.checked_candidate_names)
                self.lookup_seen[item.source] = list(
                    dict.fromkeys((*self.lookup_seen.get(item.source, []), *map(str, candidates)))
                )
                cards = (
                    self.offer_candidates(
                        item.source, list(candidates.values()), lookup_names=item.names
                    )
                    if self.runner.identity_selectors
                    else [
                        c.model_dump(mode="json", exclude={"evidence"}) for c in candidates.values()
                    ]
                )
                if not self.runner.identity_selectors:
                    self.issue(c.object_id for c in candidates.values())
                else:
                    # Deliver State for exact requested names before the model drafts changes.
                    # Broad lexical candidates remain orientation, without flooding State context.
                    names = {normalize_alias(name) for name in item.names}
                    state_ids = tuple(
                        candidate.object_id
                        for candidate in candidates.values()
                        if names
                        & {normalize_alias(n) for n in (candidate.name, *candidate.aliases)}
                    )
                    ids = tuple(dict.fromkeys((*self.bootstrap.object_ids, *state_ids)))
                    if ids != self.bootstrap.object_ids:
                        self.bootstrap = self.bootstrap.model_copy(update={"object_ids": ids})
                        self._bootstrap_context = None
                        self.save_recovery()
                result.append(
                    {
                        "source": item.source,
                        "candidates": cards,
                        "checked_candidate_names": tuple(dict.fromkeys(checked_names)),
                        "more_candidates_available": any(
                            normalize_alias(name) not in checked_names for name in item.names
                        ),
                        "continuation": "Repeat these names for the next candidate page; "
                        "previously returned candidates remain usable.",
                    }
                )
            self.fence()
            if self.runner.identity_selectors and self._issued_lookup_context == (
                self.snapshot,
                self.bootstrap.object_ids,
                len(self.searches),
            ):
                # No exact-name root was added since the issued turn. Candidate cards
                # above are fresh; recheck frozen access without rebuilding State/Goals.
                # An explicit empty delta tells both provider paths not to refresh again.
                self.request()
                return {"sources": result, "context_delta": {}}
            return {"sources": result}

    def _wire_keys(self, ref: str, proposals: list[dict[str, Any]]) -> set[tuple[Any, ...]]:
        return {(proposal["decision_key"],) for proposal in proposals}

    def _resolve_issued_identity_support(
        self, value: _IdentitySupportEnvelope
    ) -> _IdentitySupportEnvelope:
        """Accept a visible Evidence handle only when this batch actually issued it."""
        issued_ids = (
            set(self.refs.values())
            | self.issued_evidence
            | {e for search in self.searches for e in search.replay.evidence_ids}
        )
        by_handle = {
            make_run_handle(
                self.tenant, self.snapshot, HandleKind.EVIDENCE, str(evidence_id)
            ).token: str(evidence_id)
            for evidence_id in issued_ids
        }
        data = value.model_dump(mode="json")
        decisions = (
            [source["decisions"] for source in data["sources"]] if "sources" in data else [data]
        )
        changed = False
        for decision in decisions:
            for proposal in decision["proposals"]:
                for support in proposal["support"]:
                    evidence_id = support["evidence_id"]
                    if evidence_id in by_handle:
                        support["evidence_id"] = by_handle[evidence_id]
                        changed = True
        return type(value).model_validate_json(json.dumps(data)) if changed else value

    def apply(self, batch: IdentityBatchDecisions | IdentityWireBatchDecisions) -> dict[str, Any]:
        if isinstance(batch, IdentityWireBatchDecisions):
            batch = self._resolve_issued_identity_support(batch)
        else:
            batch = self._resolve_issued_identity_support(batch)
        wire_rows = (
            {item.source: item.decisions.model_dump(mode="json") for item in batch.sources}
            if isinstance(batch, IdentityWireBatchDecisions)
            else {}
        )
        if isinstance(batch, IdentityWireBatchDecisions):
            try:
                batch = self._convert_wire(batch)
            except IdentityValidationError as error:
                for ref, incoming in wire_rows.items():
                    if ref in self.accepted or ref not in self.refs:
                        continue
                    previous = self.pending.get(ref, {"proposals": []})
                    proposals = list(previous["proposals"])
                    if not proposals and not incoming["proposals"]:
                        continue
                    known = {p["decision_key"] for p in proposals}
                    for proposal in incoming["proposals"]:
                        key = proposal["decision_key"]
                        if key not in known:
                            proposals.append(proposal)
                            known.add(key)
                    self.pending[ref] = {"proposals": proposals, "wire": True}
                self.save_recovery()
                self.runner.fault("after_identity_rejection")
                return {
                    "status": "rejected",
                    "error": str(error),
                    **(
                        {"issues": error.issues} if isinstance(error, _IdentityTargetErrors) else {}
                    ),
                    "pending_sources": list(self.pending),
                    "pending_decisions": self.pending,
                    "accepted": list(self.accepted),
                    "state_ready": False,
                    "local_to_object_ids": self.mappings,
                }
        supplied = {s.source: s.decisions for s in batch.sources}
        withdrawals = {s.source: s.withdrawal_reason for s in batch.sources if s.withdrawal_reason}
        if len(supplied) != len(batch.sources) or not supplied.keys() <= self.refs.keys():
            raise ValueError("identity decisions require unique issued source references")
        order = list(self.refs)
        stop = (
            len(order) if batch.finish else max((order.index(r) + 1 for r in supplied), default=0)
        )
        if not batch.finish and any(
            r not in supplied and r not in self.accepted for r in order[:stop]
        ):
            raise ValueError("unfinished prefix requires explicit decisions, including no-ops")
        for item in batch.sources:
            if item.source not in self.accepted and item.decisions.proposals:
                incoming = wire_rows.get(item.source, item.decisions.model_dump(mode="json"))
                previous = self.pending.get(item.source, {"proposals": []})
                # Retain previously declared occurrences across failed retries, including work
                # behind a rejected source. These are model proposals, not a noun census.
                proposals = list(previous["proposals"])
                if item.source in wire_rows:
                    if previous.get("proposals") and not previous.get("wire"):
                        raise IdentityValidationError("identity repair protocol changed")
                    retained_keys = {p["decision_key"] for p in proposals}
                    for proposal in incoming["proposals"]:
                        key = proposal["decision_key"]
                        if key not in retained_keys:
                            proposals.append(proposal)
                            retained_keys.add(key)
                    self.pending[item.source] = {"proposals": proposals, "wire": True}
                else:
                    retained = Counter(normalize_alias(p["mention"]["text"]) for p in proposals)
                    seen: Counter[str] = Counter()
                    for proposal in incoming["proposals"]:
                        label = normalize_alias(proposal["mention"]["text"])
                        seen[label] += 1
                        if seen[label] > retained[label]:
                            proposals.append(proposal)
                    self.pending[item.source] = {"proposals": proposals}
        # Save intent before commits: an interruption cannot discard later supplied sources.
        self.save_recovery()
        assert self.app.identities is not None
        for ref in order[:stop]:
            decisions = supplied.get(ref, IdentityModelOutput(proposals=()))
            try:
                if ref in self.accepted:
                    if ref in wire_rows and decisions.proposals:
                        correction_issue = self.correct_wire(ref, decisions, wire_rows[ref])
                        if correction_issue is not None:
                            return correction_issue
                    elif ref in supplied and ref not in wire_rows:
                        self.accepted[ref].apply(self.translate(decisions))
                    continue
                if (
                    self.pending.get(ref, {}).get("proposals")
                    and not decisions.proposals
                    and ref not in withdrawals
                    and (
                        not self.pending[ref].get("wire")
                        or self._wire_keys(ref, self.pending[ref]["proposals"])
                    )
                ):
                    raise IdentityValidationError(
                        "pending identity requires corrected decisions, supported uncertainty, "
                        "or an explicit withdrawal_reason; omission is not acceptance"
                    )
                if ref in wire_rows:
                    declared_wire = self._wire_keys(
                        ref, self.pending.get(ref, {}).get("proposals", [])
                    )
                    retained_wire = self._wire_keys(ref, wire_rows[ref]["proposals"])
                    omitted_wire = sorted(declared_wire - retained_wire, key=repr)
                    omitted: Any = omitted_wire
                    omitted_display: Any = omitted_wire
                else:
                    declared_legacy = Counter(
                        normalize_alias(p["mention"]["text"])
                        for p in self.pending.get(ref, {}).get("proposals", [])
                    )
                    retained_legacy = Counter(
                        normalize_alias(p.mention.text)
                        for p in decisions.proposals
                        if p.mention is not None
                    )
                    omitted = declared_legacy - retained_legacy
                    omitted_display = dict(omitted)
                if omitted and ref not in withdrawals:
                    raise IdentityValidationError(
                        "pending identity omitted previously submitted mentions: "
                        f"{omitted_display}. "
                        "Retain supported proposals, explicitly retain source uncertainty, or "
                        "provide withdrawal_reason for the removed proposals."
                    )
                self.fence()
                source = SharedIdentitySource(
                    self.app.identities,
                    self.principal,
                    self.refs[ref],
                    self.command(ref),
                    as_of_sequence=self.snapshot.evidence_cutoff_sequence,
                    expected_registry_version=self.snapshot.object_cutoff_version,
                    on_demand_candidates=self.runner.identity_selectors,
                )
                creation_issue = self.check_creation_names(ref, source, decisions)
                if creation_issue is not None:
                    return creation_issue
                # Every frozen batch trigger was issued in identity_sources. Supporting
                # another trigger does not require rediscovering it through Search.
                issued = (
                    set(self.refs.values())
                    | self.issued_evidence
                    | {e for s in self.searches for e in s.replay.evidence_ids}
                )
                requested = tuple(
                    dict.fromkeys(
                        s.evidence_id
                        for p in decisions.proposals
                        for s in p.support
                        if s.evidence_id != source.source
                    )
                )
                if not set(requested) <= set(issued):
                    raise IdentityValidationError(
                        "identity support was not issued in initial source context, "
                        "the batch, or Search: " + ", ".join(sorted(set(requested) - set(issued)))
                    )
                if requested:
                    source.extend(requested)
                decisions = self.translate(decisions)
                available = {str(c.object_id) for c in source.context.candidates}
                targets = {t for p in decisions.proposals for t in p.targets}
                additional = tuple(ObjectId(t) for t in sorted((targets & self.issued) - available))
                if additional:
                    source.context = self.app.identities.issue_prepared_objects(
                        self.tenant,
                        self.principal,
                        self.refs[ref],
                        self.command(ref),
                        additional,
                    )
                if ref in withdrawals:
                    self.withdrawals[ref] = withdrawals[ref]
                    self.save_recovery()
                outcome = (
                    source.apply_anchored(
                        self._anchored_wire_output(ref, decisions, wire_rows[ref])
                    )
                    if ref in wire_rows
                    else source.apply(decisions)
                )
                if outcome["status"] == "rejected":
                    self.issues[ref] = str(outcome["error"])
                    self.save_recovery()
                    self.runner.fault("after_identity_rejection")
                    return {
                        **outcome,
                        "unfinished_source": ref,
                        "pending_sources": list(self.pending),
                        "pending_decisions": self.pending.get(ref),
                        "accepted": list(self.accepted),
                        "state_ready": False,
                        "local_to_object_ids": self.mappings,
                    }
                # Reload the atomic accepted receipt, including anchored output/local mappings.
                source = SharedIdentitySource(
                    self.app.identities,
                    self.principal,
                    self.refs[ref],
                    self.command(ref),
                    as_of_sequence=self.snapshot.evidence_cutoff_sequence,
                    on_demand_candidates=self.runner.identity_selectors,
                )
                self.advance(ref, source)
                self.pending.pop(ref, None)
                if ref in withdrawals:
                    self.withdrawals[ref] = withdrawals[ref]
                self.runner.fault("after_identity_checkpoint")
                self.save_recovery()
            except IdentityValidationError as error:
                self.issues[ref] = str(error)
                self.save_recovery()
                self.runner.fault("after_identity_rejection")
                return {
                    "status": "rejected",
                    "unfinished_source": ref,
                    "pending_sources": list(self.pending),
                    "pending_decisions": self.pending.get(ref),
                    "error": str(error),
                    "accepted": list(self.accepted),
                    "state_ready": False,
                    "local_to_object_ids": self.mappings,
                }
        self.ready = len(self.accepted) == len(self.refs)
        return {
            "status": "accepted",
            "withdrawals": self.withdrawals,
            "sources": {
                ref: {
                    "binding_ids": list(source.result.binding_ids),
                    "unresolved_count": source.result.unresolved_count,
                    "unanchored_mentions": [
                        a.model_dump(mode="json")
                        for a in source.accepted_output.unanchored_mentions
                    ],
                }
                for ref, source in self.accepted.items()
                if source.result is not None and source.accepted_output is not None
            },
            "accepted": list(self.accepted),
            "state_ready": self.ready,
            "local_to_object_ids": self.mappings,
        }

    def translate(self, decisions: IdentityModelOutput) -> IdentityModelOutput:
        mapping = {
            f"{ref}/{local}": target
            for ref, mappings in self.mappings.items()
            for local, target in mappings.items()
        }
        return decisions.model_copy(
            update={
                "proposals": tuple(
                    p.model_copy(update={"targets": tuple(mapping.get(t, t) for t in p.targets)})
                    for p in decisions.proposals
                )
            }
        )

    def lookup_goals(self, payload: dict[str, Any]) -> PreparedGoalLookupResult:
        with self.runner.measure("goal_lookup"):
            self.fence()
            self.app.semantic_loop.check_goal_lookup(payload, self.goal_lookups)
            updated_resolution = None
            prepared = None
            context_stamp = None
            receipts: tuple[GoalLookupReceipt, ...] = ()
            result = None
            # Re-create tentative identities only for this short read transaction.
            # Nothing, including shadow recovery bookkeeping, survives its rollback.
            cached = self._resolved_preparation
            if cached is not None:
                try:
                    with self.app.database_scope.publication(repeatable_read=True):
                        reusable = self.reusable_resolution(cached.identity)
                        stamp = (
                            reusable.canonical_stamp
                            if reusable is not None
                            else self.app.database_scope.canonical_read_stamp(str(self.tenant))
                        )
                        shadow = self._preview_copy()
                        identity_result = shadow.apply(cached.identity)
                        if identity_result.get("state_ready"):
                            turn = (
                                shadow.adopt_resolution(reusable, identity_result)
                                if reusable is not None
                                else None
                            )
                            phase = (
                                "goal_prepared_reuse"
                                if turn is not None
                                else "goal_preparation_refresh"
                            )
                            with self.runner.measure(phase):
                                if turn is None:
                                    shadow.turn()
                                assert shadow._prepared_context is not None
                                prepared, receipts, result = (
                                    self.app.semantic_loop.prepare_goal_lookup(
                                        shadow._prepared_context.request,
                                        payload,
                                        prepared=shadow._prepared_context,
                                    )
                                )
                            updated_resolution = _ResolvedPreparation(
                                "", stamp, cached.identity, identity_result, prepared
                            )
                        raise _PreviewComplete()
                except _PreviewComplete:
                    pass
            if prepared is None:
                with self.app.database_scope.publication(repeatable_read=True):
                    context_stamp, base = self._prepare_current_context()
                    with self.runner.measure("goal_prepared_reuse"):
                        prepared, receipts, result = self.app.semantic_loop.prepare_goal_lookup(
                            base.request, payload, prepared=base
                        )
            assert result is not None
            previous_receipts = self.goal_lookups
            previous_retained = self.retained_state_entry_handles
            self.goal_lookups = (*self.goal_lookups, *receipts)
            self.retained_state_entry_handles = [
                handle.token for handle in prepared.request.retained_state_entry_handles
            ]
            try:
                self.save_recovery()
            except BaseException:
                self.goal_lookups = previous_receipts
                self.retained_state_entry_handles = previous_retained
                raise
            self._resolved_preparation = (
                replace(updated_resolution, inputs=self._resolution_inputs())
                if updated_resolution is not None
                else None
            )
            self._delivered_turn = result.turn
            self._prepared_context = prepared
            self._context_preparation = (
                (context_stamp, prepared) if context_stamp is not None else None
            )
            self._issued_turn_evidence_handles = result.turn.model_evidence_handles
            self._issued_lookup_context = (
                self.snapshot,
                self.bootstrap.object_ids,
                len(self.searches),
            )
            return result

    def lookup_investigations(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self.app.semantic_loop.lookup_investigations(self.request(), payload)

    def search(self, value: InlineSearchQuestions) -> InlineSearchResult:
        with self.runner.measure("search"):
            if len(self.searches) >= self.runner.config.max_search_rounds:
                raise ToolRejection(
                    "search_budget_exhausted",
                    "No Search rounds remain.",
                    "Finish using issued context; do not retry Search.",
                )
            if len(value.questions) > self.runner.config.max_questions_per_search:
                raise ToolRejection(
                    "search_question_budget_exhausted",
                    "Too many questions in one Search call.",
                    f"Use at most {self.runner.config.max_questions_per_search} questions.",
                    "/questions",
                )
            previous = {
                key
                for search in self.searches
                for key in InlineSearchQuestions(
                    questions=search.request.questions,
                    breadth=search.request.delivery_breadth,
                ).question_keys()
            }
            if any(key in previous for key in value.question_keys()):
                raise ToolRejection(
                    "duplicate_search_question",
                    "This question and breadth were already searched.",
                    "Use its previous result, ask a distinct question, or expand a focused page.",
                    "/questions",
                )
            request = self.request()
            prior = tuple(
                self.app.retrieval.hydrate_search_replay(
                    self.tenant, self.principal, s.request, s.replay
                )
                for s in request.prior_searches
            )
            max_results, max_characters = value.budget_limits(
                self.runner.config.search_max_results,
                self.runner.config.search_max_characters,
            )
            search = SearchRequest(
                delivery_breadth=value.breadth,
                questions=value.questions,
                snapshot=self.snapshot,
                anchors=anchors_from_contexts(request.context, *(s.results for s in prior)),
                budget=RetrievalBudget(
                    max_results=max_results,
                    max_characters=max_characters,
                ),
            )
            result = self.app.retrieval.search(self.tenant, self.principal, search)
            replay = self.app.retrieval.make_search_replay_payload(
                self.tenant, self.principal, result
            )
            seed = PriorSearch(request=search, replay=replay)
            self.runner.sessions.record_search(
                self.tenant, self.batch_id, seed.model_dump(mode="json")
            )
            self.searches.append(seed)
            projected = compact_search_results(
                request.context,
                (*prior, result),
                # Exact already-issued handles suffice for delta bookkeeping. Search,
                # replay hydration and exposure above/below still authorize each read.
                initially_visible_evidence_handles=self._issued_turn_evidence_handles,
            )[-1]
            digest = _digest(result.model_dump(mode="json"))
            exposure = self.app.retrieval.expose(self.tenant, self.principal, result.results)
            self.issue(o.object_id for o in exposure.objects)
            return InlineSearchResult(
                identity_evidence_ids={e.handle.token: e.evidence_id for e in exposure.evidence},
                identity_object_ids={}
                if self.runner.identity_selectors
                else {o.handle.token: str(o.object_id) for o in exposure.objects},
                search=projected,
                remaining_search_rounds=self.runner.config.max_search_rounds - len(self.searches),
                request_digest=_digest(value.model_dump(mode="json")),
                result_digest=digest,
                tool_result_digest=_digest(projected.model_dump(mode="json")),
                elapsed_milliseconds=0,
            )
