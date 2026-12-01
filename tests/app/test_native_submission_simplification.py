"""Direct native proposals retain canonical admission, exact anchors and replay."""

import json

import jsonschema
import pytest

from fyralis.app.shared_identity_batch import (
    SharedIdentityBatchRunner,
    _raw_support_quote,
    _wire_span,
)
from fyralis.objects import IdentityValidationError
from fyralis.providers import CodexCliConfig
from fyralis.semantic_loop import RunCapability, reconciliation_request
from tests.providers.state_review_fixture import ScriptedReviewProvider
from tests.support.app_shared_identity_batch import CONFIG, counts, staged
from tests.support.providers_shared_identity_core import final


def test_unique_quote_selects_the_intended_repeated_pronoun_without_counting():
    source = "William: That is our status. Aaron: We will audit our other repositories."
    start, end = _wire_span(source, "our", "audit our other repositories", None)
    assert source[start:end] == "our"
    assert start == source.rfind("our")
    assert _wire_span(source, "our", None, 1)[0] == source.index("our")
    with pytest.raises(IdentityValidationError, match="exactly once"):
        _wire_span(source, "our", "our", None)
    with pytest.raises(IdentityValidationError, match="whole-token"):
        _wire_span("Morphos", "Morpho", "Morphos", None)
    with pytest.raises(IdentityValidationError, match="whole-token"):
        _wire_span(source, "our", None, None)


def test_unique_identity_quote_tolerates_punctuation_only_with_raw_support():
    source = (
        "Simanta Gautam: We are on the agreement, like for example, just circle "
        "like when we go live on mainnet, I think we owe them part of the cost."
    )
    quote = "for example just circle like when we go live on mainnet"
    start, end = _wire_span(source, "circle", quote, None)
    assert source[start:end] == "circle"
    assert _raw_support_quote(source, quote, start, end) == (
        "for example, just circle like when we go live on mainnet"
    )
    with pytest.raises(IdentityValidationError, match="exactly once"):
        _wire_span(source + " " + source, "circle", quote, None)
    with pytest.raises(IdentityValidationError, match="exactly once"):
        _wire_span(source, "circle", quote.replace("mainnet", "testnet"), None)
    with pytest.raises(IdentityValidationError, match="exactly once"):
        _wire_span(source, "circle", quote, 1)


def test_markdown_heading_quote_does_not_count_nested_marker_as_duplicate():
    source = "# Introduction to Alpen\n## Introduction to Alpen\n"
    assert _wire_span(source, "Introduction to Alpen", "# Introduction to Alpen", None) == (
        2,
        23,
    )
    # Explicit occurrence keeps the existing raw-source indexing convention.
    assert _wire_span(source, "Introduction to Alpen", "# Introduction to Alpen", 2) == (
        27,
        48,
    )
    with pytest.raises(IdentityValidationError, match="exactly once"):
        _wire_span("# Alpen\n# Alpen", "Alpen", "# Alpen", None)


def test_one_jira_smart_link_has_one_implicit_mention():
    url = "https://alpenlabs.atlassian.net/browse/STR-1449"
    quote = f"here [{url}|{url}|smart-link]  : )"
    start, end = _wire_span(quote, "STR-1449", quote, None)
    assert quote[start:end] == "STR-1449"
    assert start == quote.index("STR-1449")
    assert _wire_span(quote, "STR-1449", None, None) == (start, end)
    with pytest.raises(IdentityValidationError, match="whole-token"):
        _wire_span("STR-1449 and STR-1449", "STR-1449", "STR-1449 and STR-1449", None)
    different = f"[{url}|https://other.example/STR-1449|smart-link]"
    with pytest.raises(IdentityValidationError, match="whole-token"):
        _wire_span(different, "STR-1449", different, None)


