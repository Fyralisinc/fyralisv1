import inspect
from types import SimpleNamespace

import pytest

from fyralis.foundation import HandleKind, RunHandle
from fyralis.semantic_loop import SemanticTurnRequest, prompts
from scripts import run_general_state_holdout as assay


def test_instruction_arm_changes_only_core_and_preserves_search_and_repair_suffix() -> None:
    core = prompts._STATE_ONLY_ASSIMILATION_CORE.rstrip()
    request = SemanticTurnRequest.model_construct(
        instructions=core + "\n\nSearch context and bounded repair scope.",
    )
    changed = assay._arm_request(request, "frozen baseline core")
    assert changed.instructions == (
        "frozen baseline core\n\nSearch context and bounded repair scope."
    )
    assert request.instructions.startswith(core)
    assert assay._arm_request(request, core) == request
    assert changed.model_dump(exclude={"instructions"}) == request.model_dump(
        exclude={"instructions"},
    )


def test_instruction_arm_rejects_unrecognized_runtime_prefix() -> None:
    with pytest.raises(ValueError, match="State-only instruction prefix"):
        assay._arm_request(SemanticTurnRequest.model_construct(instructions="other mode"), "old")


def test_two_arm_budget_and_composition_are_bounded() -> None:
    config = assay._config()
    assert assay.ARMS == ("baseline", "generic")
    assert len(assay.ARMS) * assay.CALL_CAP == 6
    assert assay.TRIGGER_COUNT == 20
    assert config.max_search_rounds == config.max_questions_per_search == 1
    assert config.max_semantic_repairs == config.max_protocol_corrections == 1
    assert config.max_new_investigations_per_run == config.max_activated_investigations_per_run == 0
    assert config.prompt_version == prompts.STATE_ONLY_PROMPT_VERSION
    assert config.protocol_version == prompts.STATE_ONLY_PROTOCOL_VERSION


def test_gold_never_enters_preparation_or_substitution() -> None:
    for function in (assay._prepare, assay._arm_request, assay._InstructionArm.deliberate):
        source = inspect.getsource(function)
        assert "private-expectations" not in source
        assert "required_operation" not in source


def test_frozen_core_hash_checked_before_import(tmp_path) -> None:
    path = tmp_path / "baseline.py"
    path.write_text("raise AssertionError('must not execute')\n")
    with pytest.raises(ValueError, match="changed after freeze"):
        assay._load_core(
            tmp_path,
            "baseline",
            {
                "baseline_module": path.name,
                "baseline_sha256": "different",
            },
        )


def test_seed_selects_exact_owner_not_first_bootstrap_object() -> None:
    other = RunHandle(kind=HandleKind.OBJECT, token="other")
    target = RunHandle(kind=HandleKind.OBJECT, token="target")
    evidence = RunHandle(kind=HandleKind.EVIDENCE, token="trigger")
    turn = SemanticTurnRequest.model_construct(
        context=SimpleNamespace(
            resolved_objects=(
                SimpleNamespace(canonical_name="Other", handle=other),
                SimpleNamespace(canonical_name="Target", handle=target),
            ),
            trigger=SimpleNamespace(evidence_handles=(evidence,)),
        )
    )
    response = assay._seed_response(
        turn,
        "Target",
        [
            {
                "dimension": "condition",
                "statement": "Target is running.",
            }
        ],
    )
    assert response.calls[0].object == target
    assert response.calls[0].add[0].basis_evidence_handles == (evidence,)
