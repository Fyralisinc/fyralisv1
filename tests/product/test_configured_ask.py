from types import SimpleNamespace

from fyralis.foundation import PrincipalContext
from fyralis.product import ProductAskHttpApp
from fyralis.semantic_loop import SemanticExecutionConfig
from tests.product.test_browser_product_e2e import invoke


def test_saved_ask_limits_survive_actual_http_request_construction(tenant):
    principal = PrincipalContext(tenant_id=tenant, principal_id="operator", policy_version=1)
    requests = []

    def ask(request, **kwargs):
        requests.append(request)
        return SimpleNamespace(
            rendered_text="Fixture answer",
            segments=(),
            goal_id=None,
            replayed=False,
            answer_origin="synthesis",
            matched_question=None,
            state_entry_version_id=None,
            coverage_statement="fixture",
            semantic_calls=1,
            searches=0,
        )

    config = SemanticExecutionConfig(
        max_search_rounds=3,
        search_max_results=17,
        search_max_characters=9000,
        native_context_characters=24000,
    )
    app = ProductAskHttpApp(
        SimpleNamespace(product_requests=None, ask_product=ask),
        authenticate=lambda _: principal,
        question_config=config,
    )
    status, _, body = invoke(
        app, method="POST", path="/ask", body={"question": "Why is Atlas blocked?"}
    )
    assert status == 200, body
    assert requests[0].config.max_search_rounds == 3
    assert requests[0].config.search_max_characters == 9000
    assert requests[0].config.search_max_results == 17
    assert requests[0].config.native_context_characters == 24000
    assert requests[0].config.product_question
