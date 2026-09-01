from fyralis.foundation import HandleKind, RunHandle
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.semantic_loop import (
    NoChangeCall,
    ObjectLocalStateCloseDisposition,
    ObjectLocalStateLifecycle,
    ObjectLocalStateRevisionSupportMode,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryClosure,
    StateEntryRevision,
    StateEntrySupport,
    UpdateObjectStateCall,
)
from scripts.run_semantic_compiler_live_qualification import (
    ASSAY_VERSION,
    CASE_COUNT,
    PHYSICAL_CALL_CAP,
    REPETITIONS,
    ROOT,
    SCORER_VERSION,
    _ideal_response,
    _round_trip_ideal_response,
    build_case_fixtures,
    build_provider_free_receipt,
    build_replay_receipt,
    score_case,
)

FIXED_POINT_CASE_IDS = {
    "SC19_OUTCOME_CLOSES_FULFILLED_DEPENDENCY",
    "SC20_RESOLVED_BLOCKER_REVISES_HEALTH",
    "SC21_COMPLETED_ACTIVITY_CLOSES",
    "SC22_EXECUTION_CLOSES_FULFILLED_COMMITMENTS",
    "SC23_CLOSE_DEPENDENCY_KEEP_INDEPENDENT_OBLIGATION",
    "SC24_REVISE_ABSENCE_CLOSE_INSTANCE_KEEP_RULE",
}


def test_current_world_gate_is_versioned_and_does_not_authorize_e100() -> None:
    receipt, _prompts = build_provider_free_receipt()

    assert ASSAY_VERSION == "semantic-compiler-live-v6"
    assert SCORER_VERSION == "semantic-compiler-current-world-score-v6"
    assert receipt["passed"] is True
    assert "separate explicit authority" in str(receipt["live_gate"])
    assert receipt["world_model_100_event_authorized_by_this_receipt"] is False


def test_all_frozen_cases_build_and_contract_perfect_responses_pass() -> None:
    fixtures = build_case_fixtures()

    assert len(fixtures) == CASE_COUNT
    assert PHYSICAL_CALL_CAP == CASE_COUNT * REPETITIONS == 48
    assert all(score_case(fixture, _ideal_response(fixture))["passed"] for fixture in fixtures)
    assert all(
        _round_trip_ideal_response(fixture)[0] == _ideal_response(fixture)
        for fixture in fixtures
    )
    assert all(fixture.request.remaining_search_rounds == 0 for fixture in fixtures)
    assert all(
        [tool.value for tool in fixture.request.allowed_tools]
        == ["update_object_state", "no_change", "abstain"]
        for fixture in fixtures
    )


def test_every_frozen_operation_is_reachable_through_exact_schema_and_parser() -> None:
    schemas = []
    for fixture in build_case_fixtures():
        actual, _wire, schema = _round_trip_ideal_response(fixture)
        schemas.append(schema)
        assert actual == _ideal_response(fixture)

    state_variants = [
        next(
            item
            for item in schema["properties"]["calls"]["items"]["anyOf"]
            if item["properties"]["tool"]["const"] == "update_object_state"
        )
        for schema in schemas
    ]
    assert all(item["properties"]["add"]["maxItems"] == 16 for item in state_variants)
    assert all(
        "lifecycle" not in item["properties"]["add"]["items"]["properties"]
        for item in state_variants
    )
    assert all("support" in item["required"] for item in state_variants)


def test_lifecycle_and_evaluator_identity_metadata_never_reach_the_model() -> None:
    fixture = next(
        item
        for item in build_case_fixtures()
        if item.case["case_id"] == "SC01_MULTI_DIMENSION_ONE_OWNER"
    )
    prompt = CodexCliProvider(CodexCliConfig()).render_prompt(fixture.request).casefold()

    assert "continuous" not in prompt
    assert "episodic" not in prompt
    assert "lifecycle" not in prompt
    assert "dimension_any" not in prompt
    assert "identity_any" not in prompt
    assert "meaning_all" not in prompt
    assert "ideal_statement" not in prompt
    assert "forbidden_actions" not in prompt
    assert "legal dependency" not in prompt


