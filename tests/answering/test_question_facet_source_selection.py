"""Scope source selection to each learned facet, using the actual hydration producer."""

from types import SimpleNamespace

import pytest

from fyralis.foundation import HandleKind, ObjectId, PrincipalContext
from fyralis.retrieval import BootstrapMode, ContextTrigger, EvidenceHydration, make_run_handle
from fyralis.semantic_loop import (
    RunCapability,
    RunMode,
    SemanticExecutionConfig,
    SemanticLoop,
    SemanticRunRequest,
)
from tests.support.providers_codex_cli import _request


@pytest.mark.parametrize("reverse_hydration", [False, True])
def test_broad_source_vocabulary_cannot_displace_a_direct_nominated_facet(reverse_hydration):
    base = _request().context
    company, finance = ObjectId("company"), ObjectId("finance")
    context = base.model_copy(
        update={
            "mode": BootstrapMode.ANSWER,
            "trigger": ContextTrigger(
                mode=BootstrapMode.ANSWER,
                question="Compare the original launch readiness and partner planning records.",
            ),
            "visible_evidence": (),
            "budget_report": base.budget_report.model_copy(
                update={
                    "max_results": 3,
                    "max_characters": 512,
                }
            ),
        }
    )
    principal = PrincipalContext(
        tenant_id=context.tenant_id,
        principal_id="selection-reader",
        policy_version=1,
    )
    facts = (
        (finance, "finance", "Finance budget", "Finance budget awaits spending approval."),
        (
            company,
            "coordination",
            "Release coordination",
            "Release coordination belongs to Rowan; gate adoption remains unconfirmed.",
        ),
        (
            company,
            "prototype",
            "Supplier cost tracker",
            "Supplier cost tracker prototype lives privately; shared billing is unresolved.",
        ),
        (company, "policy", "Incident policy", "Incident policy is drafted."),
    )
    entries = tuple(
        SimpleNamespace(
            entry_version_id=key,
            dimension=dimension,
            statement=statement,
            full_support_evidence_ids=(key,),
            corroborating_evidence_ids=(),
        )
        for _, key, dimension, statement in facts
    )
    objects = tuple(
        base.resolved_objects[0].model_copy(
            update={
                "handle": make_run_handle(
                    context.tenant_id, context.snapshot, HandleKind.OBJECT, owner
                ),
                "canonical_name": str(owner),
            }
        )
        for owner in (company, finance)
    )
    originals = []
    for owner, key, dimension, statement in facts:
        content = dimension + ". " + statement
        if key == "policy":
            # This is an index of the other topics, not their status evidence. Global
            # vocabulary novelty used to mistake these words for broader coverage.
            content += " Index vocabulary only: " + " ".join(
                row[2] + " " + row[3] for row in facts[:3]
            )
        originals.append(
            base.visible_evidence[0].model_copy(
                update={
                    "handle": make_run_handle(
                        context.tenant_id, context.snapshot, HandleKind.EVIDENCE, key
                    ),
                    "content": content,
                    "bound_object_handles": (
                        next(obj.handle for obj in objects if obj.canonical_name == str(owner)),
                    ),
                }
            )
        )
    hydration = EvidenceHydration(
        evidence=tuple(reversed(originals)) if reverse_hydration else tuple(originals),
        objects=objects,
        sources=base.source_context,
    )

    class Hydrator:
        calls = 0

        def hydrate_evidence(self, tenant, reader, snapshot, evidence_ids):
            self.calls += 1
            assert (tenant, reader, snapshot) == (context.tenant_id, principal, context.snapshot)
            assert evidence_ids == tuple(row[1] for row in facts)
            return hydration

    discovered = SimpleNamespace(
        targets=tuple(
            SimpleNamespace(
                object_id=owner,
                current=SimpleNamespace(
                    active_entries=tuple(
                        entry
                        for entry, fact in zip(entries, facts, strict=True)
                        if fact[0] == owner
                    )
                ),
            )
            for owner in (company, finance)
        ),
        discovered_entries=(),
    )
    request = SemanticRunRequest(
        tenant_id=context.tenant_id,
        semantic_run_id=context.snapshot.scope_id,
        principal=principal,
        mode=RunMode.QUESTION,
        capabilities=frozenset({RunCapability.SEARCH, RunCapability.ANSWER}),
        context=context,
        question_state_entry_version_ids=tuple(row[1] for row in facts),
        config=SemanticExecutionConfig(
            product_question=True,
            bootstrap_max_characters=512,
            search_max_results=3,
        ),
    )
    hydrator = Hydrator()
    loop = object.__new__(SemanticLoop)
    loop._evidence_hydrator = hydrator
    selected = loop._hydrate_discovered_state(request, context, discovered)
    assert hydrator.calls == 1
    assert {item.handle for item in selected.visible_evidence} == {
        item.handle for item in originals[:3]
    }
    assert len(selected.visible_evidence) == 3
    assert sum(len(item.content) for item in selected.visible_evidence) <= 512
    assert all(item in originals for item in selected.visible_evidence)
    assert selected.retrieval_coverage.truncated
