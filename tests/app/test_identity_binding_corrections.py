"""Native binding corrections retain history, issued scope and restart safety."""

import json
from contextlib import contextmanager

import pytest

from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.providers import CodexCliConfig, IdentityWireBatchDecisions
from fyralis.semantic_loop import (
    BeliefReconciliationOutput,
    ReconciledBelief,
    ReconciledObject,
    reconciliation_request,
    resolve_initial_state,
)
from tests.providers.state_review_fixture import ScriptedReviewProvider
from tests.support.app_shared_identity_batch import CONFIG, staged
from tests.support.providers_shared_identity_core import final


def wire(proposals):
    return IdentityWireBatchDecisions.model_validate_json(
        json.dumps({"sources": [{"source": "S1", "decisions": {"proposals": proposals}}]})
    )


def proposal(action, text, *, target=None, number=1, occurrence=1):
    return {
        "action": action,
        "decision_key": f"{action}:{number}:{occurrence}:{text}",
        "subject": text,
        "targets": [target] if target else [],
        "local_id": f"N{number}" if action == "create" else None,
        "name": text if action == "create" else None,
        "kind": "project" if action == "create" else None,
        "support": [],
        "reason": "The cited source identifies this continuing project.",
        "author_fallback": False,
    }


def understanding(current, names):
    turn = reconciliation_request(current())
    return BeliefReconciliationOutput(
        objects=tuple(
            ReconciledObject(
                object=owner.object,
                beliefs=(
                    ReconciledBelief(
                        belief=None,
                        topic="What is the delivery milestone?",
                        statement=f"{owner.canonical_name} has an August 7 delivery milestone.",
                        admission_path="direct_durable",
                        consequence="Defines the delivery milestone.",
                        basis_evidence_handles=turn.trigger_evidence_handles,
                    ),
                ),
            )
            for owner in turn.objects
            if owner.canonical_name in names
        )
    )


def test_source_qualified_creation_binds_initial_state(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Project Lantern has an August 7 delivery milestone. "
            "Project Lantern will publish the milestone update.",
        ),
    )

    class Model:
        supports_identity_selectors = True

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, current, **kw):
            creation = proposal("create", "Project Lantern")
            creation["local_id"] = "S1/N1"
            accepted = apply(
                wire(
                    [
                        creation,
                        proposal("match", "Project Lantern", target="S1/N1", occurrence=2),
                    ]
                )
            )
            assert accepted["state_ready"], accepted
            assert set(accepted["local_to_object_ids"]["S1"]) == {"N1"}
            bound = json.loads(
                resolve_initial_state(
                    {
                        "response": {
                            "objects": [{"object": "S1/N1", "beliefs": [], "remove": []}],
                            "open_investigations": [],
                        }
                    },
                    accepted,
                    current(),
                )
            )
            owner = reconciliation_request(current()).objects[0].object.token
            assert bound["response"]["objects"][0]["object"] == owner
            return understanding(current, {"Project Lantern"})

    result = SharedIdentityBatchRunner(app, Model(), CONFIG).run(viewer, ids)
    assert result.acknowledged