def test_scorer_rejects_wrong_owner_and_wrong_add_dimension() -> None:
    fixture = next(
        item for item in build_case_fixtures() if item.case["case_id"] == "SC03_OPINION_OWNER"
    )
    trigger = fixture.trigger_handle
    harbor = next(handle for handle, token in fixture.owner_by_handle.items() if token == "harbor")
    wrong = SemanticTurnResponse(
        calls=(
            UpdateObjectStateCall(
                object=harbor,
                add=(
                    StateEntryAdd(
                        lifecycle=ObjectLocalStateLifecycle.EPISODIC,
                        dimension="release status",
                        statement="Harbor is ready for release.",
                        basis_evidence_handles=(trigger,),
                    ),
                ),
            ),
        )
    )

    score = score_case(fixture, wrong)

    assert score["passed"] is False
    assert score["dimensions"]["owner_dimension_action_topology_matches"] is False


def test_scorer_accepts_bounded_semantic_alias_but_rejects_generic_fusion() -> None:
    fixture = next(
        item for item in build_case_fixtures() if item.case["case_id"] == "SC05_DEPENDENCY_OWNER"
    )
    harbor = next(handle for handle, token in fixture.owner_by_handle.items() if token == "harbor")
    semantic_alias = SemanticTurnResponse(
        calls=(
            UpdateObjectStateCall(
                object=harbor,
                add=(
                    StateEntryAdd(
                        dimension="launch prerequisite",
                        statement="Harbor launch requires available Quill capacity.",
                        basis_evidence_handles=(fixture.trigger_handle,),
                    ),
                ),
            ),
        )
    )
    generic_fusion = SemanticTurnResponse(
        calls=(
            UpdateObjectStateCall(
                object=harbor,
                add=(
                    StateEntryAdd(
                        dimension="execution status",
                        statement="Harbor cannot launch until Quill capacity is available.",
                        basis_evidence_handles=(fixture.trigger_handle,),
                    ),
                ),
            ),
        )
    )

    assert score_case(fixture, semantic_alias)["passed"] is True
    rejected = score_case(fixture, generic_fusion)
    assert rejected["passed"] is False
    assert rejected["dimensions"]["required_semantic_actions_match"] is False


def test_new_blocker_does_not_revise_an_unchanged_broadly_labeled_phase() -> None:
    fixture = next(
        item
        for item in build_case_fixtures()
        if item.case["case_id"] == "SC01_MULTI_DIMENSION_ONE_OWNER"
    )
    ideal = _ideal_response(fixture)
    update = ideal.calls[0]
    assert isinstance(update, UpdateObjectStateCall)
    phase_entry = fixture.request.object_local_states[0].entries[0].entry
    fused = update.model_copy(
        update={
            "revise": (
                StateEntryRevision(
                    entry=phase_entry,
                    support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
                    statement="Cedar deployment is blocked pending Legal approval.",
                    basis_evidence_handles=(fixture.trigger_handle,),
                ),
            )
        }
    )

    assert score_case(fixture, ideal)["passed"] is True
    rejected = score_case(fixture, SemanticTurnResponse(calls=(fused,)))
    assert rejected["passed"] is False
    assert rejected["dimensions"]["required_semantic_actions_match"] is True
    assert rejected["dimensions"]["remaining_actions_are_allowed_optional_actions"] is False


def test_scorer_accepts_only_declared_material_optional_actions() -> None:
    fixture = next(
        item for item in build_case_fixtures() if item.case["case_id"] == "SC14_CROSS_OWNER_CLOSE"
    )
    ideal = _ideal_response(fixture)
    harbor = next(handle for handle, token in fixture.owner_by_handle.items() if token == "harbor")
    optional_release = UpdateObjectStateCall(
        object=harbor,
        add=(
            StateEntryAdd(
                dimension="current release status",
                statement="Harbor is released successfully.",
                basis_evidence_handles=(fixture.trigger_handle,),
            ),
        ),
    )
    accepted = SemanticTurnResponse(calls=(optional_release, *ideal.calls))
    unrelated = SemanticTurnResponse(
        calls=(
            optional_release.model_copy(
                update={
                    "add": (
                        StateEntryAdd(
                            dimension="marketing plan",
                            statement="Harbor needs a marketing plan.",
                            basis_evidence_handles=(fixture.trigger_handle,),
                        ),
                    )
                }
            ),
            *ideal.calls,
        )
    )

    assert score_case(fixture, accepted)["passed"] is True
    rejected = score_case(fixture, unrelated)
    assert rejected["passed"] is False
    assert rejected["dimensions"]["remaining_actions_are_allowed_optional_actions"] is False


