"""History text sharing preserves whole-text lexical decisions and receipt bytes."""

import pytest

from fyralis.semantic_loop import state_history as history


def _candidate(version, text):
    return history.StateHistoryCandidate(
        object_id="atlas",
        state_version=version,
        summary=text,
        effect_digest=f"{version:064x}",
    )


def _whole_text_reference(current, candidates):
    """Independent lexical oracle: tokenize each complete authorized State text."""
    ordered = tuple(sorted(candidates, key=lambda item: item.state_version))
    tokens = {item.state_version: history._tokens(item.summary) for item in ordered}
    current_tokens = history._tokens(current)
    return history._PreparedStateHistoryText(
        current_state=current,
        candidates=ordered,
        candidate_tokens=tokens,
        normalized_candidates={
            item.state_version: (
                None
                if tokens[item.state_version] and tokens[item.state_version] <= current_tokens
                else history._normalized(item.summary)
            )
            for item in ordered
        },
        current_tokens=current_tokens,
        common_terms=(
            frozenset.intersection(current_tokens, *tokens.values()) if ordered else frozenset()
        ),
        normalized_current=history._normalized(current),
        candidate_set_digest=history._digest([item.model_dump(mode="json") for item in ordered]),
    )


@pytest.mark.parametrize("boundary", ["\n", "\r\n", "\n\n", "\n \n", "\t\n"])
@pytest.mark.parametrize("edge", ["-", "'", ".", "", "é", "İ", "漢字", "e\u0301"])
def test_shared_history_tokens_and_receipts_match_whole_text_oracle(boundary, edge):
    common = "Atlas retains O'Brien's x.y and long-lived gateway constraints."
    current = boundary.join((common, f"left{edge}", "RIGHT", "Current approval remains open."))
    candidates = (
        _candidate(1, boundary.join((common, f"left{edge}", "RIGHT", "Prior approval pending."))),
        _candidate(2, current),
        _candidate(3, boundary.join((common, "İstanbul Straße 漢字 e\u0301", "Gateway approved."))),
    )
    reference = _whole_text_reference(current, candidates)
    prepared = history._prepare_state_history_text(current, candidates)
    assert prepared == reference
    arguments = dict(
        object_id="atlas",
        trigger="What approval changed for the gateway?",
        current_state=current,
        candidates=candidates,
    )
    actual = history._select_prepared_state_history(**arguments, prepared=prepared)
    expected = history._select_prepared_state_history(**arguments, prepared=reference)
    assert actual.model_dump_json() == expected.model_dump_json()
    assert actual.receipt_digest == expected.receipt_digest


def test_repeated_history_lines_are_tokenized_once_per_preparation(monkeypatch):
    shared = tuple(
        f"Atlas control {index} retains a reviewed gateway prerequisite." for index in range(30)
    )
    current = "\n".join((*shared, "Atlas current delivery awaits approval."))
    candidates = tuple(
        _candidate(
            version,
            "\n".join(
                (
                    *shared,
                    f"Atlas historical decision {version} remains scoped.",
                )
            ),
        )
        for version in range(1, 65)
    )
    reference = _whole_text_reference(current, candidates)
    tokenize = history._tokens
    calls = []

    def counted(value):
        calls.append(value)
        return tokenize(value)

    monkeypatch.setattr(history, "_tokens", counted)
    prepared = history._prepare_state_history_text(current, candidates)
    unique_lines = set(current.split("\n")) | {
        line for item in candidates for line in item.summary.split("\n")
    }
    assert prepared == reference
    assert len(calls) == len(unique_lines)
    assert set(calls) == unique_lines
    assert sum(map(len, calls)) == sum(map(len, unique_lines))
    assert sum(map(len, calls)) * 10 < len(current) + sum(len(item.summary) for item in candidates)


def test_same_version_text_change_invalidates_only_changed_candidate(monkeypatch):
    current = "Atlas controls remain active.\nDelivery awaits approval."
    candidates = (
        _candidate(1, "Atlas controls remain active.\nPrior ceramic approval required."),
        _candidate(2, "Atlas controls remain active.\nGateway delivery blocked."),
    )
    previous = history._prepare_state_history_text(current, candidates)
    changed = (
        candidates[0],
        candidates[1].model_copy(
            update={
                "summary": "Atlas controls remain active.\nGateway delivery approved.",
            }
        ),
    )
    reference = _whole_text_reference(current, changed)
    tokenize = history._tokens
    calls = []

    def counted(value):
        calls.append(value)
        return tokenize(value)

    monkeypatch.setattr(history, "_tokens", counted)
    actual = history._prepare_state_history_text(current, changed, previous)
    assert actual == reference
    assert actual.candidate_tokens[1] is previous.candidate_tokens[1]
    assert actual.current_tokens is previous.current_tokens
    assert set(calls) == set(changed[1].summary.split("\n"))
    assert actual.candidate_set_digest != previous.candidate_set_digest
    calls.clear()
    assert history._prepare_state_history_text(current, changed, actual) is actual
    assert calls == []
    # A changed current answer also re-evaluates duplicate/normalization status.
    updated_current = "Atlas controls remain active.\nPrior ceramic approval required."
    assert history._prepare_state_history_text(updated_current, changed, actual) == (
        _whole_text_reference(updated_current, changed)
    )
