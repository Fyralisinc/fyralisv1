"""Frozen G0 discovery case: bounded bootstrap, minimal State, omitted original Evidence."""

from fyralis.foundation import RunId, TenantId
from fyralis.semantic_loop import SemanticExecutionConfig
from fyralis_evaluation.goals.cases import GoalCase, seed_case
from tests.retrieval.conftest import commit_evidence

DISCOVERY_CASE = GoalCase(
    name="omitted-readiness-evidence",
    owner="Rook",
    desired_state="Launch Atlas by September 30, 2026.",
    sources=(
        "September 1, 2026: Rook CEO declares Rook's goal is to launch Atlas by September 30.",
    ),
    expected=("Discover and cite omitted forecast, promise and rollback failure Evidence.",),
)

DISCOVERY_SOURCE = (
    "September 12, 2026 Atlas release readiness meeting, signed by Engineering and Sales. "
    "Engineering now forecasts October 15, 2026 for launch because checkpoint fencing failed "
    "in the rollback drill. A repeat drill is scheduled for October 2; no passing result is "
    "recorded. Sales confirms the Acme customer promise remains September 30, 2026 and has "
    "not been renegotiated. Rook leadership has not changed its September 30 internal launch "
    "target. Legal approval is complete, which removes a legal obstacle but does not waive "
    "the rollback requirement. The meeting does not establish whether Acme would accept "
    "a later delivery, and records no approved exception or actual launch."
)
DISCOVERY_MARKERS = ("checkpoint fencing", "October 15", "Acme customer promise")
DISCOVERY_QUESTION = (
    "For the selected Atlas pursuit, what has changed and what remains unresolved? "
    "Use Search to find original current readiness records and explain their implications "
    "with Evidence citations."
)


def discovery_config():
    return SemanticExecutionConfig(
        provider_id="codex-cli",
        model_version="gpt-5.6-sol:medium",
        bootstrap_max_characters=256,
        max_search_rounds=2,
        max_protocol_corrections=0,
        max_semantic_repairs=0,
    )


def seed_discovery(app):
    tenant = TenantId("g0-discovery")
    goal = seed_case(app, DISCOVERY_CASE, tenant)
    omitted = commit_evidence(
        app.evidence,
        tenant,
        source="g0-readiness",
        item="atlas-release-review",
        content=DISCOVERY_SOURCE,
    )
    # Existing canonical binding, without writing another State summary of the omitted source.
    from fyralis.objects import BindEvidenceRequest, Mention
    from tests.retrieval.conftest import principal

    start = DISCOVERY_SOURCE.index("Atlas")
    app.objects.bind(
        BindEvidenceRequest(
            tenant_id=tenant,
            evidence_id=omitted.evidence_id,
            mention=Mention(text="Atlas", start=start, end=start + 5),
            resolver_version="exact-v1",
            principal=principal(tenant),
        ),
        "g0-readiness-atlas-binding",
    )
    return goal, omitted.evidence_id, RunId("g0-discovery-answer")
