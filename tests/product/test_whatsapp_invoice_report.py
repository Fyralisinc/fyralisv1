"""Simulated WhatsApp intake and signed Ask use one invoice's human report history."""

import json
from datetime import UTC, datetime, timedelta
from hashlib import sha256

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.whatsapp_gateway import (
    WHATSAPP_INBOUND_TOPIC_V1,
    WhatsAppGatewayCoreV1,
    WhatsAppGatewayInboundV1,
    WhatsAppGatewayStoreV1,
)
from fyralis.app.whatsapp_gateway_runtime import compose_environment_whatsapp_intake_review_v1
from fyralis.app.whatsapp_intake_review import (
    WhatsAppReportInvoice,
    WhatsAppTextReportProfile,
)
from fyralis.connectors import normalize_document
from fyralis.connectors.runtime import RawDeliveryV1
from fyralis.evidence import (
    DocumentBlock,
    DocumentBlockKind,
    DocumentEntitlement,
    DocumentOccurrence,
    EntitlementCapability,
    RevisionCapability,
    SourceDescriptor,
)
from fyralis.foundation import AccessLabel, FrozenClock, PrincipalContext, PrincipalId, TenantId
from fyralis.objects import (
    NativeIdentityClaim,
    ObjectKind,
    SourceReferenceInput,
    admit_native_identity,
)
from scripts.company_host_config import CompanyOperator
from scripts.serve_company_preview import NoModel, preview_host
from tests.product.test_browser_product_e2e import invoke
from tests.product.test_product_human_feedback import browser
from tests.retrieval.conftest import register_object