def test_paired_controls_prove_questions_can_change_independently() -> None:
    paired = [
        fixture
        for fixture in build_case_fixtures()
        if fixture.case["case_id"]
        in {
            "SC15_DEPENDENCY_CLOSE_STAGE_SUPPORT",
            "SC16_STAGE_REVISE_DEPENDENCY_SUPPORT",
        }
    ]

    assert len(paired) == 2
    assert all(score_case(fixture, _ideal_response(fixture))["passed"] for fixture in paired)


def test_fixed_point_extension_covers_closure_and_independent_currentness() -> None:
    fixtures = {
        item.case["case_id"]: item
        for item in build_case_fixtures()
        if item.case["case_id"] in FIXED_POINT_CASE_IDS
    }

    assert set(fixtures) == FIXED_POINT_CASE_IDS
    assert all(score_case(item, _ideal_response(item))["passed"] for item in fixtures.values())
    assert all(
        "CURRENT-WORLD CHECK" in CodexCliProvider(CodexCliConfig()).render_prompt(item.request)
        for item in fixtures.values()
    )


def test_fixed_point_rejects_closing_an_independent_continuing_obligation() -> None:
    fixture = next(
        item
        for item in build_case_fixtures()
        if item.case["case_id"] == "SC23_CLOSE_DEPENDENCY_KEEP_INDEPENDENT_OBLIGATION"
    )
    ideal = _ideal_response(fixture)
    customer_success = next(
        call
        for call in ideal.calls
        if isinstance(call, UpdateObjectStateCall)
        and fixture.owner_by_handle[call.object] == "customer_success"
    )
    obligation = customer_success.support[0].entry
    wrong_customer_success = customer_success.model_copy(
        update={
            "support": (),
            "close": (
                StateEntryClosure(
                    entry=obligation,
                    disposition=ObjectLocalStateCloseDisposition.RESOLVED,
                    reason="The release ended the support obligation.",
                    basis_evidence_handles=(fixture.trigger_handle,),
                ),
            ),
        }
    )
    wrong = SemanticTurnResponse(
        calls=tuple(
            wrong_customer_success if call is customer_success else call for call in ideal.calls
        )
    )

    assert score_case(fixture, ideal)["passed"] is True
    rejected = score_case(fixture, wrong)
    assert rejected["passed"] is False
    assert rejected["dimensions"]["no_unexpected_relation_mirrors"] is False


def test_unchanged_answer_rejects_wording_only_revision() -> None:
    fixture = next(
        item
        for item in build_case_fixtures()
        if item.case["case_id"] == "SC16_STAGE_REVISE_DEPENDENCY_SUPPORT"
    )
    ideal = _ideal_response(fixture)
    update = ideal.calls[0]
    assert isinstance(update, UpdateObjectStateCall)
    dependency = fixture.request.object_local_states[0].entries[1]
    wording_only_revision = StateEntryRevision(
        entry=dependency.entry,
        support_mode=ObjectLocalStateRevisionSupportMode.EXTEND,
        statement="Cedar deployment depends on Legal approval, which remains pending.",
        basis_evidence_handles=(dependency.supporting_evidence_handles[0], fixture.trigger_handle),
    )
    wrong = update.model_copy(
        update={
            "revise": (*update.revise, wording_only_revision),
            "support": (),
        }
    )

    assert score_case(fixture, ideal)["passed"] is True
    rejected = score_case(fixture, SemanticTurnResponse(calls=(wrong,)))
    assert rejected["passed"] is False
    assert rejected["dimensions"]["required_semantic_actions_match"] is False


