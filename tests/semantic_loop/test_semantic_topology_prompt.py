from fyralis.semantic_loop.prompts import (
    PROMPT_VERSION,
    PROTOCOL_VERSION,
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    trusted_instructions,
)
from fyralis.semantic_loop.types import RunMode, SemanticExecutionConfig, SemanticToolName


def test_semantic_state_backed_answering_v40_requires_epistemic_state_writes() -> None:
    prompt = trusted_instructions(RunMode.ASSIMILATE)

    assert PROMPT_VERSION == "semantic-state-backed-answering-v40"
    assert PROTOCOL_VERSION == "capability-calls-v17"
    assert SemanticExecutionConfig().prompt_version == PROMPT_VERSION
    assert SemanticExecutionConfig().protocol_version == PROTOCOL_VERSION
    assert prompt.startswith("Assimilate the visible Evidence into Fyralis.\n")
    assert "Evidence records what individual Sources reported" in prompt
    assert "compact fused\ncurrent result" in prompt
    assert "single current fused answer" in prompt
    assert "one independently changing question" in prompt
    assert "dimension label cannot change" in prompt
    assert "never classify a question by predicting how it will behave in the future" in " ".join(
        prompt.split()
    )
    assert "Every State entry is the current answer" in prompt
    assert "Classify a new lineage" not in prompt
    assert "active\nepisodic entries" not in prompt
    assert "continuous" not in prompt.casefold()
    assert "episodic" not in prompt.casefold()
    assert "Do not create a\nsecond dimension merely because a Source, actor" in prompt
    assert "represent the unresolved answer" in prompt
    assert "Same-source\nrepetition" in prompt
    assert "never promote limited or\nattributed Evidence to unqualified Object truth" in prompt
    assert "A material qualified view may remain State" in prompt
    assert "declare exactly one `epistemic_form`" in prompt
    assert "trusted runtime\npreserves the latter two forms" in prompt
    assert "support_mode=replace" in prompt
    assert "support_mode=extend" in prompt
    assert "Default to no State update" in prompt
    assert "DECOMPOSE" in prompt
    assert "OWNER" in prompt
    assert "give each atomic predicate exactly one canonical semantic locus" in prompt
    assert "Never mirror one relation under its several" in prompt
    assert "a broad or\n   imperfect label does not make every related claim part" in prompt
    assert "A revision\n   is the complete new answer to the exact issued question" in prompt
    assert "SEMANTIC DELTA" in prompt
    assert "choose the operation from meaning before drafting new wording" in prompt
    assert "a\n   correct answer to the exact issued question would differ" in prompt
    assert "making already implied meaning explicit is not a\nrevision" in prompt
    assert "Do not use a revision merely to restate" in prompt
    assert "CURRENT-WORLD CHECK" in prompt
    assert "required_state_review_entry_handles" in prompt
    assert "KEEP, REVISE, SUPPORT or CLOSE" in prompt
    assert "runtime rejects an\nomitted, duplicated, conflicting or wrong-Object" in prompt
    assert "stable question no longer needs a current" in prompt
    assert "terminal, absent or completed answer does not by itself end" in prompt
    assert "do not\n   leave an affected predecessor active" in prompt
    assert "may remain historically true without remaining current State" in prompt
    assert "smallest mutually consistent set of\nuseful current answers" in prompt
    assert "Do not close an\n   unrelated independent fact" in prompt
    assert "RELATION OWNERSHIP TEST" in prompt
    assert "Effects on\nseveral Objects do not create several State copies" in prompt
    assert "Several ADD operations are correct" in " ".join(prompt.split())
    assert "SUPPORT materially useful" in prompt
    assert "affected_existing" in prompt
    assert "never ADD through this scope" in prompt
    assert "visible_support_only" in prompt
    assert "keep at most six active entries per Object" not in prompt
    assert "dimensionless entry may be closed but not revised" in " ".join(prompt.split())
    assert "never use the provider wall clock" in prompt
    assert "latest\nvisible recorded_at is only the observation cutoff" in prompt
    assert "CURRENT-STATE PROJECTION" in prompt
    assert "subject, semantic relation or type, scope, modality, and polarity" in prompt
    assert "Change only the semantic factors established by" in prompt
    assert "Removing or changing one qualifier does not end a broader relation" in prompt
    assert "If a stable question remains material but its answer becomes absence" in prompt
    assert "perspective-limited report stays explicitly attributed" in prompt
    assert "attributed unresolved answer until Evidence actually resolves" in prompt
    assert "Include a current cause or explanation when it materially changes" in prompt
    assert "Do not retain transition narration or a previous value" in prompt
    assert "Explicitly name the owning" in prompt
    assert "do not use pronouns" in prompt
    assert "Independently ask what reusable structure became newly established" in prompt
    assert "Proposition-worthiness never implies State-worthiness" in prompt
    assert "CONDITIONAL SCOPE" in prompt
    assert "subject, scope, modality, polarity and semantic time" in prompt
    assert "Finalization budget" not in prompt
    assert "likely next developments" not in prompt
    assert "Preserve useful independent dimensions" not in prompt
    assert "INVESTIGATIONS" in prompt
    assert "`focus_objects` is its complete machine-readable Object identity" in prompt
    assert "Never rely on a pronoun or surrounding prose to supply focus" in prompt


def test_state_only_contract_versions_advance_for_lifecycle_neutral_direct_state() -> None:
    assert STATE_ONLY_PROMPT_VERSION == "semantic-object-state-only-v39"
    assert STATE_ONLY_PROTOCOL_VERSION == "capability-calls-v30"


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
    assert "answer directly from a complete relevant State entry" in question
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

    assert "one focused Search could materially change what you would persist" in prompt
    assert "If so, emit only `search_memory`" in prompt
    assert "Do not Search for meaning already visible" in prompt
    assert "inactive rules, generic confirmation, or mere absence" in prompt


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
    assert "Write only the corrected current meaning" in prompt
    assert "Do not retain or narrate superseded values" in prompt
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

    assert "For an affected-existing entry" in incomplete
    assert "never ADD" in incomplete
    assert "Never omit its owning call" in incomplete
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
    prompt = trusted_instructions(RunMode.ASSIMILATE)

    assert "Relevance, explanation,\n   causation" in prompt
    assert "do not by themselves make two\n   questions one" in prompt
    assert "A single Evidence item may update several questions" in prompt
    assert "Evidence novelty is not State novelty" in prompt
    assert "QUESTION IDENTITY TEST" in prompt
    assert (
        "Ask whether\nplausible future Evidence could change or close one answer while the other "
        "remained current"
        in prompt
    )
    assert "Fuse only when the answers must change together" in prompt
    assert "same owner, relation or type, identity-defining participants and scope" in prompt
    assert "workflow phase and every active condition" not in prompt
    assert "do not ADD a parallel blocker" not in prompt
    assert "Nimbus" not in prompt
    assert "EMEA" not in prompt


def test_object_state_prompt_and_repair_require_one_consolidated_call_per_object() -> None:
    prompt = trusted_instructions(RunMode.ASSIMILATE)
    repair = trusted_instructions(
        RunMode.ASSIMILATE,
        "object_state_target_duplicated",
    )

    assert "Consolidate every Object's deltas" in prompt
    assert "Never emit two `update_object_state` calls for the same Object" in prompt
    assert "Merge all issued deltas for the same Object" in repair
