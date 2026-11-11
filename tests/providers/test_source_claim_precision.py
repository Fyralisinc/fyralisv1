"""Precision policy reaches model boundaries; these are not model quality scores."""

import pytest

from fyralis.providers.codex_cli import (
    _atomic_joint_prompt,
    _atomic_joint_repair_prompt,
    _atomic_joint_target_prompt,
    _belief_reconciliation_prompt,
    _compact_shared_instructions,
)
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.learning_wire import learning_effect_instructions
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.semantic_loop.prompts import trusted_instructions
from fyralis.semantic_loop.scientific_learning import (
    batch_learning_hypothesis_requests,
    learning_discovery_instructions,
    learning_hypothesis_instructions,
    render_learning_hypothesis_batch_prompt,
    render_learning_hypothesis_prompt,
)
from fyralis.semantic_loop.types import RunMode
from tests.providers.test_inquiry_selection_policy import _hypothesis
from tests.providers.test_learning_effect_phase_contract import _context
from tests.providers.test_product_ask_cli import turn
from tests.support.providers_belief_reconciliation import _request


@pytest.mark.parametrize(
    "path",
    [
        "state",
        "state_only",
        "state_repair",
        "answer",
        "product_answer",
        "product_message",
        "belief",
        "compact_belief",
        "atomic",
        "atomic_repair",
        "atomic_target",
        "discovery",
        "hypothesis",
        "exploration",
        "batch",
        "native_exploration",
        "native_publication",
    ],
)
def test_precision_policy_survives_each_supported_authoring_and_reading_path(path):
    request = _request()
    if path in {"product_answer", "product_message"}:
        prompt = ProductAskCliProvider(CodexCliConfig()).render_prompt(
            turn("What is reported versus approved?" if path == "product_message" else None)
        )
    elif path in {"state", "state_only", "state_repair", "answer"}:
        prompt = trusted_instructions(
            RunMode.QUESTION if path == "answer" else RunMode.ASSIMILATE,
            state_only=path in {"state_only", "state_repair"},
            repair_code="unknown_object_handle" if path == "state_repair" else None,
        )
    elif path in {"belief", "compact_belief"}:
        prompt = _belief_reconciliation_prompt(request)
        if path == "compact_belief":
            prompt = _compact_shared_instructions(prompt)
    elif path == "atomic":
        prompt = _atomic_joint_prompt(
            request,
            [],
            goal_lookup_enabled=False,
            investigation_lookup_enabled=True,
            repair_feedback=None,
        )
    elif path == "atomic_repair":
        prompt = _atomic_joint_repair_prompt(
            request,
            {},
            {"code": "identity_rejected"},
            payload={"affected_sources": []},
        )
    elif path == "atomic_target":
        prompt = _atomic_joint_target_prompt({"targets": []})
    elif path == "discovery":
        prompt = learning_discovery_instructions()
    elif path == "hypothesis":
        prompt = render_learning_hypothesis_prompt(_hypothesis())
    elif path == "exploration":
        prompt = learning_hypothesis_instructions(exploratory=True)
    elif path == "batch":
        prompt = render_learning_hypothesis_batch_prompt(
            batch_learning_hypothesis_requests((_hypothesis(),))
        )
    else:
        prompt = learning_effect_instructions(
            exploratory=path == "native_exploration",
            context=_context(published=False),
        )
    assert prompt.count("SOURCE CLAIM PRECISION") == 1
    normalized = " ".join(prompt.split())
    for requirement in (
        "Selected context, State ownership or inquiry focus does not prove "
        "which subject or episode",
        "ask which run, release or work episode was involved",
        "A saved employee report documents the account, not an established procedure",
        "Call a practice documented only with evidence of a procedure record",
        "approved only with evidence of approval",
        "retain the useful attributed practice and its conditions",
        "update the account and next question instead of keeping confirmed facts hypothetical",
    ):
        assert requirement in normalized