@pytest.mark.parametrize("interrupt", [False, True])
def test_native_source_correction_is_immutable_idempotent_and_restart_safe(
    connection_factory, tenant, interrupt
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Project Lantern and Project Beacon are continuing projects. "
            "Mia from Project Beacon: our delivery milestone is August 7.",
        ),
    )

    class Model:
        supports_identity_selectors = True
        original = None

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, current, **kw):
            if not sources[0]["accepted"]:
                initial = apply(
                    wire(
                        [
                            proposal("create", "Project Lantern"),
                            proposal("create", "Project Beacon", number=2),
                            proposal("match", "our", target="N1"),
                        ]
                    )
                )
                assert initial["state_ready"], initial
                with connection_factory() as connection:
                    self.original = connection.execute(
                        "SELECT output_json FROM objects.identity_runs WHERE command_id "
                        "NOT LIKE '%:correction:%' AND status='completed'"
                    ).fetchone()[0]
                invalid = apply(wire([proposal("match", "our", target="S1/N999")]))
                assert invalid["status"] == "rejected" and "not issued" in invalid["error"]
            correction = wire([proposal("match", "our", target="S1/N2")])
            corrected = apply(correction)
            assert corrected["state_ready"], corrected
            repeated = apply(correction)
            assert repeated["state_ready"]
            assert corrected["local_to_object_ids"] == repeated["local_to_object_ids"]
            assert set(corrected["local_to_object_ids"]["S1"]) == {"N1", "N2"}
            return understanding(current, {"Project Beacon"})

    seen = []

    def fault(point):
        if interrupt and point == "after_identity_correction" and not seen:
            seen.append(point)
            raise RuntimeError("correction commit interruption")

    model = Model()
    runner = SharedIdentityBatchRunner(app, model, CONFIG, fault=fault)
    if interrupt:
        with pytest.raises(RuntimeError, match="correction commit interruption"):
            runner.run(viewer, ids)
    result = runner.run(viewer, ids)
    assert result.acknowledged
    assert runner.run(viewer, ids).replayed
    with connection_factory() as connection:
        runs = connection.execute(
            "SELECT command_id,output_json FROM objects.identity_runs WHERE status='completed'"
        ).fetchall()
        assert len(runs) == 2  # Initial receipt plus one correction, including invalid retry.
        original = next(output for command, output in runs if ":correction:" not in command)
        assert original == model.original
        rows = connection.execute(
            "SELECT o.canonical_name FROM objects.current_evidence_bindings c "
            "JOIN objects.evidence_binding_decisions b USING (tenant_id,binding_id) "
            "JOIN objects.evidence_binding_objects bo USING (tenant_id,binding_id) "
            "JOIN objects.objects o USING (tenant_id,object_id) WHERE b.subject='our'"
        ).fetchall()
        assert rows == [("Project Beacon",)]
        assert connection.execute("SELECT count(*) FROM objects.objects").fetchone()[0] == 2


def test_native_state_can_keep_seventeen_distinct_owners(connection_factory, tenant):
    names = {f"Project {i}" for i in range(1, 18)}
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "All continuing projects have an August 7 delivery milestone: "
            + ", ".join(sorted(names))
            + ".",
        ),
    )

    class Model:
        supports_identity_selectors = True

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, current, **kw):
            accepted = apply(
                wire(
                    [proposal("create", name, number=i) for i, name in enumerate(sorted(names), 1)]
                )
            )
            assert accepted["state_ready"], accepted
            output = understanding(current, names)
            assert len(output.objects) == 17
            return output

    result = SharedIdentityBatchRunner(app, Model(), CONFIG).run(viewer, ids)
    assert result.acknowledged
    assert len(result.batch.terminal_outcome.object_state_receipt.updates) == 17


@pytest.mark.parametrize("interrupt", [False, True])
def test_native_can_discover_new_owner_after_initial_identity_acceptance(
    connection_factory, tenant, interrupt
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Project Lantern and Project Beacon are continuing projects. "
            "Project Beacon has an August 7 delivery milestone.",
        ),
    )

    class Model:
        supports_identity_selectors = True

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, current, **kw):
            if not sources[0]["accepted"]:
                initial = apply(wire([proposal("create", "Project Lantern")]))
                assert initial["state_ready"], initial
            correction = wire([proposal("create", "Project Beacon", number=2)])
            accepted = apply(correction)
            assert accepted["state_ready"], accepted
            assert set(accepted["local_to_object_ids"]["S1"]) == {"N1", "N2"}
            repeated = apply(correction)
            assert repeated["local_to_object_ids"] == accepted["local_to_object_ids"]
            invalid = apply(wire([proposal("create", "Project Beacon", number=1)]))
            assert invalid["status"] == "rejected" and "local" in invalid["error"]
            return understanding(current, {"Project Beacon"})

    stopped = []

    def fault(point):
        if interrupt and point == "after_identity_correction" and not stopped:
            stopped.append(point)
            raise RuntimeError("late creation interruption")

    runner = SharedIdentityBatchRunner(app, Model(), CONFIG, fault=fault)
    if interrupt:
        with pytest.raises(RuntimeError, match="late creation interruption"):
            runner.run(viewer, ids)
    result = runner.run(viewer, ids)
    assert result.acknowledged and runner.run(viewer, ids).replayed
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM objects.objects").fetchone()[0] == 2
        assert (
            connection.execute(
                "SELECT count(*) FROM objects.identity_runs WHERE status='completed'"
            ).fetchone()[0]
            == 2
        )


