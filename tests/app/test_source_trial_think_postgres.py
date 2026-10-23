import hashlib
import json
from collections.abc import Callable
from pathlib import Path

import psycopg
import pytest
from psycopg import Connection
from pydantic import ValidationError

from fyralis.app.source_trial import (
    TrialImportLimitsV1,
    TrialLiveThinkControllerV1,
    TrialScriptedThinkControllerV1,
    TrialSourceImportError,
    TrialSourceImporterV1,
    TrialThinkControlsV1,
    TrialThinkPlannerV1,
    TrialThinkPreflightV1,
    TrialThinkPreflightV2,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectKind, ObjectRegistry
from fyralis.providers import CodexCliConfig
from fyralis.semantic_loop import (
    STATE_ONLY_PROMPT_VERSION,
    STATE_ONLY_PROTOCOL_VERSION,
    AbstainCall,
    NoChangeCall,
    SemanticExecutionConfig,
    SemanticTurnRequest,
    SemanticTurnResponse,
)
from tests.retrieval.conftest import register_object
from tests.support.app_shared_identity_batch import CONFIG as COMPANY_CONFIG
from tests.support.app_source_trial_postgres import _slack_observation, _spool


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def trial_object_registry(connection_factory, instant):
    ledger = EvidenceLedger(connection_factory, clock=FrozenClock(instant))
    return ObjectRegistry(connection_factory, ledger, clock=FrozenClock(instant))


def _route_counts(postgres_database_url: str) -> tuple[int, int]:
    with psycopg.connect(postgres_database_url) as connection:
        row = connection.execute(
            """
            SELECT
                count(*) FILTER (WHERE status = 'pending'),
                count(*) FILTER (WHERE status = 'published')
            FROM evidence.route_outbox
            """
        ).fetchone()
    assert row is not None
    return int(row[0]), int(row[1])


class _RecordingNoChangeModel:
    def __init__(self, abstain=False) -> None:
        self.abstain = abstain
        self.requests: list[SemanticTurnRequest] = []

    def deliberate(self, request: SemanticTurnRequest) -> SemanticTurnResponse:
        self.requests.append(request)
        call = AbstainCall if self.abstain else NoChangeCall
        return SemanticTurnResponse(calls=(call(reason="bounded live transport fake"),))


def test_rebased_company_preflight_freezes_one_physical_call_per_turn(
    connection_factory, instant, tmp_path, trial_object_registry
):
    spool = _spool(tmp_path / "spool", tuple(_slack_observation(i) for i in range(2)))
    imported = TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        (spool,),
        tmp_path / "import.json",
        limits=TrialImportLimitsV1(
            max_observations=2,
            max_evidence=2,
            cohort_size=2,
            assimilation_batch_size=2,
        ),
    )
    assert imported.evidence_count == 2
    company = register_object(
        trial_object_registry,
        imported.tenant_id,
        "Café Company",
        "trial-company",
        kind=ObjectKind.ORGANIZATION,
    )
    controls = TrialThinkControlsV1(
        understanding_contract="company-v1",
        execution_mode="rebased",
        semantic_config=COMPANY_CONFIG.model_copy(
            update={"company_state_owner_object_id": company.object_id}
        ),
        assimilation_batch_size=2,
        rendered_prompt_character_limit=300_000,
    )
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        tmp_path / "import.json",
        _sha256(tmp_path / "import.json"),
        controls,
        tmp_path / "rebased-preflight.json",
    )
    assert len(plan.batches) == 1
    assert plan.controls.execution_mode == "rebased"
    assert plan.maximum_physical_calls_per_batch == 40
    assert plan.physical_call_ceiling == 40
    assert plan.controls.semantic_config.company_state_owner_object_id == company.object_id


