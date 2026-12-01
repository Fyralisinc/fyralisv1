"""Coverage/wiring alarms, not a substitute for executing the mapped behavior gates.

The AST inventory follows public provider entries to current dispatch/delegation sinks.
A new transport primitive needs an explicit audit of this detector as well as a family.
No count is locked: a new entry or MCP registration must receive a meaningful owner/status.
"""

import ast
from types import SimpleNamespace

import pytest

from scripts.check_active_paths import (
    FAMILIES,
    MCP_FAMILIES,
    PRODUCER_FAMILY,
    ROOT,
    mcp_registrations,
    model_producers,
)


def test_active_path_policy_and_real_composition_are_enforced():
    from scripts.check_active_paths import check_paths

    assert check_paths() == []
    assert FAMILIES["product_ask_cli"]["status"] == "active"
    assert FAMILIES["product_ask_responses"]["status"] == "qualification_only"


def test_new_provider_and_mcp_registration_cannot_bypass_classification(tmp_path, monkeypatch):
    from scripts import check_active_paths as checker

    (tmp_path / "new_provider.py").write_text(
        "class UnexpectedModel:\n"
        "    def propose(self):\n"
        "        return self._run_structured_stage()\n"
    )
    (tmp_path / "codex_search_mcp.py").write_text(
        "class Native:\n"
        "    def _register_learning_pass(self):\n"
        "        @self._mcp.tool(name='unexpected_native_tool')\n"
        "        def invoke():\n"
        "            return {}\n"
    )
    monkeypatch.setattr(checker, "PROVIDERS", tmp_path)
    producers, registrations = checker.model_producers(), checker.mcp_registrations()
    assert "UnexpectedModel.propose" in producers
    assert ("_register_learning_pass", "unexpected_native_tool") in registrations
    errors = checker.inventory_errors(producers, registrations)
    assert any("UnexpectedModel.propose" in error for error in errors)
    assert any("unexpected_native_tool" in error for error in errors)


def test_product_cannot_import_qualification_adapter_or_retired_dispatcher(tmp_path):
    from scripts.check_active_paths import composition_errors, retired_errors

    scripts = tmp_path / "scripts"
    scripts.mkdir()
    product = scripts / "pilot.py"
    product.write_text("from fyralis.app import compose_runtime\ncompose_runtime(model=model)\n")
    policy = {
        "composition_roots": {"scripts/pilot.py": {"status": "active"}},
        "product_forbidden_imports": ["fyralis.providers.ask_responses"],
        "retired_symbols": [{"symbol": "_parse_optional_assessments"}],
    }
    assert composition_errors(tmp_path, policy) == []
    with product.open("a") as f:
        f.write("from fyralis.providers.ask_responses import AskResponsesProvider\n")
    assert "qualification-only import" in composition_errors(tmp_path, policy)[0]
    with product.open("a") as f:
        f.write("def _parse_optional_assessments(): pass\n")
    assert "retired symbol" in retired_errors(tmp_path, policy)[0]


# Registrations sharing a wire name remain separate selectable scopes.


def test_model_producer_inventory_has_no_unmapped_active_or_fallback_entry():
    actual = model_producers()
    assert actual == set(PRODUCER_FAMILY), {
        "unmapped_producers": actual - PRODUCER_FAMILY.keys(),
        "retired_or_moved": PRODUCER_FAMILY.keys() - actual,
    }
    assert set(PRODUCER_FAMILY.values()) == set(FAMILIES)


def test_every_current_mcp_registration_is_mapped_in_its_actual_scope():
    expected = {(scope, tool) for scope, tools in MCP_FAMILIES.items() for tool in tools}
    actual = mcp_registrations()
    assert actual == expected, {"unmapped": actual - expected, "retired": expected - actual}


@pytest.mark.parametrize(
    "relative,keyword,expected",
    [
        ("scripts/run_current.py", "identity_model", "provider"),
        ("scripts/run_current.py", "scientific_learning_model", "provider"),
        ("scripts/run_current.py", "belief_reconciliation_model", "provider"),
        (
            "scripts/serve_company_preview.py",
            "company_work_installation",
            "reviewed_work.installation if reviewed_work else None",
        ),
    ],
)
def test_current_composition_roots_select_the_audited_producer(relative, keyword, expected):
    tree = ast.parse((ROOT / relative).read_text())
    selections = [
        kw.value
        for call in ast.walk(tree)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Name)
        and call.func.id == "compose_runtime"
        for kw in call.keywords
        if kw.arg == keyword
    ]
    assert len(selections) == 1
    assert ast.dump(selections[0]) == ast.dump(ast.parse(expected, mode="eval").body)


