import re
from datetime import UTC, datetime

from fyralis.retrieval import BootstrapMode, SearchAnchorSet
from fyralis.retrieval.query import TimeRole, compile_questions
from fyralis.semantic_loop.prompts import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    PROMPT_VERSION,
    PROTOCOL_VERSION,
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    trusted_instructions,
)
from fyralis.semantic_loop.types import RunMode, SemanticExecutionConfig, SemanticToolName


def test_source_date_search_guidance_compiles_to_publication_time_without_event_time_guessing():
    instructions = trusted_instructions(RunMode.QUESTION, evidence_detail_required=True)
    example = next(text for text in re.findall(r'"([^"]+)"', instructions) if "YYYY-MM-DD" in text)
    frozen = datetime(2026, 10, 20, tzinfo=UTC)
    frames = compile_questions(
        tuple(example.replace("YYYY-MM-DD", day) for day in ("2026-09-10", "2026-09-17")),
        SearchAnchorSet(mode=BootstrapMode.ANSWER),
        frozen_at=frozen,
    )
    assert [frame.time_constraints[0].start.day for frame in frames] == [10, 17]
    assert all(frame.time_constraints[0].role == TimeRole.SOURCE_CREATED for frame in frames)
    assert all(not frame.unresolved for frame in frames)
    event = compile_questions(
        ("What happened at the mainnet event on 2026-09-10?",),
        SearchAnchorSet(mode=BootstrapMode.ANSWER),
        frozen_at=frozen,
    )[0]
    assert not event.time_constraints
    assert event.unresolved == ("semantic_or_event_time_not_hard_filtered",)


def test_prompt_versions_and_shared_result_first_contract() -> None:
    assert PROMPT_VERSION == "semantic-state-backed-answering-v90-evidence-interpretation"
    assert STATE_ONLY_PROMPT_VERSION == ("semantic-object-state-only-v128-evidence-interpretation")
    assert STATE_ONLY_PROTOCOL_VERSION == "capability-calls-v55"
    assert INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION == (
        "semantic-object-state-only-v150-evidence-interpretation"
    )
    assert SemanticExecutionConfig().prompt_version == PROMPT_VERSION
    assert SemanticExecutionConfig().protocol_version == PROTOCOL_VERSION
    for mode in (RunMode.ASSIMILATE, RunMode.RECONCILE):
        for state_only in (False, True):
            prompt = " ".join(trusted_instructions(mode, state_only=state_only).split())
            assert prompt.count("AUTHORITY AND INPUTS") == 1
            assert prompt.count("OUTPUT AND FINAL CHECK") == 1
            for clause in (
                "Determine the resulting meaning before choosing",
                "Company truth can be plural",
                "State ownership is not source authorship",
                "Do not choose a winner, invent consensus",
                "Unexplained contradictions even from the same source remain unresolved",
                "Before concluding no change",
                "Distinct attributed perspectives are not redundant copies",
                "Distinguish identity-defining scope from changeable answer values",
                "do not prove every claim concerns that time",
                "Do not preserve a superseded operative claim "
                "by silently treating it as historical",
                "must not supply a missing historical or uncertainty qualification",
                "Silence alone does not withdraw a previously supported fact",
                "does not justify manufacturing uncertainty",
                "Preserve unresolved material disagreement",
                "Satisfying a prerequisite does not establish completion",
                "Correcting a misleading implication or changed applicability is semantic change",
                "purely stylistic clarification is not",
                "whole unchanged answer, including its qualifications and time scope",
                "one connector can contain independent observations",
                "epistemic ceiling is an upper bound, not proof of the particular claim",
                "not proof of new facts",
                "Completion alone does not confirm every earlier instruction",
                "Explicit confirmation may settle the uncertainty",
                "Implementation and acceptance are separate questions",
                "Keep the accepted result's tested scope, uncertainty "
                "and success criteria attached",
                "support_mode=replace",
                "support_mode=extend",
                "Ground changes in issued Evidence",
                "visible_support_only target permits SUPPORT only",
                "Synthesized Learning entries are read-only",
            ):
                assert clause in prompt
            assert prompt.index("UNDERSTAND THE WHOLE UPDATE") < prompt.index("OPERATIONS")
            assert prompt.count("CONSTRUCT THE RESULTING UNDERSTANDING") == 1
            for obsolete in (
                "making already implied meaning explicit is not a revision",
                "Treat source-created or source-updated time as event time",
                "Default to no State update",
                "CURRENT-STATE PROJECTION",
                "Vendor Lyra",
                "Customer Orbit",
                "January 31",
            ):
                assert obsolete not in prompt


