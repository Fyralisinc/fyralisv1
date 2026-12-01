import re
from datetime import UTC, datetime
from random import Random

import pytest

from fyralis.foundation import EvidenceId, ObjectId
from fyralis.retrieval.fusion import rank_fusion_score
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateEntryHandle,
    ObjectLocalStateEntryRecord,
)
from fyralis.semantic_loop.state_entry_routing import (
    AuthorizedStateEntryCandidate,
    StateEntryRoutingObjectMetadata,
    StateEntryRoutingSignal,
    _pack_scored_state_entries,
    _score_active_state_entries,
    route_active_state_entries,
)


def _candidate(
    suffix: str,
    *,
    owner: str = "project",
    grounded: tuple[str, ...] = (),
    dimension: str = "approval",
    statement: str = "Approval is pending.",
) -> AuthorizedStateEntryCandidate:
    return AuthorizedStateEntryCandidate(
        object_id=ObjectId(owner),
        entry=ObjectLocalStateEntryRecord(
            handle=ObjectLocalStateEntryHandle(token=suffix),
            entry_id=suffix,
            entry_version=1,
            entry_version_id=f"{suffix}-v1",
            dimension=dimension,
            statement=statement,
            basis_evidence_ids=(EvidenceId(f"evidence-{suffix}"),),
            grounded_object_ids=tuple(ObjectId(item) for item in sorted({owner, *grounded})),
            entry_version_digest="0" * 64,
            created_at=datetime(2026, 9, 1, tzinfo=UTC),
        ),
    )


def _signal(
    identity: str = "one", text: str = "Approval granted.", owner: str = "project"
) -> StateEntryRoutingSignal:
    return StateEntryRoutingSignal(signal_id=identity, text=text, object_ids=(ObjectId(owner),))


def test_agreement_outranks_object_only_without_a_loser_catalog() -> None:
    weak = _candidate("a-weak", dimension="office location", statement="Office is in Toronto.")
    strong = _candidate("z-strong")
    result = route_active_state_entries(
        (weak, strong), signals=(_signal(),), max_entries=1, max_characters=12_000
    )
    assert result.detailed_entry_version_ids == ("z-strong-v1",)
    assert result.omitted_entry_version_ids == ("a-weak-v1",)
    decision = result.decisions[1]
    assert {item.pathway for item in decision.matches} == {"object", "lexical"}
    assert decision.score == rank_fusion_score((1, 1))


def test_source_support_routes_prior_account_without_treating_it_as_a_correction() -> None:
    unrelated = _candidate("a-unrelated", statement="Approval remains pending.")
    related = _candidate("z-related", dimension="Wallet incident", statement="Restoration unknown.")
    result = route_active_state_entries(
        (unrelated, related),
        signals=(
            StateEntryRoutingSignal(
                signal_id="short-reply",
                text="Done.",
                evidence_ids=related.entry.basis_evidence_ids,
            ),
        ),
        max_entries=1,
        max_characters=8000,
    )
    assert result.detailed_entry_version_ids == (related.entry.entry_version_id,)
    assert result.decisions[1].reason == "ranked_match"
    assert {match.pathway for match in result.decisions[1].matches} == {"provenance"}
    bounded = route_active_state_entries(
        (related,),
        signals=(
            StateEntryRoutingSignal(
                signal_id="short-reply",
                text="Done.",
                evidence_ids=related.entry.basis_evidence_ids,
            ),
        ),
        max_entries=0,
        max_characters=0,
    )
    assert bounded.detailed_entry_version_ids == ()
    assert not bounded.required_over_budget


