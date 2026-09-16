from enum import StrEnum

from fyralis.foundation import Contract
from fyralis_evaluation.scenarios import ExpectedEffect

LIFECYCLE_POLICY_VERSION = "operational-negative-v1"


class LifecycleArchetype(StrEnum):
    TEMPORARY_GATE_WITHDRAWAL = "temporary_gate_withdrawal"
    AUTHORIZATION_CANCELLATION = "authorization_cancellation"
    FORECAST_RETRACTION = "forecast_retraction"
    CLAIM_RETRACTION = "claim_retraction"
    EXPLICIT_NEGATIVE_FINDING = "explicit_negative_finding"
    RESTORATION_AFTER_NEGATIVE_STATE = "restoration_after_negative_state"
    NEW_TRUTH_AFTER_RETIREMENT = "new_truth_after_retirement"


class LifecyclePolicy(Contract):
    archetype: LifecycleArchetype
    preferred_effect: ExpectedEffect
    allowed_effects: frozenset[ExpectedEffect]
    current_answer: str
    rationale: str


LIFECYCLE_POLICIES = (
    LifecyclePolicy(
        archetype=LifecycleArchetype.TEMPORARY_GATE_WITHDRAWAL,
        preferred_effect=ExpectedEffect.REPLACE,
        allowed_effects=frozenset({ExpectedEffect.REPLACE}),
        current_answer="The operational gate is withdrawn or blocked.",
        rationale=(
            "A directly asserted negative gate remains decision-relevant and answers the same "
            "operational question as the former positive state."
        ),
    ),
    LifecyclePolicy(
        archetype=LifecycleArchetype.AUTHORIZATION_CANCELLATION,
        preferred_effect=ExpectedEffect.REPLACE,
        allowed_effects=frozenset({ExpectedEffect.REPLACE}),
        current_answer="The authorization is withdrawn and no replacement target is approved.",
        rationale=(
            "Cancellation is a durable governance answer rather than mere absence of the old "
            "authorization."
        ),
    ),
    LifecyclePolicy(
        archetype=LifecycleArchetype.FORECAST_RETRACTION,
        preferred_effect=ExpectedEffect.RETIRE,
        allowed_effects=frozenset({ExpectedEffect.RETIRE}),
        current_answer="No current forecast is known from that perspective.",
        rationale="The source withdrew the forecast and supplied no successor estimate.",
    ),
    LifecyclePolicy(
        archetype=LifecycleArchetype.CLAIM_RETRACTION,
        preferred_effect=ExpectedEffect.RETIRE,
        allowed_effects=frozenset({ExpectedEffect.RETIRE}),
        current_answer="The earlier claim is no longer supported and no successor answer is known.",
        rationale="Epistemic withdrawal removes support without asserting an opposite state.",
    ),
    LifecyclePolicy(
        archetype=LifecycleArchetype.EXPLICIT_NEGATIVE_FINDING,
        preferred_effect=ExpectedEffect.REMEMBER,
        allowed_effects=frozenset({ExpectedEffect.REMEMBER, ExpectedEffect.REPLACE}),
        current_answer="The source's explicit negative finding is current.",
        rationale=(
            "A new negative finding is remembered when independent, or replaces a current answer "
            "to the same question."
        ),
    ),
    LifecyclePolicy(
        archetype=LifecycleArchetype.RESTORATION_AFTER_NEGATIVE_STATE,
        preferred_effect=ExpectedEffect.REPLACE,
        allowed_effects=frozenset({ExpectedEffect.REPLACE}),
        current_answer="The operational state is restored.",
        rationale="Restoration supersedes the current negative operational answer.",
    ),
    LifecyclePolicy(
        archetype=LifecycleArchetype.NEW_TRUTH_AFTER_RETIREMENT,
        preferred_effect=ExpectedEffect.REMEMBER,
        allowed_effects=frozenset({ExpectedEffect.REMEMBER}),
        current_answer="A new current truth exists after the earlier assertion ceased.",
        rationale="A genuinely retired assertion has no current target to replace.",
    ),
)

_POLICY_BY_ARCHETYPE = {item.archetype: item for item in LIFECYCLE_POLICIES}


def lifecycle_policy(archetype: LifecycleArchetype) -> LifecyclePolicy:
    return _POLICY_BY_ARCHETYPE[archetype]
