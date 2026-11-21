"""Current Ask changes policy text while keeping issued data and the answer wire intact."""

from fyralis.providers.codex_cli import _strict_output_schema
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import GUIDANCE, ProductAskCliProvider
from tests.providers.test_state_answer_assembly import assembly_turn


def test_current_ask_replaces_repeated_policy_with_short_meaning_first_instructions():
    provider = ProductAskCliProvider(CodexCliConfig())
    turn = assembly_turn().model_copy(update={"question_state_composition": True})
    prompt = provider.render_prompt(turn)
    policy, _ = prompt.split("QUESTION_RECORDS_JSON\n", 1)
    legacy = provider.render_prompt(assembly_turn()).split("QUESTION_RECORDS_JSON\n", 1)[0]
    assert "Preserve meaning before shortening" in policy
    assert "Nonfactual advice uses factual=false with an empty basis." in policy
    assert not policy.startswith(GUIDANCE)
    assert len(policy) < len(legacy) * 0.7
    assert "FINAL ANSWER CHECK:" not in prompt
    assert all(name not in policy for name in ("Alpen", "Aster", "Nacre", "PR 2273"))


def test_short_policy_keeps_the_same_payload_schema_and_legacy_instructions():
    provider = ProductAskCliProvider(CodexCliConfig())
    turn = assembly_turn().model_copy(update={"question_state_composition": True})
    assert provider.render_payload(turn) == provider.render_payload(assembly_turn())
    assert provider._prepared_question(turn).schema == _strict_output_schema(turn)
    legacy = provider.render_prompt(assembly_turn())
    assert legacy.startswith(GUIDANCE)
    assert "FINAL ANSWER CHECK:" in legacy


def test_current_ask_keeps_known_options_distinct_from_unknown_execution():
    provider = ProductAskCliProvider(CodexCliConfig())
    turn = assembly_turn().model_copy(update={"question_state_composition": True})
    policy = provider.render_prompt(turn).split("QUESTION_RECORDS_JSON\n", 1)[0]
    assert (
        "Distinguish known options from the route actually used. "
        "When the records give alternative methods, retain each material method and its "
        "condition even if the actual choice is unknown. "
        "State known options separately from confirmed execution; "
        "an unknown route does not make the options unknown."
    ) in policy
    assert "Reported success does not erase its prerequisites" not in policy
    assert "Distinguish known options" not in provider.render_prompt(assembly_turn())


def test_current_ask_composes_independent_answers_with_locally_scoped_unknowns():
    provider = ProductAskCliProvider(CodexCliConfig())
    turn = assembly_turn().model_copy(update={"question_state_composition": True})
    policy = provider.render_prompt(turn).split("QUESTION_RECORDS_JSON\n", 1)[0]
    assert "one independently useful answer to a relevant part" in policy
    assert "scope uncertainty to the proposition it actually limits" in policy
    assert "Combine entries when they answer the same point" in policy
    assert "it need not answer the whole question" in policy
    assert "Answer the relevant supplied company questions directly" in policy
    assert "State the actual choices" in policy
    assert "Do not add an overview that repeats" in policy
    assert "when that complete answer already fits the question" not in policy
    assert "one independently useful answer" not in provider.render_prompt(assembly_turn())