def test_company_preflight_requires_existing_organization_fallback(
    connection_factory, instant, tmp_path, trial_object_registry
):
    spool = _spool(tmp_path / "spool", tuple(_slack_observation(i) for i in range(2)))
    imported = TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        (spool,),
        tmp_path / "import.json",
        limits=TrialImportLimitsV1(
            max_observations=2,
            max_evidence=2,
            cohort_size=2,
            assimilation_batch_size=2,
        ),
    )
    person = register_object(
        trial_object_registry,
        imported.tenant_id,
        "A person",
        "trial-person",
        kind=ObjectKind.PERSON,
    )
    controls = TrialThinkControlsV1(
        understanding_contract="company-v1",
        execution_mode="rebased",
        semantic_config=COMPANY_CONFIG,
        assimilation_batch_size=2,
        rendered_prompt_character_limit=300_000,
    )
    planner = TrialThinkPlannerV1(connection_factory)
    with pytest.raises(TrialSourceImportError, match="requires a company State owner"):
        planner.freeze(
            tmp_path / "import.json",
            _sha256(tmp_path / "import.json"),
            controls,
            tmp_path / "missing.json",
        )
    controls = controls.model_copy(
        update={
            "semantic_config": COMPANY_CONFIG.model_copy(
                update={"company_state_owner_object_id": person.object_id}
            )
        }
    )
    with pytest.raises(TrialSourceImportError, match="existing organization"):
        planner.freeze(
            tmp_path / "import.json",
            _sha256(tmp_path / "import.json"),
            controls,
            tmp_path / "person.json",
        )


def test_think_preflight_is_content_free_exact_and_does_not_claim_routes(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant,
    tmp_path: Path,
) -> None:
    spool = _spool(tmp_path / "spool", tuple(_slack_observation(i) for i in range(6)))
    importer = TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant))
    imported = importer.run(
        (spool,),
        tmp_path / "import.json",
        limits=TrialImportLimitsV1(
            max_observations=6,
            max_evidence=6,
            cohort_size=3,
            assimilation_batch_size=2,
        ),
    )
    controls = TrialThinkControlsV1(
        assimilation_batch_size=2,
        rendered_prompt_character_limit=60_000,
    )

    with pytest.raises(TrialSourceImportError, match="digest does not match"):
        TrialThinkPlannerV1(connection_factory).freeze(
            tmp_path / "import.json",
            "0" * 64,
            controls,
            tmp_path / "rejected-preflight.json",
        )

    plan = TrialThinkPlannerV1(connection_factory).freeze(
        tmp_path / "import.json",
        _sha256(tmp_path / "import.json"),
        controls,
        tmp_path / "think-preflight.json",
    )

    assert len(plan.batches) == 3
    assert plan.binding_count == 12
    assert plan.schema_version == "trial-think-preflight-v2"
    assert tuple(len(batch.evidence_ids) for batch in plan.batches) == (2, 2, 2)
    assert all(
        batch.mandatory_context_characters > batch.trigger_characters for batch in plan.batches
    )
    assert len({item for batch in plan.batches for item in batch.evidence_ids}) == 6
    assert plan.maximum_physical_calls_per_batch == 5
    assert plan.physical_call_ceiling == 15
    assert plan.maximum_rendered_prompt_characters == 900_000
    assert plan.controls.semantic_config.prompt_version == STATE_ONLY_PROMPT_VERSION
    assert plan.controls.semantic_config.protocol_version == STATE_ONLY_PROTOCOL_VERSION
    assert plan.controls.maximum_stage_batches is None
    assert _route_counts(postgres_database_url) == (6, 0)
    text = (tmp_path / "think-preflight.json").read_text(encoding="utf-8")
    assert "Synthetic message" not in text
    assert json.loads(text)["corpus_digest"] == imported.corpus_digest

    historical = plan.model_dump(mode="json")
    historical["schema_version"] = "trial-think-preflight-v1"
    for batch in historical["batches"]:
        batch.pop("mandatory_context_characters")
    historical_bytes = json.dumps(historical)
    assert TrialThinkPreflightV1.model_validate_json(historical_bytes).schema_version.endswith("v1")
    with pytest.raises(ValidationError):
        TrialThinkPreflightV2.model_validate_json(historical_bytes)

    old_prompt = plan.model_dump(mode="json")
    old_prompt["controls"]["semantic_config"]["prompt_version"] = (
        "semantic-object-state-only-v79-plural-perspectives"
    )
    old_prompt_path = tmp_path / "historical-prompt-preflight.json"
    old_prompt_path.write_text(json.dumps(old_prompt), encoding="utf-8")
    assert TrialThinkPreflightV2.model_validate_json(
        json.dumps(old_prompt)
    ).controls.semantic_config.prompt_version == (
        "semantic-object-state-only-v79-plural-perspectives"
    )
    with pytest.raises(TrialSourceImportError, match="historical Think prompt is readable"):
        TrialScriptedThinkControllerV1(connection_factory).run(
            old_prompt_path,
            _sha256(old_prompt_path),
            tmp_path / "historical-prompt-rejected.json",
            batch_limit=1,
        )
    assert _route_counts(postgres_database_url) == (6, 0)