def test_explicit_occurrence_disambiguates_repeated_jira_quote():
    quote = "https://alpenlabs.atlassian.net/browse/STR-4219"
    source = f"Blocked by [{quote}|{quote}|smart-link]."
    first = _wire_span(source, "STR-4219", quote, 1)
    second = _wire_span(source, "STR-4219", quote, 2)
    assert first[0] == source.index("STR-4219")
    assert second[0] == source.rindex("STR-4219")
    assert _wire_span(source, "STR-4219", quote, None) == first
    with pytest.raises(IdentityValidationError, match="exactly once"):
        _wire_span(source + " " + source, "STR-4219", quote, None)
    with pytest.raises(IdentityValidationError, match="absent"):
        _wire_span(source, "STR-4219", quote, 3)


def test_rendered_markdown_link_quote_keeps_raw_mention_offset():
    source = (
        "The Strata bridge is a "
        "[glock-based](https://www.alpenlabs.io/blog/glock-verification-on-bitcoin) "
        "protocol."
    )
    quote = "The Strata bridge is a glock-based protocol"
    start, end = _wire_span(source, "Strata", quote, None)
    assert (start, end) == (source.index("Strata"), source.index("Strata") + 6)
    assert _raw_support_quote(source, quote, start, end) == source[:-1]
    assert _wire_span(source, "glock-based", quote, None) == (
        source.index("glock-based"),
        source.index("glock-based") + len("glock-based"),
    )
    with pytest.raises(IdentityValidationError, match="exactly once"):
        _wire_span(source + " " + source, "Strata", quote, None)
    with pytest.raises(IdentityValidationError, match="exactly once"):
        _wire_span(source, "Strata", quote.replace("glock-based", "glocked"), None)
    with pytest.raises(IdentityValidationError, match="whole-token"):
        _wire_span(source, "alpenlabs", quote, None)


def test_unique_transcript_speaker_quote_can_omit_a_lead_in_without_losing_raw_support():
    source = (
        "Stefano Pepe: There's a lot of material here that is in place and this upcoming "
        "release from Engineering should be a good opportunity to test the Alpen CLI.\n"
        "tarek elmougy: And here is a breakdown all these test cases we will work and we."
    )
    quotes = (
        (
            "Stefano Pepe",
            "Stefano Pepe: This upcoming release from Engineering should be a good "
            "opportunity to test the Alpen CLI.",
        ),
        (
            "tarek elmougy",
            "tarek elmougy: Here is a breakdown all these test cases we will work and we.",
        ),
    )
    for speaker, quote in quotes:
        start, end = _wire_span(source, speaker, quote, None)
        raw = _raw_support_quote(source, quote, start, end)
        assert raw.startswith(speaker + ": ")
        assert source[start:end] == speaker
        assert raw in source
        assert _wire_span(source, speaker, raw, None) == (start, end)


def test_speaker_quote_normalization_rejects_wrong_ambiguous_or_inexact_source():
    turn = "Stefano Pepe: And here is a breakdown all these test cases we will work and we."
    quote = "Stefano Pepe: Here is a breakdown all these test cases we will work and we."
    assert _wire_span(turn, "Stefano Pepe", quote, None) == (0, len("Stefano Pepe"))
    for source, mention, candidate in (
        (turn + "\n" + turn, "Stefano Pepe", quote),
        (turn, "tarek elmougy", quote),
        (turn, "Stefano Pepe", quote.replace("will work", "will finish")),
        (turn, "Stefano Pepe", "Stefano Pepe: Here is a breakdown"),
    ):
        with pytest.raises(IdentityValidationError):
            _wire_span(source, mention, candidate, None)
    # Explicit occurrence retains the original exact-quote contract.
    with pytest.raises(IdentityValidationError):
        _wire_span(turn, "Stefano Pepe", quote, 1)


