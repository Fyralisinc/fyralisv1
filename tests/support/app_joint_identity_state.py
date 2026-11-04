"""Shared scenario builders; contains no test cases."""

import json

import jsonschema

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers import (
    CodexCliConfig,
    IdentityBatchLookup,
)
from fyralis.providers.state_meaning_compact import GUIDANCE as OBJECT_STATE_MEANING_GUIDANCE
from fyralis.semantic_loop import reconciliation_request
from tests.providers.state_review_fixture import ScriptedReviewProvider, reviewed_terminal
from tests.support.app_shared_identity_batch import CONFIG, decision, staged
from tests.support.providers_shared_identity_core import final


class JointProvider(ScriptedReviewProvider):
    # Exercise the preserved pre-staging joint-terminal protocol explicitly.
    # Current native canonical staging has separate MCP integration coverage.
    supports_proposal_validation = False
    supports_identity_selectors = False

    def __init__(self, failure=None):
        super().__init__(CodexCliConfig())
        self.calls = 0
        self.failure = failure

    def reconcile_identity_batch(self, request, sources, search, apply, lookup, current, **kwargs):
        self.initial = reconciliation_request(request, identity_pending=True)
        self.sources = sources
        if self.failure != "invalid_target":
            lookup(
                IdentityBatchLookup.model_validate_json(
                    json.dumps({"sources": [{"source": "S1", "names": ["Project Lantern"]}]})
                )
            )
        return super().reconcile_identity_batch(
            request, sources, search, apply, lookup, current, **kwargs
        )

    def _run_structured_stage(self, *, schema, **kwargs):
        self.calls += 1
        assert kwargs["prompt"].count(OBJECT_STATE_MEANING_GUIDANCE) == 1
        assert "STATE AND GOAL DECISIONS" in kwargs["prompt"]
        assert "In response.objects use source-qualified creation references" in kwargs["prompt"]
        assert "Each belief has belief:null; remove:[]" not in kwargs["prompt"]
        assert "source_reviews" not in schema["properties"]["result"]["anyOf"][0]["required"]
        response = final("S1/N1" if self.failure != "forged" else "S1/forged")
        response["response"].pop("investigation_assessment", None)
        response["response"].pop("no_change_evidence_handles", None)
        evidence = self.initial.evidence[0]
        row = response["response"]["objects"][0]
        row["beliefs"][0]["basis_evidence_handles"] = [
            e.handle.token for e in self.initial.evidence
        ]
        if self.failure == "bad_basis":
            row["beliefs"][0]["basis_evidence_handles"] = ["h_forged"]
        if self.failure == "existing_entry":
            row["beliefs"][0]["belief"] = "h_forged_belief"
            row["beliefs"][0]["stable_question"] = None
        p = decision("create", "Project Lantern", evidence.content)
        p["author_fallback"] = False
        if self.failure == "invalid_target":
            p.update(action="match", targets=["obj_unissued"], local_id=None, name=None, kind=None)
        response["identity_batch"] = {
            "sources": [{"source": "S1", "decisions": {"proposals": [p]}}],
            "finish": True,
        }
        if len(self.initial.evidence) == 2:
            second = decision(
                "match",
                "Project Lantern",
                self.initial.evidence[1].content,
                ("S1/missing" if self.failure == "second_rejected" else "S1/N1",),
            )
            second.update(local_id=None, name=None, kind=None, author_fallback=False)
            response["identity_batch"]["sources"].append(
                {"source": "S2", "decisions": {"proposals": [second]}}
            )
        for item in response["identity_batch"]["sources"]:
            item["withdrawal_reason"] = None
        # Corrupt citation/entry tests deliberately bypass constrained decoding.
        response = reviewed_terminal(self, response, schema)
        if self.failure not in {"bad_basis", "existing_entry"}:
            jsonschema.validate(json.loads(json.dumps(response)), schema)
        return json.dumps(response).encode()


def setup(connection_factory, tenant, failure=None, fault=None, write_capabilities=None):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, our continuing cancellation-safe recovery engine project. "
            "Its delivery milestone is August 7.",
        ),
        write_capabilities=write_capabilities,
    )
    model = JointProvider(failure)
    runner = SharedIdentityBatchRunner(app, model, CONFIG, fault=fault)
    return app, ids, viewer, model, runner