def test_scorer_rejects_incomplete_revision_even_when_handle_topology_is_correct() -> None:
    fixture = next(
        item
        for item in build_case_fixtures()
        if item.case["case_id"] == "SC17_REVISION_RETAINS_UNCHANGED_FACTOR"
    )
    ideal = _ideal_response(fixture)
    update = ideal.calls[0]
    assert isinstance(update, UpdateObjectStateCall)
    revision = update.revise[0]
    incomplete = StateEntryRevision(
        entry=revision.entry,
        support_mode=ObjectLocalStateRevisionSupportMode.REPLACE,
        statement="Legal approval has arrived for Cedar deployment.",
        basis_evidence_handles=revision.basis_evidence_handles,
    )

    score = score_case(
        fixture,
        SemanticTurnResponse(calls=(update.model_copy(update={"revise": (incomplete,)}),)),
    )

    assert score["passed"] is False
    assert score["dimensions"]["required_action_topology_matches"] is True
    assert score["dimensions"]["revision_meaning_matches"] is False


def test_canonical_locus_deduplicates_one_relation_but_keeps_two_predicates() -> None:
    fixtures = {item.case["case_id"]: item for item in build_case_fixtures()}
    one_relation = fixtures["SC04_COMMITMENT_OWNER"]
    two_predicates = fixtures["SC18_DISTINCT_RELATIONS_FOR_TWO_PARTICIPANTS"]
    ideal = _ideal_response(one_relation)
    arbor = next(
        handle for handle, token in one_relation.owner_by_handle.items() if token == "arbor"
    )
    mirrored = UpdateObjectStateCall(
        object=arbor,
        add=(
            StateEntryAdd(
                dimension="promised migration window",
                statement="Arbor has been promised a Friday migration window by Customer Success.",
                basis_evidence_handles=(one_relation.trigger_handle,),
            ),
        ),
    )

    duplicate_score = score_case(
        one_relation,
        SemanticTurnResponse(calls=(*ideal.calls, mirrored)),
    )

    assert duplicate_score["passed"] is False
    assert duplicate_score["dimensions"]["no_unexpected_relation_mirrors"] is False
    assert score_case(two_predicates, _ideal_response(two_predicates))["passed"] is True


def test_v3_live_responses_replay_as_29_semantic_passes_for_the_right_failures() -> None:
    source = (
        ROOT
        / "artifacts/evaluation/semantic-compiler-live-v3/runs"
        / "20260830Tstable-question-v3/live-receipt-v1.json"
    )

    receipt = build_replay_receipt(source)

    assert receipt["executed_provider_calls"] == 0
    assert receipt["replay_completed"] is True
    assert receipt["source_attempt_count"] == 32
    assert receipt["passed_attempts"] == 29
    assert receipt["failed_attempts"] == 3
    assert receipt["new_cases_not_replayed"] == [
        "SC17_REVISION_RETAINS_UNCHANGED_FACTOR",
        "SC18_DISTINCT_RELATIONS_FOR_TWO_PARTICIPANTS",
        *sorted(FIXED_POINT_CASE_IDS),
    ]
    failed = [
        (item["case_id"], item["repetition"])
        for item in receipt["outcomes"]
        if item["score"]["passed"] is False
    ]
    assert sorted(failed) == [
        ("SC01_MULTI_DIMENSION_ONE_OWNER", 1),
        ("SC01_MULTI_DIMENSION_ONE_OWNER", 2),
        ("SC04_COMMITMENT_OWNER", 1),
    ]