def test_unique_short_speaker_quote_can_omit_only_a_brief_lead_in():
    source = "Stefano Pepe: So I will add you also to product.\nStefano Pepe: Okay."
    quote = "Stefano Pepe: I will add you also to product."
    start, end = _wire_span(source, "Stefano Pepe", quote, None)
    assert source[start:end] == "Stefano Pepe"
    assert _raw_support_quote(source, quote, start, end) == (
        "Stefano Pepe: So I will add you also to product."
    )
    for altered in (
        source + "\n" + source,
        source.replace("Stefano Pepe", "tarek elmougy"),
        source.replace("So I will", "We will"),
        source.replace("So I will", "A much longer preface means I will"),
    ):
        with pytest.raises(IdentityValidationError):
            _wire_span(altered, "Stefano Pepe", quote, None)
    with pytest.raises(IdentityValidationError):
        _wire_span(source, "Stefano Pepe", quote, 1)


@pytest.mark.parametrize("first_error", [None, "shape", "citation", "locator", "identity-shape"])
def test_direct_joint_proposal_publishes_state_goal_and_replays(
    connection_factory, tenant, first_error
):
    content = (
        "Start Project Lantern, our continuing recovery engine. Its delivery milestone is August 7."
    )
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (content,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )

    class DirectProvider(ScriptedReviewProvider):
        supports_identity_selectors = True

        def __init__(self):
            super().__init__(CodexCliConfig())
            self.calls = 0

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, current, **kw):
            self.initial = reconciliation_request(request, identity_pending=True)
            return super().reconcile_identity_batch(
                request, sources, search, apply, lookup, current, **kw
            )

        def _run_structured_stage(self, *, prompt, schema, **kwargs):
            self.calls += 1
            assert ("NATIVE JOINT SUBMISSION" in prompt) == (self.calls == 1)
            assert "Resolve other identities\nbefore staging" not in prompt
            assert "then stage one response" not in prompt
            assert "apply identity and read that" not in prompt
            assert (
                "Submit material identity decisions with the joint State and Goal stage"
                not in prompt
            )
            response = final("S1/N1")
            response["response"].pop("investigation_assessment", None)
            response["response"].pop("no_change_evidence_handles", None)
            basis = self.initial.evidence[0].handle.token
            response["response"]["objects"][0]["beliefs"][0].update(
                current_answer="Project Lantern's delivery milestone is August 7.",
                basis_evidence_handles=[basis],
            )
            response["response"]["goal_updates"] = [
                {
                    "operation": "add",
                    "goal": None,
                    "owner": "S1/N1",
                    "desired_state": "Deliver Project Lantern by August 7.",
                    "standing": "inferred",
                    "grounded_objects": ["S1/N1"],
                    "basis_evidence": [basis],
                    "inherit_prior_support": False,
                    "close_reason": None,
                    "reason": "The source states the delivery outcome.",
                }
            ]
            response["identity_batch"] = {
                "sources": [
                    {
                        "source": "S1",
                        "withdrawal_reason": None,
                        "decisions": {
                            "proposals": [
                                {
                                    "action": "create",
                                    "mention": {
                                        "text": "Project Lantern",
                                        "quote": "Start Project Lantern",
                                        "occurrence": None,
                                    },
                                    "targets": [],
                                    "local_id": "N1",
                                    "name": "Project Lantern",
                                    "kind": "project",
                                    "support": [],
                                    "author_fallback": False,
                                    "distinct_from": [],
                                    "reason": "The source introduces an enduring recovery project.",
                                }
                            ],
                        },
                    }
                ],
                "finish": True,
            }
            if first_error == "shape" and self.calls == 1:
                response["response"]["objects"][0].pop("remove")
            elif first_error == "locator" and self.calls == 1:
                response["identity_batch"]["sources"][0]["decisions"]["proposals"][0]["mention"][
                    "quote"
                ] = "Its delivery milestone is August 7."
            elif first_error == "identity-shape" and self.calls == 1:
                response["identity_batch"]["sources"][0]["decisions"]["proposals"][0]["mention"][
                    "quote"
                ] = None
                # The retained identity wire permits nullable quote, but binding
                # still rejects a locator without quote or occurrence.
                jsonschema.validate({"result": response}, schema)
            elif first_error == "citation" and self.calls == 1:
                response["response"]["objects"][0]["beliefs"][0]["basis_evidence_handles"] = [
                    "h_forged"
                ]
            else:
                if first_error == "citation" and self.calls == 2:
                    response["identity_batch"] = None
                jsonschema.validate({"result": response}, schema)
            if self.calls == 2:
                assert "NATIVE FINAL PROPOSAL REPAIR" in prompt
                marker = "\nNATIVE FINAL PROPOSAL REPAIR\n"
                repair = json.loads(prompt.split(marker, 1)[1])
                assert "current_context" not in repair
                begin = "\nBELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n"
                end = "\nBELIEF_RECONCILIATION_REQUEST_JSON_END\n"
                assert begin not in prompt and end not in prompt
                assert "rejected_submission" not in repair
                assert "context_delta" in repair
                if first_error == "locator":
                    issue = repair["rejection"]["identity_result"]["issues"][0]
                    assert issue["source"] == "S1" and issue["path"][-1] == "mention"
                if first_error == "identity-shape":
                    issue = repair["rejection"]["issues"][0]
                    assert issue["path"] == [
                        "identity_batch",
                        "sources",
                        0,
                        "decisions",
                        "proposals",
                        0,
                        "mention",
                    ]
                    assert "input" not in issue
                assert (
                    "missing required fields"
                    if first_error == "shape"
                    else "whole-token"
                    if first_error == "locator"
                    else "source quote or occurrence"
                    if first_error == "identity-shape"
                    else "Evidence"
                ) in prompt
            return json.dumps({"result": response}).encode()

    model = DirectProvider()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, ids)
    assert result.acknowledged
    assert result.batch.terminal_outcome.object_state_receipt
    assert model.calls == (2 if first_error else 1)
    with connection_factory() as connection:
        assert (
            connection.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone()[0]
            == 1
        )
        support = connection.execute(
            "SELECT output_json FROM objects.identity_runs WHERE tenant_id=%s",
            (str(tenant),),
        ).fetchone()[0]
        assert "Start Project Lantern" in json.dumps(support)
    before = counts(connection_factory)
    assert runner.run(viewer, ids).replayed
    assert counts(connection_factory) == before
    assert model.calls == (2 if first_error else 1)


