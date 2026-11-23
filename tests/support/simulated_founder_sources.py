"""Fictional provider records through existing native source adapters and stores."""

from __future__ import annotations

import base64
import hashlib
import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fyralis.app.gmail_access import GmailMessageAccessService
from fyralis.app.gmail_documents import GmailMessageProjectionService
from fyralis.app.source_trial import (
    TrialActorLabelV1,
    TrialEntitySeedV1,
    TrialGroundingCatalogV1,
    TrialImportLimitsV1,
    TrialSourceImporterV1,
)
from fyralis.app.source_trial_jira import JiraTrialSourceImporterV3
from fyralis.connectors.gmail import (
    GMAIL_READONLY_SCOPE,
    GmailAuthorizationModeV1,
    GmailInstallationConfigV1,
    GmailMailboxV1,
    adapt_gmail_message_v1,
    normalize_gmail_message_bundle_v1,
)
from fyralis.connectors.http import EnvironmentSecretReferenceV1
from fyralis.evidence import EvidenceLedger, RevisionCapability, SourceDescriptor
from fyralis.foundation import FrozenClock, PrincipalContext
from fyralis.ingestion import NormalizedObservationV1, NormalizedObservationV2
from fyralis.objects import ObjectKind, ObjectRegistry
from fyralis.workflows import DocumentRouteCoordinator
from tests.ingestion.test_trial_adapter import notion_observation
from tests.support.app_jira_trial_import_postgres import _observation as jira_template
from tests.support.app_jira_trial_import_postgres import _spool as jira_spool
from tests.support.app_source_trial_postgres import _spool
from tests.support.ingestion_trial_observation import observation as slack_template

TENANT = "synthetic-founder-live-20261109"
FOUNDER = "principal:mara@rook.invalid"
NOW = datetime(2026, 11, 9, 12, tzinfo=UTC)
CORPUS = (
    (
        "slack",
        (
            "Atlas launch scope is pending. Mara must confirm the revised "
            "scope; no launch is recorded."
        ),
    ),
    (
        "slack",
        (
            "Atlas engineering: the SSO implementation is complete, but "
            "implementation is not security acceptance."
        ),
    ),
    (
        "slack",
        "Atlas sales: the customer expects SSO and a signed support plan before the pilot starts.",
    ),
    (
        "slack",
        (
            "Atlas support: the onboarding runbook is drafted. The escalation"
            " contact still needs confirmation."
        ),
    ),
    (
        "slack",
        (
            "Atlas design: the onboarding walkthrough was reviewed; the team "
            "has no further design requests."
        ),
    ),
    ("slack", "Atlas release: do not equate a merged pull request with a production launch."),
    (
        "slack",
        "Atlas previous scope draft included SSO only. The customer later added the support plan.",
    ),
    (
        "slack",
        (
            "Atlas: Mara is the CEO and owns the revised launch-scope "
            "decision; Lena owns security acceptance."
        ),
    ),
    (
        "slack",
        (
            "Atlas engineering can run the final smoke check after the scope "
            "and security decisions are recorded."
        ),
    ),
    (
        "slack",
        (
            "Atlas has not been launched. The team is waiting for scope "
            "confirmation, not another implementation pass."
        ),
    ),
    (
        "slack",
        (
            "Atlas team update: the support-plan draft is ready for Mara to "
            "review with the revised scope."
        ),
    ),
    (
        "slack",
        (
            "Atlas: there is no committed pilot start date until acceptance "
            "and revised scope are confirmed."
        ),
    ),
    ("jira", "Atlas SSO implementation is merged. Security acceptance by Lena remains open."),
    (
        "jira",
        "Atlas revised launch scope requires Mara's confirmation; the earlier scope is outdated.",
    ),
    ("jira", "Atlas onboarding runbook is drafted; confirm the escalation contact before launch."),
    (
        "jira",
        "Atlas production smoke test is waiting for scope confirmation and security acceptance.",
    ),
    (
        "notion",
        (
            "Atlas success means enterprise SSO, an agreed support plan, "
            "security acceptance and a successful production smoke test. No "
            "launch is recorded."
        ),
    ),
    (
        "notion",
        (
            "Atlas responsibilities: Mara confirms scope and support terms. "
            "Lena confirms security acceptance. Engineering runs the "
            "production smoke test afterward."
        ),
    ),
    (
        "gmail",
        (
            "Private customer update for Mara: the Atlas pilot requires the "
            "revised scope and support plan. This is a request, not customer "
            "acceptance. Launch has not been approved."
        ),
    ),
    (
        "gmail",
        (
            "Private commercial note for Mara: Rook's customer offered a "
            "planning slot, but signed scope, security acceptance and "
            "production smoke evidence are still missing."
        ),
    ),
)


