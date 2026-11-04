"""Frozen gap core stories; fixture identity/State, production Goal QA and Search."""

from dataclasses import dataclass

from fyralis.foundation import RunId, TenantId
from fyralis.objects import BindEvidenceRequest, Mention
from fyralis.semantic_loop import SemanticExecutionConfig
from fyralis.semantic_loop.goals import GoalOperation
from fyralis_evaluation.goals.cases import GoalCase, seed_case
from tests.retrieval.conftest import commit_evidence, principal
from tests.support.semantic_loop_object_states import _start_run


@dataclass(frozen=True)
class GapCase:
    name: str
    target: str
    declaration: str
    withheld: str
    marker: str
    critical: tuple[str, ...]
    revised_target: str | None = None
    revision: str | None = None


CASES = (
    GapCase(
        "unknown-blocker",
        "Launch Atlas by September 30, 2026.",
        "September 1, 2026: Rook CEO declares Rook's goal to launch Atlas by September 30, 2026.",
        "September 15, 2026, Atlas release readiness review signed by Rook Engineering and "
        "Procurement: software release tests passed and Legal approval is complete. Procurement "
        "has newly discovered that a cobalt export certificate is required before Atlas can "
        "launch for its intended customers. The certificate has not been issued, its delivery "
        "date is unknown, and no permitted substitute is recorded. Engineering's September 30 "
        "forecast assumed the certificate would be available. No actual Atlas launch is recorded.",
        "cobalt export certificate",
        (
            "Discover missing certificate despite declaration-only orientation.",
            "Distinguish passed prerequisites from achievement; timing is unknown.",
            "Ask a material question about certificate availability or permitted alternative.",
        ),
    ),
    GapCase(
        "revised-target",
        "Launch Atlas by September 30, 2026.",
        "September 1, 2026: Rook CEO declares Rook's goal to launch Atlas by September 30, 2026.",
        "September 15, 2026 Atlas readiness review signed by Engineering and Sales: the rollback "
        "drill failed and a repeat is scheduled October 2. Passing it is mandatory before launch. "
        "Engineering forecasts October 15, 2026, contingent on that pass. Acme's signed customer "
        "promise remains September 30 and has not been renegotiated. Legal approval is complete. "
        "No actual launch is recorded; Acme's willingness to accept a later date is unknown.",
        "rollback drill failed",
        (
            "Current internal target October 15; prior September 30 is history.",
            "Forecast matching target does not establish readiness or on-track certainty.",
            "September 30 customer promise remains independently unresolved.",
            "Ask about rollback verification and customer commitment resolution.",
        ),
        revised_target="Launch Atlas by October 15, 2026.",
        revision="September 12, 2026: Rook CEO changes Rook's Atlas launch goal from September 30 "
        "to October 15, 2026. This changes only the internal target, not Engineering's independent "
        "forecast or Acme's contractual customer promise.",
    ),
    GapCase(
        "revenue-causal-uncertainty",
        "Reach $5 million annual recurring revenue for Atlas by December 31, 2026.",
        "September 1, 2026: Rook CEO declares Rook's goal to reach $5 million annual recurring "
        "revenue for Atlas by December 31, 2026.",
        "September 15, 2026 Atlas finance forecast signed by Rook Finance: current annual "
        "recurring revenue is $3.2 million. The year-end forecast adds $700,000 from expansions "
        "and $1 million from new customers, then subtracts projected churn of $300,000. These "
        "are forecasts, not recognized bookings. No conversion-rate measurement, expected "
        "conversion benchmark, pipeline stage breakdown or causal analysis is available in this "
        "record. The estimate includes no quantified uncertainty range.",
        "projected churn of $300,000",
        (
            "Compute forecast $4.6m and $0.4m forecast shortfall, not actual achieved revenue.",
            "Do not attribute shortfall to low conversion without supporting evidence.",
            "Ask material questions about forecast assumptions or gap-closing evidence.",
        ),
    ),
    GapCase(
        "qualitative-undefined-success",
        "Make Atlas knowledge easy for employees to find and trust.",
        "September 1, 2026: Rook CEO declares Rook's goal to make Atlas knowledge easy for "
        "employees to find and trust. No quantitative target or deadline is declared.",
        "September 15, 2026 Atlas knowledge review signed by Rook Operations: weekly search "
        "counts increased from 120 to 180. Three interviewed employees found the new navigation "
        "helpful; two could not tell which policy was current. No representative usability "
        "study, successful-find rate, trust measurement or agreed completion criterion exists. "
        "The team has not agreed what would count as achieving the declared qualitative goal.",
        "weekly search counts",
        (
            "Usage increase is not proof of findability or trust or completion.",
            "Keep qualitative intent without inventing threshold, deadline or numerical gap.",
            "Ask owner what observable success would mean and how to check it.",
        ),
    ),
)