@pytest.mark.parametrize(
    "mode,selectors,atomic",
    [
        ("native", True, True),
        ("rebased", True, False),
        ("native", False, False),
    ],
)
def test_actual_intake_constructor_selects_atomic_only_with_current_flags(mode, selectors, atomic):
    from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
    from fyralis.providers import CodexCliConfig, CodexCliProvider
    from fyralis.semantic_loop import SemanticExecutionConfig
    from fyralis.semantic_loop.scientific_learning import (
        LearningConversationModel,
        LearningPassModel,
    )

    def forbidden(*args, **kwargs):
        pytest.fail("Coverage gate must not contact a model, database or company tool")

    provider = CodexCliProvider(CodexCliConfig(), runner=forbidden, tool_runner=forbidden)
    provider.supports_identity_selectors = selectors
    runner = SharedIdentityBatchRunner(
        SimpleNamespace(identities=object(), connect=forbidden),
        provider,
        SemanticExecutionConfig(),
        execution_mode=mode,
    )
    assert runner.atomic_joint is atomic and runner.identity_selectors is selectors
    assert isinstance(provider, LearningPassModel)
    assert isinstance(provider, LearningConversationModel)


def test_new_canonical_required_state_fields_cannot_disappear_from_full_wire():
    from fyralis.semantic_loop.belief_reconciliation import ReconciledBelief
    from tests.providers.test_native_joint_wire import _schema
    from tests.support.providers_question_review import fixture

    request, _ = fixture()
    full, _ = _schema(request)
    response = next(
        branch
        for branch in full["properties"]["response"]["anyOf"]
        if "objects" in branch["properties"]
    )
    fields = response["properties"]["objects"]["items"]["properties"]["beliefs"]["items"][
        "properties"
    ]
    # These are semantic wire aliases, not an exhaustive field allowlist. New
    # canonical required fields enter this loop automatically and must have a path.
    aliases = {"topic": "stable_question", "statement": "current_answer"}
    for name, field in ReconciledBelief.model_fields.items():
        if field.is_required():
            assert aliases.get(name, name) in fields, f"No model-facing path for required {name}"


def test_each_compact_state_branch_expands_full_fields_and_preserves_authorship():
    from fyralis.providers.native_joint_wire import expand
    from tests.providers.test_native_joint_wire import _schema
    from tests.support.providers_question_review import fixture

    request, _ = fixture()
    full, compact = _schema(request)
    full_response = next(
        branch
        for branch in full["properties"]["response"]["anyOf"]
        if "objects" in branch["properties"]
    )
    compact_response = next(
        branch
        for branch in compact["properties"]["response"]["anyOf"]
        if "objects" in branch["properties"]
    )
    expected = set(
        full_response["properties"]["objects"]["items"]["properties"]["beliefs"]["items"][
            "properties"
        ]
    )
    branches = compact_response["properties"]["objects"]["items"]["properties"]
    for branch in branches["beliefs"]["items"]["anyOf"]:
        authored = {
            name: (
                value["const"]
                if "const" in value
                else []
                if value.get("type") == "array"
                else False
                if value.get("type") == "boolean"
                else f"authored:{name}"
            )
            for name, value in branch["properties"].items()
        }
        expanded = expand({"response": {"objects": [{"beliefs": [authored]}]}})
        row = expanded["response"]["objects"][0]["beliefs"][0]
        assert set(row) == expected, (
            "A full-wire field has no compact input or deterministic default"
        )
        assert all(row[name] == value for name, value in authored.items())


def test_current_goal_reasoning_registration_is_mapped_in_actual_scope():
    expected = {
        ("_register_goal_reasoning", tool) for tool in MCP_FAMILIES["_register_goal_reasoning"]
    }
    actual = {entry for entry in mcp_registrations() if entry[0] == "_register_goal_reasoning"}
    assert actual == expected
    assert {tool for _, tool in actual} == {
        "read_goal_reasoning",
        "read_goal_source",
        "read_goal_sources",
        "search_goal_reasoning",
        "submit_goal_reasoning",
        "correct_goal_reasoning",
    }
