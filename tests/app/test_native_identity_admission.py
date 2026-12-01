"""Scripted native selector correction and publication; no model/provider contact."""

import json

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import SourceInstanceId
from fyralis.objects import ObjectKind, SourceReferenceInput
from fyralis.providers import IdentityBatchLookup, IdentityWireBatchDecisions, ScriptedProvider
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    InvestigationAssessment,
    ReconciledBelief,
    ReconciledObject,
    reconciliation_request,
)
from tests.support.app_identity_ingestion import NoModel
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.objects_postgres_registry import _register


def _wire(proposal):
    return IdentityWireBatchDecisions.model_validate_json(
        json.dumps(
            {
                "sources": [{"source": "S1", "decisions": {"proposals": [proposal]}}],
            }
        )
    )


def _proposal(action, mention, name, kind, *, targets=(), distinct_from=()):
    return {
        "action": action,
        "mention": {"text": mention, "occurrence": 1},
        "targets": targets,
        "local_id": "N1" if action == "create" else None,
        "name": name if action == "create" else None,
        "kind": kind.value if action == "create" else None,
        "support": [],
        "author_fallback": False,
        "distinct_from": distinct_from,
        "reason": "The exact source identifies this subject and its stated distinction.",
    }


def _lookup(lookup, name):
    return lookup(
        IdentityBatchLookup.model_validate_json(
            json.dumps(
                {
                    "sources": [{"source": "S1", "names": [name]}],
                }
            )
        )
    )["sources"][0]["candidates"]


def _state(current, statement):
    turn = reconciliation_request(current())
    bound = {handle for evidence in turn.evidence for handle in evidence.bound_object_handles}
    owners = [owner for owner in turn.objects if owner.object in bound]
    assert len(owners) == 1
    return BeliefReconciliationOutput(
        objects=(
            ReconciledObject(
                object=owners[0].object,
                beliefs=(
                    ReconciledBelief(
                        belief=None,
                        topic="What is the delivery date?",
                        statement=statement,
                        admission_path="direct_durable",
                        consequence="Sets the stated delivery date.",
                        basis_evidence_handles=turn.trigger_evidence_handles,
                    ),
                ),
            ),
        ),
        investigation_assessment=InvestigationAssessment(
            disposition="none",
            reason="The exact source states the subject and date.",
        ),
    )


def _durable(connect):
    with connect() as c:
        return {
            table: c.execute(
                f"SELECT to_jsonb(t) FROM {table} t ORDER BY to_jsonb(t)::text"
            ).fetchall()
            for table in (
                "objects.objects",
                "objects.object_source_refs",
                "objects.object_command_receipts",
                "objects.evidence_binding_decisions",
                "objects.current_evidence_bindings",
                "objects.identity_runs",
                "semantic_runs.object_local_state_effects",
                "semantic_runs.object_local_state_entry_versions",
                "workflow_assimilation.batches",
                "evidence.route_outbox",
            )
        }


def _replay_without_contact(connect, tenant, viewer, ids, result):
    class NoContact:
        supports_identity_selectors = True

        def reconcile_identity_batch(self, *args, **kwargs):
            raise AssertionError("fresh replay must not start a model conversation")

    before = _durable(connect)
    fresh = compose_runtime(
        connect,
        ScriptedProvider(()),
        identity_model=NoModel(),
        semantic_config=CONFIG,
    )
    replay = SharedIdentityBatchRunner(fresh, NoContact(), CONFIG).run(viewer, ids)
    assert replay.replayed and replay.batch == result.batch
    assert _durable(connect) == before


