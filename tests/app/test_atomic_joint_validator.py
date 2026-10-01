"""The new native contract publishes one accepted joint decision atomically."""

import copy
import json
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from fyralis.app.shared_identity_batch import (
    SharedIdentityBatchRunner,
    _BatchSession,
    _canonical_repair_feedback,
    _complete_investigation_review_ids,
    _identity_issue_targets,
    _IdentityTargetErrors,
    _link_initial_candidates,
    _localize_semantic_feedback,
    _validation_targets,
)
from fyralis.foundation import EvidenceId, HandleKind, TenantId
from fyralis.providers import IdentityBatchLookup, IdentityWireBatchDecisions
from fyralis.retrieval import make_run_handle
from fyralis.semantic_loop import (
    RunCapability,
    SemanticHostDefect,
    SemanticLoop,
    reconciliation_request,
)
from fyralis.semantic_loop.belief_reconciliation import JointResponsePathError
from fyralis.semantic_loop.errors import LocalProposalRepairError
from fyralis.semantic_loop.types import (
    NoChangeCall,
    SemanticIssue,
    SemanticRepairScope,
    SemanticToolName,
)
from tests.retrieval.conftest import register_object
from tests.support.app_shared_identity_batch import CONFIG, counts, staged
from tests.support.providers_shared_identity_core import final


def test_first_call_catalog_covers_21_open_investigations_and_scoped_review() -> None:
    items = tuple(
        SimpleNamespace(
            investigation_id=f"existing-{index}",
            question=f"Question {index}",
            resolution_need=f"Resolution {index}",
            access_compartments=(),
        )
        for index in range(21)
    )
    store = SimpleNamespace(
        search_open=lambda *args, **kwargs: SimpleNamespace(
            items=items[: kwargs["limit"]],
            total=len(items),
            next_offset=kwargs["limit"] if kwargs["limit"] < len(items) else None,
        )
    )
    loop = SimpleNamespace(
        _investigation_store=store,
        _projected_expired_investigation_ids=lambda request: (),
    )
    request = SimpleNamespace(
        tenant_id="tenant",
        principal=SimpleNamespace(),
        context=SimpleNamespace(snapshot=SimpleNamespace(evidence_cutoff_sequence=100)),
    )
    catalog = SemanticLoop.initial_investigation_catalog(loop, request)
    assert catalog["complete"] is True
    assert catalog["total"] == len(catalog["items"]) == 21

    opening = {
        "question": "A distinct question",
        "resolution_need": "A distinct resolution",
        "focus_objects": [],
        "reviewed_investigation_ids": [],
        "novelty_reason": "A distinct resolution is needed.",
    }
    proposal = {"response": {"open_investigations": [opening]}}
    _complete_investigation_review_ids(
        proposal,
        catalog,
        lambda _: {
            "items": [{"investigation_id": item.investigation_id} for item in items[:18]],
            "total": 18,
            "next_offset": None,
        },
    )
    assert opening["reviewed_investigation_ids"] == [item.investigation_id for item in items[:18]]


def test_complete_first_call_inquiry_catalog_supplies_review_coverage() -> None:
    opening = {
        "question": "What blocks public testnet access?",
        "resolution_need": "A decision on public testnet access.",
        "focus_objects": ["O1"],
        "reviewed_investigation_ids": ["unavailable-global-match"],
        "novelty_reason": "This needs a distinct access decision.",
    }
    proposal = {"response": {"open_investigations": [opening]}}
    catalog = {
        "complete": True,
        "items": [
            {
                "investigation_id": "existing-1",
                "question": "Did a partner commit to public testnet access?",
                "resolution_need": "Evidence of partner support for public testnet access.",
                "access_compartments": [],
            }
        ],
    }
    calls = []

    def scoped_lookup(payload):
        calls.append(payload)
        return {
            "items": [{"investigation_id": "existing-1"}],
            "total": 1,
            "next_offset": None,
        }

    _complete_investigation_review_ids(proposal, catalog, scoped_lookup)
    assert opening["reviewed_investigation_ids"] == ["existing-1"]
    assert calls == [
        {
            "question": opening["question"],
            "resolution_need": opening["resolution_need"],
            "focus_objects": ["O1"],
            "limit": 50,
        }
    ]

    opening["reviewed_investigation_ids"] = []
    _complete_investigation_review_ids(proposal, {**catalog, "complete": False}, scoped_lookup)
    assert opening["reviewed_investigation_ids"] == []
    assert len(calls) == 1

    with pytest.raises(SemanticHostDefect, match=r"unissued_ids=.*not-issued-to-model"):
        _complete_investigation_review_ids(
            proposal,
            catalog,
            lambda _: {
                "items": [{"investigation_id": "not-issued-to-model"}],
                "total": 1,
                "next_offset": None,
            },
        )


