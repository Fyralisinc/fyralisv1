"""External declarations cannot derive actor authority or disclosure from read access."""

import pytest
from pydantic import ValidationError

from fyralis.app import compose_runtime
from fyralis.app.goal_declarations import (
    CreateGoalRequest,
    GoalDeclarationDenied,
    GoalDeclarationGrant,
    GoalDeclarationService,
)
from fyralis.foundation import TenantId
from fyralis.objects import ObjectKind
from tests.goals.test_goal_runtime import GoalProvider
from tests.retrieval.conftest import principal, register_object


@pytest.fixture
def boundary(connection_factory):
    provider = GoalProvider()
    app = compose_runtime(connection_factory, provider)
    tenant = TenantId("external-goal-boundary")
    viewer = principal(tenant)
    actor = register_object(app.objects, tenant, "Alex", "actor", kind=ObjectKind.PERSON)
    company = register_object(app.objects, tenant, "Rook", "company", kind=ObjectKind.ORGANIZATION)
    request = CreateGoalRequest(
        command_id="declare-1",
        owner_object_id=company.object_id,
        desired_state="Launch Atlas by September 30.",
    )
    return app, viewer, actor, company, request, provider


def counts(connect):
    with connect() as connection:
        return connection.execute(
            "SELECT (SELECT count(*) FROM evidence.items), "
            "(SELECT count(*) FROM semantic_runs.goal_versions)"
        ).fetchone()


@pytest.mark.parametrize("configured", [False, True])
def test_read_access_does_not_authorize_company_declaration(
    connection_factory, boundary, configured
):
    app, viewer, _actor, company, request, provider = boundary
    assert app.objects.get(viewer.tenant_id, company.object_id, viewer) is not None
    service = GoalDeclarationService(
        connection_factory, **({"authorizer": lambda principal, owner: None} if configured else {})
    )
    with pytest.raises(GoalDeclarationDenied):
        service.create(viewer, request)
    assert counts(connection_factory) == (0, 0)
    assert not provider.requests


@pytest.mark.parametrize(
    "forged", ["actor_object_id", "principal", "grant", "required_compartments"]
)
def test_request_cannot_supply_authentication_or_declaration_grant(boundary, forged):
    _, _, actor, _, request, _ = boundary
    with pytest.raises(ValidationError):
        CreateGoalRequest.model_validate({**request.model_dump(), forged: str(actor.object_id)})


@pytest.mark.parametrize("actor_kind", ["organization", "foreign-person"])
def test_authorizer_actor_must_be_current_person_in_same_tenant(
    connection_factory, boundary, actor_kind
):
    app, viewer, _actor, company, request, _ = boundary
    invalid_actor = (
        company
        if actor_kind == "organization"
        else register_object(
            app.objects,
            TenantId("other-tenant"),
            "Alex",
            "foreign-actor",
            kind=ObjectKind.PERSON,
        )
    )
    service = GoalDeclarationService(
        connection_factory,
        authorizer=lambda principal, owner: GoalDeclarationGrant(
            actor_object_id=invalid_actor.object_id
        ),
    )
    with pytest.raises(GoalDeclarationDenied):
        service.create(viewer, request)
    assert counts(connection_factory) == (0, 0)


def test_owner_specific_permission_and_revocation_apply_to_saved_success(
    connection_factory, boundary
):
    _app, viewer, actor, _company, request, provider = boundary
    granted = True

    def authorize(actual, owner):
        assert actual == viewer
        return (
            GoalDeclarationGrant(actor_object_id=actor.object_id)
            if granted and owner == actor.object_id
            else None
        )

    service = GoalDeclarationService(connection_factory, authorizer=authorize)
    with pytest.raises(GoalDeclarationDenied):
        service.create(viewer, request)
    personal = request.model_copy(update={"owner_object_id": actor.object_id})
    created = service.create(viewer, personal)
    assert created.goal.owner_object_id == actor.object_id
    assert counts(connection_factory) == (1, 1)
    granted = False
    with pytest.raises(GoalDeclarationDenied):
        service.create(viewer, personal)
    assert counts(connection_factory) == (1, 1)
    assert not provider.requests


def test_unreadable_declaration_access_grant_cannot_create_evidence(connection_factory, boundary):
    _, viewer, actor, _, request, _ = boundary
    service = GoalDeclarationService(
        connection_factory,
        authorizer=lambda principal, owner: GoalDeclarationGrant(
            actor_object_id=actor.object_id, required_compartments=frozenset({"secret"})
        ),
    )
    with pytest.raises(GoalDeclarationDenied):
        service.create(viewer, request)
    assert counts(connection_factory) == (0, 0)


