"""Explicit fresh-source shared conversation; ordinary ingestion defaults are unchanged."""

import hashlib
import json
from collections import Counter
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import uuid4

from fyralis.app.compose import RuntimeApplication
from fyralis.app.shared_identity import SharedIdentitySource
from fyralis.evidence import EvidenceRouteEvent
from fyralis.foundation import EvidenceId, ObjectId, PrincipalContext
from fyralis.objects import IdentityModelOutput, IdentityValidationError, normalize_alias
from fyralis.providers import IdentityBatchDecisions, IdentityBatchLookup, compact_identity_context
from fyralis.retrieval import (
    BootstrapMode,
    BootstrapRequest,
    RetrievalBudget,
    RetrievalSnapshot,
    SearchRequest,
    anchors_from_contexts,
)
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    GoalLookupReceipt,
    InlineSearchExecutor,
    InlineSearchQuestions,
    InlineSearchResult,
    InvestigationLookupModel,
    PriorSearch,
    RunCapability,
    RunMode,
    SemanticExecutionConfig,
    SemanticRunRequest,
    SemanticTurnRequest,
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


class SharedBatchModel(Protocol):
    def reconcile_identity_batch(
        self,
        request: SemanticTurnRequest,
        sources: list[dict[str, Any]],
        execute_search: InlineSearchExecutor,
        apply_batch: Callable[[IdentityBatchDecisions], dict[str, Any]],
        lookup_batch: Callable[[IdentityBatchLookup], dict[str, Any]],
        current_turn: Callable[[], SemanticTurnRequest],
        lookup_investigations: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
        lookup_goals: Callable[[dict[str, Any]], dict[str, Any]] | None = None,
    ) -> BeliefReconciliationOutput: ...


def _digest(value: Any) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