def digest(value: object) -> str:
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()


def _raw(directory: Path, source: str, ordinal: int, text: str):
    raw = json.dumps({"source": source, "ordinal": ordinal, "text": text}, sort_keys=True).encode()
    sha = hashlib.sha256(raw).hexdigest()
    target = directory / "raw" / (sha + ".json")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(raw)
    return (
        {"object_key": "raw/" + sha + ".json", "content_digest": sha, "content_length": len(raw)},
    )


def ingest(connect, directory: Path, *, tenant: str = TENANT, founder: str = FOUNDER):
    directory.mkdir(parents=True, exist_ok=True)
    clock = FrozenClock(NOW)

    def authority(source):
        return {
            "tenant_id": tenant,
            "source_instance_id": source + ":founder-simulation",
            "connector_installation_id": source + "-simulation",
            "installation_generation": 1,
        }

    slack, notion, jira = [], [], []
    for i, (source, text) in enumerate(CORPUS):
        at = NOW - timedelta(hours=24) + timedelta(minutes=i)
        revision = at.isoformat(timespec="microseconds")
        raw = _raw(directory, source, i, text)
        if source == "slack":
            ts = f"{int(at.timestamp())}.000000"
            base = slack_template()
            data = base.model_dump(mode="python")
            data.update(
                authority_assertion=authority(source),
                provider_item_id=f"C1:{ts}",
                provider_revision_id=ts,
                immutable_event_id=f"slack:C1:{ts}:{ts}",
                source_created_at=at,
                source_updated_at=at,
                author_locator="slack:user:MARA",
                source_locator=f"slack://ROOK/C1/{ts}",
                raw_objects=raw,
                payload=base.payload.model_copy(update={"message_timestamp": ts, "text": text}),
            )
            slack.append(NormalizedObservationV1.model_validate(data, strict=True))
        elif source == "notion":
            base = notion_observation()
            key = "atlas-page-" + str(i)
            data = base.model_dump(mode="python")
            block = base.payload.blocks[-1].model_copy(update={"block_id": key, "text": text})
            data.update(
                authority_assertion=authority(source),
                provider_item_id=key,
                provider_revision_id=revision,
                immutable_event_id=f"notion:{key}:{revision}",
                source_created_at=at,
                source_updated_at=at,
                author_locator="notion:user:LENA",
                source_locator="https://notion.invalid/" + key,
                raw_objects=raw,
                container_claim=base.container_claim.model_copy(
                    update={"reference_value": key, "display_name": "Atlas launch plan"}
                ),
                payload=base.payload.model_copy(
                    update={"page_id": key, "title": "Atlas launch plan", "blocks": (block,)}
                ),
            )
            notion.append(NormalizedObservationV1.model_validate(data, strict=True))
        elif source == "jira":
            base = jira_template("jira_issue.json")
            key = f"ATLAS-{i}"
            issue = str(20000 + i)
            data = base.model_dump(mode="python")
            payload = base.payload.model_copy(
                update={
                    "issue_id": issue,
                    "issue_key": key,
                    "summary": text,
                    "description": text,
                    "created_at": at,
                    "updated_at": at,
                    "reporter": base.payload.reporter.model_copy(
                        update={"display_name": "Lena", "account_id": "lena"}
                    ),
                    "assignee": base.payload.assignee.model_copy(
                        update={"display_name": "Lena", "account_id": "lena"}
                    ),
                }
            )
            data.update(
                authority_assertion=authority(source),
                provider_item_id="jira:issue:" + issue,
                provider_revision_id=revision,
                immutable_event_id=f"jira:issue:{issue}:{revision}",
                source_created_at=at,
                source_updated_at=at,
                source_locator="jira://rook/issue/" + issue,
                raw_objects=raw,
                payload=payload,
                container_claim=base.container_claim.model_copy(
                    update={"display_name": "Atlas delivery"}
                ),
                subject_claim=base.subject_claim.model_copy(
                    update={"reference_value": issue, "display_name": key + " " + text}
                ),
                attributes=(("jira_issue_key", key), ("jira_status", "In Progress")),
            )
            jira.append(NormalizedObservationV2.model_validate(data, strict=True))
    catalog = TrialGroundingCatalogV1(
        actor_labels=(
            TrialActorLabelV1(author_locator="slack:user:MARA", canonical_name="Mara"),
            TrialActorLabelV1(author_locator="notion:user:LENA", canonical_name="Lena"),
        ),
        entities=(
            TrialEntitySeedV1(canonical_name="Rook", kind=ObjectKind.ORGANIZATION),
            TrialEntitySeedV1(canonical_name="Atlas", kind=ObjectKind.PROJECT),
        ),
    )
    TrialSourceImporterV1(connect, clock=clock).run(
        (_spool(directory / "slack", tuple(slack)), _spool(directory / "notion", tuple(notion))),
        directory / "collaboration-import.json",
        grounding_catalog=catalog,
        limits=TrialImportLimitsV1(
            max_observations=30, max_evidence=100, cohort_size=20, assimilation_batch_size=20
        ),
    )
    JiraTrialSourceImporterV3(connect, clock=clock).run(
        jira_spool(directory / "jira", tuple(jira)), directory / "jira-import.json"
    )
    ledger = EvidenceLedger(connect, clock=clock)
    objects = ObjectRegistry(connect, ledger, clock=clock)
    ledger.register_source(
        SourceDescriptor(
            tenant_id=tenant,
            source_instance_id="gmail:founder-simulation",
            descriptor_version=1,
            source_type="gmail",
            semantic_role="Customer emails to the CEO",
            authority_notes="Fictional qualification fixture; no provider account",
            freshness_notes="Dated simulated messages",
            revision_capability=RevisionCapability.FULL_SNAPSHOT_TOTAL_ORDER,
        )
    )
    config = GmailInstallationConfigV1(
        tenant_id=tenant,
        source_instance_id="gmail:founder-simulation",
        connector_installation_id="gmail-simulation",
        installation_generation=1,
        enabled=True,
        api_url="https://gmail.googleapis.com",
        credential_reference=EnvironmentSecretReferenceV1(variable_name="SIMULATED_GMAIL_UNUSED"),
        authorization_mode=GmailAuthorizationModeV1.USER_OAUTH,
        granted_scopes=(GMAIL_READONLY_SCOPE,),
        selected_mailboxes=(
            GmailMailboxV1(email_address="mara@rook.invalid", owner_principal_id=founder),
        ),
    )
    mail_ids = []
    (directory / "gmail-config.json").write_text(config.model_dump_json(indent=2))
    for i, (source, text) in enumerate(CORPUS):
        if source != "gmail":
            continue
        at = NOW - timedelta(hours=24) + timedelta(minutes=i)
        encoded = base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")
        message = {
            "id": f"message-{i}",
            "threadId": f"thread-{i}",
            "historyId": str(1000 + i),
            "internalDate": str(int(at.timestamp() * 1000)),
            "labelIds": ["INBOX"],
            "sizeEstimate": len(text) + 512,
            "snippet": text,
            "payload": {
                "partId": "",
                "mimeType": "text/plain",
                "filename": "",
                "headers": [
                    {"name": "From", "value": "customer@customer.invalid"},
                    {"name": "To", "value": "mara@rook.invalid"},
                    {"name": "Subject", "value": "Atlas pilot scope"},
                ],
                "body": {"data": encoded, "size": len(text.encode())},
            },
        }
        provider = json.dumps(message, sort_keys=True).encode()
        bundle = json.dumps(
            {
                "schema_version": "gmail-raw-message-bundle-v1",
                "installation_generation": 1,
                "mailbox_address": "mara@rook.invalid",
                "message_id": message["id"],
                "thread_id": message["threadId"],
                "history_id": message["historyId"],
                "message_response_base64": base64.b64encode(provider).decode(),
                "message_response_sha256": hashlib.sha256(provider).hexdigest(),
                "attachments": [],
            },
            sort_keys=True,
        ).encode()
        (directory / "raw" / (hashlib.sha256(bundle).hexdigest() + ".gmail.json")).write_bytes(
            bundle
        )
        adapted = adapt_gmail_message_v1(
            normalize_gmail_message_bundle_v1(bundle), config, revision_order=1
        )
        (directory / f"gmail-adapted-{i}.json").write_text(adapted.model_dump_json(indent=2))
        receipt = GmailMessageProjectionService(ledger, objects).project(
            adapted,
            principal=PrincipalContext(
                tenant_id=tenant, principal_id=adapted.grounding_principal_id, policy_version=1
            ),
            command_id=f"simulated-gmail-{i}",
        )
        GmailMessageAccessService(ledger).apply_current(
            adapted, config, observed_at=NOW, command_id=f"simulated-gmail-owner-{i}"
        )
        mail_ids.extend(str(e.evidence_id) for e in receipt.document.inserted_evidence)
    coordinator = DocumentRouteCoordinator(ledger, clock=clock)
    while coordinator.run_once(tenant, "simulated-document-release", limit=100):
        pass
    with connect() as c:
        rows = c.execute(
            (
                "SELECT item.evidence_id,item.source_instance_id,route.event_id "
                "FROM evidence.items item JOIN evidence.route_outbox route "
                "USING(tenant_id,evidence_id) WHERE item.tenant_id=%s AND "
                "route.status='pending' ORDER BY item.evidence_sequence"
            ),
            (tenant,),
        ).fetchall()
        roster = {
            name: str(oid)
            for oid, name in c.execute(
                (
                    "SELECT object_id,canonical_name FROM objects.objects WHERE "
                    "tenant_id=%s AND canonical_name IN ('Rook','Atlas','Mara')"
                ),
                (tenant,),
            )
        }
    assert set(roster) == {"Rook", "Atlas", "Mara"}, roster
    counts = {
        source: sum(str(instance).startswith(source + ":") for _, instance, _ in rows)
        for source in ["slack", "jira", "notion", "gmail"]
    }
    assert all(counts.values()), counts
    receipt = {
        "corpus_digest": digest(CORPUS),
        "provider_records": len(CORPUS),
        "canonical_pending_evidence": len(rows),
        "source_counts": counts,
        "evidence_ids": [str(r[0]) for r in rows],
        "route_event_ids": [str(r[2]) for r in rows],
        "mail_evidence_ids": mail_ids,
        "payload_digests": {},
        "roster": roster,
        "boundary": (
            "Authored normalized Slack/Notion/Jira source records and native "
            "Gmail raw-body normalization; no real source network, Kafka or "
            "S3 claim"
        ),
    }
    with connect() as c:
        receipt["payload_digests"] = {
            str(k): v
            for k, v in c.execute(
                "SELECT evidence_id,stable_payload_digest FROM evidence.items WHERE tenant_id=%s",
                (tenant,),
            )
        }
    (directory / "source-receipt.json").write_text(json.dumps(receipt, indent=2) + "\n")
    return receipt