def test_demand_lookup_issues_prior_state_and_repairs_quote_without_withdrawal(
    connection_factory, tenant
):
    from fyralis.providers import IdentityBatchLookup, IdentityWireBatchDecisions
    from fyralis.semantic_loop import BeliefReconciliationOutput, InvestigationAssessment
    from tests.evidence.conftest import candidate
    from tests.support.app_joint_identity_state import setup

    app, ids, viewer, _, seed = setup(connection_factory, tenant)
    assert seed.run(viewer, ids).acknowledged
    source = candidate(
        tenant,
        "decisions",
        "later-pronoun",
        "1",
        order=2,
        content="Our delivery milestone remains August 7.",
    ).model_copy(
        update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
    )
    later = app.evidence.append_for_identity(source, "held:later-pronoun").evidence.evidence_id

    class Model:
        supports_identity_selectors = True

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, current):
            assert reconciliation_request(current(), identity_pending=True).objects == ()
            found = lookup(
                IdentityBatchLookup.model_validate_json(
                    json.dumps({"sources": [{"source": "S1", "names": ["Project Lantern"]}]})
                )
            )
            before_commit = reconciliation_request(current(), identity_pending=True)
            owner = next(o for o in before_commit.objects if o.canonical_name == "Project Lantern")
            assert "August 7" in owner.beliefs[0].statement
            with connection_factory() as connection:
                recovery = connection.execute(
                    "SELECT recovery_json FROM workflow_assimilation.shared_identity_sessions "
                    "WHERE tenant_id=%s AND final_json IS NULL",
                    (str(tenant),),
                ).fetchone()[0]
            assert recovery["state_context_object_ids"]
            selector = found["sources"][0]["candidates"][0]["selector"]
            proposal = {
                "action": "match",
                "mention": {"text": "Our", "quote": "not in source"},
                "targets": [selector],
                "local_id": None,
                "name": None,
                "kind": None,
                "support": [],
                "author_fallback": False,
                "reason": "The source concerns the existing project.",
            }

            def submit():
                return apply(
                    IdentityWireBatchDecisions.model_validate_json(
                        json.dumps(
                            {
                                "sources": [
                                    {"source": "S1", "decisions": {"proposals": [proposal]}}
                                ],
                                "finish": True,
                            }
                        )
                    )
                )

            assert submit()["status"] == "rejected"
            proposal["mention"]["quote"] = "Our delivery milestone"
            assert submit()["state_ready"]
            return BeliefReconciliationOutput(
                no_change_evidence_handles=request.context.trigger.evidence_handles,
                investigation_assessment=InvestigationAssessment(
                    disposition="none", reason="Unchanged milestone."
                ),
            )

    runner = SharedIdentityBatchRunner(app, Model(), CONFIG)
    assert runner.run(viewer, (later,)).acknowledged
    assert runner.run(viewer, (later,)).replayed