def test_explicit_owner_scopes_keep_broad_answers_from_starving_other_subjects():
    broad = tuple(
        _candidate(
            f"a-company-{n}",
            owner="company",
            dimension="Fullnode recovery",
            statement=(
                "The fullnode remains down; incident recovery is unknown. " * (60 if n < 2 else 5)
            ),
        )
        for n in range(4)
    )
    narrow = _candidate(
        "z-testnet",
        owner="testnet",
        dimension="Alerting",
        statement="Contact the engineering channel.",
    )
    signals = (
        StateEntryRoutingSignal(
            signal_id="company",
            text="fullnode incident recovery unknown",
            object_ids=(ObjectId("company"),),
        ),
        StateEntryRoutingSignal(
            signal_id="testnet",
            text="fullnode incident recovery unknown",
            object_ids=(ObjectId("testnet"),),
        ),
    )
    scopes = {signal.signal_id: signal.object_ids[0] for signal in signals}
    chosen = route_active_state_entries(
        (*broad, narrow),
        signals=signals,
        requested_owner_scopes=scopes,
        max_entries=32,
        max_characters=8000,
    )
    assert narrow.entry.entry_version_id in chosen.detailed_entry_version_ids
    assert any(entry.entry.entry_version_id in chosen.detailed_entry_version_ids for entry in broad)
    assert chosen.selected_text_characters <= 8000
    assert not chosen.required_over_budget
    # A second source for the company does not buy it another share of the read budget.
    duplicate = signals[0].model_copy(update={"signal_id": "company-second-source"})
    repeated = route_active_state_entries(
        (*broad, narrow),
        signals=(*signals, duplicate),
        requested_owner_scopes={**scopes, duplicate.signal_id: ObjectId("company")},
        max_entries=32,
        max_characters=8000,
    )
    assert repeated.detailed_entry_version_ids == chosen.detailed_entry_version_ids


def test_factored_names_preserve_overlaps_boundaries_and_unicode_case():
    from fyralis.semantic_loop.state_entry_routing import _name_pattern

    names = sorted(
        {
            "ALPEN",
            "alpen bridge",
            "Alpen Bridge Test",
            "A longer unrelated name",
            "I",
            "\u0130",
            "\u0131",
            "\u017f",
            "Sodor",
            "\u212a",
            "k-name",
            "\u03a3",
            "\u03c2",
            "\u1e9e",
            "ß-name",
            "c++",
            "C++ bridge",
            "(Bridge)",
        },
        key=lambda name: (-len(name), name),
    )
    original = re.compile(
        r"(?<!\w)(?:" + "|".join(re.escape(name) for name in names) + r")(?!\w)", re.I
    )
    factored = _name_pattern(names)
    assert factored is not None and _name_pattern(()) is None
    for text in (
        "ALPEN bridge test and alpen bridge need acceptance; XALPEN stays.",
        "I \u0130 \u0131 i \u017f s SODOR \u212a k-name K-NAME "
        "\u03a3 \u03c3 \u03c2 \u1e9e ß-name \u1e9e-NAME",
        "c++ bridge and C++; (Bridge), X(Bridge)X; A longer unrelated name",
    ):
        assert factored.sub(" ", text) == original.sub(" ", text)


def test_identity_is_not_a_lexical_or_relationship_second_vote() -> None:
    entry = _candidate("one", dimension="Cedar", statement="Project Cedar.")
    result = route_active_state_entries(
        (entry,),
        signals=(_signal(text="Project Cedar, Cedar."),),
        object_metadata=(
            StateEntryRoutingObjectMetadata(
                object_id=ObjectId("project"), name="Project Cedar", aliases=("Cedar",)
            ),
        ),
        max_entries=24,
        max_characters=12_000,
    )
    assert [match.pathway for match in result.decisions[0].matches] == ["object"]


def test_dimension_and_answer_are_one_lexical_family() -> None:
    result = route_active_state_entries(
        (_candidate("one", owner="other"),),
        signals=(_signal(),),
        max_entries=24,
        max_characters=12_000,
    )
    assert len(result.decisions[0].matches) == 1
    assert result.decisions[0].matches[0].pathway == "lexical"
    assert result.detailed_entry_version_ids == ("one-v1",)