def test_later_creation_reviews_exact_collision_before_creating(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Project Lantern and Project Beacon are continuing projects. "
            "Project Beacon has an August 7 delivery milestone.",
        ),
    )

    class Model:
        supports_identity_selectors = True

        def reconcile_identity_batch(self, request, sources, search, apply, lookup, current, **kw):
            initial = apply(
                wire(
                    [
                        proposal("create", "Project Lantern"),
                        proposal("create", "Project Beacon", number=2),
                    ]
                )
            )
            assert initial["state_ready"], initial
            rejected = apply(wire([proposal("create", "Project Beacon", number=3)]))
            assert rejected["status"] == "rejected" and rejected["candidates"], rejected
            candidate = next(c for c in rejected["candidates"] if c["name"] == "Project Beacon")
            accepted = apply(
                wire([proposal("match", "Project Beacon", target=candidate["selector"])])
            )
            assert accepted["state_ready"], accepted
            assert set(accepted["local_to_object_ids"]["S1"]) == {"N1", "N2"}
            return understanding(current, {"Project Beacon"})

    result = SharedIdentityBatchRunner(app, Model(), CONFIG).run(viewer, ids)
    assert result.acknowledged
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM objects.objects").fetchone()[0] == 2


def test_native_correction_refreshes_an_already_settled_state_draft(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Project Lantern and Project Beacon are continuing projects. "
            "Mia from Project Beacon: our delivery milestone is August 7.",
        ),
    )

    class Provider(ScriptedReviewProvider):
        supports_identity_selectors = True

        def reconcile_identity_batch(self, request, sources, *args, **kwargs):
            self.initial = reconciliation_request(request, identity_pending=True)
            return super().reconcile_identity_batch(request, sources, *args, **kwargs)

        @contextmanager
        def _search_runner(self, *args, **kwargs):
            self.identity_tools = kwargs["identity_batch_tools"]
            with super()._search_runner(*args, **kwargs) as runner:
                yield runner

        def _run_structured_stage(self, *, schema, **kwargs):
            payload = final("S1/N2")
            payload["response"].pop("investigation_assessment")
            payload["response"].pop("no_change_evidence_handles")
            belief = payload["response"]["objects"][0]["beliefs"][0]
            belief["current_answer"] = "Project Beacon's delivery milestone is August 7."
            belief["basis_evidence_handles"] = [self.initial.trigger_evidence_handles[0].token]
            payload["identity_batch"] = wire(
                [
                    proposal("create", "Project Lantern"),
                    proposal("create", "Project Beacon", number=2),
                    proposal("match", "our", target="N1"),
                ]
            ).model_dump(mode="json")
            staged_draft = self.scripted_review_tools["stage"](payload)
            assert staged_draft["settled"], staged_draft
            corrected = self.identity_tools["apply"](
                wire([proposal("match", "our", target="S1/N2")])
            )
            refreshed = corrected["state_review_after_identity"]
            assert corrected["state_ready"] and refreshed["settled"], corrected
            assert refreshed["draft_digest"] != staged_draft["draft_digest"]
            return json.dumps({"result": {"reviewed_draft": refreshed["draft_digest"]}}).encode()

    result = SharedIdentityBatchRunner(app, Provider(CodexCliConfig()), CONFIG).run(viewer, ids)
    assert result.acknowledged