def test_same_source_synthesis_repair_freezes_state_topology() -> None:
    prompt = trusted_instructions(
        RunMode.ASSIMILATE,
        "call_5:object_state_synthesis_requires_independent_sources",
    )

    assert "change only its epistemic_form to attributed_report" in prompt
    assert "Never switch EXTEND to REPLACE" in prompt
    assert "discard predecessor support or meaning" in prompt


def test_prompt_sections_follow_actual_capabilities_and_context() -> None:
    state_only = trusted_instructions(
        RunMode.ASSIMILATE,
        allowed_tools=(
            SemanticToolName.UPDATE_OBJECT_STATE,
            SemanticToolName.NO_CHANGE,
            SemanticToolName.ABSTAIN,
        ),
    )
    searchable_history = trusted_instructions(
        RunMode.ASSIMILATE,
        allowed_tools=(
            SemanticToolName.SEARCH_MEMORY,
            SemanticToolName.UPDATE_OBJECT_STATE,
            SemanticToolName.REMEMBER,
            SemanticToolName.NO_CHANGE,
        ),
        historical_state_present=True,
    )
    lifecycle = trusted_instructions(
        RunMode.RECONCILE,
        allowed_tools=(
            SemanticToolName.REPLACE,
            SemanticToolName.RETIRE,
            SemanticToolName.NO_CHANGE,
        ),
    )
    corroboration_only = trusted_instructions(
        RunMode.RECONCILE,
        allowed_tools=(SemanticToolName.SAME_AS, SemanticToolName.NO_CHANGE),
    )
    question = trusted_instructions(
        RunMode.QUESTION,
        allowed_tools=(SemanticToolName.ANSWER, SemanticToolName.ABSTAIN),
    )

    assert "SEARCH" not in state_only
    assert "HISTORICAL STATE" not in state_only
    assert "LIFECYCLE" not in state_only
    assert "RECONCILIATION" not in state_only
    assert "SEARCH" in searchable_history
    assert "HISTORICAL STATE" in searchable_history
    assert searchable_history.index("SEARCH") < searchable_history.index("HISTORICAL STATE")
    assert "LIFECYCLE" in lifecycle
    assert "LIFECYCLE ACTION DECISION" in lifecycle
    assert "RECONCILIATION" in lifecycle
    assert "LIFECYCLE" not in corroboration_only
    assert "RECONCILIATION" in corroboration_only
    assert "Question answering:" in question
    assert "Active dimensioned State is the compact read model" in question
    assert "ordinary questions directly from a complete relevant State entry" in question
    assert "Search Evidence for missing" in question
    assert "Do not invent\n  an unasked prerequisite" in question
    assert "Preserve material status, stage, date, numeric value and modality" in question
    assert "OBJECT STATE" not in question
    assert "CURRENT-STATE PROJECTION" not in question


def test_search_module_is_short_and_exclusive() -> None:
    prompt = trusted_instructions(
        RunMode.ASSIMILATE,
        allowed_tools=(
            SemanticToolName.SEARCH_MEMORY,
            SemanticToolName.UPDATE_OBJECT_STATE,
            SemanticToolName.REMEMBER,
            SemanticToolName.NO_CHANGE,
        ),
    )

    assert "could materially change a necessary State decision" in prompt
    assert "emit only `search_memory`" in prompt
    assert "Do not Search for meaning already visible" in prompt
    assert "Missing or empty results do not establish" in prompt


def test_reconciliation_prompt_keeps_correction_and_lifecycle_distinct() -> None:
    prompt = trusted_instructions(
        RunMode.RECONCILE,
        allowed_tools=(
            SemanticToolName.REPLACE,
            SemanticToolName.RETIRE,
            SemanticToolName.NO_CHANGE,
        ),
    )

    assert "RETIRE when the operative relation no longer exists or applies" in prompt
    assert "REPLACE when the operative relation remains in force" in prompt
    assert "Do not create a negative replacement" in prompt
    assert "Write the corrected warranted meaning" in prompt
    assert "Preserve material historical scope" in prompt
    assert prompt.index("LIFECYCLE") < prompt.index("RECONCILIATION")


