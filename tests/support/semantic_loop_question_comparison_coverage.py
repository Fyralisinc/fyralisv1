"""Shared scenario builders; contains no test cases."""

from fyralis.foundation import FrozenClock, RunId
from fyralis.retrieval import BootstrapMode, BootstrapRequest, PostgresRetrieval, RetrievalBudget
from fyralis.semantic_loop import PostgresObjectLocalStateStore, PostgresRunJournal
from fyralis.semantic_loop.object_states import (
    ObjectLocalStateFormationContext,
    make_object_local_state_entry_effect,
    make_object_local_state_entry_mutation,
)
from tests.retrieval.conftest import bind_objects, commit_evidence, principal, register_object
from tests.support.semantic_loop_object_states import _start_run

QUESTION = (
    "Compare January review durations for projects with assigned and unassigned rollback owners."
)


def _seed_cases(
    connection_factory,
    instant,
    evidence_ledger,
    object_registry,
    tenant,
    *,
    missing=False,
    private=False,
    oversized=False,
    mixed_periods=False,
):
    retrieval = PostgresRetrieval(connection_factory)
    store = PostgresObjectLocalStateStore(connection_factory, clock=FrozenClock(instant))
    journal = PostgresRunJournal(connection_factory, clock=FrozenClock(instant))
    for index, name in enumerate(
        ("Aster", "Birch", "Cedar", "Dune", "Elm", "Fir", "Secret")
        if private
        else ("Aster", "Birch", "Cedar", "Dune", "Elm", "Fir")
    ):
        compartments = ("leadership",) if name == "Secret" else ()
        viewer = principal(tenant, *compartments)
        obj = register_object(object_registry, tenant, name, f"coverage-{index}")
        facts = [
            (
                "January review rollback ownership",
                f"{name} had {'no ' if index < 3 else ''}rollback owner assigned "
                "at January review entry.",
            ),
            (
                "January review duration",
                f"{name}'s January review lasted {index + 3 if index < 3 else 0} days.",
            ),
            ("January review entry date", f"{name} entered review on January 1."),
            ("January review outcome", f"{name}'s January review was approved."),
            (
                "January review historical status",
                f"{name}'s review was pending at January 1 entry.",
            ),
        ]
        if mixed_periods and name == "Cedar":
            facts.extend(
                (
                    ("February review duration", "Cedar's February review lasted 0 days."),
                    (
                        "January review duration disputed report",
                        "A competing report puts Cedar's January review at 7 days; "
                        "it is unresolved.",
                    ),
                )
            )
        if missing and name == "Cedar":
            facts.pop(1)
            facts[2] = (
                "January review outcome",
                "Cedar's January review remains pending; no duration is known.",
            )
        if oversized:
            facts[0] = (facts[0][0], facts[0][1] + " Detailed ownership qualification." * 35)
        evidence = commit_evidence(
            evidence_ledger,
            tenant,
            source=f"coverage-{index}",
            item="review",
            content=" ".join(text for _, text in facts),
            compartments=frozenset(compartments),
        )
        bind_objects(object_registry, evidence, (obj,), viewer)
        run = f"coverage-seed-{index}"
        context = _start_run(retrieval, journal, tenant, viewer, evidence, run)
        target = store.load(tenant, viewer, context.snapshot, (obj.object_id,)).targets[0]
        mutations = tuple(
            make_object_local_state_entry_mutation(
                operation_ordinal=n,
                operation="add",
                dimension=dimension,
                entry_id=f"case-{index}-dimension-{n}",
                entry_version=1,
                entry_version_id=f"case-{index}-dimension-{n}-v1",
                statement=text,
                basis_evidence_ids=(evidence.evidence_id,),
                grounded_object_ids=(obj.object_id,),
                predecessor_version_id=None,
                close_disposition=None,
                close_reason=None,
            )
            for n, (dimension, text) in enumerate(facts, 1)
        )
        store.apply_effects(
            tenant,
            RunId(run),
            viewer,
            (
                make_object_local_state_entry_effect(
                    effect_ordinal=1,
                    object_id=obj.object_id,
                    expected_object_version=target.object_version,
                    expected_state_version=0,
                    expected_prior_effect_digest=None,
                    supporting_evidence_ids=(evidence.evidence_id,),
                    grounded_object_ids=(obj.object_id,),
                    entry_mutations=mutations,
                    active_entry_version_ids=tuple(m.entry_version_id for m in mutations),
                    access_scope_digest=context.snapshot.access_scope_digest,
                    formation_context=ObjectLocalStateFormationContext(
                        turn_request_digest="9" * 64,
                        model_evidence_ids=(evidence.evidence_id,),
                        trigger_evidence_ids=(evidence.evidence_id,),
                    ),
                ),
            ),
        )
    viewer = principal(tenant)
    context = retrieval.bootstrap(
        tenant,
        viewer,
        BootstrapRequest(
            mode=BootstrapMode.ANSWER,
            scope_id=RunId("coverage-question"),
            question=QUESTION,
            budget=RetrievalBudget(max_results=1),
        ),
    )
    return store, viewer, context
