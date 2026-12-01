"""Explicit historical Scientific Learning adapters.

Current product composition exposes native whole-pass research only. These retained
frontier/seed/batch algorithms serve historical assays and old journal recovery; they
are never a fallback for a failed native provider or a paused/held allowance. All
writes/admission still go through the supplied native owner and original journals.
"""

import json
from typing import Any, cast

from .api import InvestigationLookupModel
from .errors import SemanticJournalError, SemanticRunConflict
from .learning import LearningRunIndeterminate
from .scientific_learning import (
    _SETTLED_LEARNING_RETRY_ERRORS,
    LearningConversationModel,
    LearningDiscoveryOutput,
    LearningDiscoveryRequest,
    LearningHypothesisOutput,
    LearningHypothesisRequest,
    LearningSearchRound,
    LearningSeedProposal,
    NativeLearningQuestion,
    PostgresScientificLearningLoop,
    ScientificLearningFrontierOutcome,
    ScientificLearningFrontierRequest,
    ScientificLearningSeedOutcome,
    ScientificLearningSeedRequest,
    _digest,
    _LearningHypothesisAttempt,
    normalize_learning_discovery,
    normalize_learning_hypothesis,
)


def run_frontier_once(
    loop: PostgresScientificLearningLoop, request: ScientificLearningFrontierRequest
) -> ScientificLearningFrontierOutcome:
    """LEGACY_QUALIFICATION_ONLY: standalone discovery, never a whole-pass fallback.

    Owner/remaining callers/deletion gate: learning-authorization-batching-20261103.md
    under docs/plans. Preserve historical discovery receipts until callers migrate.
    """
    with loop._connect() as connection:
        if (
            connection.execute(
                "SELECT 1 FROM semantic_runs.learning_passes WHERE tenant_id=%s AND "
                "learning_run_id=%s",
                (str(request.tenant_id), str(request.learning_run_id)),
            ).fetchone()
            is not None
        ):
            raise SemanticRunConflict("Resume this native frontier through run_pass_with_tools")
    batch, replay = loop._claim_frontier(request)
    loop._authorize_goal_context(
        request.principal,
        loop._goal_context_from_payload(batch["model_request"]),
        completed=batch["status"] == "completed",
    )
    if batch["status"] == "completed":
        outcome = ScientificLearningFrontierOutcome.model_validate_json(
            json.dumps(batch["terminal_outcome"])
        )
        return outcome.model_copy(update={"replayed": replay})
    if batch["status"] == "model_inflight":
        loop._mark_frontier_failed(request, "provider_call_indeterminate")
        raise LearningRunIndeterminate(
            "Learning discovery call was inflight; checkpoint was not advanced"
        )
    if batch["status"] == "failed":
        raise SemanticRunConflict(f"Learning discovery previously failed: {batch['error_code']}")
    model_request = LearningDiscoveryRequest.model_validate_json(json.dumps(batch["model_request"]))
    if batch["status"] == "model_completed":
        output = LearningDiscoveryOutput.model_validate_json(json.dumps(batch["model_response"]))
        trusted_output = normalize_learning_discovery(model_request, output)
        loop._validate_discovery(model_request, trusted_output)
        return loop._complete_frontier(request, batch, trusted_output)
    loop._mark_frontier_inflight(request)
    try:
        output = loop._model.discover_learning(model_request)
    except Exception as error:
        try:
            loop._mark_frontier_failed(request, f"provider_call_failed:{type(error).__name__}")
        except BaseException as receipt_error:
            error.add_note(
                "Learning discovery failure receipt also failed: " + type(receipt_error).__name__
            )
        raise
    loop._record_frontier_response(request, output)
    trusted_output = normalize_learning_discovery(model_request, output)
    loop._validate_discovery(model_request, trusted_output)
    return loop._complete_frontier(request, batch, trusted_output)


