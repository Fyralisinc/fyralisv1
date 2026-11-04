"""Shared scenario builders; contains no test cases."""

import json

from fyralis.app import compose_runtime
from fyralis.providers import IdentityBatchDecisions, IdentityBatchLookup, ScriptedProvider
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    BeliefReconciliationOutput,
    InvestigationAssessment,
    ReconciledBelief,
    ReconciledObject,
    SemanticExecutionConfig,
    reconciliation_request,
)
from tests.evidence.conftest import candidate, source_descriptor
from tests.support.app_identity_ingestion import NoModel
from tests.support.objects_postgres_registry import _principal

CONFIG = SemanticExecutionConfig(
    prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
)


def staged(connection_factory, tenant, contents, *, write_capabilities=None):
    app = compose_runtime(
        connection_factory,
        ScriptedProvider(()),
        identity_model=NoModel(),
        semantic_config=CONFIG,
        normal_write_capabilities=write_capabilities,
    )
    app.evidence.register_source(source_descriptor(tenant, "decisions"))
    ids = []
    for i, text in enumerate(contents):
        source = candidate(tenant, "decisions", f"record-{i}", "1", order=1, content=text)
        source = source.model_copy(
            update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
        )
        ids.append(app.evidence.append_for_identity(source, f"held:{i}").evidence.evidence_id)
    return app, tuple(ids), _principal(tenant)


def decision(action, text, quote, targets=()):
    value = {
        "action": action,
        "mention": {"text": text, "quote": quote},
        "targets": targets,
        "support": [],
        "reason": "Explicit continuing recovery project.",
        "distinct_from": [],
    }
    if action == "create":
        value.update(local_id="N1", name="Project Lantern", kind="project")
    return value


class TwoSources:
    calls = 0

    def reconcile_identity_batch(
        self, request, sources, execute_search, apply_batch, lookup_batch, current_turn
    ):
        self.calls += 1
        lookup_batch(
            IdentityBatchLookup.model_validate_json(
                json.dumps({"sources": [{"source": "S1", "names": ["Project Lantern"]}]})
            )
        )
        source_text = {
            e.handle: e.content
            for e in reconciliation_request(request, identity_pending=True).evidence
            if e.handle in request.context.trigger.evidence_handles
        }
        proposals = []
        for ref, text in zip(("S1", "S2"), source_text.values(), strict=True):
            if not next(s for s in sources if s["source"] == ref)["accepted"]:
                proposals.append(
                    {
                        "source": ref,
                        "decisions": {
                            "proposals": [
                                decision(
                                    "create" if ref == "S1" else "match",
                                    "Project Lantern",
                                    text,
                                    () if ref == "S1" else ("S1/N1",),
                                )
                            ]
                        },
                    }
                )
        result = apply_batch(
            IdentityBatchDecisions.model_validate_json(json.dumps({"sources": proposals}))
        )
        assert result["state_ready"], result
        turn = reconciliation_request(current_turn())
        target = next(o for o in turn.objects if o.canonical_name == "Project Lantern")
        return BeliefReconciliationOutput(
            objects=(
                ReconciledObject(
                    object=target.object,
                    beliefs=(
                        ReconciledBelief(
                            belief=None,
                            topic="What is the delivery milestone?",
                            statement="Project Lantern's delivery milestone is August 7.",
                            admission_path="direct_durable",
                            consequence="Sets the project's delivery milestone.",
                            basis_evidence_handles=turn.trigger_evidence_handles,
                        ),
                    ),
                ),
            ),
            investigation_assessment=InvestigationAssessment(
                disposition="none", reason="Explicit project and milestone."
            ),
        )


def counts(connect):
    with connect() as c:
        return (
            c.execute("SELECT count(*) FROM objects.objects").fetchone()[0],
            c.execute(
                "SELECT count(*) FROM objects.identity_runs WHERE status='completed'"
            ).fetchone()[0],
            c.execute("SELECT status FROM evidence.route_outbox ORDER BY evidence_id").fetchall(),
        )
