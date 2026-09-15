import pytest

from fyralis.semantic_loop.learning_assessment import resolve_learning_quote


@pytest.mark.parametrize("separator", [";", ",", ":"])
def test_sentence_display_resolves_to_exact_clause_words(separator):
    source = "The accepted run measured 228 ms" + separator + " JF-9 remains outside the gate."
    assert (
        resolve_learning_quote("The accepted run measured 228 ms.", source)
        == "The accepted run measured 228 ms"
    )
    assert (
        resolve_learning_quote("the accepted run measured 228 ms.", source)
        == "The accepted run measured 228 ms"
    )
    assert resolve_learning_quote("The accepted run measured 229 ms.", source) is None
    assert resolve_learning_quote("The accepted run measured 228 ms and passed.", source) is None
    assert resolve_learning_quote(".", source.rstrip(".")) is None


def test_no_arbitrary_truncation_or_fragment_rewrite():
    assert resolve_learning_quote("The run.", "The runner passed;") is None
    assert resolve_learning_quote("The run passed.", "The run passed and then failed") is None
