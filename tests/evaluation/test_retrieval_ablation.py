from fyralis.foundation import AccessLabel, PrincipalContext, PrincipalId, TenantId
from fyralis_evaluation.retrieval_ablation import (
    RetrievalAblationCase,
    RetrievalAblationItem,
    RetrievalAblationLane,
    RetrievalAblationVariant,
    evaluate_retrieval_ablation,
)


def _case(tenant: TenantId) -> RetrievalAblationCase:
    public = AccessLabel(tenant_id=tenant)
    secret = AccessLabel(tenant_id=tenant, required_compartments=frozenset({"secret"}))
    proposition = RetrievalAblationItem(
        item_id="prop-current",
        text="Atlas launch is approved for 17 November.",
        access=public,
        rank=1,
        information_need_keys=("launch-date",),
        citation_available=True,
        requires_basis_closure=True,
    )
    basis = RetrievalAblationItem(
        item_id="basis-current",
        text="The board approved the Atlas launch for 17 November.",
        access=public,
        rank=2,
        citation_available=True,
    )
    raw = tuple(
        RetrievalAblationItem(
            item_id=f"raw-{ordinal}",
            text=(
                "The board approved the Atlas launch for 17 November."
                if ordinal == 3
                else f"Routine operational log {ordinal} with no durable decision."
            ),
            access=public,
            rank=ordinal,
            information_need_keys=(("launch-date",) if ordinal == 3 else ()),
            citation_available=True,
        )
        for ordinal in range(1, 5)
    )
    hidden = RetrievalAblationItem(
        item_id="hidden-secret",
        text="Hidden launch override is 1 December.",
        access=secret,
        rank=1,
        information_need_keys=("launch-date",),
        stale_or_forbidden=True,
        citation_available=True,
    )
    return RetrievalAblationCase(
        case_id="atlas-launch",
        question="When is Atlas launching?",
        required_information_need_keys=("launch-date",),
        lanes=(
            RetrievalAblationLane(
                variant=RetrievalAblationVariant.PROPOSITION_FIRST,
                items=(proposition, basis, hidden),
            ),
            RetrievalAblationLane(
                variant=RetrievalAblationVariant.EVIDENCE_ONLY,
                items=(*raw, hidden),
            ),
            RetrievalAblationLane(
                variant=RetrievalAblationVariant.ROLLING_SUMMARY,
                items=(
                    proposition.model_copy(
                        update={
                            "item_id": "summary",
                            "citation_available": False,
                            "requires_basis_closure": False,
                        }
                    ),
                ),
            ),
            RetrievalAblationLane(
                variant=RetrievalAblationVariant.PROPOSITION_MEMORY,
                items=(
                    proposition.model_copy(
                        update={
                            "item_id": "memory-only",
                            "citation_available": False,
                            "basis_closure_complete": False,
                        }
                    ),
                ),
            ),
        ),
    )


def test_ablation_applies_equal_budget_and_access_to_every_lane() -> None:
    tenant = TenantId("ablation")
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("reviewer"),
        policy_version=1,
    )

    report = evaluate_retrieval_ablation(
        _case(tenant),
        principal,
        max_input_characters=145,
    )

    by_variant = {item.variant: item for item in report.scores}
    proposition_first = by_variant[RetrievalAblationVariant.PROPOSITION_FIRST]
    evidence_only = by_variant[RetrievalAblationVariant.EVIDENCE_ONLY]
    assert proposition_first.semantic_slot_recall == 1.0
    assert evidence_only.semantic_slot_recall == 0.0
    assert proposition_first.context_characters < proposition_first.raw_visible_characters
    assert proposition_first.complete_basis_closure_rate == 1.0
    assert "hidden-secret" not in {
        item_id for score in report.scores for item_id in score.selected_item_ids
    }
    assert all(
        score.context_characters <= 145 - len(_case(tenant).question) for score in report.scores
    )


def test_ablation_replay_digest_and_selection_ignore_input_tuple_order() -> None:
    tenant = TenantId("ablation-replay")
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("reviewer"),
        policy_version=1,
    )
    case = _case(tenant)
    reversed_case = case.model_copy(
        update={
            "lanes": tuple(
                lane.model_copy(update={"items": tuple(reversed(lane.items))})
                for lane in reversed(case.lanes)
            )
        }
    )

    first = evaluate_retrieval_ablation(case, principal, max_input_characters=145)
    replay = evaluate_retrieval_ablation(reversed_case, principal, max_input_characters=145)

    assert first == replay