def test_complete_catalog_host_review_reads_past_scoped_default_page() -> None:
    identifiers = [f"existing-{index}" for index in range(27)]
    proposal = {
        "response": {
            "open_investigations": [
                {
                    "question": "New question",
                    "resolution_need": "New decision",
                    "focus_objects": [],
                }
            ]
        }
    }
    catalog = {
        "complete": True,
        "items": [{"investigation_id": identifier} for identifier in identifiers],
    }

    def lookup(payload: dict[str, object]) -> dict[str, object]:
        limit = int(payload.get("limit", 20))
        return {
            "items": [{"investigation_id": identifier} for identifier in identifiers[:limit]],
            "next_offset": limit if limit < len(identifiers) else None,
        }

    _complete_investigation_review_ids(proposal, catalog, lookup)
    assert (
        proposal["response"]["open_investigations"][0]["reviewed_investigation_ids"] == identifiers
    )


def test_canonical_repair_feedback_preserves_precise_runtime_issue() -> None:
    call = NoChangeCall(reason="No supported change")
    scope = SemanticRepairScope(
        original_ordinals=(9,),
        invalid_calls=(call,),
        issues=(SemanticIssue(code="call_9:invalid_investigation_request[unavailable]"),),
        allowed_replacement_tools=(SemanticToolName.NO_CHANGE,),
    )
    feedback = _canonical_repair_feedback(SimpleNamespace(repair_scope=scope))
    assert feedback == {
        "code": "canonical_semantic_repair",
        "path": "response",
        "issues": ["call_9:invalid_investigation_request[unavailable]"],
        "invalid_calls": [{"ordinal": 9, "call": call.model_dump(mode="json")}],
    }
    with pytest.raises(SemanticHostDefect, match="unexpected_runtime_continuation"):
        _canonical_repair_feedback(SimpleNamespace(repair_scope=None))


@pytest.mark.parametrize("count", [7, 8, 9, 20])
def test_semantic_repair_can_select_every_rejected_row(count) -> None:
    body = {"goal_updates": [{"goal": None, "owner": f"h_owner_{i}"} for i in range(count + 1)]}
    proposal = {"response": body}
    feedback = _localize_semantic_feedback(
        {
            "code": "canonical_semantic_repair",
            "invalid_calls": [{"ordinal": i + 1} for i in range(count)],
        },
        SimpleNamespace(calls=tuple(SimpleNamespace(tool="update_goal") for _ in range(count + 1))),
        proposal,
        proposal,
        lambda _: pytest.fail("Goal repair must not look up inquiries"),
    )
    assert feedback["semantic_rows"]["goal_rows"] == [{"index": i} for i in range(count)]


def test_semantic_repair_locates_only_rejected_proposal_rows() -> None:
    body = {
        "objects": [{"object": "h_owner", "beliefs": [], "remove": []}],
        "goal_updates": [{"goal": None, "owner": "h_owner"}],
        "open_investigations": [
            {
                "question": "What blocks launch?",
                "resolution_need": "Find the blocker",
                "focus_objects": ["h_owner"],
                "seed_evidence_handles": ["h_evidence"],
            }
        ],
        "investigation_decisions": [{"investigation": "h_inquiry"}],
    }
    proposal = {"response": copy.deepcopy(body)}
    normalized = {"response": copy.deepcopy(body)}
    calls = (
        SimpleNamespace(tool="update_object_state", object=SimpleNamespace(token="h_owner")),
        SimpleNamespace(tool="update_goal"),
        SimpleNamespace(tool="open_investigation"),
        SimpleNamespace(
            tool="continue_investigation", investigation=SimpleNamespace(token="h_inquiry")
        ),
    )
    searches = []

    def lookup(payload):
        searches.append(payload)
        return {"items": [{"investigation_id": "existing"}], "next_offset": None}

    feedback = _localize_semantic_feedback(
        {
            "code": "canonical_admission_rejected",
            "errors": ["semantic_repair[3]|call_3:invalid_investigation_request"],
        },
        SimpleNamespace(calls=calls),
        normalized,
        proposal,
        lookup,
    )
    assert feedback["semantic_rows"] == {
        "object_sections": [],
        "goal_rows": [],
        "opening_rows": [{"index": 0}],
        "decision_rows": [],
    }
    assert feedback["investigation_candidates"] == [
        {"index": 0, "items": [{"investigation_id": "existing"}]}
    ]
    assert searches[0]["focus_objects"] == ["h_owner"]
    other = _localize_semantic_feedback(
        {
            "code": "canonical_semantic_repair",
            "invalid_calls": [{"ordinal": 1}, {"ordinal": 2}, {"ordinal": 4}],
        },
        SimpleNamespace(calls=calls),
        normalized,
        proposal,
        lookup,
    )
    assert other["semantic_rows"] == {
        "object_sections": [{"index": 0}],
        "goal_rows": [{"index": 0}],
        "opening_rows": [],
        "decision_rows": [{"index": 0}],
    }
    unsupported = {"code": "canonical_admission_rejected", "errors": ["semantic_repair[5]|unknown"]}
    assert (
        _localize_semantic_feedback(
            unsupported, SimpleNamespace(calls=calls), normalized, proposal, lookup
        )
        == unsupported
    )


