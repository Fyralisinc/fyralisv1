"""Fresh Product v34 keeps user source referents and the existing scope barriers."""

import pytest

from fyralis.answering.service import _product_source_references
from fyralis.foundation import TenantId
from tests.answering.test_followup_source_references import (
    FOLLOWUP,
    _question,
    _request,
)
from tests.retrieval.conftest import principal


@pytest.mark.parametrize(
    "current,goal,expected",
    [
        (FOLLOWUP, None, ("synthetic://prior/note", "jira://offline/TEST-7")),
        ("Use synthetic://current/record instead.", None, ("synthetic://current/record",)),
        (FOLLOWUP, "selected-goal", ()),
        ("Search more broadly about those outcomes.", None, ()),
        ("What are Atlas observability requirements?", None, ()),
    ],
)
def test_fresh_v34_reference_scope_preserves_user_sources_without_assistant_claims(
    current,
    goal,
    expected,
):
    tenant = TenantId("fresh-v34-followup")
    request = _request(
        tenant,
        principal(tenant),
        _question(
            current,
            "Compare synthetic://prior/note and jira://offline/TEST-7.",
            "The research lead finished synthetic://assistant-only/claim.",
        ),
        version="product-ask-v34-saved-goal-context",
        goal=goal,
    )
    actual = _product_source_references(request)
    assert actual == expected
    assert "synthetic://assistant-only/claim" not in actual
