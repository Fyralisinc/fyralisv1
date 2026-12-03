"""Normalize source-summary State through existing native publication and product reading."""

from fyralis.providers.native_joint_policy import SEMANTIC_POLICY
from fyralis.semantic_loop import RunMode
from fyralis.semantic_loop.object_states import object_local_state_scope_allows
from fyralis.semantic_loop.prompts import trusted_instructions
from tests.product import test_state_reconciliation_loop as lifecycle


def test_normalization_is_required_for_existing_source_containers_in_all_authors():
    for prompt in (
        SEMANTIC_POLICY,
        *(
            trusted_instructions(mode, state_only=state_only)
            for mode in (RunMode.ASSIMILATE, RunMode.RECONCILE)
            for state_only in (False, True)
        ),
    ):
        assert "NORMALIZE EXISTING AND NEW STATE" in prompt
        assert (
            "Choose the resulting company questions before mapping old entry identities" in prompt
        )
        assert "A still-true source-summary container can be superseded" in prompt
        assert "across the resulting answers" in prompt
        assert "normalization does not grant write authority" in prompt
    assert object_local_state_scope_allows("visible_support_only", "support")
    assert not any(
        object_local_state_scope_allows("visible_support_only", operation)
        for operation in ("add", "revise", "close")
    )


def test_long_unchanged_source_summary_normalizes_without_losing_history_or_conditions(
    monkeypatch,
    connection_factory,
    postgres_database_url,
    tenant,
    instant,
):
    question = "What did the monthly operating reviews report?"
    chronology = " ".join(
        f"At review {number}, the participants reported: "
        + lifecycle.ROLLOUT_ANSWER
        + " "
        + lifecycle.RECOVERY_ANSWER
        for number in range(1, 14)
    )
    assert len(chronology.split()) > 350
    initial = {
        lifecycle.FORMAT: lifecycle.OLD_FORMAT,
        question: chronology,
        lifecycle.HISTORY: lifecycle.HISTORY_ANSWER,
    }
    monkeypatch.setattr(lifecycle, "COMPOSITE", question)
    monkeypatch.setattr(lifecycle, "INITIAL", initial)
    # The composite's facts are unchanged. Only their representation is superseded;
    # the separate format revision and genuinely historical drill retain the old witness.
    lifecycle.test_revise_split_close_preserve_history_and_feed_current_product_after_correction(
        connection_factory,
        postgres_database_url,
        tenant,
        instant,
    )
    rows = lifecycle.state_versions(connection_factory)
    original = next(row for row in rows if row["statement"] == chronology)
    closure = next(row for row in rows if row["operation"] == "close")
    assert closure["predecessor_version_id"] == original["entry_version_id"]
    assert closure["dimension"] == question
    focused = [row for row in rows if row["dimension"] in (lifecycle.ROLLOUT, lifecycle.RECOVERY)]
    assert {row["statement"] for row in focused} == {
        lifecycle.ROLLOUT_ANSWER,
        lifecycle.RECOVERY_ANSWER,
    }
    assert sum(len(row["statement"].split()) for row in focused) < 50