def test_pathway_agreement_cannot_be_borrowed_from_another_signal() -> None:
    entry = _candidate("one")
    result = route_active_state_entries(
        (entry,),
        signals=(
            _signal("one", "Inventory updated."),
            _signal("two", "Approval granted.", "other"),
        ),
        max_entries=24,
        max_characters=12_000,
    )
    assert [(item.signal_id, item.pathway) for item in result.decisions[0].matches] == [
        ("one", "object"),
        ("two", "lexical"),
    ]
    assert result.decisions[0].score == rank_fusion_score((1,))


def test_cross_owner_relationship_is_a_separate_recall_path() -> None:
    related = _candidate("related", owner="council", grounded=("project",))
    result = route_active_state_entries(
        (related,),
        signals=(_signal(text="Launch completed."),),
        max_entries=24,
        max_characters=12_000,
    )
    assert result.detailed_entry_version_ids == ("related-v1",)
    assert [match.pathway for match in result.decisions[0].matches] == ["relationship"]


def test_exact_correction_is_protected_even_without_text_or_object_overlap() -> None:
    entry = _candidate("old", owner="other")
    signal = _signal(text="The previous report was withdrawn.").model_copy(
        update={"corrected_evidence_ids": entry.entry.full_support_evidence_ids}
    )
    result = route_active_state_entries(
        (entry,),
        signals=(signal,),
        max_entries=0,
        max_characters=0,
    )
    assert result.detailed_entry_version_ids == ("old-v1",)
    assert result.required_over_budget
    assert result.decisions[0].reason == "hard_required"
    assert [item.pathway for item in result.decisions[0].matches] == ["correction"]


def test_governing_required_input_survives_nominal_budget() -> None:
    entry = _candidate("required")
    result = route_active_state_entries(
        (entry,),
        signals=(),
        hard_required_entries=(entry.entry.handle,),
        max_entries=0,
        max_characters=0,
    )
    assert result.detailed_entry_version_ids == ("required-v1",)
    assert result.required_over_budget


def test_round_robin_serves_each_signal_before_one_takes_more_slots() -> None:
    candidates = (_candidate("a"), _candidate("b"), _candidate("z", owner="other"))
    signals = (_signal("one", "Changed."), _signal("two", "Changed.", "other"))
    result = route_active_state_entries(
        candidates,
        signals=signals,
        max_entries=2,
        max_characters=12_000,
    )
    assert result.detailed_entry_version_ids == ("a-v1", "z-v1")
    assert result == route_active_state_entries(
        tuple(reversed(candidates)),
        signals=tuple(reversed(signals)),
        max_entries=2,
        max_characters=12_000,
    )


def test_shared_entry_is_sent_once_and_retains_both_match_receipts() -> None:
    result = route_active_state_entries(
        (_candidate("shared"),),
        signals=(_signal("a"), _signal("b")),
        max_entries=24,
        max_characters=12_000,
    )
    assert result.detailed_entry_version_ids == ("shared-v1",)
    assert {match.signal_id for match in result.decisions[0].matches} == {"a", "b"}


def test_no_match_does_not_fill_spare_capacity() -> None:
    result = route_active_state_entries(
        (_candidate("none", owner="other"),),
        signals=(_signal(text="Inventory updated."),),
        max_entries=24,
        max_characters=12_000,
    )
    assert result.detailed_entry_version_ids == ()
    assert result.decisions[0].reason == "no_match"


def test_text_budget_never_truncates_an_entry_and_can_skip_an_oversized_candidate() -> None:
    large = _candidate("a-large", statement="Approval " * 100)
    small = _candidate("b-small")
    limit = len(small.entry.dimension or "") + len(small.entry.statement)
    result = route_active_state_entries(
        (large, small),
        signals=(_signal(),),
        max_entries=24,
        max_characters=limit,
    )
    assert result.detailed_entry_version_ids == ("b-small-v1",)
    assert result.selected_text_characters == limit
    assert result.decisions[0].reason == "budget"


