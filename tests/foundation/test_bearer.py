"""The common lexical parser preserves the host's exact ASCII bearer grammar."""

import pytest

from fyralis.foundation import parse_bearer_authorization


@pytest.mark.parametrize(
    ("header", "token"),
    [
        ("Bearer token", "token"),
        ("bEaReR  A_b-~+/9.==", "A_b-~+/9.=="),
        ("Bearer ", None),
        ("Bearer ==", None),
        ("Bearer\ttoken", None),
        (" Bearer token", None),
        ("Bearer token ", None),
        ("Bearer token\n", None),
        ("Basic token", None),
        ("Bearer töken", None),
        ("Bearer to\u212aen", None),
    ],
)
def test_bearer_grammar(header, token):
    assert parse_bearer_authorization(header) == token
