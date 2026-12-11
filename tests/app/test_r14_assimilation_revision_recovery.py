"""Exercise the routed Assimilation ceiling and current source custody after restart."""

import asyncio
import json
from datetime import timedelta

import pytest

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.connectors import normalize_document
from fyralis.evidence import DocumentBlock, DocumentBlockKind, EvidenceKind
from fyralis.foundation import FrozenClock, PostgresSessionLocks, SourceInstanceId
from fyralis.objects import BindEvidenceRequest, Mention, ObjectKind
from fyralis.semantic_loop import (
    NoChangeCall,
    RunCapability,
    RunMode,
    SemanticTurnResponse,
    StateEntryAdd,
    StateEntryEpistemicForm,
    StateEntryKeep,
    UpdateObjectStateCall,
)
from fyralis.workflows import AssimilationEventConflict
from tests.app.test_database_transactions import host_pools as host_pools
from tests.evidence.conftest import candidate, source_descriptor
from tests.evidence.test_document_store import _entitlement, _occurrence, _prior
from tests.product.test_goal_work_recovery_journey import BrowserRoutes
from tests.retrieval.conftest import principal, register_object

BOUND = 100
PROJECT = "Project Astra"
REMOVED = "Project Astra can use temporary approval."
RETAINED = "Project Astra requires a signed release record."
OLD_TIMING = "Project Astra safety checks are due Monday."
NEW_TIMING = "Project Astra safety checks are now due Thursday."
NEW_OWNER = "Project Astra has an independent approval owner."
TICKET = "Project Astra approved the public rollout."
CLAIMS = {
    REMOVED: "When can temporary approval be used?",
    RETAINED: "What signed record is needed?",
    OLD_TIMING: "When were the initial safety checks due?",
    NEW_TIMING: "When are the corrected safety checks due?",
    NEW_OWNER: "Who approves the change?",
    TICKET: "Was a public rollout recorded?",
}


@pytest.fixture
def pooled_company(host_pools):
    data_pool, lock_pool = host_pools
    return data_pool.connection, PostgresSessionLocks(lock_pool.connection)


class InterruptPublication:
    def hit(self, stage):
        if stage == "after_semantic_outcome":
            raise RuntimeError("lost wide Assimilation acknowledgement")


class PublishIssuedClaims:
    def __init__(self):
        self.contacts = []
        self.repairs = []

    def deliberate(self, turn):
        assert turn.mode == RunMode.ASSIMILATE
        if turn.repair_scope is not None:
            self.repairs.append(
                [issue.model_dump(mode="json") for issue in turn.repair_scope.issues]
            )
        assert turn.repair_scope is None, turn.repair_scope
        members = {
            item.handle: item
            for item in turn.context.visible_evidence
            if item.handle in turn.context.trigger.evidence_handles
        }
        assert members.keys() == set(turn.context.trigger.evidence_handles)
        self.contacts.append(tuple(sorted(item.content for item in members.values())))
        claims = []
        owner = None
        for text, dimension in CLAIMS.items():
            for item in members.values():
                if text not in item.content:
                    continue
                (bound,) = item.bound_object_handles
                assert owner is None or owner == bound
                owner = bound
                claims.append(
                    StateEntryAdd(
                        dimension=dimension,
                        statement=text,
                        epistemic_form=StateEntryEpistemicForm.ATTRIBUTED_REPORT,
                        basis_evidence_handles=(item.handle,),
                    )
                )
        if owner is None:
            return SemanticTurnResponse(calls=(NoChangeCall(reason="No material changes."),))
        required = set(turn.required_state_review_entry_handles)
        kept = tuple(
            StateEntryKeep(
                entry=entry.entry, reason="This source leaves that observation unchanged."
            )
            for state in turn.object_local_states
            if state.object_handle == owner
            for entry in state.entries
            if entry.entry in required
        )
        return SemanticTurnResponse(
            calls=(UpdateObjectStateCall(object=owner, add=tuple(claims), keep=kept),)
        )


def attributed(text):
    return "Attributed report: " + text


def _blocks(conditions):
    return tuple(
        block
        for title, text in conditions.items()
        for block in (
            DocumentBlock(
                kind=DocumentBlockKind.HEADING,
                text=title,
                heading_level=1,
                native_block_id=f"head-{title}",
            ),
            DocumentBlock(kind=DocumentBlockKind.PARAGRAPH, text=text, native_block_id=title),
        )
    )


