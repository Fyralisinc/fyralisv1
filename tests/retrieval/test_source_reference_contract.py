"""The advertised exact-reference grammar and safe error boundary agree."""

import re

import pytest
from jsonschema import Draft202012Validator
from pydantic import TypeAdapter, ValidationError

from fyralis.retrieval import (
    RetrievalBudgetExceeded,
    RetrievalHandleError,
    RetrievalStaleSnapshot,
    SourceReference,
)
from fyralis.retrieval.types import SOURCE_REFERENCE_PATTERN
from tests.retrieval.test_learning_source_feedback import _call


@pytest.mark.parametrize(
    "value,valid",
    [
        ("jira://one/RELEASE-7", True),
        ("slack://workspace/channel/message", True),
        ("https://example.test/document#section", True),
        ("notion://one/page", True),
        ("RELEASE-7", True),
        ("workspace-artifact:erp-receivables:finance-export-12:1", True),
        ("workspace-artifact:erp-receivables:finance:export:1", True),
        ("workspace-artifact:erp-receivables:finance-export-12:0", False),
        ("workspace-artifact:erp-receivables:finance-export-12:1\n", False),
        ("workspace-artifact:erp-receivables:finance export:1", False),
        ("A1-7", True),
        ("A-197", False),
        ("a1-7", False),
        ("release plan", False),
        ("jira://one/RELEASE-7\n", False),
        ("jira://one/RELEASE-7<", False),
        ("", False),
    ],
)
def test_source_reference_grammar_matches_typed_and_advertised_contract(value, valid):
    adapter = TypeAdapter(SourceReference)
    try:
        adapter.validate_python(value)
        accepted = True
    except ValidationError:
        accepted = False
    assert accepted == valid
    assert Draft202012Validator(adapter.json_schema()).is_valid(value) == valid
    assert (re.fullmatch(SOURCE_REFERENCE_PATTERN, value) is not None) == valid


@pytest.mark.parametrize("standalone", [False, True])
@pytest.mark.parametrize(
    "fault",
    [
        RetrievalHandleError("unissued or unauthorized internal handle"),
        RetrievalStaleSnapshot("stale private snapshot"),
        RetrievalBudgetExceeded("trusted retrieval limit"),
    ],
)
def test_source_feedback_does_not_downgrade_other_retrieval_faults(standalone, fault):
    def fail(_):
        raise fault

    (response,) = _call(
        {"search_state_history": fail},
        [
            (
                "search_state_history",
                {
                    **({} if standalone else {"seed_id": "seed"}),
                    "questions": ["Find the source"],
                },
            )
        ],
        standalone=standalone,
    )
    assert response.is_error and response.structured_content is None
    feedback = " ".join(item.text for item in response.content)
    assert str(fault) not in feedback
    assert "source_unavailable_in_snapshot" not in feedback
    assert "ambiguous_source_reference" not in feedback


@pytest.mark.parametrize(
    "value,valid",
    [
        ("jira:issue:20001", True),
        ("jira:issue:20001:comment:30001", True),
        ("jira:issue:20001\n", False),
        ("jira:issue:20001:comment:", False),
        ("jira:issue:20001:other:30001", False),
    ],
)
def test_native_jira_reference_grammar_preserves_exact_typed_and_json_bounds(value, valid):
    adapter = TypeAdapter(SourceReference)
    assert Draft202012Validator(adapter.json_schema()).is_valid(value) is valid
    if valid:
        assert adapter.validate_python(value) == value
    else:
        with pytest.raises(ValidationError):
            adapter.validate_python(value)
    assert (re.fullmatch(SOURCE_REFERENCE_PATTERN, value) is not None) is valid