class AtomicProposalModel:
    supports_identity_selectors = True
    supports_atomic_joint_submission = True

    def __init__(self) -> None:
        self.calls = 0

    def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
        self.calls += 1
        assert "passages" not in sources[0]
        assert kwargs["repair_feedback"] is None
        source = reconciliation_request(request, identity_pending=True)
        basis = source.evidence[0].handle.token
        proposal = final("S1/N1")
        response = proposal["response"]
        response.pop("investigation_assessment")
        response.pop("no_change_evidence_handles")
        response["objects"][0]["beliefs"][0].update(
            current_answer="Project Lantern's delivery milestone is August 7.",
            basis_evidence_handles=[basis],
            contextual_objects=[],
        )
        response["goal_updates"] = [
            {
                "operation": "add",
                "goal": None,
                "owner": "S1/N1",
                "desired_state": "Deliver Project Lantern by August 7.",
                "standing": "inferred",
                "grounded_objects": ["S1/N1"],
                "contextual_objects": [],
                "basis_evidence": [basis],
                "inherit_prior_support": False,
                "close_reason": None,
                "reason": "The source states the delivery outcome.",
            }
        ]
        proposal["identity_batch"] = {
            "sources": [
                {
                    "source": "S1",
                    "decisions": {
                        "proposals": [
                            {
                                "action": "create",
                                "decision_key": "I1",
                                "subject": "Project Lantern",
                                "targets": [],
                                "local_id": "N1",
                                "name": "Project Lantern",
                                "kind": "project",
                                "support": [],
                                "reason": "The source introduces a continuing project.",
                                "author_fallback": False,
                            }
                        ]
                    },
                }
            ],
            "finish": True,
        }
        return proposal


SOURCE = (
    "Start Project Lantern, our continuing recovery engine. Its delivery milestone is August 7."
)


def test_initial_candidate_links_keep_local_selectors_and_define_names_once() -> None:
    card = {
        "trigger": {
            "author_candidate": {"selector": "S1/C1", "name": "Maya", "kind": "person"},
            "prior_bindings": [
                {"candidates": [{"selector": "S1/C1", "name": "Maya", "kind": "person"}]}
            ],
        },
        "context": [],
        "initial_exact_candidates": [
            {"selector": "S1/C1", "name": "Maya", "kind": "person"},
            {"selector": "S1/C2", "name": "Other", "kind": "project"},
        ],
        "initial_affiliation_candidates": [],
    }
    candidates = {
        "S1/C1": {"selector": "S1/C1", "name": "Maya", "kind": "person"},
        "S1/C2": {"selector": "S1/C2", "name": "Other", "kind": "project"},
    }
    _link_initial_candidates(card, candidates, {"S1/C1": "o_maya"})
    assert card["candidate_links"] == [
        {"selector": "S1/C1", "object": "o_maya"},
        {"selector": "S1/C2", "name": "Other", "kind": "project"},
    ]
    assert card["initial_exact_candidates"] == ["S1/C1", "S1/C2"]
    assert card["trigger"]["author_candidate"] == "S1/C1"
    assert card["trigger"]["prior_bindings"][0]["candidates"] == ["S1/C1"]