class SharedIdentityBatchRunner:
    """One bounded provider session followed by the real semantic admission pipeline.

    A caller stages sources with append_for_identity first. Accepted identities are replayed,
    never regenerated. This entry point intentionally handles only held ASSIMILATE routes.
    """

    def __init__(
        self,
        app: RuntimeApplication,
        sessions: SharedIdentitySessions,
        model: SharedBatchModel,
        config: SemanticExecutionConfig,
        *,
        fault: Callable[[str], None] | None = None,
    ) -> None:
        if app.identities is None:
            raise ValueError("shared identity service is required")
        self.app, self.sessions, self.model, self.config = app, sessions, model, config
        self.fault = fault or (lambda _: None)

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
        self, principal: PrincipalContext, sources: tuple[EvidenceId, ...]
    ) -> AssimilationBatchWorkResult:
        if not 1 <= len(sources) <= 8 or len(set(sources)) != len(sources):
            raise ValueError("one to eight distinct fresh sources required")
        tenant = principal.tenant_id
        spec = {
            "principal": principal.model_dump(mode="json"),
            "sources": list(sources),
            "config": self.config.model_dump(mode="json"),
            "contract": "shared-identity-batch-v1",
        }
        if RunCapability.GOAL in self.app.normal_write_capabilities:
            spec["goal_contract"] = "goal-v1"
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
        events: tuple[EvidenceRouteEvent, ...] = ()
        try:
            events = self.app.evidence.claim_identity_sources(tenant, sources, owner, until)
            if len(events) != len(sources):
                raise ValueError(
                    "shared batch requires fresh held sources for this capability selection"
                )
            # Submission order can differ from route order when timestamps tie.
            # Keep the caller spec for replay lookup; execute canonical frozen membership.
            events = tuple(sorted(events, key=lambda event: (event.created_at, event.event_id)))
            sources = tuple(event.evidence_id for event in events)
            batch = self.app.assimilation_batches.begin_or_load(
                events,
                principal,
                self.config,
                2,
                policy_id="shared-identity-batch-v1",
                target_size=len(sources),
            )
            if batch.status in {AssimilationStatus.COMPLETE, AssimilationStatus.FAILED}:
                self.app.evidence.acknowledge_outbox_batch(
                    tenant, tuple(e.event_id for e in events), owner
                )
                self._authorize_goal_replay(batch, principal)
                return AssimilationBatchWorkResult(batch=batch, acknowledged=True, replayed=True)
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
                self, principal, sources, batch.batch_id, bootstrap, snapshot, saved
            )
            if saved["final"] is None:
                session.restore_prefix()
                turn = session.turn()
                evidence = reconciliation_request(turn, identity_pending=True).model_dump(
                    mode="json"
                )["evidence"]
                cards = []
                assert self.app.identities is not None
                for ref, source in session.refs.items():
                    context = self.app.identities.preview_compact(tenant, principal, source)
                    card = compact_identity_context(context, evidence)
                    session.issued_evidence.update(
                        str(s.evidence_id) for s in (context.trigger, *context.context)
                    )
                    session.issue(c.object_id for c in context.candidates)
                    card.update(
                        source=ref,
                        accepted=ref in session.accepted,
                        pending_decisions=session.pending.get(ref),
                        pending_issue=session.issues.get(ref),
                        withdrawal_reason=session.withdrawals.get(ref),
                        local_to_object_ids=session.mappings.get(ref, {}),
                    )
                    cards.append(card)
                session.fence()
                output = self.model.reconcile_identity_batch(
                    turn,
                    cards,
                    session.search,
                    session.apply,
                    session.lookup,
                    session.turn,
                    **(
                        {"lookup_investigations": session.lookup_investigations}
                        if isinstance(self.model, InvestigationLookupModel)
                        and self.model.supports_investigation_lookup
                        else {}
                    ),
                    **(
                        {"lookup_goals": session.lookup_goals}
                        if getattr(self.model, "supports_goal_lookup", False)
                        else {}
                    ),
                )
                if not session.ready:
                    result = session.apply(IdentityBatchDecisions(sources=(), finish=True))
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
            session.snapshot = RetrievalSnapshot.model_validate_json(json.dumps(final["snapshot"]))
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
            batch = self.app.assimilation_batches.record_outcome(tenant, batch.batch_id, outcome)
            self.fault("after_batch_receipt")
            if batch.status not in {AssimilationStatus.COMPLETE, AssimilationStatus.FAILED}:
                return AssimilationBatchWorkResult(batch=batch, acknowledged=False)
            self.app.evidence.acknowledge_outbox_batch(
                tenant, tuple(e.event_id for e in events), owner
            )
            return AssimilationBatchWorkResult(
                batch=batch, acknowledged=True, replayed=outcome.replayed
            )
        finally:
            if events:
                self.app.evidence.release_outbox_batch(
                    tenant, tuple(e.event_id for e in events), owner
                )
            self.app.assimilation_batches.release_tenant(tenant, owner)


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
    ) -> None:
        self.runner, self.app, self.principal = runner, runner.app, principal
        self.tenant, self.batch_id, self.bootstrap = principal.tenant_id, batch_id, bootstrap
        self.snapshot = snapshot
        self.refs = {f"S{i}": s for i, s in enumerate(sources, 1)}
        self.accepted: dict[str, SharedIdentitySource] = {}
        self.mappings: dict[str, dict[str, str]] = {}
        self.lookups: dict[str, list[str]] = saved["lookups"]
        self.searches = [PriorSearch.model_validate_json(json.dumps(s)) for s in saved["searches"]]
        self.ready = False
        recovery = saved.get("recovery", {})
        self.goal_lookups = tuple(
            GoalLookupReceipt.model_validate_json(json.dumps(item))
            for item in recovery.get("goal_lookups", ())
        )
        self.pending: dict[str, dict[str, Any]] = recovery.get("pending", {})
        self.withdrawals: dict[str, str] = recovery.get("withdrawals", {})
        self.issued: set[str] = set(recovery.get("issued", ()))
        self.issues: dict[str, str] = recovery.get("issues", {})
        self.issued_evidence: set[str] = set(recovery.get("issued_evidence", ()))

    def save_recovery(self) -> None:
        self.runner.sessions.record_recovery(
            self.tenant,
            self.batch_id,
            {
                "goal_lookups": [item.model_dump(mode="json") for item in self.goal_lookups],
                "pending": self.pending,
                "issues": self.issues,
                "withdrawals": self.withdrawals,
                "issued": sorted(self.issued),
                "issued_evidence": sorted(self.issued_evidence),
            },
        )

    def issue(self, identifiers: Any) -> None:
        self.issued.update(str(identifier) for identifier in identifiers)
        self.save_recovery()

    def command(self, ref: str) -> str:
        return f"shared:{self.batch_id}:{ref}"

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
        checkpoint = self.app.identities.checkpoint(self.tenant, self.principal, self.command(ref))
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
        self.mappings[ref] = dict(zip(names, source.result.created_object_ids, strict=True))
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
            )
            self.advance(ref, prepared)
        self.ready = len(self.accepted) == len(self.refs)
        self.fence()
        self.save_recovery()

    def request(self) -> SemanticRunRequest:
        context = self.app.retrieval.bootstrap(
            self.tenant,
            self.principal,
            self.bootstrap.model_copy(update={"snapshot": self.snapshot}),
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
            prior_goal_lookups=self.goal_lookups,
        )

    def turn(self) -> SemanticTurnRequest:
        return self.app.semantic_loop.preview_identity_turn(self.request())

    def lookup(self, lookup: IdentityBatchLookup) -> dict[str, Any]:
        self.fence()
        assert self.app.identities is not None
        result = []
        for item in lookup.sources:
            if item.source not in self.refs:
                raise ValueError("lookup source was not issued")
            self.runner.sessions.record_lookup(self.tenant, self.batch_id, item.source, item.names)
            self.lookups[item.source] = list(
                dict.fromkeys((*self.lookups.get(item.source, []), *item.names))
            )
            context = self.app.identities.preview_compact(
                self.tenant, self.principal, self.refs[item.source], names=item.names
            )
            self.issue(c.object_id for c in context.candidates)
            result.append(
                {
                    "source": item.source,
                    "candidates": [
                        c.model_dump(mode="json", exclude={"evidence"}) for c in context.candidates
                    ],
                    "checked_candidate_names": context.checked_candidate_names,
                }
            )
        self.fence()
        return {"sources": result}

    def apply(self, batch: IdentityBatchDecisions) -> dict[str, Any]:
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
                incoming = item.decisions.model_dump(mode="json")
                previous = self.pending.get(item.source, {"proposals": []})
                # Retain previously declared occurrences across failed retries, including work
                # behind a rejected source. These are model proposals, not a noun census.
                proposals = list(previous["proposals"])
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
                    if ref in supplied:
                        self.accepted[ref].apply(self.translate(decisions))
                    continue
                if ref in self.pending and not decisions.proposals and ref not in withdrawals:
                    raise IdentityValidationError(
                        "pending identity requires corrected decisions, supported uncertainty, "
                        "or an explicit withdrawal_reason; omission is not acceptance"
                    )
                declared = Counter(
                    normalize_alias(p["mention"]["text"])
                    for p in self.pending.get(ref, {}).get("proposals", [])
                )
                retained = Counter(normalize_alias(p.mention.text) for p in decisions.proposals)
                omitted = declared - retained
                if omitted and ref not in withdrawals:
                    raise IdentityValidationError(
                        f"pending identity omitted previously submitted mentions: {dict(omitted)}. "
                        "Retain supported proposals, explicitly retain source uncertainty, or "
                        "provide withdrawal_reason for the removed proposals. "
                        "Changing a locator quote does not require changing its mention label."
                    )
                self.fence()
                source = SharedIdentitySource(
                    self.app.identities,
                    self.principal,
                    self.refs[ref],
                    self.command(ref),
                    as_of_sequence=self.snapshot.evidence_cutoff_sequence,
                    expected_registry_version=self.snapshot.object_cutoff_version,
                )
                names = self.lookups.get(ref, [])
                for start in range(0, len(names), 8):
                    source.lookup(tuple(names[start : start + 8]))
                # Lookup scope is the batch, but authority and registry freshness remain
                # source-local. Refresh only relevant shared names, not every batch lookup.
                own_names = {normalize_alias(n) for n in names}
                batch_names = {
                    normalize_alias(n) for values in self.lookups.values() for n in values
                }
                shared_names = tuple(
                    dict.fromkeys(
                        p.name
                        for p in decisions.proposals
                        if p.action == "create"
                        and p.name
                        and normalize_alias(p.name) not in own_names
                        and normalize_alias(p.name) in batch_names
                    )
                )
                for name in shared_names:
                    source.lookup((name,))
                    # A refreshed shared lookup cannot silently turn discovered candidates
                    # into permission to create. Return cards for explicit model review.
                    found = self.app.identities.preview_compact(
                        self.tenant, self.principal, self.refs[ref], names=(name,)
                    )
                    self.fence()
                    if found.candidates:
                        self.issue(c.object_id for c in found.candidates)
                        self.runner.fault("after_identity_rejection")
                        return {
                            "status": "rejected",
                            "unfinished_source": ref,
                            "error": "shared lookup found candidates; review them and call "
                            "lookup_objects for this source before deciding whether to create",
                            "name": name,
                            "candidates": [
                                c.model_dump(mode="json", exclude={"evidence"})
                                for c in found.candidates
                            ],
                            "accepted": list(self.accepted),
                            "state_ready": False,
                            "local_to_object_ids": self.mappings,
                        }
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
                outcome = source.apply(decisions)
                if outcome["status"] == "rejected":
                    self.issues[ref] = str(outcome["error"])
                    self.save_recovery()
                    self.runner.fault("after_identity_rejection")
                    return {
                        **outcome,
                        "unfinished_source": ref,
                        "pending_sources": list(self.pending),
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

    def lookup_goals(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.fence()
        receipt, result = self.app.semantic_loop.lookup_goals(self.request(), payload)
        self.goal_lookups = (*self.goal_lookups, receipt)
        self.save_recovery()
        return result

    def lookup_investigations(self, payload: dict[str, Any]) -> dict[str, Any]:
        return self.app.semantic_loop.lookup_investigations(self.request(), payload)

    def search(self, value: InlineSearchQuestions) -> InlineSearchResult:
        if len(self.searches) >= self.runner.config.max_search_rounds:
            raise ValueError("shared Search budget exhausted")
        if len(value.questions) > self.runner.config.max_questions_per_search:
            raise ValueError("shared Search question budget exhausted")
        previous = {
            " ".join(q.casefold().split()) for s in self.searches for q in s.request.questions
        }
        if any(" ".join(q.casefold().split()) in previous for q in value.questions):
            raise ValueError("duplicate Search question; use the previously returned result")
        request = self.request()
        prior = tuple(
            self.app.retrieval.hydrate_search_replay(
                self.tenant, self.principal, s.request, s.replay
            )
            for s in request.prior_searches
        )
        search = SearchRequest(
            questions=value.questions,
            snapshot=self.snapshot,
            anchors=anchors_from_contexts(request.context, *(s.results for s in prior)),
            budget=RetrievalBudget(
                max_results=self.runner.config.search_max_results,
                max_characters=self.runner.config.search_max_characters,
            ),
        )
        result = self.app.retrieval.search(self.tenant, self.principal, search)
        replay = self.app.retrieval.make_search_replay_payload(self.tenant, self.principal, result)
        seed = PriorSearch(request=search, replay=replay)
        self.runner.sessions.record_search(self.tenant, self.batch_id, seed.model_dump(mode="json"))
        self.searches.append(seed)
        projected = compact_search_results(
            request.context,
            (*prior, result),
            initially_visible_evidence_handles=self.app.semantic_loop.preview_identity_turn(
                request.model_copy(update={"prior_searches": ()})
            ).model_evidence_handles,
        )[-1]
        digest = _digest(result.model_dump(mode="json"))
        exposure = self.app.retrieval.expose(self.tenant, self.principal, result.results)
        self.issue(o.object_id for o in exposure.objects)
        return InlineSearchResult(
            identity_evidence_ids={e.handle.token: e.evidence_id for e in exposure.evidence},
            identity_object_ids={o.handle.token: str(o.object_id) for o in exposure.objects},
            search=projected,
            remaining_search_rounds=self.runner.config.max_search_rounds - len(self.searches),
            request_digest=_digest(value.model_dump(mode="json")),
            result_digest=digest,
            tool_result_digest=_digest(projected.model_dump(mode="json")),
            elapsed_milliseconds=0,
        )