def test_locator_feedback_collects_errors_and_only_protects_valid_pending_referents(
    connection_factory, tenant
):
    from fyralis.providers import IdentityWireBatchDecisions
    from fyralis.semantic_loop import BeliefReconciliationOutput, InvestigationAssessment
    from tests.support.app_shared_identity_batch import decision

    app, ids, viewer = staged(
        connection_factory, tenant, ("Start Project Lantern. OL block assembly. Morpho waits.",)
    )

    class Model:
        supports_identity_selectors = True

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, current):
            valid = decision("create", "Project Lantern", "Start Project Lantern")
            bad_ol = decision("unresolved", "OL", "Start Project Lantern")
            bad_morpho = decision("unresolved", "Morpho", "not in source")

            def submit(proposals):
                return apply(
                    IdentityWireBatchDecisions.model_validate_json(
                        json.dumps(
                            {
                                "sources": [
                                    {"source": "S1", "decisions": {"proposals": proposals}}
                                ],
                                "finish": True,
                            }
                        )
                    )
                )

            rejected = submit([valid, bad_ol, bad_morpho])
            assert rejected["status"] == "rejected"
            assert [issue["text"] for issue in rejected["issues"]] == ["OL", "Morpho"]
            assert [issue["path"][-2] for issue in rejected["issues"]] == [1, 2]
            with connection_factory() as connection:
                assert connection.execute("SELECT count(*) FROM objects.objects").fetchone()[0] == 0
            # A real pending referent cannot disappear because another locator failed.
            omitted = submit([])
            assert omitted["status"] == "rejected"
            assert "pending identity" in omitted["error"]
            # Invalid locators bind nothing and may be dropped without withdrawal ceremony.
            assert submit([valid])["state_ready"]
            return BeliefReconciliationOutput(
                no_change_evidence_handles=request.context.trigger.evidence_handles,
                investigation_assessment=InvestigationAssessment(
                    disposition="none", reason="Identity-only mechanical control."
                ),
            )

    runner = SharedIdentityBatchRunner(app, Model(), CONFIG)
    assert runner.run(viewer, ids).acknowledged
    assert runner.run(viewer, ids).replayed
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM objects.objects").fetchone()[0] == 1


@pytest.mark.parametrize(
    ("source", "text", "quote", "expected"),
    [
        (
            "Turnkey elsewhere. maybe where turnkey plays a role here is.",
            "Turnkey",
            "maybe where turnkey plays a role here is.",
            "turnkey",
        ),
        ("Turnkey plays a role.", "turnkey", "Turnkey plays a role.", "Turnkey"),
    ],
)
def test_native_quoted_mention_retains_source_first_letter_case(source, text, quote, expected):
    start, end = _wire_span(source, text, quote, None)
    assert source[start:end] == expected
    assert quote.index(expected) + source.index(quote) == start