def test_mixed_intake_recovers_exact_publication_and_cold_opens_current_originals(
    pooled_company,
    tenant,
    instant,
    tmp_path,
):
    connection_factory, locks = pooled_company
    model = PublishIssuedClaims()
    viewer = principal(tenant)

    def open_runtime(at, *, fault=None, provider=model):
        return compose_runtime(
            connection_factory,
            provider,
            clock=FrozenClock(at),
            assimilation_batch_size=BOUND,
            assimilation_fault_injector=fault,
            session_locks=locks,
            normal_write_capabilities=frozenset({RunCapability.OBJECT_STATE}),
        )

    app = open_runtime(instant, fault=InterruptPublication())
    assert app.assimilation.batch_target_size == BOUND
    registry = app.objects
    project = register_object(registry, tenant, PROJECT, "object-astra")
    operator = register_object(
        registry,
        tenant,
        "Release operator",
        "release-operator",
        kind=ObjectKind.PERSON,
    )
    company = register_object(
        registry,
        tenant,
        "Astra release company",
        "release-company",
        kind=ObjectKind.ORGANIZATION,
    )

    def bind_markers(records):
        for item in records:
            content = item.candidate.content
            if not any(text in content for text in CLAIMS):
                continue
            target = project
            name = target.canonical_name
            offset = content.index(name)
            mutation = app.objects.bind(
                BindEvidenceRequest(
                    tenant_id=tenant,
                    evidence_id=item.evidence_id,
                    mention=Mention(text=name, start=offset, end=offset + len(name)),
                    principal=viewer,
                    resolver_version="exact-v1",
                ),
                "bind-" + item.evidence_id,
            )
            assert mutation.binding is not None
            assert mutation.binding.object_ids == (target.object_id,)

    original_conditions = {
        "record": RETAINED,
        "temporary": REMOVED,
        "schedule": OLD_TIMING,
        **{
            f"checkpoint-{i:02}": f"Release checkpoint {i:02} belongs to region {i % 4}."
            for i in range(33)
        },
    }
    app.evidence.register_source(source_descriptor(tenant, "docs"))

    def document(conditions, revision, *, prior=None):
        predecessor = None if revision == 1 else f"r{revision - 1}"
        occurrence = _occurrence(
            tenant,
            _blocks(conditions),
            revision=f"r{revision}",
            predecessor=predecessor,
            entitlement=_entitlement(
                principals=(str(viewer.principal_id),),
                observed_at=instant + timedelta(minutes=revision),
            ),
        )
        return normalize_document(occurrence, prior_sections=() if prior is None else _prior(prior))

    r1 = document(original_conditions, 1)
    initial_doc = app.evidence.append_document_revision(r1, "first-document")
    assert app.evidence.append_document_revision(r1, "first-document") == initial_doc
    assert len(initial_doc.inserted_evidence) == 36
    [document_route] = app.document_routes.run_once(tenant, "release-documents")
    assert len(document_route.members) == 36
    assert not app.document_routes.run_once(tenant, "duplicate-documents")
    bind_markers(initial_doc.inserted_evidence)

    records = []
    for source, kind, subject in (
        ("tickets", EvidenceKind.TICKET, "readiness assessment"),
        ("decisions", EvidenceKind.EVENT, "policy outcome"),
        ("messages", EvidenceKind.MESSAGE, "staff handoff"),
        ("checks", EvidenceKind.EVENT, "coverage measurement"),
    ):
        app.evidence.register_source(source_descriptor(tenant, source))
        for site in range(16):
            key = f"site-{site:02}"
            text = (
                TICKET
                if (source, site) == ("tickets", 0)
                else f"Site {site:02} posted {subject} {site * 3 + len(source)}."
            )
            original = candidate(tenant, source, key, "r2", order=2, content=text).model_copy(
                update={"kind": kind},
            )
            delivery = f"{source}-{key}"
            receipt = app.evidence.append(original, delivery)
            if text == TICKET:
                assert app.evidence.append(original, delivery) == receipt
                delayed = candidate(
                    tenant,
                    source,
                    key,
                    "r1",
                    order=1,
                    content="Obsolete public rollout proposal had no approval.",
                )
                stale = app.evidence.append(delayed, "late-revision").evidence
                head = app.evidence.head(tenant, SourceInstanceId(source), key)
                assert head.evidence_id == receipt.evidence.evidence_id
                assert app.evidence.get(tenant, stale.evidence_id, viewer) == stale
            records.append(receipt.evidence)
    bind_markers(records)
    older = {item.evidence_id for item in (*records, *initial_doc.inserted_evidence)}
    assert len(older) == BOUND

    tail = app.evidence.append(
        candidate(
            tenant,
            "tickets",
            "late",
            "r1",
            order=1,
            content="Site Central recorded a calibration handoff for next week.",
        ),
        "late-ticket",
    ).evidence

    def routes():
        with connection_factory() as connection:
            return {
                evidence: (event, status)
                for evidence, event, status in connection.execute(
                    "SELECT evidence_id,event_id,status FROM evidence.route_outbox "
                    "WHERE tenant_id=%s",
                    (tenant,),
                ).fetchall()
            }

    def state():
        with connection_factory() as connection:
            return connection.execute(
                "SELECT statement,entry_version_id,basis_evidence_ids,formation_mode "
                "FROM semantic_runs.object_local_state_entry_versions WHERE tenant_id=%s "
                "ORDER BY statement,entry_version",
                (tenant,),
            ).fetchall()

    before = routes()
    assert set(before) == older | {tail.evidence_id}
    assert {status for _, status in before.values()} == {"pending"}
    frozen = tuple(before[evidence][0] for evidence in sorted(older))
    with pytest.raises(ValueError, match="exceeds the configured batch size"):
        app.assimilation.run_frozen_batch(
            tenant, viewer, "overflow", (*frozen, before[tail.evidence_id][0])
        )
    assert not model.contacts and not state() and routes() == before

    with pytest.raises(RuntimeError, match="lost wide Assimilation acknowledgement"):
        app.assimilation.run_frozen_batch(tenant, viewer, "original-batch", frozen)
    cut_state = state()
    assert {row[0] for row in cut_state} == set(
        map(attributed, (RETAINED, REMOVED, OLD_TIMING, TICKET))
    )
    assert tuple(map(len, model.contacts)) == (BOUND,)
    assert all("Obsolete public rollout" not in text for text in model.contacts[0])
    interrupted = routes()
    assert {interrupted[evidence][1] for evidence in older} == {"processing"}
    assert interrupted[tail.evidence_id][1] == "pending"
    with pytest.raises(AssimilationEventConflict):
        open_runtime(instant).assimilation.run_frozen_batch(tenant, viewer, "too-early", frozen)
    assert state() == cut_state and tuple(map(len, model.contacts)) == (BOUND,)

    recovered_at = instant + app.workflow_lease_duration + timedelta(seconds=1)
    app = open_runtime(recovered_at)
    recovered = app.assimilation.run_frozen_batch(
        tenant,
        viewer,
        "rebuild-first-batch",
        tuple(reversed(frozen)),
    )
    assert recovered.acknowledged and recovered.replayed and recovered.batch.status == "complete"
    assert {member.evidence_id for member in recovered.batch.members} == older
    assert {
        observed.evidence_id for observed in recovered.batch.terminal_outcome.trigger_accounting
    } == older
    assert state() == cut_state and tuple(map(len, model.contacts)) == (BOUND,)
    assert not app.assimilation.run_once(tenant, viewer, "partial-without-drain")
    [last] = app.assimilation.run_once(tenant, viewer, "drain-tail", drain=True)
    assert last.acknowledged and last.batch.status == "complete", model.repairs
    assert tuple(member.evidence_id for member in last.batch.members) == (tail.evidence_id,)
    assert tuple(map(len, model.contacts)) == (BOUND, 1)

    class StoredAnswersOnly:
        calls = 0

        def deliberate(self, _):
            self.calls += 1
            raise AssertionError("The selected stored answer must not call synthesis")

    stored_only = StoredAnswersOnly()

    def signed(at):
        return BrowserRoutes(
            open_runtime(at, provider=stored_only),
            GoalHostPolicy(
                principal=viewer,
                actor_object_id=operator.object_id,
                product_goal_owner_object_ids=frozenset({company.object_id}),
            ),
            tmp_path,
        )

    def answer(reader, statement, key):
        version = next(row[1] for row in state() if row[0] == attributed(statement))

        async def ask():
            code, _, body = await reader.send(
                "POST",
                "/api/ask",
                {
                    "request_id": key,
                    "question": CLAIMS[statement],
                    "state_entry_version_id": version,
                },
            )
            if code == 202:
                code, _, body = await reader.send(
                    "GET", f"/api/ask/{body['conversation_id']}/events"
                )
            assert code == 200 and body["status"] == "completed", body
            return body

        return asyncio.run(ask())

    old_view = signed(recovered_at)
    old_claim = answer(old_view, REMOVED, "ask-before-removal")
    (removed_source,) = old_claim["segments"][0]["citations"]
    removed_id = removed_source["evidence_id"]
    assert REMOVED in old_view.request("GET", f"/api/evidence/{removed_id}")["content"]

    prior = app.evidence.document_manifest(
        tenant,
        SourceInstanceId("docs"),
        "operating-plan",
        viewer,
    )
    revised = dict(original_conditions)
    revised.pop("temporary")
    revised["schedule"] = NEW_TIMING
    revised["owner"] = NEW_OWNER
    r2 = document(revised, 2, prior=prior)
    revised_doc = app.evidence.append_document_revision(r2, "corrected-document")
    assert app.evidence.append_document_revision(r2, "corrected-document") == revised_doc
    assert (revised_doc.changed_sections, revised_doc.removed_sections) == (1, 1)
    assert len(revised_doc.inserted_evidence) == 2
    bind_markers(revised_doc.inserted_evidence)
    [correction] = app.document_routes.run_once(tenant, "corrected-documents")
    assert sorted(member.change_kind for member in correction.members) == [
        "added",
        "changed",
        "removed",
    ]
    current_manifest = app.evidence.document_manifest(
        tenant, SourceInstanceId("docs"), "operating-plan", viewer
    )
    assert current_manifest.revision_key == "r2"
    assert {section.evidence_id for section in current_manifest.sections} == (
        {section.evidence_id for section in prior.sections}
        - {member.old_evidence_id for member in correction.members if member.old_evidence_id}
        | {item.evidence_id for item in revised_doc.inserted_evidence}
    )
    [ready] = app.assimilation.run_once(tenant, viewer, "corrected-claims", drain=True)
    assert ready.acknowledged and ready.batch.status == "complete"
    assert ready.batch.terminal_outcome
    assert tuple(map(len, model.contacts)) == (BOUND, 1, 2)
    corrected = signed(recovered_at)
    current = answer(corrected, NEW_TIMING, "ask-corrected-section")
    (current_fact,) = current["segments"]
    assert current_fact["text"] == attributed(NEW_TIMING)
    (current_source,) = current_fact["citations"]
    assert (
        NEW_TIMING
        in corrected.request(
            "GET",
            f"/api/evidence/{current_source['evidence_id']}",
        )["content"]
    )
    assert (
        signed(recovered_at).request("GET", f"/api/ask/{current['conversation_id']}")["segments"]
        == current["segments"]
    )
    assert answer(corrected, RETAINED, "ask-unchanged")["segments"][0]["text"] == attributed(
        RETAINED
    )
    assert stored_only.calls == 0
    settled = routes()
    assert len(settled) == BOUND + 3
    assert {status for _, status in settled.values()} == {"published"}
    assert not app.assimilation.run_once(tenant, viewer, "final-empty", drain=True)
    expected_basis = {
        attributed(statement): [item.evidence_id]
        for item in (
            *initial_doc.inserted_evidence,
            *records,
            *revised_doc.inserted_evidence,
        )
        for statement in CLAIMS
        if statement in item.candidate.content
    }
    published = state()
    assert len(published) == len(CLAIMS) and {row[3] for row in published} == {"observed"}
    assert {text: bases for text, _, bases, _ in published} == expected_basis
    (tmp_path / "assimilation-stress-proof.json").write_text(
        json.dumps(
            {
                "configured_batch_limit": BOUND,
                "first_exact_batch_size": len(recovered.batch.members),
                "provider_trigger_counts": list(map(len, model.contacts)),
                "first_batch_state_write_count": len(cut_state),
                "state_basis": {text: bases for text, _, bases, _ in state()},
                "published_routes": len(settled),
                "storage_fault": "after_semantic_outcome",
                "removed_document_sections": revised_doc.removed_sections,
                "signed_correction_cold_reopened": NEW_TIMING,
                "physical_provider_contacts": 0,
            },
            indent=2,
            sort_keys=True,
        )
        + "\n"
    )