def test_missing_required_and_duplicate_candidates_are_rejected() -> None:
    candidate = _candidate("one")
    with pytest.raises(ValueError, match="absent"):
        route_active_state_entries(
            (candidate,),
            signals=(),
            hard_required_entries=(ObjectLocalStateEntryHandle(token="missing"),),
            max_entries=24,
            max_characters=12_000,
        )
    with pytest.raises(ValueError, match="unique"):
        route_active_state_entries(
            (candidate, candidate),
            signals=(),
            max_entries=24,
            max_characters=12_000,
        )


def test_semantic_agreement_is_scoped_to_its_original_signal():
    entry = _candidate("one", dimension="deadline", statement="Delivery due soon.")
    signals = (_signal("one", "Inventory updated."), _signal("two", "Approval granted.", "other"))
    result = route_active_state_entries(
        (entry,),
        signals=signals,
        semantic_entries_by_signal={"two": ("one-v1",)},
        max_entries=24,
        max_characters=12000,
    )
    assert [(m.signal_id, m.pathway) for m in result.decisions[0].matches] == [
        ("one", "object"),
        ("two", "semantic"),
    ]
    assert result.decisions[0].score == rank_fusion_score((1,))
    same_need = route_active_state_entries(
        (entry,),
        signals=signals,
        semantic_entries_by_signal={"one": ("one-v1",)},
        max_entries=24,
        max_characters=12000,
    )
    assert same_need.decisions[0].score == rank_fusion_score((1, 1))


def test_scores_pack_complete_receipts_without_repeating_token_or_pathway_work(monkeypatch):
    import fyralis.semantic_loop.state_entry_routing as routing

    weak = _candidate("a-weak", dimension="office location", statement="Office is in Toronto.")
    strong = _candidate("z-strong")
    other = _candidate("other", owner="other", dimension="capacity", statement="Storage is ready.")
    candidates = (weak, strong, other)
    signals = (_signal("one"), _signal("two", "Storage is ready.", "other"))
    expected = route_active_state_entries(
        candidates,
        signals=signals,
        max_entries=1,
        max_characters=12000,
    )
    retained = route_active_state_entries(
        candidates,
        signals=signals,
        hard_required_entries=(weak.entry.handle,),
        max_entries=2,
        max_characters=12000,
    )
    work = {"tokens": 0, "fusion": 0}
    tokens, fusion = routing._tokens, routing.rank_fusion_score

    def count_tokens(*args):
        work["tokens"] += 1
        return tokens(*args)

    def count_fusion(*args, **kwargs):
        work["fusion"] += 1
        return fusion(*args, **kwargs)

    monkeypatch.setattr(routing, "_tokens", count_tokens)
    monkeypatch.setattr(routing, "rank_fusion_score", count_fusion)
    scored = _score_active_state_entries(candidates, signals=signals)
    assert work == {"tokens": 2 * len(candidates) + len(signals), "fusion": 3}
    assert (
        _pack_scored_state_entries(
            scored,
            max_entries=1,
            max_characters=12000,
        )
        == expected
    )
    assert expected.detailed_entry_version_ids == (strong.entry.entry_version_id,)
    assert (
        _pack_scored_state_entries(
            scored,
            hard_required_entries=(weak.entry.handle,),
            max_entries=2,
            max_characters=12000,
        )
        == retained
    )
    assert retained.detailed_entry_version_ids == (
        weak.entry.entry_version_id,
        strong.entry.entry_version_id,
    )
    # Repacking another budget changes allocation, never tokenization or pathway receipts.
    empty = _pack_scored_state_entries(scored, max_entries=0, max_characters=0)
    assert empty.detailed_entry_version_ids == ()
    assert empty.decisions[0].matches == expected.decisions[0].matches
    assert work == {"tokens": 8, "fusion": 3}