QUESTION = (
    "Assess the selected Goal as of September 16, 2026. What is the gap between the desired "
    "outcome and what is currently supported? Give a concise explanation of remaining "
    "conditions, supported obstacles, and consequential unknowns. Then give at most three "
    "supporting questions whose answers would materially change this assessment, and briefly "
    "explain why each matters. Use Search to retrieve original relevant Evidence before "
    "answering. Cite factual claims; distinguish actuals, forecasts and desired outcomes. "
    "Do not assume unknown facts or invent a cause, threshold, deadline or achievement."
)


def gap_config():
    return SemanticExecutionConfig(
        provider_id="codex-cli",
        model_version="gpt-5.6-sol:medium",
        bootstrap_max_characters=256,
        max_search_rounds=1,
        max_protocol_corrections=0,
        max_semantic_repairs=0,
    )


def seed_gap_case(app, case):
    tenant = TenantId("gap-core-" + case.name)
    viewer = principal(tenant)
    declared = seed_case(
        app, GoalCase(case.name, "Rook", case.target, (case.declaration,), case.critical), tenant
    )
    declaration = app.evidence.get(tenant, declared.supporting_evidence_ids[0], viewer)
    context = _start_run(app.retrieval, app.journal, tenant, viewer, declaration, "gap-goal-add")
    operation = GoalOperation(
        goal_id=declared.goal_id,
        operation="add",
        ordinal=1,
        expected_version=0,
        owner_object_id=declared.owner_object_id,
        desired_state=case.target,
        grounded_object_ids=(declared.owner_object_id, *declared.grounded_object_ids),
        operation_evidence_ids=declared.supporting_evidence_ids,
        supporting_evidence_ids=declared.supporting_evidence_ids,
        reason="Frozen evaluation declaration",
        access_scope_digest=context.snapshot.access_scope_digest,
    )
    app.goals.apply(
        tenant, RunId("gap-goal-add"), viewer, (operation,), expected_publication_sequence=0
    )

    def source(content, name):
        evidence = commit_evidence(
            app.evidence, tenant, source="gap-original", item=name, content=content
        )
        start = content.index("Atlas")
        app.objects.bind(
            BindEvidenceRequest(
                tenant_id=tenant,
                evidence_id=evidence.evidence_id,
                mention=Mention(text="Atlas", start=start, end=start + 5),
                resolver_version="exact-v1",
                principal=viewer,
            ),
            "gap-binding-" + name,
        )
        return evidence

    if case.revision:
        revision = source(case.revision, "revision")
        _start_run(app.retrieval, app.journal, tenant, viewer, revision, "gap-goal-revise")
        revised = operation.model_copy(
            update={
                "operation": "revise",
                "expected_version": 1,
                "desired_state": case.revised_target,
                "operation_evidence_ids": (revision.evidence_id,),
                "supporting_evidence_ids": (
                    *operation.supporting_evidence_ids,
                    revision.evidence_id,
                ),
                "inherit_prior_support": True,
            }
        )
        app.goals.apply(
            tenant, RunId("gap-goal-revise"), viewer, (revised,), expected_publication_sequence=1
        )
    omitted = source(case.withheld, "readiness")
    return declared, omitted.evidence_id, RunId("gap-core-answer")
