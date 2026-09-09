import pytest

from fyralis.semantic_loop.learning_assessment import resolve_learning_quote


@pytest.mark.parametrize(
    "quote,expected",
    [
        ("The Harbor working agreement identifies Lens.", True),
        ("the Harbor\n working agreement identifies Lens.", True),
        ("the Harbor working agreement does not identify Lens.", False),
        ("the Harbor agreement identifies Lens.", False),
        ("", False),
    ],
)
def test_only_quote_format_is_tolerated(quote, expected):
    assert (
        resolve_learning_quote(quote, "Assignments; the Harbor working agreement identifies Lens.")
        is not None
    ) == expected


def test_preserve_numbers_acronyms_and_negation():
    assert resolve_learning_quote("US approved 25 ms.", "us approved 250 ms.") is None
    assert resolve_learning_quote("Atlas is ready.", "Atlas is not ready.") is None
    assert resolve_learning_quote("US accepts.", "us accepts.") is None