def test_prepared_corrections_remain_required_and_bad_pack_can_be_corrected(monkeypatch):
    import fyralis.semantic_loop.state_entry_routing as routing

    entry = _candidate("old", owner="other")
    signal = _signal(text="The previous report was withdrawn.").model_copy(
        update={"corrected_evidence_ids": entry.entry.full_support_evidence_ids}
    )
    scored = _score_active_state_entries((entry,), signals=(signal,))

    def no_rescoring(*args, **kwargs):
        raise AssertionError("packing must not recompute relevance")

    monkeypatch.setattr(routing, "_tokens", no_rescoring)
    monkeypatch.setattr(routing, "rank_fusion_score", no_rescoring)
    with pytest.raises(ValueError, match="absent"):
        _pack_scored_state_entries(
            scored,
            hard_required_entries=(ObjectLocalStateEntryHandle(token="missing"),),
            max_entries=1,
            max_characters=100,
        )
    with pytest.raises(ValueError, match="non-negative"):
        _pack_scored_state_entries(scored, max_entries=-1, max_characters=100)
    fixed = _pack_scored_state_entries(scored, max_entries=0, max_characters=0)
    assert fixed.detailed_entry_version_ids == (entry.entry.entry_version_id,)
    assert fixed.required_over_budget
    assert fixed.decisions[0].reason == "hard_required"
    assert [match.pathway for match in fixed.decisions[0].matches] == ["correction"]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"signals": (_signal("same"), _signal("same"))}, "unique identities"),
        (
            {
                "object_metadata": (
                    StateEntryRoutingObjectMetadata(object_id=ObjectId("project"), name="Project"),
                    StateEntryRoutingObjectMetadata(
                        object_id=ObjectId("project"), name="Duplicate"
                    ),
                )
            },
            "unique identities",
        ),
        ({"requested_owner_scopes": {"missing": ObjectId("project")}}, "exactly"),
        ({"semantic_entries_by_signal": {"missing": ("one-v1",)}}, "unknown signal"),
        ({"semantic_entries_by_signal": {"one": ("unissued-v1",)}}, "unauthorized State"),
    ],
)
def test_score_scope_failure_can_be_corrected_without_dropping_valid_candidates(changes, message):
    candidate = _candidate("one")
    with pytest.raises(ValueError, match=message):
        _score_active_state_entries((candidate,), **{"signals": (_signal(),), **changes})
    corrected = _score_active_state_entries((candidate,), signals=(_signal(),))
    assert _pack_scored_state_entries(
        corrected,
        max_entries=1,
        max_characters=12000,
    ).detailed_entry_version_ids == (candidate.entry.entry_version_id,)


def test_repeated_semantic_references_keep_their_first_original_rank():
    candidates = (_candidate("a", owner="other"), _candidate("b", owner="other"))
    scored = _score_active_state_entries(
        candidates,
        signals=(StateEntryRoutingSignal(signal_id="semantic", text=""),),
        semantic_entries_by_signal={"semantic": ("a-v1", "b-v1", "a-v1")},
    )
    result = _pack_scored_state_entries(scored, max_entries=2, max_characters=12000)
    assert result.detailed_entry_version_ids == ("a-v1", "b-v1")
    assert result.decisions[0].score > result.decisions[1].score
    assert [match.rank for match in result.decisions[0].matches] == [1]