def test_think_preflight_splits_batches_to_fit_bootstrap_context(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    instant,
    tmp_path: Path,
) -> None:
    observations = tuple(
        value.model_copy(update={"payload": value.payload.model_copy(update={"text": "x" * 8000})})
        for value in (_slack_observation(i) for i in range(3))
    )
    spool = _spool(tmp_path / "spool", observations)
    TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        (spool,),
        tmp_path / "import.json",
        limits=TrialImportLimitsV1(
            max_observations=3,
            max_evidence=3,
            cohort_size=3,
            assimilation_batch_size=3,
        ),
    )
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        tmp_path / "import.json",
        _sha256(tmp_path / "import.json"),
        TrialThinkControlsV1(assimilation_batch_size=3),
        tmp_path / "think-preflight.json",
    )
    assert len(plan.batches) > 1
    assert sum(len(batch.evidence_ids) for batch in plan.batches) == 3
    assert all(
        batch.mandatory_context_characters <= plan.controls.semantic_config.bootstrap_max_characters
        for batch in plan.batches
    )


def test_think_preflight_preserves_an_exact_prefix_boundary(
    connection_factory: Callable[[], Connection[tuple[object, ...]]], instant, tmp_path: Path
) -> None:
    spool = _spool(tmp_path / "spool", tuple(_slack_observation(i) for i in range(6)))
    TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        (spool,),
        tmp_path / "import.json",
        limits=TrialImportLimitsV1(
            max_observations=6,
            max_evidence=6,
            cohort_size=3,
            assimilation_batch_size=2,
        ),
    )
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        tmp_path / "import.json",
        _sha256(tmp_path / "import.json"),
        TrialThinkControlsV1(assimilation_batch_size=2, prefix_evidence_count=3),
        tmp_path / "prefix-preflight.json",
    )
    assert [len(batch.evidence_ids) for batch in plan.batches] == [2, 1, 2, 1]
    assert sum(len(batch.evidence_ids) for batch in plan.batches[:2]) == 3
    assert sum(len(batch.evidence_ids) for batch in plan.batches) == 6


def test_think_preflight_reserves_room_for_post_identity_context(
    connection_factory: Callable[[], Connection[tuple[object, ...]]], instant, tmp_path: Path
) -> None:
    observations = tuple(
        value.model_copy(update={"payload": value.payload.model_copy(update={"text": "x" * 8000})})
        for value in (_slack_observation(i) for i in range(3))
    )
    TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        (_spool(tmp_path / "spool", observations),),
        tmp_path / "import.json",
        limits=TrialImportLimitsV1(
            max_observations=3,
            max_evidence=3,
            cohort_size=3,
            assimilation_batch_size=3,
        ),
    )
    controls = TrialThinkControlsV1(
        assimilation_batch_size=3,
        packing_character_limit=16_000,
        semantic_config=SemanticExecutionConfig(
            prompt_version=STATE_ONLY_PROMPT_VERSION,
            protocol_version=STATE_ONLY_PROTOCOL_VERSION,
            bootstrap_max_characters=30_000,
        ),
    )
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        tmp_path / "import.json",
        _sha256(tmp_path / "import.json"),
        controls,
        tmp_path / "preflight.json",
    )
    assert [len(batch.evidence_ids) for batch in plan.batches] == [1, 1, 1]
    assert all(batch.mandatory_context_characters <= 16_000 for batch in plan.batches)
    assert plan.controls.semantic_config.bootstrap_max_characters == 30_000
    with pytest.raises(ValidationError, match="packing limit cannot exceed"):
        TrialThinkControlsV1(
            packing_character_limit=31_000,
            semantic_config=SemanticExecutionConfig(
                prompt_version=STATE_ONLY_PROMPT_VERSION,
                protocol_version=STATE_ONLY_PROTOCOL_VERSION,
                bootstrap_max_characters=30_000,
            ),
        )