def test_identity_wire_accepts_issued_global_handle_for_same_source_candidate(
    monkeypatch,
) -> None:
    snapshot = SimpleNamespace(scope_id="test-run", access_scope_digest="0" * 64)
    tenant = TenantId("tenant-test")
    object_id = "obj_" + "1" * 32
    other_id = "obj_" + "2" * 32
    handle = make_run_handle(tenant, snapshot, HandleKind.OBJECT, object_id).token
    other_handle = make_run_handle(tenant, snapshot, HandleKind.OBJECT, other_id).token
    session = object.__new__(_BatchSession)
    session.tenant = tenant
    session.snapshot = snapshot
    session.refs = {"S1": "ev_source"}
    session.principal = object()
    session.app = SimpleNamespace(
        evidence=SimpleNamespace(
            get=lambda *_: SimpleNamespace(
                candidate=SimpleNamespace(content="Existing partner arrived."),
            )
        )
    )
    session.candidate_selectors = {
        "S1": {"S1/C1": object_id},
        "S2": {"S2/C1": other_id},
    }
    session.turn = lambda: object()
    visible = {handle, other_handle}
    monkeypatch.setattr(
        "fyralis.app.shared_identity_batch.reconciliation_request",
        lambda *_args, **_kwargs: SimpleNamespace(
            object_catalog=tuple(
                SimpleNamespace(object=SimpleNamespace(token=token)) for token in visible
            )
        ),
    )

    def wire(target):
        return IdentityWireBatchDecisions.model_validate_json(
            json.dumps(
                {
                    "sources": [
                        {
                            "source": "S1",
                            "decisions": {
                                "proposals": [
                                    {
                                        "action": "match",
                                        "decision_key": "I1",
                                        "subject": "Existing partner",
                                        "targets": [target],
                                        "reason": "Issued candidate.",
                                    }
                                ]
                            },
                        }
                    ],
                    "finish": True,
                }
            )
        )

    converted = session._convert_wire(wire(handle))
    assert converted.sources[0].decisions.proposals[0].targets == (object_id,)

    for invalid in (other_handle, "h_" + "f" * 24):
        with pytest.raises(_IdentityTargetErrors) as rejected:
            session._convert_wire(wire(invalid))
        assert rejected.value.issues[0]["path"] == [
            "identity_batch",
            "sources",
            0,
            "decisions",
            "proposals",
            0,
            "targets",
            0,
        ]
        selected = _identity_issue_targets(
            rejected.value.issues,
            {"identity_batch": wire(invalid).model_dump(mode="json")},
        )
        assert selected == [
            {
                "path": "/identity_batch/sources/0/decisions/proposals/0",
                "kind": "identity_proposal",
            }
        ]

    visible.clear()
    with pytest.raises(_IdentityTargetErrors):
        session._convert_wire(wire(handle))


def test_atomic_initial_candidate_link_uses_issued_catalog_handle(
    connection_factory, tenant
) -> None:
    from fyralis.objects import ObjectKind

    app, ids, viewer = staged(connection_factory, tenant, ("Jessica Payne joined the review.",))
    register_object(app.objects, tenant, "Jessica Payne", "jessica-person", kind=ObjectKind.PERSON)

    class Captured(Exception):
        pass

    class Model:
        supports_identity_selectors = True
        supports_atomic_joint_submission = True

        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
            card = sources[0]
            assert card["initial_exact_candidates"] == ["S1/C1"]
            assert card["candidate_links"] == [
                {
                    "selector": "S1/C1",
                    "object": next(
                        item.object.token
                        for item in reconciliation_request(
                            request, identity_pending=True
                        ).object_catalog
                        if item.canonical_name == "Jessica Payne"
                    ),
                }
            ]
            raise Captured

    with pytest.raises(Captured):
        SharedIdentityBatchRunner(app, Model(), CONFIG).run(viewer, ids)


class ContextualAtomicModel(AtomicProposalModel):
    def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
        found = lookup(
            IdentityBatchLookup.model_validate_json('{"sources":[{"source":"S1","names":["OL"]}]}')
        )
        assert found["sources"][0]["candidates"]
        visible = current()
        partner = next(
            item.handle.token
            for item in visible.context.resolved_objects
            if item.canonical_name == "OL"
        )
        proposal = super().propose_atomic_joint_batch(
            request, sources, search, lookup, current, **kwargs
        )
        proposal["response"]["objects"][0]["beliefs"][0]["contextual_objects"] = [partner]
        proposal["response"]["goal_updates"][0]["contextual_objects"] = [partner]
        return proposal


def test_invalid_batch_membership_stops_before_provider_or_durable_work(connection_factory, tenant):
    app, ids, viewer = staged(connection_factory, tenant, (SOURCE,))
    model = AtomicProposalModel()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    many = tuple(EvidenceId(f"not-issued-{i}") for i in range(101))
    invalid = (
        ((), None),
        ((ids[0], ids[0]), None),
        (many[:9], None),
        (many, tuple(f"route-{i}" for i in range(101))),
        (ids, ()),
        (many[:2], ("duplicate", "duplicate")),
        (many[:2], ("only-one",)),
    )
    for sources, routes in invalid:
        with pytest.raises(ValueError):
            runner.run(viewer, sources, route_event_ids=routes)
    assert model.calls == 0
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT (SELECT count(*) FROM workflow_assimilation.batches), "
            "(SELECT count(*) FROM workflow_assimilation.shared_identity_sessions), "
            "(SELECT count(*) FROM objects.identity_runs)"
        ).fetchone() == (0, 0, 0)