def test_ordinary_retention_is_a_selected_set_fixed_point():
    # The caller renders selected entries in canonical owner order. Required IDs
    # sort before ranked IDs, so packing order/reason need not be a fixed point.
    rng = Random(20261028)
    for case in range(128):
        candidates = tuple(
            _candidate(
                f"{case}-{index}",
                owner=f"owner-{index % 3}",
                dimension=rng.choice(("deadline", "control", "storage")),
                statement=" ".join(
                    rng.choices(
                        ("approval", "unknown", "pending", "launch", "delivery"),
                        k=rng.randint(1, 25),
                    )
                ),
            )
            for index in range(rng.randint(1, 8))
        )
        signals = tuple(
            _signal(
                str(index),
                " ".join(rng.choices(("approval", "delivery", "launch"), k=3)),
                f"owner-{index % 3}",
            )
            for index in range(rng.randint(0, 3))
        )
        hard = tuple(item.entry.handle for item in candidates if rng.randrange(5) == 0)
        count, characters = rng.randint(0, 6), rng.randint(0, 250)
        scored = _score_active_state_entries(candidates, signals=signals)
        baseline = _pack_scored_state_entries(
            scored,
            hard_required_entries=hard,
            max_entries=count,
            max_characters=characters,
        )

        retained = {item.entry.entry_version_id for item in candidates if rng.randrange(2)}
        packed = []
        for _ in range(2):
            displaced = retained - set(baseline.detailed_entry_version_ids)
            handles = tuple(
                item.entry.handle for item in candidates if item.entry.entry_version_id in retained
            )
            result = _pack_scored_state_entries(
                scored,
                hard_required_entries=(*hard, *handles),
                max_entries=count + len(displaced),
                max_characters=characters + sum(scored.costs[version] for version in displaced),
            )
            packed.append(result)
            retained.update(result.detailed_entry_version_ids)
        first, second = packed
        assert set(first.detailed_entry_version_ids) == set(second.detailed_entry_version_ids)
        assert first.selected_text_characters == second.selected_text_characters


def test_sparse_matching_visits_only_the_union_of_existing_pathways(monkeypatch):
    import fyralis.semantic_loop.state_entry_routing as routing

    candidates = tuple(
        _candidate(
            f"entry-{n}",
            owner=f"owner-{n}",
            dimension="capacity",
            statement="Copper delivery" if n == 127 else "Unrelated baseline",
        )
        for n in range(256)
    )
    signal = StateEntryRoutingSignal(signal_id="sparse", text="Copper", object_ids=())
    original = routing._matching_state_entries
    visited = []

    def matches(*args):
        found = original(*args)
        visited.append(len(found))
        return found

    monkeypatch.setattr(routing, "_matching_state_entries", matches)
    result = route_active_state_entries(
        candidates,
        signals=(signal,),
        max_entries=2,
        max_characters=1000,
    )
    assert result.detailed_entry_version_ids == ("entry-127-v1",)
    assert visited == [1]
    assert len(result.decisions) == 256  # Omission accounting remains complete.
    assert len(result.omitted_entry_version_ids) == 255


def test_incremental_scores_tokenize_only_new_signals_and_preserve_corrections(monkeypatch):
    import fyralis.semantic_loop.state_entry_routing as routing

    old, other = _candidate("old"), _candidate("other", owner="other", statement="Storage ready")
    correction = StateEntryRoutingSignal(
        signal_id="correction",
        text="Withdrawn",
        corrected_evidence_ids=old.entry.basis_evidence_ids,
    )
    prepared = _score_active_state_entries((old, other), signals=(correction,))
    calls = []
    tokens = routing._tokens

    def count(text, pattern):
        calls.append(text)
        return tokens(text, pattern)

    monkeypatch.setattr(routing, "_tokens", count)
    added = StateEntryRoutingSignal(signal_id="new", text="Storage ready")
    extended = _score_active_state_entries(
        (old, other),
        signals=(correction, added),
        previous=prepared,
    )
    assert calls == ["Storage ready"]
    assert extended.index is prepared.index
    assert extended.signals["correction"] is prepared.signals["correction"]
    actual = _pack_scored_state_entries(extended, max_entries=0, max_characters=0)
    assert actual.detailed_entry_version_ids == (old.entry.entry_version_id,)
    assert actual.required_over_budget
    assert actual == _pack_scored_state_entries(
        _score_active_state_entries((old, other), signals=(correction, added)),
        max_entries=0,
        max_characters=0,
    )
    with pytest.raises(ValueError, match="unique identities"):
        _score_active_state_entries((old, other), signals=(added, added), previous=extended)
    corrected = _score_active_state_entries(
        (old, other),
        signals=(correction, added),
        previous=extended,
    )
    assert _pack_scored_state_entries(corrected, max_entries=0, max_characters=0) == actual