def test_scripted_think_drain_pauses_resumes_and_accounts_for_every_batch(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant,
    tmp_path: Path,
) -> None:
    spool = _spool(tmp_path / "spool", tuple(_slack_observation(i) for i in range(6)))
    TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        (spool,),
        tmp_path / "import.json",
        limits=TrialImportLimitsV1(
            max_observations=6,
            max_evidence=6,
            cohort_size=3,
            assimilation_batch_size=2,
        ),
    )
    controls = TrialThinkControlsV1(
        assimilation_batch_size=2,
        rendered_prompt_character_limit=60_000,
    )
    TrialThinkPlannerV1(connection_factory).freeze(
        tmp_path / "import.json",
        _sha256(tmp_path / "import.json"),
        controls,
        tmp_path / "preflight.json",
    )
    controller = TrialScriptedThinkControllerV1(connection_factory, clock=FrozenClock(instant))

    preflight_digest = _sha256(tmp_path / "preflight.json")
    first = controller.run(
        tmp_path / "preflight.json",
        preflight_digest,
        tmp_path / "stage-1.json",
        batch_limit=1,
    )
    assert first.attempted_batches == 1
    assert first.completed_batches == 1
    assert first.physical_calls == 1
    assert first.remaining_planned_batches == 2
    assert _route_counts(postgres_database_url) == (4, 2)

    resumed = controller.run(
        tmp_path / "preflight.json",
        preflight_digest,
        tmp_path / "stage-rest.json",
        batch_limit=5,
    )
    assert resumed.attempted_batches == 2
    assert resumed.completed_batches == 2
    assert resumed.physical_calls == 2
    assert resumed.remaining_planned_batches == 0
    assert _route_counts(postgres_database_url) == (0, 6)
    assert all(item.succeeded for item in (*first.calls, *resumed.calls))
    assert all(item.rendered_prompt_characters <= 60_000 for item in resumed.calls)
    assert "Synthetic message" not in (tmp_path / "stage-rest.json").read_text()
    with psycopg.connect(postgres_database_url) as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_effects"
        ).fetchone() == (0,)
        assert connection.execute("SELECT count(*) FROM semantic_runs.runs").fetchone() == (3,)


