"""Focused native candidate checks for affiliation and positive Goal review."""

import json

import jsonschema
import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.objects import ObjectKind, RegisterObjectRequest
from fyralis.providers import CodexCliConfig
from fyralis.providers.state_review_session import StateReviewSession
from fyralis.semantic_loop import reconciliation_request
from tests.providers.state_review_fixture import ScriptedReviewProvider
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.providers_shared_identity_core import final
from tests.support.providers_state_change_review import case


def test_email_affiliation_issues_company_candidate_without_binding(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Participants: david@alpenlabs.io, joe@turnkey.io. "
            + "David Seroy: We are going very hard after distribution partners.",
        ),
    )
    app.objects.register(
        RegisterObjectRequest(
            tenant_id=tenant, canonical_name="Alpen Labs", kind=ObjectKind.ORGANIZATION
        ),
        "known:alpen-labs",
    )

    class Inspect(ScriptedReviewProvider):
        supports_identity_selectors = True

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, current, **kw):
            cards = sources[0]["initial_affiliation_candidates"]
            assert any(card["name"] == "Alpen Labs" for card in cards)
            assert not any(
                card["name"] == "Alpen Labs" for card in sources[0]["initial_exact_candidates"]
            )
            assert not sources[0]["trigger"].get("prior_bindings")
            raise RuntimeError("affiliation candidate observed")

    runner = SharedIdentityBatchRunner(app, Inspect(CodexCliConfig()), CONFIG)
    with pytest.raises(RuntimeError, match="affiliation candidate observed"):
        runner.run(viewer, ids)
    with connection_factory() as conn:
        assert (
            conn.execute(
                "SELECT count(*) FROM objects.evidence_binding_objects b "
                "JOIN objects.objects o USING (tenant_id,object_id) "
                "WHERE o.canonical_name='Alpen Labs'",
            ).fetchone()[0]
            == 0
        )


def test_latest_draft_can_be_amended_after_context_changes():
    request, payload = case("Old", "Good")
    current = [request]
    session = StateReviewSession(lambda: current[0])
    first = session.stage(payload)
    current[0] = request.model_copy(
        update={"goal_catalog_complete": not request.goal_catalog_complete}
    )
    amended = session.amend(
        {
            "digest": first["draft_digest"],
            "replacements": [
                {
                    "path": ["source_reviews", 0, "candidates", 0, "current_answer"],
                    "value": "Better",
                }
            ],
        }
    )
    assert amended["settled"]
    assert amended["draft_digest"] != first["draft_digest"]
    with pytest.raises(ValueError, match="stale or unknown"):
        session.finalize({"result": {"reviewed_draft": first["draft_digest"]}})
    assert session.finalize({"result": {"reviewed_draft": amended["draft_digest"]}})


def test_exact_creation_check_ignores_overflow_of_related_names(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        ("Start Project Lantern, a continuing recovery project. Its milestone is August 7.",),
    )
    for index in range(66):
        app.objects.register(
            RegisterObjectRequest(
                tenant_id=tenant,
                canonical_name=f"Project Lantern note {index}",
                kind=ObjectKind.DOCUMENT,
            ),
            f"related:{index}",
        )
    broad = app.identities.preview_compact(
        tenant, viewer, ids[0], names=("Project Lantern",), as_of_sequence=1
    )
    assert not broad.checked_candidate_names

    class Create(ScriptedReviewProvider):
        supports_identity_selectors = True

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, current, **kw):
            self.initial = reconciliation_request(request, identity_pending=True)
            return super().reconcile_identity_batch(
                request, sources, search, apply, lookup, current, **kw
            )

        def _run_structured_stage(self, *, schema, **kwargs):
            payload = final("S1/N1")
            payload["response"].pop("investigation_assessment", None)
            payload["response"].pop("no_change_evidence_handles", None)
            payload["response"]["objects"][0]["beliefs"][0]["basis_evidence_handles"] = [
                self.initial.trigger_evidence_handles[0].token
            ]
            payload["identity_batch"] = {
                "sources": [
                    {
                        "source": "S1",
                        "decisions": {
                            "proposals": [
                                {
                                    "action": "create",
                                    "mention": {"text": "Project Lantern", "occurrence": 1},
                                    "targets": [],
                                    "local_id": "N1",
                                    "name": "Project Lantern",
                                    "kind": "project",
                                    "support": [],
                                    "reason": "A continuing project is introduced.",
                                    "author_fallback": False,
                                }
                            ]
                        },
                        "withdrawal_reason": None,
                    }
                ],
                "finish": True,
            }
            packet = self.scripted_review_tools["stage"](payload)
            assert packet["settled"], packet
            terminal = {"result": {"reviewed_draft": packet["draft_digest"]}}
            jsonschema.validate(terminal, schema)
            return json.dumps(terminal).encode()

    assert (
        SharedIdentityBatchRunner(app, Create(CodexCliConfig()), CONFIG)
        .run(viewer, ids)
        .acknowledged
    )