def test_changed_names_support_and_scope_invalidate_only_compatible_score_reuse():
    entry = _candidate("one", owner="owner", statement="Copper delivery")
    signal = StateEntryRoutingSignal(signal_id="one", text="Copper")
    previous = _score_active_state_entries((entry,), signals=(signal,))
    assert previous.matches[entry.entry.entry_version_id]
    renamed = _score_active_state_entries(
        (entry,),
        signals=(signal,),
        previous=previous,
        object_metadata=(
            StateEntryRoutingObjectMetadata(
                object_id=ObjectId("owner"),
                name="Copper",
            ),
        ),
    )
    # A visible name does not alter a fact without a structural identity path.
    assert renamed.index is previous.index
    assert (
        renamed.matches[entry.entry.entry_version_id]
        == previous.matches[entry.entry.entry_version_id]
    )
    bound = _score_active_state_entries(
        (entry,),
        signals=(signal.model_copy(update={"object_ids": (ObjectId("owner"),)}),),
        previous=renamed,
        object_metadata=(
            StateEntryRoutingObjectMetadata(
                object_id=ObjectId("owner"),
                name="Copper",
            ),
        ),
    )
    assert {match.pathway for match in bound.matches[entry.entry.entry_version_id]} == {"object"}
    withdrawn = entry.model_copy(
        update={
            "entry": entry.entry.model_copy(
                update={
                    "basis_evidence_ids": (EvidenceId("replacement"),),
                }
            )
        }
    )
    support_signal = signal.model_copy(
        update={
            "text": "",
            "evidence_ids": entry.entry.basis_evidence_ids,
        }
    )
    before = _score_active_state_entries((entry,), signals=(support_signal,))
    after = _score_active_state_entries((withdrawn,), signals=(support_signal,), previous=before)
    assert after.index is not before.index and not after.matches[entry.entry.entry_version_id]
    scoped = _score_active_state_entries(
        (entry,),
        signals=(signal,),
        previous=previous,
        requested_owner_scopes={"one": ObjectId("different")},
    )
    assert scoped.index is previous.index and not scoped.matches[entry.entry.entry_version_id]


def test_new_candidates_extend_token_index_without_mutating_prior_checkpoint(monkeypatch):
    import fyralis.semantic_loop.state_entry_routing as routing

    first = _candidate("one", owner="owner", statement="Copper delivery")
    signal = StateEntryRoutingSignal(signal_id="one", text="Copper")
    previous = _score_active_state_entries((first,), signals=(signal,))
    old_words = {word: set(versions) for word, versions in previous.index.words.items()}
    added = _candidate("two", owner="other", statement="Copper capacity ready")
    tokens = routing._tokens
    texts = []

    def count(text, pattern):
        texts.append(text)
        return tokens(text, pattern)

    monkeypatch.setattr(routing, "_tokens", count)
    extended = _score_active_state_entries((first, added), signals=(signal,), previous=previous)
    assert texts == [added.entry.dimension, added.entry.statement, signal.text]
    assert previous.index.words == old_words
    assert previous.index.tokens.keys() == {first.entry.entry_version_id}
    assert (
        extended.index.tokens[first.entry.entry_version_id]
        is previous.index.tokens[first.entry.entry_version_id]
    )
    assert _pack_scored_state_entries(extended, max_entries=2, max_characters=1000) == (
        route_active_state_entries(
            (first, added), signals=(signal,), max_entries=2, max_characters=1000
        )
    )
    removed = _score_active_state_entries((added,), signals=(signal,), previous=extended)
    assert set(removed.index.tokens) == {added.entry.entry_version_id}
    assert _pack_scored_state_entries(removed, max_entries=2, max_characters=1000) == (
        route_active_state_entries((added,), signals=(signal,), max_entries=2, max_characters=1000)
    )