def test_live_think_requires_exact_spend_ack_and_drains_all_frozen_batches(
    connection_factory: Callable[[], Connection[tuple[object, ...]]],
    postgres_database_url: str,
    instant,
    tmp_path: Path,
) -> None:
    spool = _spool(tmp_path / "spool", tuple(_slack_observation(i) for i in range(6)))
    import_path = tmp_path / "import.json"
    TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        (spool,),
        import_path,
        limits=TrialImportLimitsV1(
            max_observations=6,
            max_evidence=6,
            cohort_size=3,
            assimilation_batch_size=2,
        ),
    )
    preflight_path = tmp_path / "preflight.json"
    TrialThinkPlannerV1(connection_factory).freeze(
        import_path,
        _sha256(import_path),
        TrialThinkControlsV1(
            assimilation_batch_size=2,
            rendered_prompt_character_limit=60_000,
        ),
        preflight_path,
    )
    model = _RecordingNoChangeModel()
    controller = TrialLiveThinkControllerV1(
        connection_factory,
        config=CodexCliConfig(model="gpt-test-codex", reasoning_effort="medium"),
        model=model,
        clock=FrozenClock(instant),
    )

    with pytest.raises(TrialSourceImportError, match="data egress"):
        controller.run(
            preflight_path,
            _sha256(preflight_path),
            tmp_path / "rejected.json",
            data_egress_acknowledged=False,
            acknowledged_physical_call_ceiling=15,
        )
    assert model.requests == []
    assert _route_counts(postgres_database_url) == (6, 0)

    with pytest.raises(TrialSourceImportError, match="physical-call ceiling"):
        controller.run(
            preflight_path,
            _sha256(preflight_path),
            tmp_path / "wrong-ceiling.json",
            data_egress_acknowledged=True,
            acknowledged_physical_call_ceiling=5,
        )
    assert model.requests == []
    assert _route_counts(postgres_database_url) == (6, 0)

    partial_receipt_path = tmp_path / "live-partial.json"
    partial = controller.run(
        preflight_path,
        _sha256(preflight_path),
        partial_receipt_path,
        data_egress_acknowledged=True,
        acknowledged_physical_call_ceiling=15,
        batch_limit=1,
    )

    assert partial.attempted_batches == partial.completed_batches == 1
    assert partial.acknowledged_physical_call_ceiling == 15
    assert partial.maximum_physical_calls == 5
    assert partial.remaining_planned_batches == 2
    assert len(partial.uncited_evidence_ids or ()) == 2

    receipt_path = tmp_path / "live.json"
    result = controller.run(
        preflight_path,
        _sha256(preflight_path),
        receipt_path,
        data_egress_acknowledged=True,
        acknowledged_physical_call_ceiling=15,
    )

    assert result.attempted_batches == result.completed_batches == 2
    assert result.physical_calls == result.model_calls_external == 2
    assert result.acknowledged_physical_call_ceiling == 15
    assert result.maximum_physical_calls == 10
    assert result.remaining_planned_batches == 0
    assert result.provider_kind == "codex-cli-v1"
    assert result.model == "gpt-test-codex"
    assert result.reasoning_effort == "medium"
    assert result.semantic_successful_batches == 2
    assert result.abstained_batches == 0
    assert result.state_effect_count == 0
    assert len(result.uncited_evidence_ids or ()) == 4
    assert len(model.requests) == 3
    assert _route_counts(postgres_database_url) == (0, 6)
    raw = receipt_path.read_text(encoding="utf-8")
    assert "Synthetic message" not in raw
    assert json.loads(raw)["data_egress_acknowledged"] is True


def test_published_routes_without_durable_batch_are_not_skipped(
    connection_factory,
    instant,
    tmp_path,
):
    from fyralis.app.source_trial import _pending_think_batches

    spool = _spool(tmp_path / "spool", tuple(_slack_observation(i) for i in range(2)))
    imported = tmp_path / "import.json"
    TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        (spool,),
        imported,
        limits=TrialImportLimitsV1(
            max_observations=2, max_evidence=2, cohort_size=2, assimilation_batch_size=2
        ),
    )
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        imported,
        _sha256(imported),
        TrialThinkControlsV1(assimilation_batch_size=2),
        tmp_path / "preflight.json",
    )
    with connection_factory() as connection:
        connection.execute(
            "UPDATE evidence.route_outbox SET status='published', published_at=now()"
        )
    with pytest.raises(TrialSourceImportError, match="exact durable completion membership"):
        _pending_think_batches(connection_factory, plan)


def test_abstention_is_reported_and_cannot_be_silently_skipped(
    connection_factory, instant, tmp_path
):
    from fyralis.app.source_trial import TrialLiveThinkReceiptV2, _pending_think_batches

    spool = _spool(tmp_path / "spool", tuple(_slack_observation(i) for i in range(2)))
    imported = tmp_path / "import.json"
    TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        (spool,),
        imported,
        limits=TrialImportLimitsV1(
            max_observations=2, max_evidence=2, cohort_size=2, assimilation_batch_size=2
        ),
    )
    path = tmp_path / "preflight.json"
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        imported,
        _sha256(imported),
        TrialThinkControlsV1(assimilation_batch_size=2),
        path,
    )
    output = tmp_path / "result.json"
    with pytest.raises(TrialSourceImportError, match="did not complete"):
        TrialLiveThinkControllerV1(
            connection_factory, model=_RecordingNoChangeModel(True), clock=FrozenClock(instant)
        ).run(
            path,
            _sha256(path),
            output,
            data_egress_acknowledged=True,
            acknowledged_physical_call_ceiling=plan.physical_call_ceiling,
        )
    receipt = TrialLiveThinkReceiptV2.model_validate_json(output.read_text())
    assert receipt.completed_batches == 1
    assert receipt.abstained_batches == 1 and receipt.semantic_successful_batches == 0
    assert set(receipt.uncited_evidence_ids or ()) == set(plan.batches[0].evidence_ids)
    with pytest.raises(TrialSourceImportError, match="unresolved abstention"):
        _pending_think_batches(connection_factory, plan)


