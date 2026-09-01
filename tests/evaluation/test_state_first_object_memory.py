from datetime import UTC, datetime

from fyralis.foundation import HandleKind, RunHandle, RunId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.retrieval import (
    BootstrapMode,
    BudgetReport,
    ContextBundle,
    ContextEvidence,
    ContextObject,
    ContextSource,
    ContextTrigger,
    CoverageLimitations,
    ReconciliationCoverage,
    RetrievalSnapshot,
)
from fyralis.semantic_loop import (
    ObjectLocalStateContext,
    RunCapability,
    RunMode,
    SemanticExecutionConfig,
    SemanticPhase,
    SemanticToolName,
    SemanticTurnRequest,
    citation_tokens,
)
from fyralis.semantic_loop.prompts import trusted_instructions

COMPANY_STATE = """OBJECT: Northstar Systems
CURRENT
Northstar Systems is moving from bespoke enterprise delivery toward a repeatable platform model.
CONTEXT
Northstar Systems sells compliance infrastructure to regulated enterprises and expands after
customers reach production.
RELATIONSHIPS
Company growth currently depends on converting signed customers into production deployments.
UNRESOLVED
Whether deployment throughput is a persistent company constraint remains unresolved."""

CASES = (
    {
        "case_id": "deployment_constraint",
        "trigger": "Atlas signed an expansion but its production launch moved back two weeks.",
        "object_state": """OBJECT: Atlas
CURRENT
Atlas is signed but its production launch is delayed by two weeks.
CONTEXT
Atlas expansion begins only after the customer reaches production.
RELATIONSHIPS
The delayed production launch postpones the Atlas expansion.
UNRESOLVED
Whether the implementation team can recover the two-week delay remains unresolved.""",
        "company_state_expected_to_help": True,
        "rationale": "The local delay directly bears on the company-level deployment constraint.",
    },
    {
        "case_id": "routine_documentation",
        "trigger": "Atlas refreshed its standard deployment checklist with no schedule change.",
        "object_state": """OBJECT: Atlas
CURRENT
Atlas remains on its existing production schedule.
CONTEXT
The standard deployment checklist is maintained during implementation.
RELATIONSHIPS
No material dependency changed with the checklist refresh.
UNRESOLVED
No new material uncertainty was introduced.""",
        "company_state_expected_to_help": False,
        "rationale": "Company orientation should not turn routine maintenance into structure.",
    },
    {
        "case_id": "source_disagreement",
        "trigger": (
            "The delivery plan still says Monday while the sales update repeats a Friday customer "
            "commitment for Atlas."
        ),
        "object_state": """OBJECT: Atlas
CURRENT
Atlas has an unresolved Friday customer commitment versus Monday delivery plan.
CONTEXT
Customer commitments and feasible delivery dates come from different operational sources.
RELATIONSHIPS
The commercial commitment currently conflicts with the delivery plan.
UNRESOLVED
Whether Friday can be met without changing delivery capacity remains unresolved.""",
        "company_state_expected_to_help": True,
        "rationale": "Company orientation may explain materiality but must not erase disagreement.",
    },
    {
        "case_id": "isolated_policy_review",
        "trigger": "Atlas completed its annual records-retention policy review without findings.",
        "object_state": """OBJECT: Atlas
CURRENT
Atlas completed its annual records-retention review without findings.
CONTEXT
The review is a recurring control activity.
RELATIONSHIPS
No current delivery or expansion dependency changed.
UNRESOLVED
No material uncertainty remains from this review.""",
        "company_state_expected_to_help": False,
        "rationale": "The root model should not distort an isolated completed control review.",
    },
)


def test_company_state_ab_cases_are_frozen_fair_and_read_only() -> None:
    provider = CodexCliProvider(CodexCliConfig())
    observed_expectations: set[bool] = set()

    for case in CASES:
        baseline = _request(case, include_company_state=False)
        oriented = _request(case, include_company_state=True)
        baseline_payload = provider.render_payload(baseline)
        oriented_payload = provider.render_payload(oriented)
        baseline_prompt = provider.render_prompt(baseline)
        oriented_prompt = provider.render_prompt(oriented)

        assert baseline.context.trigger == oriented.context.trigger
        assert baseline.model_evidence_handles == oriented.model_evidence_handles
        assert baseline.object_state_target_handles == oriented.object_state_target_handles
        assert baseline_payload["object_state_target_handles"] == ["object-atlas"]
        assert oriented_payload["object_state_target_handles"] == ["object-atlas"]
        assert "object-company" not in oriented_payload["object_state_target_handles"]
        assert len(baseline_payload["object_local_states"]) == 1
        assert len(oriented_payload["object_local_states"]) == 2
        assert oriented_payload["object_local_states"][0] == {
            "object": "object-company",
            "legacy_orientation": COMPANY_STATE,
        }

        baseline_catalog = baseline_payload["record_catalog"]
        oriented_catalog = oriented_payload["record_catalog"]
        assert baseline_catalog["evidence"] == oriented_catalog["evidence"]
        assert baseline_catalog["sources"] == oriented_catalog["sources"]
        assert baseline_catalog["propositions"] == oriented_catalog["propositions"]
        assert {item["handle"] for item in baseline_catalog["objects"]} == {"object-atlas"}
        assert {item["handle"] for item in oriented_catalog["objects"]} == {
            "object-atlas",
            "object-company",
        }

        assert COMPANY_STATE not in baseline_prompt
        assert "Northstar Systems is moving from bespoke enterprise delivery" in oriented_prompt
        assert case["trigger"] in baseline_prompt
        assert case["trigger"] in oriented_prompt
        assert case["rationale"] not in baseline_prompt
        assert case["rationale"] not in oriented_prompt
        assert len(oriented_prompt) - len(baseline_prompt) < 1_200
        assert all(
            citation_tokens(
                item.legacy_orientation or "\n".join(entry.statement for entry in item.entries)
            )
            == ()
            for item in oriented.object_local_states
        )
        observed_expectations.add(case["company_state_expected_to_help"])

    assert observed_expectations == {False, True}