def test_v4_live_responses_replay_as_35_passes_with_only_semantic_delta_failure() -> None:
    source = (
        ROOT
        / "artifacts/evaluation/semantic-compiler-live-v4/runs"
        / "20260830Tatomic-state-v4/live-receipt-v1.json"
    )

    receipt = build_replay_receipt(source)

    assert receipt["executed_provider_calls"] == 0
    assert receipt["replay_completed"] is True
    assert receipt["source_attempt_count"] == 36
    assert receipt["passed_attempts"] == 35
    assert receipt["failed_attempts"] == 1
    assert receipt["new_cases_not_replayed"] == sorted(FIXED_POINT_CASE_IDS)
    failed = [
        (item["case_id"], item["repetition"])
        for item in receipt["outcomes"]
        if item["score"]["passed"] is False
    ]
    assert failed == [("SC16_STAGE_REVISE_DEPENDENCY_SUPPORT", 1)]


def test_v5_live_responses_replay_without_claiming_new_fixed_point_cases() -> None:
    source = (
        ROOT
        / "artifacts/evaluation/semantic-compiler-live-v5/runs"
        / "20260830Tsemantic-delta-v5/live-receipt-v1.json"
    )

    receipt = build_replay_receipt(source)

    assert receipt["executed_provider_calls"] == 0
    assert receipt["replay_completed"] is True
    assert receipt["source_attempt_count"] == 36
    assert receipt["passed_attempts"] == 34
    assert receipt["failed_attempts"] == 2
    assert receipt["new_cases_not_replayed"] == sorted(FIXED_POINT_CASE_IDS)
    failed = [
        (item["case_id"], item["repetition"])
        for item in receipt["outcomes"]
        if item["score"]["passed"] is False
    ]
    assert failed == [
        ("SC01_MULTI_DIMENSION_ONE_OWNER", 1),
        ("SC01_MULTI_DIMENSION_ONE_OWNER", 2),
    ]


def test_scorer_rejects_duplicate_update_calls_for_one_owner() -> None:
    fixture = next(
        item
        for item in build_case_fixtures()
        if item.case["case_id"] == "SC15_DEPENDENCY_CLOSE_STAGE_SUPPORT"
    )
    ideal = _ideal_response(fixture)
    update = ideal.calls[0]
    assert isinstance(update, UpdateObjectStateCall)
    duplicate = SemanticTurnResponse(
        calls=(
            update.model_copy(update={"close": (), "support": update.support}),
            update.model_copy(update={"support": (), "close": update.close}),
        )
    )

    score = score_case(fixture, duplicate)

    assert score["passed"] is False
    assert score["dimensions"]["one_update_call_per_owner"] is False


def test_scorer_rejects_support_using_any_evidence_other_than_trigger() -> None:
    fixture = next(
        item for item in build_case_fixtures() if item.case["case_id"] == "SC07_INDEPENDENT_SUPPORT"
    )
    ideal = _ideal_response(fixture)
    update = ideal.calls[0]
    assert isinstance(update, UpdateObjectStateCall)
    bad_support = StateEntrySupport(
        entry=update.support[0].entry,
        evidence_handle=RunHandle(kind=HandleKind.EVIDENCE, token="unrelated-evidence"),
    )
    wrong = SemanticTurnResponse(calls=(update.model_copy(update={"support": (bad_support,)}),))

    score = score_case(fixture, wrong)

    assert score["passed"] is False
    assert score["dimensions"]["trigger_evidence_used"] is False


def test_no_change_cases_reject_abstention_or_state_updates() -> None:
    fixture = next(
        item
        for item in build_case_fixtures()
        if item.case["case_id"] == "SC12_STALE_NON_REGRESSION"
    )
    cedar = next(handle for handle, token in fixture.owner_by_handle.items() if token == "cedar")
    wrong = SemanticTurnResponse(
        calls=(
            UpdateObjectStateCall(
                object=cedar,
                add=(
                    StateEntryAdd(
                        lifecycle=ObjectLocalStateLifecycle.CONTINUOUS,
                        dimension="execution status",
                        statement="Cedar was queued last month.",
                        basis_evidence_handles=(fixture.trigger_handle,),
                    ),
                ),
            ),
        )
    )

    assert score_case(fixture, wrong)["passed"] is False
    assert (
        score_case(
            fixture,
            SemanticTurnResponse(calls=(NoChangeCall(reason="The archive is stale."),)),
        )["passed"]
        is True
    )
