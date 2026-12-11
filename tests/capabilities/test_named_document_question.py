"""Signed question delivery follows the current ACL of document-backed inputs."""

import json
from datetime import timedelta

from pydantic import SecretStr

from fyralis.app import compose_runtime
from fyralis.app.goal_declarations import GoalDeclarationGrant
from fyralis.app.goal_host import GoalHostPolicy
from fyralis.connectors import normalize_document
from fyralis.evidence import DocumentEntitlement, EntitlementCapability
from fyralis.foundation import FrozenClock, PrincipalId
from fyralis.objects import ObjectKind, SourceReferenceInput
from fyralis.objects.native_identity import NativeIdentityClaim, admit_native_identity
from fyralis.product import ProductGoalBrowserHttpApp
from scripts.serve_company_preview import preview_host
from tests.capabilities.test_human_inquiry_loop import QUESTION, HumanLearning
from tests.capabilities.test_inquiry_loop import CONFIG, NoModel, observed
from tests.product.test_company_operator_host import ORIGIN, http_invoke, login
from tests.retrieval.conftest import principal, register_object
from tests.support.retrieval_document_retrieval import _entitlement, _ledger, _occurrence


def test_signed_question_follows_document_identity_entitlement(
    connection_factory, tenant, instant, tmp_path
):
    origin = principal(tenant)
    employee = origin.model_copy(update={"principal_id": PrincipalId("engineer")})
    colleague = origin.model_copy(update={"principal_id": PrincipalId("reviewer")})
    learning = HumanLearning()
    grants = {}

    def compose():
        return compose_runtime(
            connection_factory,
            NoModel(),
            scientific_learning_model=learning,
            semantic_config=CONFIG,
            capability_inquiry_authorizer=lambda actor, owner: grants.get(
                (actor.principal_id, owner)
            ),
            clock=FrozenClock(instant),
        )

    app = compose()
    company = register_object(app.objects, tenant, "Alpen", "company", kind=ObjectKind.ORGANIZATION)
    engineer = register_object(app.objects, tenant, "Maya", "engineer", kind=ObjectKind.PERSON)
    reviewer = register_object(app.objects, tenant, "Ari", "reviewer", kind=ObjectKind.PERSON)
    for actor, person in ((employee, engineer), (colleague, reviewer)):
        grants[(actor.principal_id, company.object_id)] = GoalDeclarationGrant(
            actor_object_id=person.object_id
        )

    ledger = _ledger(connection_factory, tenant)
    occurrence = _occurrence(
        tenant,
        DocumentEntitlement(
            capability=EntitlementCapability.COARSE_ORGANIZATION,
            tenant_visible=True,
            observed_at=instant,
        ),
        document_key="release-board",
        title="Release board",
    )
    proof = normalize_document(occurrence)
    document = ledger.append_document_revision(proof, "release-board-revision").inserted_evidence[0]
    board = admit_native_identity(
        app.objects,
        document,
        origin,
        NativeIdentityClaim(
            kind=ObjectKind.OTHER,
            canonical_name=occurrence.title,
            source_reference=SourceReferenceInput(
                source_instance_id=occurrence.source_instance_id,
                namespace="document-key",
                value=occurrence.document_key,
            ),
        ),
        "release-board-identity",
        source_proof=proof,
    ).object
    observed(
        app,
        origin,
        company,
        "Alpen: Maya recorded issue completion on the Release board before handoff.",
        "release-context",
        (engineer, board),
    )

    def grant_document(day, *actors):
        ledger.append_document_entitlement(
            tenant,
            occurrence.source_instance_id,
            occurrence.document_key,
            _entitlement(
                *(str(actor.principal_id) for actor in (origin, *actors)),
                observed_at=instant + timedelta(days=day),
            ),
            f"release-board-acl-{day}",
        )

    grant_document(1, colleague)
    discovery = app.human_inquiries.discover(origin, "release-discovery")
    assert discovery.status == "completed"
    (outcome,) = discovery.outcomes
    (investigation_id,) = outcome.investigation_ids
    recovered = compose()
    path = f"/api/human-questions/{outcome.seed_id}"

    def session(actor, person):
        secret = f"signed-release-document-fixture-{actor.principal_id}"
        browser = ProductGoalBrowserHttpApp(
            recovered,
            bearer_secret=SecretStr(secret),
            policy=GoalHostPolicy(
                principal=actor,
                company_name="Alpen",
                actor_object_id=person.object_id,
                human_report_owner_object_ids=frozenset({company.object_id}),
            ),
            origin=ORIGIN,
            secure_cookie=False,
            require_session_context=True,
            operation_availability={"ask": False, "human_reports": True},
        )
        host = preview_host(browser, tmp_path, human_report_writes=True)
        headers, _ = login(host, secret)

        def request(method, path, body=None, expected=200):
            status, _, raw = http_invoke(host, method=method, path=path, headers=headers, body=body)
            assert status == expected, raw
            return json.loads(raw)

        return request

    read = session(employee, engineer)
    wrong = session(colleague, reviewer)
    reply = {
        "command_id": "release-reply",
        "response_text": "Maya: A compatibility check was required.",
    }
    assert not read("GET", "/api/human-questions")["items"]
    read("GET", path, expected=403)
    read("POST", path + "/replies", reply, expected=403)
    assert app.objects.get(tenant, board.object_id, colleague) is not None
    wrong("GET", path, expected=403)
    wrong("POST", path + "/replies", reply, expected=403)

    grant_document(2, employee, colleague)
    assert app.objects.get(tenant, board.object_id, employee) is not None
    allowed = read("GET", path)
    assert (allowed["question_id"], allowed["investigation_id"], allowed["question"]) == (
        outcome.seed_id,
        investigation_id,
        QUESTION,
    )
    (inbox_item,) = read("GET", "/api/human-questions")["items"]
    assert inbox_item["question_id"] == outcome.seed_id

    grant_document(3, colleague)
    read("GET", path, expected=403)
    read("POST", path + "/replies", reply, expected=403)
    grant_document(4, employee, colleague)
    assert read("GET", path) == allowed
    saved = read("POST", path + "/replies", reply)
    assert read("POST", path + "/replies", reply)["replayed"]
    correction = read(
        "POST",
        path + "/replies",
        {
            "command_id": "release-reply-correction",
            "corrects_evidence_id": saved["evidence_id"],
            "response_text": "Maya: The required compatibility check was done by the maintainer.",
        },
    )
    assert saved["investigation_id"] == correction["investigation_id"] == investigation_id
    assert saved["evidence_id"] != correction["evidence_id"]
    assert learning.calls == 1