def run_next_seed(
    loop: PostgresScientificLearningLoop,
    request: ScientificLearningSeedRequest,
    *,
    resume_publication_review: bool = False,
) -> ScientificLearningSeedOutcome | None:
    """LEGACY_QUALIFICATION_ONLY: explicit standalone scientific assays.

    Learning/provider maintainers own removal after the consumer/assertion migration
    gate in docs/plans/learning-authorization-batching-20261103.md. Not a worker fallback.
    """
    seed, replay = loop._claim_seed(request)
    if seed is None:
        return None
    loop._seed_goal_context(request, seed["seed_id"], completed=seed["status"] == "completed")
    if seed["status"] == "completed":
        outcome = ScientificLearningSeedOutcome.model_validate_json(
            json.dumps(seed["terminal_outcome"])
        )
        return outcome.model_copy(update={"replayed": replay})
    loop._validate_seed_context(request, seed["seed_id"])
    if loop._load_learning_conversation(request, seed["seed_id"]) is not None:
        raise SemanticRunConflict(
            "Resume this native Learning seed through run_next_seed_with_tools"
        )
    with loop._connect() as connection:
        if (
            connection.execute(
                "SELECT 1 FROM semantic_runs.learning_seeds seed JOIN "
                "semantic_runs.learning_passes pass "
                "USING (tenant_id,learning_run_id) WHERE seed.tenant_id=%s AND seed.seed_id=%s",
                (str(request.tenant_id), seed["seed_id"]),
            ).fetchone()
            is not None
        ):
            raise SemanticRunConflict("Resume this native pass through run_pass_with_tools")
    seed_contract = LearningSeedProposal.model_validate_json(json.dumps(seed["seed_json"]))
    context = loop.prepare_question(request, seed["seed_id"], seed_contract)
    if context.search_round_limit is None:
        raise ValueError("Unbounded research requires the native resource-budgeted session")
    logical_rounds = context.search_round_limit + 1
    existing_attempts = loop._load_attempts(
        request.tenant_id, seed["seed_id"], logical_rounds=logical_rounds
    )
    search_rounds: list[LearningSearchRound] = []
    provider_calls = 0
    for attempt_number in range(1, logical_rounds + 1):
        model_request = context.model_copy(update={"search_rounds": tuple(search_rounds)})
        prior = existing_attempts.get(attempt_number)
        if prior is not None:
            if prior.get("repair_journal") is not None:
                journal = prior["repair_journal"]
                if _digest(journal["request_json"]) != journal["request_digest"]:
                    raise SemanticJournalError("Learning repair request digest changed")
                frozen = LearningHypothesisRequest.model_validate_json(
                    json.dumps(journal["request_json"])
                )
                model_request = frozen.model_copy(update={"repair": None})
                if prior["request_digest"] != _digest(model_request.model_dump(mode="json")):
                    raise SemanticJournalError("Learning repair changed its original request")
            if prior["status"] == "inflight":
                if prior.get("repair_journal") is None:
                    loop._fail_seed(
                        request.tenant_id, seed["seed_id"], "provider_call_indeterminate"
                    )
                    raise LearningRunIndeterminate("Learning hypothesis call was inflight")
                output = loop._resume_hypothesis_repair(
                    _LearningHypothesisAttempt(
                        request, seed["seed_id"], int(prior["attempt_number"]), model_request
                    )
                )
            elif prior["status"] == "failed":
                if (
                    prior["error_code"] not in _SETTLED_LEARNING_RETRY_ERRORS
                    or prior["repair_journal"] is not None
                    or int(prior["attempt_number"]) > logical_rounds
                    or prior["request_digest"] != _digest(model_request.model_dump(mode="json"))
                ):
                    raise SemanticRunConflict(
                        "Learning settled-failure retry changed its frozen request"
                    )
                # One reserved physical retry preserves the failed logical round.
                output = loop._call_hypothesis_model(
                    request, seed["seed_id"], logical_rounds + 1, model_request
                )
            else:
                output = LearningHypothesisOutput.model_validate_json(
                    json.dumps(prior["response_json"])
                )
        else:
            output = loop._call_hypothesis_model(
                request, seed["seed_id"], attempt_number, model_request
            )
        output = normalize_learning_hypothesis(model_request, output)
        with loop._connect() as connection:
            call_row = connection.execute(
                "SELECT semantic_calls FROM semantic_runs.runs "
                "WHERE tenant_id=%s AND semantic_run_id=%s",
                (str(request.tenant_id), seed["seed_id"]),
            ).fetchone()
        if call_row is None:
            raise SemanticJournalError("Learning call accounting is absent")
        provider_calls = int(call_row[0])
        if output.decision != "search":
            if resume_publication_review and output.decision == "investigation":
                if not getattr(loop._model, "supports_learning_publication_review", False):
                    raise TypeError(
                        "Learning model does not support publication review continuation"
                    )
                token = loop._claim_publication_review(
                    request, seed["seed_id"], context=model_request
                )
                question = loop._publication_review_question(
                    request,
                    seed["seed_id"],
                    model_request,
                    model_request,
                    token,
                    provider_calls + 1,
                )
                return _run_native_question(loop, question)
            return loop.submit_question(
                request,
                seed["seed_id"],
                model_request,
                output,
                provider_calls=provider_calls,
                search_count=len(search_rounds),
            )
        if len(search_rounds) >= logical_rounds - 1:
            loop._fail_seed(request.tenant_id, seed["seed_id"], "search_limit_exceeded")
            raise SemanticRunConflict("Learning hypothesis exhausted its Search allowance")
        context = loop.search_question(
            request,
            seed["seed_id"],
            model_request,
            output.search_questions,
            seed_contract.focus_object_ids,
            attempt_number=attempt_number,
            rationale=output.reason,
        )
        search_rounds = list(context.search_rounds)
    raise AssertionError("bounded Learning seed loop did not terminate")