@pytest.mark.parametrize("sibling_state", [False, True])
def test_failed_goal_writes_receipt_without_masking_rejection(
    connection_factory, instant, tmp_path, sibling_state
):
    from fyralis.app.source_trial import TrialLiveThinkReceiptV2, _pending_think_batches
    from fyralis.semantic_loop.goals import GoalRejection

    class RejectedGoalModel:
        def deliberate(self, request):
            from fyralis.semantic_loop import (
                StateEntryAdd,
                StateEntryEpistemicForm,
                UpdateObjectStateCall,
            )

            calls = ()
            if sibling_state:
                calls = (
                    UpdateObjectStateCall(
                        object=request.context.resolved_objects[0].handle,
                        add=(
                            StateEntryAdd(
                                dimension="What message was received?",
                                statement="The source reports Synthetic message 0.",
                                epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                                basis_evidence_handles=(
                                    request.context.trigger.evidence_handles[0],
                                ),
                            ),
                        ),
                    ),
                )
            return SemanticTurnResponse(
                calls=calls,
                goal_rejection=GoalRejection(
                    error_code="goal_object_not_grounded", proposal_digest="a" * 64
                ),
            )

    spool = _spool(tmp_path / "spool", (_slack_observation(0),))
    imported = tmp_path / "import.json"
    TrialSourceImporterV1(connection_factory, clock=FrozenClock(instant)).run(
        (spool,),
        imported,
        limits=TrialImportLimitsV1(
            max_observations=1, max_evidence=1, cohort_size=1, assimilation_batch_size=2
        ),
    )
    path = tmp_path / "preflight.json"
    plan = TrialThinkPlannerV1(connection_factory).freeze(
        imported, _sha256(imported), TrialThinkControlsV1(assimilation_batch_size=2), path
    )
    output = tmp_path / "result.json"
    with pytest.raises(TrialSourceImportError, match="did not complete; receipt was written"):
        TrialLiveThinkControllerV1(
            connection_factory, model=RejectedGoalModel(), clock=FrozenClock(instant)
        ).run(
            path,
            _sha256(path),
            output,
            data_egress_acknowledged=True,
            acknowledged_physical_call_ceiling=plan.physical_call_ceiling,
        )
    receipt = TrialLiveThinkReceiptV2.model_validate_json(output.read_text())
    assert len(receipt.uncited_evidence_ids or ()) == (0 if sibling_state else 1)
    with connection_factory() as connection:
        diagnostics = connection.execute(
            "SELECT status,error_code FROM semantic_runs.attempts"
        ).fetchall()
    assert receipt.failed_batches == (0 if sibling_state else 1), (diagnostics, receipt.calls)
    with connection_factory() as connection:
        terminal = connection.execute(
            "SELECT terminal_outcome->>'disposition',terminal_outcome->>'error_code' "
            "FROM semantic_runs.runs"
        ).fetchall()
    assert receipt.completed_batches == (1 if sibling_state else 0), terminal
    assert receipt.partial_batches == (1 if sibling_state else 0)
    assert receipt.semantic_successful_batches == 0
    from fyralis.app.company_sources import company_source_status

    status = company_source_status(connection_factory, plan)
    assert status["partial_batches"] == (1 if sibling_state else 0)
    assert status["semantic_successful_batches"] == 0
    assert receipt.remaining_planned_batches == 0
    with pytest.raises(TrialSourceImportError, match="terminal failed batch"):
        _pending_think_batches(connection_factory, plan)
    assert _pending_think_batches(connection_factory, plan, allow_failed=True) == ()


def test_company_recovery_prompt_guard_accepts_full_batch_without_changing_default():
    assert TrialThinkControlsV1().rendered_prompt_character_limit == 60_000
    assert (
        TrialThinkControlsV1(
            rendered_prompt_character_limit=300_000
        ).rendered_prompt_character_limit
        == 300_000
    )
    with pytest.raises(ValidationError):
        TrialThinkControlsV1(rendered_prompt_character_limit=300_001)