def test_native_first_letter_normalization_keeps_locator_rejections():
    with pytest.raises(IdentityValidationError, match="whole-token"):
        _wire_span("turnkey and turnkey", "Turnkey", "turnkey and turnkey", None)
    start, end = _wire_span("turnkey and turnkey", "Turnkey", "turnkey and turnkey", 2)
    assert start == 12 and end == 19
    with pytest.raises(IdentityValidationError, match="whole-token"):
        _wire_span("turnkeys", "Turnkey", "turnkeys", None)
    with pytest.raises(IdentityValidationError, match="whole-token"):
        _wire_span("Let us learn.", "US", "Let us learn.", None)
    with pytest.raises(IdentityValidationError, match="whole-token"):
        _wire_span(
            "https://example.com/turnkey",
            "https://example.com/Turnkey",
            "https://example.com/turnkey",
            None,
        )
    start, end = _wire_span("Turnkey plays a role.", "turnkey", "turnkey plays a role.", None)
    assert (start, end) == (0, 7)
    with pytest.raises(IdentityValidationError, match="whole-token"):
        _wire_span("turnkey", "Turnkey", None, 1)


def test_native_unique_titlecase_name_maps_lowercase_transcript_to_raw_span():
    source = (
        "With Morpho Midnight the product has tenors. "
        "Elsewhere, with this morpho midnight you can create a specific setup."
    )
    quote = "with this morpho midnight you can create a specific setup"
    start, end = _wire_span(source, "Morpho Midnight", quote, None)
    assert source[start:end] == "morpho midnight"
    assert start == source.index("morpho midnight")


def test_native_titlecase_name_still_requires_unique_whole_token_and_exact_words():
    with pytest.raises(IdentityValidationError, match="whole-token"):
        _wire_span(
            "morpho midnight and morpho midnight",
            "Morpho Midnight",
            "morpho midnight and morpho midnight",
            None,
        )
    with pytest.raises(IdentityValidationError, match="whole-token"):
        _wire_span("morpho midnights", "Morpho Midnight", "morpho midnights", None)
    with pytest.raises(IdentityValidationError, match="whole-token"):
        _wire_span("morpho midday", "Morpho Midnight", "morpho midday", None)
    with pytest.raises(IdentityValidationError, match="whole-token"):
        _wire_span("us Treasury", "US Treasury", "us Treasury", None)
    with pytest.raises(IdentityValidationError, match="whole-token"):
        _wire_span("morpho midnight", "Morpho Midnight", "morpho midnight", 1)


def test_native_unique_quote_accepts_only_its_first_letter_case_change():
    source = "So if we are integrating this PBOP AMM as a Dex type on fluid Dex."
    quote = "If we are integrating this PBOP AMM as a Dex type on fluid Dex"
    start, end = _wire_span(source, "fluid", quote, None)
    assert source[start:end] == "fluid"
    assert start == source.index("fluid")
    assert _raw_support_quote(source, quote, start, end) == (
        "if we are integrating this PBOP AMM as a Dex type on fluid Dex"
    )


def test_native_first_letter_quote_fallback_keeps_ambiguity_and_other_changes_strict():
    source = "if the fluid Dex works. if the fluid Dex works."
    with pytest.raises(IdentityValidationError, match="exactly once"):
        _wire_span(source, "fluid", "If the fluid Dex works.", None)
    with pytest.raises(IdentityValidationError, match="exactly once"):
        _wire_span("if the fluid Dex works", "fluid", "If the Fluid Dex works", None)
    with pytest.raises(IdentityValidationError, match="exactly once"):
        _wire_span("if the fluid Dex works", "fluid", "If the fluid Dex fails", None)
    with pytest.raises(IdentityValidationError, match="exactly once"):
        _wire_span("https://example.com/fluid", "fluid", "Https://example.com/fluid", None)
    with pytest.raises(IdentityValidationError, match="exactly once"):
        _wire_span("us fluid Dex", "fluid", "US fluid Dex", None)
    with pytest.raises(IdentityValidationError, match="exactly once"):
        _wire_span("if the fluid Dex works", "fluid", "If the fluid Dex works", 1)