def run_next_seed_with_tools(
    loop: PostgresScientificLearningLoop,
    request: ScientificLearningSeedRequest,
    *,
    resume_publication_review: bool = False,
) -> ScientificLearningSeedOutcome | None:
    """LEGACY_NATIVE_RECOVERY: retained standalone native journals/publications.

    Learning/provider maintainers own the cold-recovery deletion gate in
    docs/plans/learning-authorization-batching-20261103.md. Shared preparation stays active.
    """
    token = None
    if resume_publication_review:
        if request.seed_id is None:
            raise ValueError("Publication continuation requires its exact pending seed")
        if not getattr(loop._model, "supports_learning_publication_review", False):
            raise TypeError("Learning model does not support publication review continuation")
        token = loop._claim_publication_review(request, request.seed_id)
    prepared = loop._prepare_native_question(request, publication_review_token=token)
    if not isinstance(prepared, NativeLearningQuestion):
        return prepared
    return _run_native_question(loop, prepared)


def _run_native_question(
    loop: PostgresScientificLearningLoop, prepared: NativeLearningQuestion
) -> ScientificLearningSeedOutcome:
    """LEGACY_NATIVE_RECOVERY: single-question transport for the retained entry above."""
    if not isinstance(loop._model, LearningConversationModel):
        raise TypeError("Learning model does not support a continuous conversation")
    options: dict[str, Any] = {}
    if prepared.publication_review is not None:
        options["publication_review"] = prepared.publication_review
    if getattr(loop._model, "supports_learning_read_tools", False):
        options.update(read_history=prepared.read_history, read_source=prepared.read_source)
    if (
        isinstance(loop._model, InvestigationLookupModel)
        and loop._model.supports_investigation_lookup
    ):
        options["lookup_investigations"] = prepared.lookup_investigations
    loop._model.test_learning_hypothesis_with_tools(
        prepared.initial,
        prepared.search,
        prepared.submit,
        prepared.current,
        reject_result=prepared.reject,
        **options,
    )
    outcome = prepared.outcome()
    if outcome is None:
        raise LearningRunIndeterminate("Native Learning ended without an acknowledged outcome")
    return outcome


def run_seed_batch(
    loop: PostgresScientificLearningLoop, requests: tuple[ScientificLearningSeedRequest, ...]
) -> tuple[ScientificLearningSeedOutcome | None, ...]:
    """LEGACY_QUALIFICATION_ONLY: compatibility wrapper, one model call per seed.

    Learning/provider maintainers own removal after both evaluation callers and
    their assertions migrate; see docs/plans/learning-authorization-batching-20261103.md.
    """

    if not 1 <= len(requests) <= 4:
        raise ValueError("Learning seed batch requires one to four requests")
    if any(request.seed_id is None for request in requests):
        raise ValueError("Learning seed batch requires explicit seed IDs")
    explicit_seed_ids = tuple(cast(str, request.seed_id) for request in requests)
    if len(explicit_seed_ids) != len(set(explicit_seed_ids)):
        raise ValueError("Learning seed batch requests must not repeat an explicit seed")
    return tuple(run_next_seed(loop, request) for request in requests)