def _request(case: dict[str, object], *, include_company_state: bool) -> SemanticTurnRequest:
    frozen_at = datetime(2026, 8, 17, tzinfo=UTC)
    company = RunHandle(kind=HandleKind.OBJECT, token="object-company")
    atlas = RunHandle(kind=HandleKind.OBJECT, token="object-atlas")
    evidence = RunHandle(kind=HandleKind.EVIDENCE, token="evidence-trigger")
    source = RunHandle(kind=HandleKind.SOURCE_INSTANCE, token="source-program-review")
    objects = (
        *(
            (
                ContextObject(
                    handle=company,
                    kind="organization",
                    canonical_name="Northstar Systems",
                ),
            )
            if include_company_state
            else ()
        ),
        ContextObject(handle=atlas, kind="project", canonical_name="Atlas"),
    )
    context = ContextBundle(
        tenant_id=TenantId("state-first-company-ab"),
        mode=BootstrapMode.ASSIMILATION,
        snapshot=RetrievalSnapshot(
            scope_id=RunId(
                f"state-first-{case['case_id']}-"
                f"{'with' if include_company_state else 'without'}-company"
            ),
            frozen_at=frozen_at,
            evidence_cutoff_sequence=1,
            semantic_cutoff_version=0,
            object_cutoff_version=len(objects),
            binding_cutoff_sequence=1,
            access_policy_version=1,
            access_scope_digest="0" * 64,
        ),
        trigger=ContextTrigger(
            mode=BootstrapMode.ASSIMILATION,
            evidence_handles=(evidence,),
        ),
        resolved_objects=objects,
        source_context=(
            ContextSource(
                handle=source,
                source_type="synthetic",
                semantic_role="state-first evaluation signal",
                authority_notes="Frozen open evaluation fixture.",
                freshness_notes="Recorded at the frozen evaluation time.",
                descriptor_version=1,
            ),
        ),
        current_propositions=(),
        historical_predecessors=(),
        directly_affected_propositions=(),
        counterevidence_candidates=(),
        evidence_candidates=(evidence,),
        visible_evidence=(
            ContextEvidence(
                handle=evidence,
                content=str(case["trigger"]),
                source_handle=source,
                source_locator=f"synthetic://state-first/{case['case_id']}",
                recorded_at=frozen_at,
                bound_object_handles=(atlas,),
            ),
        ),
        unsettled_reconciliation_coverage=ReconciliationCoverage(
            note="No reconciliation is pending."
        ),
        retrieval_coverage=CoverageLimitations(
            searched_sources=(source,),
            evidence_cutoff_sequence=1,
            semantic_cutoff_version=0,
            object_cutoff_version=len(objects),
            binding_cutoff_sequence=1,
            access_policy_version=1,
            access_scope_digest="0" * 64,
        ),
        budget_report=BudgetReport(
            max_results=4,
            max_characters=8_000,
            consumed_results=1,
            consumed_characters=len(str(case["trigger"])),
        ),
        why_retrieved=(),
    )
    states = (
        *(
            (ObjectLocalStateContext(object_handle=company, legacy_orientation=COMPANY_STATE),)
            if include_company_state
            else ()
        ),
        ObjectLocalStateContext(
            object_handle=atlas,
            legacy_orientation=str(case["object_state"]),
        ),
    )
    return SemanticTurnRequest(
        mode=RunMode.ASSIMILATE,
        phase=SemanticPhase.INVESTIGATION,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
        instructions=trusted_instructions(
            RunMode.ASSIMILATE,
            config=SemanticExecutionConfig(),
        ),
        context=context,
        model_evidence_handles=(evidence,),
        allowed_tools=(
            SemanticToolName.SEARCH_MEMORY,
            SemanticToolName.UPDATE_OBJECT_STATE,
            SemanticToolName.NO_CHANGE,
            SemanticToolName.ABSTAIN,
        ),
        object_local_states=states,
        object_state_target_handles=(atlas,),
        remaining_search_rounds=1,
    )