def test_known_jira_account_create_feedback_corrected_match_publishes_without_duplicate(
    connection_factory,
    tenant,
):
    content = "[~accountid:acct-7] (Jessica Payne) will deliver the release on August 7."
    app, ids, viewer = staged(connection_factory, tenant, (content,))
    person = _register(
        app.objects,
        tenant,
        "Jessica Payne",
        "native-jira-person",
        kind=ObjectKind.PERSON,
        reference=SourceReferenceInput(
            source_instance_id=SourceInstanceId("decisions"),
            namespace="jira.user.id",
            value="acct-7",
        ),
    ).object

    class Model:
        supports_identity_selectors = True
        calls = 0

        def reconcile_identity_batch(
            self, request, sources, search, apply, lookup, current, **kwargs
        ):
            self.calls += 1
            choices = _lookup(lookup, "Jessica Payne")
            existing = next(choice for choice in choices if choice["name"] == "Jessica Payne")
            assert existing["native_references"] == [
                {
                    "source_instance_id": "decisions",
                    "namespace": "jira.user.id",
                    "value": "acct-7",
                }
            ]
            proposal = _proposal(
                "create", "[~accountid:acct-7]", "Jessica Payne", ObjectKind.PERSON
            )
            rejected = apply(_wire(proposal))
            assert rejected["status"] == "rejected" and not rejected["state_ready"]
            assert "native identity already exists" in rejected["error"], rejected
            corrected = _proposal(
                "match",
                "[~accountid:acct-7]",
                "Jessica Payne",
                ObjectKind.PERSON,
                targets=(existing["selector"],),
            )
            accepted = apply(_wire(corrected))
            assert accepted["state_ready"], accepted
            return _state(current, "Jessica Payne will deliver the release on August 7.")

    model = Model()
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert result.acknowledged and model.calls == 1
    receipt = result.batch.terminal_outcome.object_state_receipt
    assert receipt and len(receipt.updates) == 1
    assert receipt.updates[0].object_id == person.object_id
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM objects.objects").fetchone() == (1,)
        assert c.execute("SELECT object_id FROM objects.evidence_binding_objects").fetchall() == [
            (str(person.object_id),)
        ]
        assert c.execute(
            "SELECT statement FROM semantic_runs.object_local_state_entry_versions"
        ).fetchall() == [("Jessica Payne will deliver the release on August 7.",)]
    _replay_without_contact(connection_factory, tenant, viewer, ids, result)


def test_supported_same_label_namesake_distinct_selector_creates_and_publishes(
    connection_factory,
    tenant,
):
    content = (
        "Mosaic is a newly founded project, distinct from the existing project with the same name; "
        "its launch date is August 7."
    )
    app, ids, viewer = staged(connection_factory, tenant, (content,))
    original = _register(app.objects, tenant, "Mosaic", "existing-mosaic").object

    class Model:
        supports_identity_selectors = True
        calls = 0
        created = None

        def reconcile_identity_batch(
            self, request, sources, search, apply, lookup, current, **kwargs
        ):
            self.calls += 1
            choices = _lookup(lookup, "Mosaic")
            existing = next(choice for choice in choices if choice["name"] == "Mosaic")
            proposal = _proposal("create", "Mosaic", "Mosaic", ObjectKind.PROJECT)
            rejected = apply(_wire(proposal))
            assert rejected["status"] == "rejected" and not rejected["state_ready"]
            assert "matching labels" in rejected["error"], rejected
            proposal["distinct_from"] = [existing["selector"]]
            accepted = apply(_wire(proposal))
            assert accepted["state_ready"], accepted
            self.created = accepted["local_to_object_ids"]["S1"]["N1"]
            assert self.created != original.object_id
            return _state(current, "Mosaic's launch date is August 7.")

    model = Model()
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert result.acknowledged and model.calls == 1
    receipt = result.batch.terminal_outcome.object_state_receipt
    assert receipt and len(receipt.updates) == 1
    assert receipt.updates[0].object_id == model.created
    with connection_factory() as c:
        assert c.execute("SELECT count(*) FROM objects.objects").fetchone() == (2,)
        outputs = c.execute(
            "SELECT output_json FROM objects.identity_runs WHERE status='completed'"
        ).fetchall()
        assert len(outputs) == 1
        assert outputs[0][0]["proposals"][0]["distinct_from"] == [str(original.object_id)]
    _replay_without_contact(connection_factory, tenant, viewer, ids, result)
