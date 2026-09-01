from fyralis.providers import CodexCliConfig, CodexCliProvider
from scripts.run_codex_cli_smoke import _cases


def test_smoke_cases_use_the_current_capability_contract() -> None:
    cases = _cases()
    provider = CodexCliProvider(CodexCliConfig())

    assert tuple(case.name for case in cases) == (
        "novel_fact",
        "corroboration",
        "insufficient_identity",
    )
    assert all(case.request.allowed_tools for case in cases)
    assert all(case.request.remaining_search_rounds == 0 for case in cases)
    assert all("uniqueItems" not in provider.render_prompt(case.request) for case in cases)
    assert cases[1].request.corroboration_proposition_handles