def test_semantic_repairs_remain_scoped_after_the_v21_core() -> None:
    lifecycle = trusted_instructions(
        RunMode.ASSIMILATE,
        "lifecycle_target_not_authorized[p1]",
    )
    duplicate = trusted_instructions(
        RunMode.ASSIMILATE,
        "equivalent_current_proposition[p1]",
    )

    assert "A prior provider response needs bounded correction" in lifecycle
    assert "context or corroboration only" in lifecycle
    assert "do not replace or retire it" in lifecycle
    assert "exactly duplicates issued current Proposition" in duplicate
    assert "Use same_as" in duplicate


def test_multi_call_repair_guidance_preserves_each_precise_diagnostic() -> None:
    prompt = trusted_instructions(
        RunMode.ASSIMILATE,
        ("call_8:unresolved_reference[Its],call_16:investigation_focus_not_issued[object-missing]"),
    )

    assert "call_8: The proposed language contains unresolved reference span(s): Its" in prompt
    assert "call_16: Choose only issued Object handles in focus_objects" in prompt


def test_state_revision_repair_preserves_predecessor_meaning_by_switching_to_extend() -> None:
    prompt = trusted_instructions(
        RunMode.ASSIMILATE,
        "call_6:object_state_revision_requires_extend[person-maya]",
    )

    assert "call_6: The revised statement retains predecessor-authorized Person" in prompt
    assert "identical update_object_state call" in prompt
    assert "support_mode changed from replace to extend" in prompt
    assert "runtime freezes the statement, Evidence handles" in prompt
    assert "replace the revision with KEEP reviews" in prompt
    assert "Do not drop or rewrite retained attribution or qualifiers" in prompt


def test_state_review_repairs_preserve_required_keep_or_close_dispositions() -> None:
    incomplete = trusted_instructions(
        RunMode.ASSIMILATE,
        "call_2:object_state_review_incomplete",
    )
    unauthorized_person = trusted_instructions(
        RunMode.ASSIMILATE,
        "call_5:person_identity_not_authorized[person-omar]",
    )

    assert "Revise an affected entry when Evidence changes its issued question" in incomplete
    assert "ADD for a different question does not account for that entry" in incomplete
    assert "Never omit its call" in incomplete
    assert "Do not omit a required State review" in unauthorized_person
    assert "return KEEP for that issued entry" in unauthorized_person
    assert "Preserve valid frozen siblings exactly" in unauthorized_person


def test_saturated_state_extension_repair_uses_existing_support_or_replacement() -> None:
    prompt = trusted_instructions(
        RunMode.ASSIMILATE,
        "call_10:object_state_extension_support_limit[belief-project-28]",
    )

    assert "call_10: Active State belief handle(s) belief-project-28" in prompt
    assert "maximum sixteen establishing Evidence items" in prompt
    assert "Keep accepted sibling calls unchanged" in prompt
    assert "return support with the new Evidence" in prompt
    assert "use replacement only if" in prompt
    assert "Do not expand its report roster" in prompt


def test_object_state_prompt_defines_semantic_fixed_point() -> None:
    prompt = " ".join(trusted_instructions(RunMode.ASSIMILATE).split())
    assert "A related predicate is not automatically the same question" in prompt
    assert "Compare all affected existing and proposed answers" in prompt
    assert "Is disagreement accurately represented?" in prompt
    assert "Store each predicate once" in prompt
    assert "not mirrored State copies" in prompt
    assert "A legacy dimensionless entry can be closed, not revised" in prompt


def test_object_state_prompt_and_repair_require_one_consolidated_call_per_object() -> None:
    prompt = trusted_instructions(RunMode.ASSIMILATE)
    repair = trusted_instructions(
        RunMode.ASSIMILATE,
        "object_state_target_duplicated",
    )

    assert "One update_object_state call per Object" in prompt
    assert "must contain all its deltas" in prompt
    assert "Merge all issued deltas for the same Object" in repair