def test_signed_invoice_report_from_whatsapp_and_correction_from_ask(
    connection_factory, postgres_database_url, tmp_path, monkeypatch
):
    tenant = TenantId("synthetic-tamarind-report")
    occurred_at = datetime(2026, 12, 9, 8, tzinfo=UTC)
    clock = FrozenClock(occurred_at + timedelta(minutes=10))
    audience = "tamarind-sales-report"
    sales = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("sales"),
        policy_version=1,
        compartments=frozenset({audience}),
    )
    finance = sales.model_copy(update={"principal_id": PrincipalId("finance")})
    outsider = PrincipalContext(
        tenant_id=tenant, principal_id=PrincipalId("outsider"), policy_version=1
    )
    policies = {}

    def grant(principal, owner):
        policy = policies.get(principal.principal_id)
        return policy.human_inquiry_authorizer(principal, owner) if policy else None

    no_model = NoModel()
    runtime = compose_runtime(
        connection_factory,
        no_model,
        goal_clarification_authorizer=grant,
        capability_inquiry_authorizer=grant,
        clock=clock,
    )
    company = register_object(
        runtime.objects, tenant, "Shaurya", "shaurya", kind=ObjectKind.ORGANIZATION
    )
    invoice_source = SourceReferenceInput(
        source_instance_id="synthetic-approved-finance",
        namespace="erp.receivables.invoice",
        value='["Tamarind","NPR","T-940"]',
    )
    seller = register_object(runtime.objects, tenant, "Rita Shah", "rita", kind=ObjectKind.PERSON)
    reviewer = register_object(
        runtime.objects, tenant, "Kiran Joshi", "kiran", kind=ObjectKind.PERSON
    )
    for principal, actor in ((sales, seller), (finance, reviewer)):
        policies[principal.principal_id] = GoalHostPolicy(
            principal=principal,
            actor_object_id=actor.object_id,
            human_report_owner_object_ids=frozenset({company.object_id}),
        )
    ledger = runtime.evidence
    invoice_name = "Invoice T-940 for Tamarind in NPR"
    approved_text = f"{invoice_name}. Sales may report on this invoice."
    ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id=invoice_source.source_instance_id,
            descriptor_version=1,
            source_type="synthetic_invoice",
            semantic_role="Reviewed invoice",
            authority_notes="Approved for the invoice reporting group.",
            freshness_notes="Current native document revision only.",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    proof = normalize_document(
        DocumentOccurrence(
            tenant_id=tenant,
            source_instance_id=invoice_source.source_instance_id,
            document_key="T-940",
            revision_key="rev1",
            revision_order=1,
            title=invoice_name,
            source_locator="fyralis://approved-invoice/T-940",
            mime_type="text/plain",
            access=AccessLabel(tenant_id=tenant, required_compartments=frozenset({audience})),
            entitlement=DocumentEntitlement(
                capability=EntitlementCapability.FINE_GRAINED,
                observed_at=clock.now(),
                allowed_group_ids=(audience,),
            ),
            raw_content_digest=sha256(approved_text.encode()).hexdigest(),
            blocks=(
                DocumentBlock(
                    kind=DocumentBlockKind.PARAGRAPH,
                    text=approved_text,
                    native_block_id="approved-invoice",
                ),
            ),
        )
    )
    (original,) = ledger.append_document_revision(
        proof, "publish-approved-invoice"
    ).inserted_evidence
    invoice = admit_native_identity(
        runtime.objects,
        original,
        finance,
        NativeIdentityClaim(
            kind=ObjectKind.DOCUMENT, canonical_name=invoice_name, source_reference=invoice_source
        ),
        "admit-approved-invoice",
        source_proof=proof,
    ).object

    class NoExternalIO:
        def publish_output_confirmed(self, *_args, **_kwargs):
            raise AssertionError("Simulated report attempted outbound delivery")

    sender_id = "15550000100"
    sender_digest = "a" * 64
    installation_id = "synthetic-shaurya-whatsapp"
    core = WhatsAppGatewayCoreV1(
        WhatsAppGatewayStoreV1(connection_factory, tenant_id=str(tenant)),
        NoExternalIO(),
        tenant_id=str(tenant),
        installation_id=installation_id,
        installation_generation=1,
        clock=clock.now,
        intake_allowed_senders=frozenset({sender_id}),
    )
    invoice_key = sha256(b"Tamarind,T-940,NPR").hexdigest()
    operator = CompanyOperator(
        policy=policies[sales.principal_id],
        secret_file=tmp_path / "synthetic-secret",
        whatsapp_text_report_profile=WhatsAppTextReportProfile(
            company_object_id=company.object_id,
            compartment=audience,
            sender_digests={str(sales.principal_id): sender_digest},
            invoices={
                invoice_key: WhatsAppReportInvoice(reference=invoice_source, document_key="T-940")
            },
        ),
    )
    operator = CompanyOperator.model_validate_json(operator.model_dump_json())
    for name, value in {
        "FYRALIS_DATABASE_URL": postgres_database_url,
        "FYRALIS_TENANT_ID": str(tenant),
        "FYRALIS_WHATSAPP_INSTALLATION_ID": installation_id,
        "FYRALIS_WHATSAPP_INSTALLATION_GENERATION": "1",
        "FYRALIS_WHATSAPP_INTAKE_ONLY": "true",
        "FYRALIS_WHATSAPP_MODE": "bot",
        "FYRALIS_WHATSAPP_ASK_ENABLED": "false",
        "FYRALIS_WHATSAPP_MEDIA_ENABLED": "true",
        "FYRALIS_WHATSAPP_ALLOWED_USERS": sender_id,
        "FYRALIS_WHATSAPP_REVIEWERS": str(finance.principal_id),
        "FYRALIS_WHATSAPP_READERS": str(sales.principal_id),
    }.items():
        monkeypatch.setenv(name, value)
    intake = compose_environment_whatsapp_intake_review_v1(
        str(tenant),
        lambda _principal, _key: False,
        text_report_profile=operator.whatsapp_text_report_profile,
        text_only=True,
    )
    text = "I spoke to Tamarind. They promised the remaining NPR 1,550,000 for T-940 on Friday."
    event_id = "1" * 64

    def deliver(identifier, message):
        inbound = WhatsAppGatewayInboundV1(
            event_id=identifier,
            tenant_id=str(tenant),
            installation_id=installation_id,
            installation_generation=1,
            provider_message_id=identifier,
            chat_jid=sender_id + "@s.whatsapp.net",
            sender_jid=sender_id + "@s.whatsapp.net",
            admission_mode="bot",
            from_me=False,
            paired_account_digest="b" * 64,
            sender_identity_digest=sender_digest,
            received_at=occurred_at,
            message_kind="text",
            text=message,
        )
        delivery = RawDeliveryV1(
            stream_name=WHATSAPP_INBOUND_TOPIC_V1,
            partition=0,
            offset=int(identifier[0]),
            message=inbound.model_dump_json().encode(),
        )
        assert core.process(delivery).outcome == "NO_ROUTE_COMPLETE"
        assert core.process(delivery).outcome == "NO_ROUTE_COMPLETE"

    deliver(event_id, text)
    assert runtime.human_inquiries.reports(sales) == []
    question_id = "3" * 64
    deliver(question_id, "@ask-fyralis Did Tamarind pay T-940?")
    app, _, headers = browser(runtime, policies[sales.principal_id])
    report_path = f"/api/jagadamba/whatsapp/intake/{event_id}/report"
    command = {"invoice_key": invoice_key}
    status, _, _ = invoke(
        preview_host(app, tmp_path, human_report_writes=True),
        method="POST",
        path=report_path,
        headers=headers,
        body=command,
    )
    assert status == 404
    app, _, headers = browser(runtime, policies[sales.principal_id], invoice_review=intake)
    host = preview_host(app, tmp_path, human_report_writes=True)
    finance_app, _, finance_headers = browser(
        runtime, policies[finance.principal_id], invoice_review=intake
    )
    finance_host = preview_host(finance_app, tmp_path, human_report_writes=True)
    assert (
        invoke(
            finance_host, method="POST", path=report_path, headers=finance_headers, body=command
        )[0]
        == 403
    )
    assert (
        invoke(
            host, method="POST", path=report_path, headers=headers, body={"invoice_key": "2" * 64}
        )[0]
        == 403
    )
    assert (
        invoke(
            host,
            method="POST",
            path=report_path.replace(event_id, question_id),
            headers=headers,
            body=command,
        )[0]
        == 400
    )
    status, _, raw = invoke(host, method="POST", path=report_path, headers=headers, body=command)
    assert status == 201, raw
    evidence_id = json.loads(raw)["evidence_id"]
    status, _, raw = invoke(host, method="POST", path=report_path, headers=headers, body=command)
    assert status == 200 and json.loads(raw)["evidence_id"] == evidence_id
    ledger.append_document_entitlement(
        tenant,
        invoice_source.source_instance_id,
        "T-940",
        DocumentEntitlement(
            capability=EntitlementCapability.UNAVAILABLE,
            observed_at=clock.now() + timedelta(minutes=1),
        ),
        "withdraw-invoice-reporting-access",
    )
    assert invoke(host, method="POST", path=report_path, headers=headers, body=command)[0] == 403
    ledger.append_document_entitlement(
        tenant,
        invoice_source.source_instance_id,
        "T-940",
        DocumentEntitlement(
            capability=EntitlementCapability.FINE_GRAINED,
            observed_at=clock.now() + timedelta(minutes=2),
            allowed_group_ids=(audience,),
        ),
        "restore-invoice-reporting-access",
    )
    status, _, raw = invoke(host, method="POST", path=report_path, headers=headers, body=command)
    assert status == 200 and json.loads(raw)["evidence_id"] == evidence_id
    source = runtime.evidence.get(tenant, evidence_id, finance).candidate
    assert runtime.evidence.get(tenant, evidence_id, outsider) is None
    assert source.source_created_at == occurred_at and source.content == text
    assert source.source_locator.endswith("/" + event_id)
    assert source.author_locator == "person-object:" + str(seller.object_id)
    assert dict(source.attributes)["source_channel"] == "whatsapp"
    assert runtime.human_inquiries.report_status(sales, evidence_id)["status"] == "pending"
    status, _, raw = invoke(app, method="GET", path="/evidence/" + evidence_id, headers=headers)
    assert status == 200, raw
    opened = json.loads(raw)
    assert opened["content"] == text and opened["source_locator"] == source.source_locator
    correction = {
        "command_id": "correct-t940-in-ask",
        "kind": "correction",
        "owner_object_id": company.object_id,
        "subject_object_ids": [invoice.object_id],
        "related_evidence_ids": [original.evidence_id],
        "corrects_evidence_id": evidence_id,
        "text": "I checked again. Tamarind expects a Monday transfer for T-940. No new promise.",
    }
    status, _, raw = invoke(
        app,
        method="POST",
        path="/ask/feedback",
        headers=headers,
        body=correction | {"subject_object_ids": [company.object_id]},
    )
    assert status == 409 and "original invoice" in json.loads(raw)["message"]
    status, _, raw = invoke(
        app, method="POST", path="/ask/feedback", headers=headers, body=correction
    )
    assert status == 201, raw
    correction_id = json.loads(raw)["evidence_id"]
    status, _, raw = invoke(
        app, method="POST", path="/ask/feedback", headers=headers, body=correction
    )
    assert status == 200 and json.loads(raw)["evidence_id"] == correction_id
    recorded = runtime.evidence.get(tenant, correction_id, finance).candidate
    assert runtime.evidence.get(tenant, correction_id, outsider) is None
    assert recorded.content == correction["text"]
    assert recorded.author_locator == source.author_locator
    assert recorded.source_created_at == clock.now()
    assert dict(recorded.attributes)["source_channel"] == "ask"
    assert dict(recorded.attributes)["corrects_evidence_id"] == evidence_id
    reports = runtime.human_inquiries.reports(sales)
    assert len(reports) == 2
    assert {r["evidence_id"] for r in reports} == {evidence_id, correction_id}
    assert all(r["subject_object_ids"] == [str(invoice.object_id)] for r in reports)
