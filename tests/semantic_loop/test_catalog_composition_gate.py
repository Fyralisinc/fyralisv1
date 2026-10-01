"""Real catalog -> scoped lookup -> host coverage -> canonical admission."""

import pytest

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import _complete_investigation_review_ids
from fyralis.foundation import FrozenClock, RunId
from fyralis.providers import ScriptedProvider
from fyralis.retrieval import BootstrapMode, BootstrapRequest
from fyralis.semantic_loop import RunCapability, RunMode, SemanticRunRequest
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.semantic_loop.test_investigations import _open_effect, _run


@pytest.mark.parametrize("count", [0, 1, 19, 20, 21, 27, 49, 50, 51])
def test_real_catalog_paging_and_admission_agree(connection_factory, tenant, instant, count):
    app = compose_runtime(connection_factory, ScriptedProvider(()), clock=FrozenClock(instant))
    viewer = principal(tenant)
    owner = register_object(app.objects, tenant, "Atlas", "catalog-owner")
    seed = commit_evidence(
        app.evidence,
        tenant,
        source="catalog",
        item="seed",
        content="Atlas has unresolved launch dependencies.",
    )
    bind_objects(app.objects, seed, (owner,), viewer)
    _run(app.retrieval, app.journal, tenant, viewer, seed, "catalog-seed")
    effects = tuple(
        _open_effect(
            question=f"What blocks Atlas launch scenario {i}?",
            resolution_need=f"Atlas launch dependency decision for scenario {i}.",
            focus_object_ids=(owner.object_id,),
            seed_evidence_ids=(seed.evidence_id,),
            effect_ordinal=i + 1,
            novelty_reason=f"Independent scenario {i}.",
        )
        for i in range(count)
    )
    app.investigations.apply_effects(
        tenant,
        RunId("catalog-seed"),
        effects,
        (),
        max_open=100,
        inactivity_window=5000,
    )
    # A physically open but logically expired row must be invisible in every read
    # phase, even before canonical publication persists its expiration.
    expired = app.investigations.apply_effects(
        tenant,
        RunId("catalog-seed"),
        (
            _open_effect(
                question="What blocks Atlas obsolete launch?",
                resolution_need="Atlas obsolete launch decision.",
                focus_object_ids=(owner.object_id,),
                seed_evidence_ids=(seed.evidence_id,),
                effect_ordinal=count + 1,
                novelty_reason="Historical distinct decision.",
            ),
        ),
        (),
        max_open=100,
        inactivity_window=5000,
    ).opened_investigation_ids
    with connection_factory() as connection:
        connection.execute(
            "UPDATE semantic_runs.investigations SET expires_after_evidence_sequence=1 "
            "WHERE tenant_id=%s AND investigation_id=ANY(%s)",
            (str(tenant), list(expired)),
        )
        connection.commit()
    trigger = commit_evidence(
        app.evidence,
        tenant,
        source="catalog",
        item="current",
        content="Atlas has current unresolved launch dependencies.",
    )
    bind_objects(app.objects, trigger, (owner,), viewer)
    context = app.retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ASSIMILATION,
            scope_id=RunId("catalog-review"),
            trigger_evidence_id=trigger.evidence_id,
        ),
    )
    request = SemanticRunRequest(
        tenant_id=tenant,
        principal=viewer,
        semantic_run_id=RunId("catalog-review"),
        mode=RunMode.ASSIMILATE,
        context=context,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.MEMORY_EDIT}),
    )
    catalog = app.semantic_loop.initial_investigation_catalog(request)
    assert catalog["total"] == count
    assert catalog["complete"] == (count <= 50)
    assert len(catalog["items"]) == (count if count <= 50 else 0)
    owner_handle = next(
        o.handle.token for o in context.resolved_objects if o.canonical_name == "Atlas"
    )
    opening = {
        "question": "What blocks Atlas launch final review?",
        "resolution_need": "Atlas launch dependency decision for final review.",
        "focus_objects": [owner_handle],
        "reviewed_investigation_ids": [],
        "novelty_reason": "The final review requires its own decision.",
    }

    def lookup(payload):
        return app.semantic_loop.lookup_investigations(request, payload)

    # The default tool page stays small. The host's complete-catalog path must
    # deliberately request enough for the catalog it already delivered.
    page = lookup(opening)
    assert len(page["items"]) == min(20, count)
    assert page["next_offset"] == (20 if count > 20 else None)
    _complete_investigation_review_ids(
        {"response": {"open_investigations": [opening]}}, catalog, lookup
    )
    if count > 50:
        assert opening["reviewed_investigation_ids"] == []
        # Incomplete first-call catalogs require actual tool pagination. Never
        # manufacture review credit for entries not delivered to the model.
        while True:
            opening["reviewed_investigation_ids"].extend(
                i["investigation_id"] for i in page["items"]
            )
            if page["next_offset"] is None:
                break
            page = lookup({**opening, "offset": page["next_offset"]})
    assert len(set(opening["reviewed_investigation_ids"])) == count
    effect = _open_effect(
        question=opening["question"],
        resolution_need=opening["resolution_need"],
        focus_object_ids=(owner.object_id,),
        seed_evidence_ids=(seed.evidence_id,),
        reviewed_investigation_ids=tuple(opening["reviewed_investigation_ids"]),
        novelty_reason=opening["novelty_reason"],
    )
    app.investigations.validate_opening(
        tenant,
        viewer,
        effect,
        evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
        snapshot=context.snapshot,
        exclude_investigation_ids=expired,
    )
    if count:
        with pytest.raises(ValueError, match="review"):
            app.investigations.validate_opening(
                tenant,
                viewer,
                effect.model_copy(update={"reviewed_investigation_ids": ()}),
                evidence_cutoff_sequence=context.snapshot.evidence_cutoff_sequence,
                snapshot=context.snapshot,
                exclude_investigation_ids=expired,
            )

    _run(app.retrieval, app.journal, tenant, viewer, trigger, "catalog-review")

    def apply():
        return app.investigations.apply_effects(
            tenant,
            RunId("catalog-review"),
            (effect,),
            (),
            max_open=100,
            inactivity_window=5000,
            expired_investigation_ids=expired,
            principal=viewer,
            snapshot=context.snapshot,
        )

    # Expiration and new openings share the publication transaction.
    with pytest.raises(RuntimeError, match="rollback"), app.database_scope.publication():
        apply()
        raise RuntimeError("rollback")
    with connection_factory() as connection:
        assert (
            connection.execute(
                "SELECT status FROM semantic_runs.investigations WHERE tenant_id=%s "
                "AND investigation_id=%s",
                (str(tenant), expired[0]),
            ).fetchone()[0]
            == "open"
        )
    receipt = apply()
    assert receipt.expired_investigation_ids == expired
    assert receipt.open_investigation_backlog == count + 1
    assert apply() == receipt
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT status,closed_by_run FROM semantic_runs.investigations WHERE tenant_id=%s "
            "AND investigation_id=%s",
            (str(tenant), expired[0]),
        ).fetchone() == ("expired", "catalog-review")