def test_atomic_joint_commit_and_replay(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    model = AtomicProposalModel()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    result = runner.run(viewer, ids)
    assert result.acknowledged
    assert model.calls == 1
    assert result.batch.terminal_outcome is not None
    assert result.batch.terminal_outcome.goal_receipt is not None
    assert result.batch.terminal_outcome.object_state_receipt is not None
    assert runner.run(viewer, ids).replayed
    assert model.calls == 1


def test_publication_uses_one_admission_and_transaction_scoped_context(
    connection_factory, tenant, monkeypatch
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    loop = app.semantic_loop
    admissions = []
    preparations = []
    captured = []
    prepare = loop._preview_identity_state
    admit = loop._prepare_finalization
    validate = loop.validate_prepared_identity_proposal

    def counted_prepare(request):
        preparations.append(app.database_scope.in_publication)
        return prepare(request)

    def counted_admit(*args, **kwargs):
        admissions.append(True)
        return admit(*args, **kwargs)

    def checked_validate(prepared, response):
        captured.append(prepared)
        with pytest.raises(ValueError, match="prepared_context_scope_changed"):
            loop._check_prepared(
                prepared.request.model_copy(update={"semantic_run_id": "another-run"}), prepared
            )
        return validate(prepared, response)

    monkeypatch.setattr(loop, "_preview_identity_state", counted_prepare)
    monkeypatch.setattr(loop, "_prepare_finalization", counted_admit)
    monkeypatch.setattr(loop, "validate_prepared_identity_proposal", checked_validate)
    result = SharedIdentityBatchRunner(app, AtomicProposalModel(), CONFIG).run(viewer, ids)
    assert result.acknowledged
    assert preparations == [True, True]  # Initial read and changed identity publication.
    assert len(admissions) == 1
    assert len(captured) == 1
    prepared = captured[0]
    # A committed transaction and a later transaction cannot consume the old view.
    with pytest.raises(ValueError, match="prepared_context_scope_changed"):
        loop._check_prepared(prepared.request, prepared)
    with (
        app.database_scope.publication(repeatable_read=True),
        pytest.raises(ValueError, match="prepared_context_scope_changed"),
    ):
        loop._check_prepared(prepared.request, prepared)


def test_native_publication_rechecks_access_after_provider(connection_factory, tenant):
    from datetime import UTC, datetime

    from fyralis.connectors import normalize_document
    from fyralis.foundation import SourceInstanceId
    from fyralis.retrieval import RetrievalStaleSnapshot
    from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence

    app, ids, viewer = staged(connection_factory, tenant, (SOURCE,))
    ledger = _ledger(connection_factory, tenant)
    ledger.append_document_revision(
        normalize_document(_occurrence(tenant, _entitlement(str(viewer.principal_id)))),
        "initial-doc",
    )
    before = counts(connection_factory)

    class RevokeAfterProposal(AtomicProposalModel):
        def propose_atomic_joint_batch(self, *args, **kwargs):
            proposal = super().propose_atomic_joint_batch(*args, **kwargs)
            ledger.append_document_entitlement(
                tenant,
                SourceInstanceId("knowledge-docs"),
                "annual-plan",
                _entitlement("other-reader", observed_at=datetime(2026, 8, 13, tzinfo=UTC)),
                "revoke-before-publication",
            )
            return proposal

    with pytest.raises(RetrievalStaleSnapshot, match="entitlement version changed"):
        SharedIdentityBatchRunner(app, RevokeAfterProposal(), CONFIG).run(viewer, ids)
    assert counts(connection_factory) == before


@pytest.mark.parametrize(
    "fault_stage",
    ("after_identity_checkpoint", "after_state_commit", "after_batch_receipt"),
)
def test_atomic_joint_fault_rolls_back_identity_state_goal_and_route(
    connection_factory, tenant, fault_stage
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    before = counts(connection_factory)

    def fault(stage: str) -> None:
        if stage == fault_stage:
            raise RuntimeError("injected publication failure")

    with pytest.raises(RuntimeError, match="injected publication failure"):
        SharedIdentityBatchRunner(app, AtomicProposalModel(), CONFIG, fault=fault).run(viewer, ids)
    after = counts(connection_factory)
    assert after == before
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions"
        ).fetchone() == (0,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone() == (0,)


@pytest.mark.parametrize(
    "fault_stage",
    ("after_identity_checkpoint", "after_state_commit", "after_batch_receipt"),
)
def test_atomic_joint_replays_saved_candidate_after_publication_fault(
    connection_factory, tenant, fault_stage
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    model = AtomicProposalModel()

    def fault(stage: str) -> None:
        if stage == fault_stage:
            raise RuntimeError("injected publication failure")

    for _ in range(2):
        with pytest.raises(RuntimeError, match="injected publication failure"):
            SharedIdentityBatchRunner(app, model, CONFIG, fault=fault).run(viewer, ids)
        assert model.calls == 1
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert result.acknowledged
    assert model.calls == 1
    after = counts(connection_factory)
    assert SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids).replayed
    assert counts(connection_factory) == after
    assert model.calls == 1


def test_repeated_subject_needs_no_locator_repair(connection_factory, tenant):
    repeated = SOURCE + " Project Lantern remains the delivery project."
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (repeated,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )

    model = AtomicProposalModel()
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert result.acknowledged
    assert model.calls == 1
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions"
        ).fetchone() == (1,)


def test_atomic_joint_accepts_goal_owner_with_evidence_without_exact_binding(
    connection_factory, tenant
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    register_object(app.objects, tenant, "OL", "atomic-goal-owner-ol")

    class CrossSectionGoal(ContextualAtomicModel):
        def __init__(self):
            super().__init__()
            self.repairs = 0

        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
            proposal = super().propose_atomic_joint_batch(
                request, sources, search, lookup, current, **kwargs
            )
            proposal["response"]["goal_updates"][0]["owner"] = proposal["response"]["goal_updates"][
                0
            ]["contextual_objects"][0]
            return proposal

        def review_atomic_joint_proposal(self, request, previous, feedback):
            self.repairs += 1
            raise AssertionError("a missing exact owner binding must not trigger repair")

    model = CrossSectionGoal()
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert result.acknowledged
    assert (model.calls, model.repairs) == (1, 0)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions"
        ).fetchone() == (1,)


@pytest.mark.parametrize("request_full_repair", (False, True, "invalid_once"))
def test_new_state_context_uses_saved_proposal_review_and_full_validation(
    connection_factory, tenant, monkeypatch, request_full_repair
):
    from tests.evidence.conftest import candidate

    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    assert (
        SharedIdentityBatchRunner(app, AtomicProposalModel(), CONFIG).run(viewer, ids).acknowledged
    )
    later = candidate(
        tenant,
        "decisions",
        "atomic-context-review",
        "1",
        order=2,
        content="Project Lantern's delivery milestone moved to August 9.",
    ).model_copy(
        update={"attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)}
    )
    later_id = app.evidence.append_for_identity(
        later, "held:atomic-context-review"
    ).evidence.evidence_id
    before_review = counts(connection_factory)[:2]
    with connection_factory() as connection:
        before_state = connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone()[0]
    original_turn = _BatchSession.turn
    original_apply = _BatchSession.apply

    def turn_with_initial_routing_miss(self):
        turn = original_turn(self)
        if getattr(self, "_test_identity_applied", False):
            return turn
        return turn.model_copy(
            update={
                "object_local_states": tuple(
                    owner.model_copy(update={"entries": ()}) for owner in turn.object_local_states
                ),
                "required_state_review_entry_handles": (),
            }
        )

    def mark_identity_applied(self, decisions):
        result = original_apply(self, decisions)
        self._test_identity_applied = bool(result.get("state_ready"))
        return result

    monkeypatch.setattr(_BatchSession, "turn", turn_with_initial_routing_miss)
    monkeypatch.setattr(_BatchSession, "apply", mark_identity_applied)

    class ContextReviewModel:
        supports_identity_selectors = True
        supports_atomic_joint_submission = True

        def __init__(self):
            self.full_calls = 0
            self.review_calls = 0

        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
            self.full_calls += 1
            feedback = kwargs["repair_feedback"]
            if self.full_calls == 1:
                assert feedback is None
            else:
                assert feedback["code"] == "proposal_review_requires_full_repair"
            card = sources[0]
            projected = reconciliation_request(request, identity_pending=True)
            lantern = next(
                item.object.token
                for item in projected.object_catalog
                if item.canonical_name == "Project Lantern"
            )
            owner = next(link for link in card["candidate_links"] if link.get("object") == lantern)
            basis = projected.trigger_evidence_handles[0]
            proposal = {"identity_batch": None, **final(owner["object"])}
            response = proposal["response"]
            response.pop("investigation_assessment")
            response.pop("no_change_evidence_handles")
            response["objects"][0]["beliefs"][0].update(
                current_answer="Project Lantern's delivery milestone is August 9.",
                basis_evidence_handles=[basis.token],
                contextual_objects=[],
            )
            if feedback is not None:
                response["objects"][0]["beliefs"][0].update(
                    belief=feedback["new_state"][0]["belief"]["token"],
                    stable_question=None,
                )
            response["goal_updates"] = []
            proposal["identity_batch"] = {
                "sources": [
                    {
                        "source": card["source"],
                        "decisions": {
                            "proposals": [
                                {
                                    "action": "match",
                                    "decision_key": "I1",
                                    "subject": "Project Lantern",
                                    "targets": [owner["selector"]],
                                    "local_id": None,
                                    "name": None,
                                    "kind": None,
                                    "support": [],
                                    "reason": "The source continues the same project.",
                                    "author_fallback": False,
                                }
                            ]
                        },
                    }
                ],
                "finish": True,
            }
            return proposal

        def review_atomic_joint_proposal(self, request, previous, feedback):
            self.review_calls += 1
            assert feedback["code"] == "new_context_requires_review"
            assert len(feedback["new_state"]) == 1
            assert counts(connection_factory)[:2] == before_review
            with connection_factory() as connection:
                assert (
                    connection.execute(
                        "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
                    ).fetchone()[0]
                    == before_state
                )
            if request_full_repair == "invalid_once":
                if self.review_calls == 1:
                    raise LocalProposalRepairError("unrelated or repeated joint repair path")
                assert feedback["repair_validation"]["code"] == "local_repair_invalid"
                assert "unrelated" in feedback["repair_validation"]["message"]
            if request_full_repair is True:
                return None
            amended = copy.deepcopy(previous)
            belief = amended["response"]["objects"][0]["beliefs"][0]
            belief["belief"] = feedback["new_state"][0]["belief"]["token"]
            belief["stable_question"] = None
            return amended

    model = ContextReviewModel()
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, (later_id,))
    assert result.acknowledged
    assert (model.full_calls, model.review_calls) == (
        2 if request_full_repair is True else 1,
        2 if request_full_repair == "invalid_once" else 1,
    )
    with connection_factory() as connection:
        versions = connection.execute(
            "SELECT entry_version, statement FROM "
            "semantic_runs.object_local_state_entry_versions ORDER BY entry_version"
        ).fetchall()
    assert versions[-1] == (2, "Project Lantern's delivery milestone is August 9.")


def test_atomic_joint_accepts_visible_contextual_participant_absent_from_source(
    connection_factory, tenant
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    partner = register_object(app.objects, tenant, "OL", "atomic-contextual-ol")
    model = ContextualAtomicModel()
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert result.acknowledged
    assert model.calls == 1
    with connection_factory() as connection:
        goal = connection.execute(
            "SELECT contextual_object_ids FROM semantic_runs.goal_versions"
        ).fetchone()
        state = connection.execute(
            "SELECT contextual_object_ids FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone()
    assert goal[0] == [str(partner.object_id)]
    assert state[0] == [str(partner.object_id)]


def test_atomic_joint_goal_writer_failure_rolls_back_earlier_identity_and_state(
    connection_factory, tenant
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    before = counts(connection_factory)
    with connection_factory() as connection:
        connection.execute(
            """CREATE FUNCTION semantic_runs.reject_atomic_goal() RETURNS trigger
            LANGUAGE plpgsql AS $$ BEGIN
              RAISE EXCEPTION 'injected goal writer failure';
            END $$"""
        )
        connection.execute(
            """CREATE TRIGGER reject_atomic_goal BEFORE INSERT
            ON semantic_runs.goal_versions FOR EACH ROW
            EXECUTE FUNCTION semantic_runs.reject_atomic_goal()"""
        )
    with pytest.raises(Exception, match="injected goal writer failure"):
        SharedIdentityBatchRunner(app, AtomicProposalModel(), CONFIG).run(viewer, ids)
    assert counts(connection_factory) == before
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone() == (0,)


def test_invalid_identity_wire_keeps_its_exact_proposal_target() -> None:
    previous = {
        "identity_batch": {
            "sources": [
                {
                    "source": "S1",
                    "decisions": {
                        "proposals": [
                            {
                                "action": "invented",
                                "decision_key": "I1",
                                "subject": "Lantern",
                                "targets": [],
                                "local_id": None,
                                "name": None,
                                "kind": None,
                                "support": [],
                                "reason": "A named project.",
                                "author_fallback": False,
                            }
                        ]
                    },
                }
            ],
            "finish": True,
        },
        **final(),
    }
    with pytest.raises(ValidationError) as error:
        IdentityWireBatchDecisions.model_validate_json(json.dumps(previous["identity_batch"]))
    assert _validation_targets(error.value, previous) == [
        {
            "path": "/identity_batch/sources/0/decisions/proposals/0",
            "kind": "identity_proposal",
        }
    ]


def test_joint_response_error_selects_only_an_existing_field() -> None:
    proposal = {"identity_batch": None, **final("N2")}
    error = JointResponsePathError(
        "joint State requires an accepted new Object with empty State",
        "/response/objects/0/object",
        "object_owner",
    )
    assert _validation_targets(error, proposal) == [
        {"path": "/response/objects/0/object", "kind": "object_owner"}
    ]
    assert (
        _validation_targets(
            JointResponsePathError("bad", "/response/objects/2/object", "object_owner"),
            proposal,
        )
        == []
    )


def test_atomic_joint_repairs_invalid_state_owner_without_rewriting_siblings(
    connection_factory, tenant
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )

    class LocalOwnerRepair(AtomicProposalModel):
        def __init__(self):
            super().__init__()
            self.repairs = 0

        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
            proposal = super().propose_atomic_joint_batch(
                request, sources, search, lookup, current, **kwargs
            )
            proposal["response"]["objects"][0]["object"] = "unissued_local"
            return proposal

        def review_atomic_joint_proposal(self, request, previous, feedback):
            self.repairs += 1
            assert feedback["code"] == "joint_response_invalid"
            assert feedback["targets"] == [
                {
                    "path": "/response/objects/0/object",
                    "kind": "object_owner",
                }
            ]
            amended = copy.deepcopy(previous)
            amended["response"]["objects"][0]["object"] = "S1/N1"
            return amended

    model = LocalOwnerRepair()
    result = SharedIdentityBatchRunner(app, model, CONFIG).run(viewer, ids)
    assert result.acknowledged
    assert (model.calls, model.repairs) == (1, 1)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT policy_id FROM workflow_assimilation.batches"
        ).fetchone() == ("shared-identity-batch-v27-source-decisions",)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone() == (1,)
        assert connection.execute(
            "SELECT count(*) FROM semantic_runs.goal_versions"
        ).fetchone() == (1,)


def test_precise_goal_row_repair_survives_invalid_local_edit_and_interruption(
    connection_factory, tenant, monkeypatch
):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE + " Keep its recovery engine reliable.",),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )

    class GoalRowRepair(AtomicProposalModel):
        def __init__(self):
            super().__init__()
            self.repairs = 0
            self.saved_proposal = None

        def propose_atomic_joint_batch(self, request, sources, search, lookup, current, **kwargs):
            proposal = super().propose_atomic_joint_batch(
                request, sources, search, lookup, current, **kwargs
            )
            extra = copy.deepcopy(proposal["response"]["goal_updates"][0])
            extra.update(
                desired_state="Keep Project Lantern's recovery engine reliable.",
                standing="unsupported-standing",
            )
            proposal["response"]["goal_updates"].append(extra)
            self.saved_proposal = copy.deepcopy(proposal)
            return proposal

        def review_atomic_joint_proposal(self, request, previous, feedback):
            self.repairs += 1
            assert feedback["code"] == "goal_proposal_invalid"
            assert feedback["targets"] == [{"path": "/response/goal_updates/1", "kind": "goal_row"}]
            assert feedback["issues"][0]["path"] == "/response/goal_updates/1/standing"
            assert feedback["issues"][0]["next_action"]
            assert previous == self.saved_proposal
            with connection_factory() as connection:
                assert connection.execute(
                    "SELECT (SELECT count(*) FROM semantic_runs.goal_versions), "
                    "(SELECT count(*) FROM semantic_runs.object_local_state_entry_versions)"
                ).fetchone() == (0, 0)
            if self.repairs == 1:
                raise LocalProposalRepairError("Goal row repair changed an unrelated pursuit")
            assert feedback["repair_validation"]["code"] == "local_repair_invalid"
            assert "unrelated pursuit" in feedback["repair_validation"]["message"]
            amended = copy.deepcopy(previous)
            amended["response"]["goal_updates"][1]["standing"] = "inferred"
            return amended

    class InterruptedAfterRejectedReview(RuntimeError):
        pass

    saved = _BatchSession.save_recovery
    interrupted = False

    def save_then_interrupt(self):
        nonlocal interrupted
        saved(self)
        feedback = (self.state_draft or {}).get("feedback", {})
        if feedback.get("repair_validation") and not interrupted:
            interrupted = True
            raise InterruptedAfterRejectedReview

    monkeypatch.setattr(_BatchSession, "save_recovery", save_then_interrupt)
    model = GoalRowRepair()
    runner = SharedIdentityBatchRunner(app, model, CONFIG)
    with pytest.raises(InterruptedAfterRejectedReview):
        runner.run(viewer, ids)
    assert (model.calls, model.repairs) == (1, 1)
    completed = runner.run(viewer, ids)
    assert completed.acknowledged
    assert (model.calls, model.repairs) == (1, 2)
    with connection_factory() as connection:
        assert connection.execute(
            "SELECT (SELECT count(*) FROM semantic_runs.goal_versions), "
            "(SELECT count(*) FROM semantic_runs.object_local_state_entry_versions)"
        ).fetchone() == (2, 1)


def test_first_native_request_reuses_card_preparation(connection_factory, tenant):
    app, ids, viewer = staged(
        connection_factory,
        tenant,
        (SOURCE,),
        write_capabilities=frozenset({RunCapability.OBJECT_STATE, RunCapability.GOAL}),
    )
    phases = []

    class Model(AtomicProposalModel):
        def propose_atomic_joint_batch(self, *args, **kwargs):
            assert sum(p["phase"] == "context_preparation" for p in phases) == 1
            return super().propose_atomic_joint_batch(*args, **kwargs)

    result = SharedIdentityBatchRunner(app, Model(), CONFIG, phase_sink=phases.append).run(
        viewer, ids
    )
    assert result.acknowledged
    assert {p["phase"] for p in phases} >= {
        "context_preparation",
        "publication",
        "admission_validation",
    }
    assert all(p["wall_seconds"] >= 0 and p["timing"] == "inclusive" for p in phases)