@pytest.mark.parametrize("max_entries,max_characters", [(0, 0), (1, 10), (3, 1000)])
def test_selection_only_pack_keeps_policy_without_constructing_unused_decisions(
    monkeypatch,
    max_entries,
    max_characters,
):
    import fyralis.semantic_loop.state_entry_routing as routing

    candidates = tuple(_candidate(str(i)) for i in range(20))
    scores = _score_active_state_entries(candidates, signals=(_signal(),))
    required = (candidates[-1].entry.handle,)
    full = _pack_scored_state_entries(
        scores,
        hard_required_entries=required,
        max_entries=max_entries,
        max_characters=max_characters,
    )

    def forbidden(*args, **kwargs):
        raise AssertionError("selection-only runtime must not materialize per-entry decisions")

    monkeypatch.setattr(routing, "StateEntryRoutingDecision", forbidden)
    selected = _pack_scored_state_entries(
        scores,
        hard_required_entries=required,
        max_entries=max_entries,
        max_characters=max_characters,
        trace=False,
    )
    assert selected.detailed_entry_version_ids == full.detailed_entry_version_ids
    assert selected.selected_text_characters == full.selected_text_characters
    assert selected.required_over_budget == full.required_over_budget
    assert selected.decisions == selected.omitted_entry_version_ids == ()


def test_compact_scores_preserve_complete_selection_policy_without_match_receipts(monkeypatch):
    import fyralis.semantic_loop.state_entry_routing as routing

    candidates = tuple(
        _candidate(
            str(i),
            owner="left" if i % 2 else "right",
            statement="Copper capacity pending" if i % 3 else "Office lease",
        )
        for i in range(24)
    )
    signals = (
        StateEntryRoutingSignal(signal_id="left", text="Copper", object_ids=(ObjectId("left"),)),
        StateEntryRoutingSignal(
            signal_id="right",
            text="capacity",
            object_ids=(ObjectId("right"),),
            corrected_evidence_ids=candidates[0].entry.basis_evidence_ids,
        ),
    )
    for scopes in ({}, {"left": ObjectId("left"), "right": ObjectId("right")}):
        full = _score_active_state_entries(
            candidates,
            signals=signals,
            requested_owner_scopes=scopes,
        )
        with monkeypatch.context() as patch:
            patch.setattr(
                routing,
                "StateEntryRoutingMatch",
                lambda **kwargs: (_ for _ in ()).throw(
                    AssertionError("runtime must not build unused per-path receipt DTOs"),
                ),
            )
            compact = _score_active_state_entries(
                candidates,
                signals=signals,
                requested_owner_scopes=scopes,
                trace=False,
            )
        assert compact.matches == {}
        for count in (0, 1, 8, 24):
            for characters in (0, 30, 3000):
                actual = _pack_scored_state_entries(
                    compact,
                    max_entries=count,
                    max_characters=characters,
                    trace=False,
                )
                expected = _pack_scored_state_entries(
                    full,
                    max_entries=count,
                    max_characters=characters,
                )
                assert actual.detailed_entry_version_ids == expected.detailed_entry_version_ids
                assert actual.selected_text_characters == expected.selected_text_characters
                assert actual.required_over_budget == expected.required_over_budget
        with pytest.raises(ValueError, match="diagnostic scoring"):
            _pack_scored_state_entries(compact, max_entries=1, max_characters=100)
        expanded = _score_active_state_entries(
            candidates, signals=signals, requested_owner_scopes=scopes, previous=compact
        )
        assert expanded.matches == full.matches