@pytest.mark.parametrize("private_role", ["actor", "owner", "grounding"])
def test_empty_grant_cannot_publish_private_objects(connection_factory, boundary, private_role):
    from fyralis.objects import IdentityService
    from tests.retrieval.conftest import commit_evidence
    from tests.support.objects_identity_service import NewProject

    app, viewer, actor, _, request, _ = boundary
    viewer = viewer.model_copy(update={"compartments": frozenset({"private"})})
    source = commit_evidence(
        app.evidence,
        viewer.tenant_id,
        source="private-project",
        item="identity",
        content="Start Lantern.",
        compartments=frozenset({"private"}),
    )

    class PrivateIdentity(NewProject):
        def identify(self, context):
            result = super().identify(context)
            kind = {
                "actor": ObjectKind.PERSON,
                "owner": ObjectKind.ORGANIZATION,
                "grounding": ObjectKind.PROJECT,
            }[private_role]
            return result.model_copy(
                update={
                    "proposals": tuple(
                        item.model_copy(update={"kind": kind}) for item in result.proposals
                    )
                }
            )

    identified = IdentityService(
        connection_factory, app.evidence, app.objects, PrivateIdentity()
    ).resolve(
        viewer.tenant_id,
        viewer,
        source.evidence_id,
        "private-lantern",
    )
    hidden_id = identified.created_object_ids[0]
    public = viewer.model_copy(update={"compartments": frozenset()})
    assert app.objects.get(viewer.tenant_id, hidden_id, public) is None
    service = GoalDeclarationService(
        connection_factory,
        authorizer=lambda principal, owner: GoalDeclarationGrant(
            actor_object_id=hidden_id if private_role == "actor" else actor.object_id
        ),
    )
    selected = request.model_copy(
        update=(
            {"owner_object_id": hidden_id}
            if private_role == "owner"
            else {"grounded_object_ids": (hidden_id,)}
            if private_role == "grounding"
            else {}
        )
    )
    created = service.create(viewer, selected)
    assert app.objects.get(viewer.tenant_id, hidden_id, public) is None
    assert app.evidence.get(viewer.tenant_id, created.evidence_id, public) is None
    declaration = app.evidence.get(viewer.tenant_id, created.evidence_id, viewer)
    assert declaration.candidate.access.required_compartments == frozenset({"private"})


def test_named_document_private_grounding_cannot_flow_to_public_declaration(
    connection_factory, boundary
):
    from fyralis.connectors import normalize_document
    from fyralis.evidence import DocumentBlock, DocumentBlockKind
    from fyralis.objects import EvidenceNotAccessible, IdentityService
    from tests.support.objects_identity_service import NewProject
    from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence

    app, viewer, actor, _, request, _ = boundary
    ledger = _ledger(connection_factory, viewer.tenant_id)
    source = ledger.append_document_revision(
        normalize_document(
            _occurrence(
                viewer.tenant_id,
                _entitlement(str(viewer.principal_id)),
                blocks=(
                    DocumentBlock(
                        kind=DocumentBlockKind.PARAGRAPH,
                        text="Start Lantern.",
                        native_block_id="identity",
                    ),
                ),
            )
        ),
        "private-identity-document",
    ).inserted_evidence[0]
    identified = IdentityService(connection_factory, ledger, app.objects, NewProject()).resolve(
        viewer.tenant_id,
        viewer,
        source.evidence_id,
        "document-lantern",
    )
    hidden_id = identified.created_object_ids[0]
    public = viewer.model_copy(update={"principal_id": "different-reader"})
    assert app.objects.get(viewer.tenant_id, hidden_id, public) is None
    before = counts(connection_factory)
    service = GoalDeclarationService(
        connection_factory,
        authorizer=lambda principal, owner: GoalDeclarationGrant(actor_object_id=actor.object_id),
    )
    with pytest.raises((GoalDeclarationDenied, EvidenceNotAccessible)):
        service.create(viewer, request.model_copy(update={"grounded_object_ids": (hidden_id,)}))
    assert app.objects.get(viewer.tenant_id, hidden_id, public) is None
    assert counts(connection_factory) == before


@pytest.mark.parametrize("revoke_on_call", [2, 3], ids=["before-publication", "before-commit"])
def test_declaration_permission_drift_rolls_back_original_and_goal(
    connection_factory, boundary, revoke_on_call
):
    _, viewer, actor, _, request, _ = boundary
    calls = 0

    def authorize(principal, owner):
        nonlocal calls
        calls += 1
        return (
            None
            if calls >= revoke_on_call
            else GoalDeclarationGrant(actor_object_id=actor.object_id)
        )

    service = GoalDeclarationService(connection_factory, authorizer=authorize)
    with pytest.raises(GoalDeclarationDenied):
        service.create(viewer, request)
    assert counts(connection_factory) == (0, 0)
    with connection_factory() as connection:
        assert connection.execute("SELECT count(*) FROM evidence.route_outbox").fetchone()[0] == 0
        assert connection.execute("SELECT count(*) FROM semantic_runs.runs").fetchone()[0] == 0
