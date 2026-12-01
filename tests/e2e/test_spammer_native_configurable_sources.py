"""Opt-in native HTTP/custody/replay qualification against the dedicated scale run.

Requires the spammer checkout and its five mocks running with the same run ID.
Only aggregate counts/digests are printed; credentials and provider bodies stay in memory.
This gate uses memory custody and makes no Kafka, canonical-write or live-provider claim.
"""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pytest
from pydantic import SecretStr

from fyralis.connectors import fireflies, gmail, grafana
from fyralis.connectors import google_calendar as calendar
from fyralis.connectors import google_drive as drive
from fyralis.connectors.http import (
    EnvironmentSecretReferenceV1,
    SourceHttpLimitsV1,
    SourceRuntimeCredentialV1,
)
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from fyralis.foundation import AccessLabel

pytestmark = pytest.mark.skipif(
    os.environ.get("FYRALIS_SPAMMER_NATIVE_LOAD") != "1",
    reason="set FYRALIS_SPAMMER_NATIVE_LOAD=1 with five local spammer mocks",
)


@pytest.fixture(scope="module")
def corpus():
    root = Path(os.environ.get("FYRALIS_SPAMMER_ROOT", "/home/sarthak/spammer"))
    # Use the spammer's own DB runtime and token issuer without adding its dependencies
    # to Fyralis. The returned credentials are never included in proof output.
    program = """
import asyncio,json,os
from uuid import UUID
from dotenv import load_dotenv
from spammers.common.db import create_pool
from spammers.common.google_token import mint_access_token,GOOGLE_WORKSPACE_READONLY_SCOPES
async def main():
 load_dotenv('.env',override=True)
 pool=await create_pool()
 rid=UUID(os.environ.get('SPAMMER_RUN_ID','8634deeb-dedd-57ab-92f8-eed335cc40da'))
 ff=dict(await pool.fetchrow(
  'SELECT owner_user_id,api_token FROM app_fireflies.workspaces WHERE run_id=$1',rid))
 gf=dict(await pool.fetchrow(
  'SELECT org_id,org_name,sa_token FROM app_grafana.instances WHERE run_id=$1',rid))
 cal=await pool.fetchval(
  'SELECT c.calendar_id FROM app_calendar.calendars c '
  'JOIN app_calendar.accounts a ON a.id=c.account_pk '
  'WHERE a.run_id=$1 AND c.calendar_id=$2',rid,'scale-000@alpenlabs.io')
 counts={}
 for key,query in {
 'gmail':("SELECT count(*) FROM app_gmail.messages m "
   "JOIN app_gmail.threads t ON t.id=m.thread_pk "
   "JOIN app_gmail.mailboxes b ON b.id=t.mailbox_pk "
   "JOIN app_gmail.customers c ON c.id=b.customer_pk "
   "WHERE c.run_id=$1 AND b.email='scale-000@alpenlabs.io'"),
 'calendar':("SELECT count(*) FROM app_calendar.events e "
   "JOIN app_calendar.calendars c ON c.id=e.calendar_pk "
   "JOIN app_calendar.accounts a ON a.id=c.account_pk "
   "WHERE a.run_id=$1 AND c.calendar_id='scale-000@alpenlabs.io'"),
 'drive':("SELECT count(*) FROM app_drive.files f "
   "JOIN app_drive.drives d ON d.id=f.drive_pk "
   "JOIN app_drive.installations i ON i.id=d.installation_pk "
   "WHERE i.run_id=$1 AND d.drive_id='ingestion-scale-drive'"),
 'fireflies':("SELECT count(*) FROM app_fireflies.transcripts t "
   "JOIN app_fireflies.workspaces w ON w.id=t.workspace_pk WHERE w.run_id=$1"),
 'grafana':("SELECT count(*) FROM app_grafana.annotations a "
   "JOIN app_grafana.instances i ON i.id=a.instance_pk WHERE i.run_id=$1")
 }.items(): counts[key]=await pool.fetchval(query,rid)
 token=mint_access_token('scale-000@alpenlabs.io',
  ' '.join(sorted(GOOGLE_WORKSPACE_READONLY_SCOPES)))[0]
 print(json.dumps(dict(ff=ff,gf=gf,calendar_id=cal,counts=counts,token=token)))
 await pool.close()
asyncio.run(main())
"""
    result = subprocess.run(
        [str(root / ".venv/bin/python"), "-c", program],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(result.stdout)


def credential(secret):
    return SourceRuntimeCredentialV1(secret=SecretStr(secret))


def common(source):
    return dict(
        tenant_id="tenant-scale",
        source_instance_id=f"{source}:scale",
        connector_installation_id=f"{source}-scale",
        installation_generation=1,
        enabled=True,
        credential_reference=EnvironmentSecretReferenceV1(
            variable_name="FYRALIS_SYNTHETIC_CREDENTIAL"
        ),
    )


def proof(source, count, expected, objects, broker, digests, pages, *, inventory_records=None):
    assert expected > 0
    assert count == expected
    assert objects.write_count == broker.publish_count
    print(
        json.dumps(
            dict(
                source=source,
                records=count,
                inventory_records=count if inventory_records is None else inventory_records,
                pages=pages,
                custody_objects=objects.write_count,
                normalized_digest=hashlib.sha256("".join(digests).encode()).hexdigest(),
            ),
            sort_keys=True,
        )
    )


def test_gmail_native_scale(corpus):
    subject = "scale-000@alpenlabs.io"
    config = gmail.GmailInstallationConfigV1(
        **common("gmail"),
        api_url="http://127.0.0.1:7004",
        authorization_mode=gmail.GmailAuthorizationModeV1.USER_OAUTH,
        granted_scopes=(gmail.GMAIL_READONLY_SCOPE,),
        selected_mailboxes=(
            gmail.GmailMailboxV1(email_address=subject, owner_principal_id="principal:scale"),
        ),
        limits=gmail.GmailAcquisitionLimitsV1(page_size=100, max_requests=100000),
    )
    client = gmail.GmailReadOnlyClientV1(
        config, credential(corpus["token"]), credential_mailbox_address=subject
    )
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    token, seen, digests, pages = None, set(), [], 0
    client.verify_mailbox(subject)
    while True:
        page = client.list_messages_page(subject, page_token=token)
        pages += 1
        for reference in page.messages:
            assert reference.message_id not in seen
            seen.add(reference.message_id)
            result = gmail.capture_gmail_message_v1(
                config,
                subject,
                reference.message_id,
                client,
                current_configuration=lambda: config,
                objects=objects,
                broker=broker,
            )
            raw = objects.read(result.receipt.object_receipt.object_key)
            normalized = gmail.normalize_gmail_message_bundle_v1(raw)
            assert normalized == gmail.normalize_gmail_message_bundle_v1(raw)
            digests.append(normalized.semantic_revision_sha256)
        token = page.next_page_token
        if token is None:
            break
    assert pages > 1
    proof("gmail", len(seen), corpus["counts"]["gmail"], objects, broker, digests, pages)


def test_calendar_native_scale(corpus):
    subject = "scale-000@alpenlabs.io"
    config = calendar.GoogleCalendarInstallationConfigV1(
        **common("google-calendar"),
        api_url="http://127.0.0.1:7005",
        authorization_mode=calendar.GoogleCalendarAuthorizationModeV1.USER_OAUTH,
        granted_scopes=calendar.GOOGLE_CALENDAR_READONLY_SCOPES,
        selected_subjects=(
            calendar.GoogleCalendarSubjectV1(
                email_address=subject,
                owner_principal_id="principal:scale",
                selected_calendars=(
                    calendar.GoogleCalendarSelectedCalendarV1(calendar_id=corpus["calendar_id"]),
                ),
            ),
        ),
        selected_event_types=(calendar.GoogleCalendarEventTypeV1.DEFAULT,),
        limits=calendar.GoogleCalendarAcquisitionLimitsV1(page_size=100),
    )
    client = calendar.GoogleCalendarReadOnlyClientV1(
        config, credential(corpus["token"]), credential_subject=subject
    )
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    token, seen, digests, pages = None, set(), [], 0
    while True:
        page = client.list_events_page(subject, corpus["calendar_id"], page_token=token)
        receipt = calendar.capture_google_calendar_event_page_v1(
            config,
            subject,
            page,
            requested_page_token=token,
            current_configuration=lambda: config,
            objects=objects,
            broker=broker,
            captured_at=datetime(2026, 11, 7, tzinfo=UTC),
        )
        raw = objects.read(receipt.object_receipt.object_key)
        normalized = calendar.normalize_google_calendar_event_page_v1(raw, config)
        assert normalized == calendar.normalize_google_calendar_event_page_v1(raw, config)
        for event in normalized.events:
            assert event.event_id not in seen
            seen.add(event.event_id)
        digests.append(hashlib.sha256(normalized.model_dump_json().encode()).hexdigest())
        pages += 1
        token = page.next_page_token
        if token is None:
            break
    assert pages > 1
    proof("calendar", len(seen), corpus["counts"]["calendar"], objects, broker, digests, pages)


def test_fireflies_native_scale(corpus):
    config = fireflies.FirefliesInstallationConfigV1(
        **common("fireflies"),
        api_url="http://127.0.0.1:7022",
        expected_user_id=corpus["ff"]["owner_user_id"],
        coverage_mode=fireflies.FirefliesCoverageModeV1.PRINCIPAL_ACCESSIBLE,
        limits=fireflies.FirefliesAcquisitionLimitsV1(page_size=50, max_requests=100000),
    )
    client = fireflies.FirefliesGraphQLClientV1(config, credential(corpus["ff"]["api_token"]))
    discovery = client.discover_transcripts(
        from_date=datetime(2020, 1, 1, tzinfo=UTC), to_date=datetime(2027, 1, 1, tzinfo=UTC)
    )
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    digests = []
    for reference in discovery.transcripts:
        result = fireflies.capture_fireflies_transcript_v1(
            config,
            reference,
            client,
            current_configuration=lambda: config,
            objects=objects,
            broker=broker,
        )
        raw = objects.read(result.receipt.object_receipt.object_key)
        normalized = fireflies.normalize_fireflies_transcript_capture_v1(raw)
        assert normalized == fireflies.normalize_fireflies_transcript_capture_v1(raw)
        digests.append(hashlib.sha256(normalized.model_dump_json().encode()).hexdigest())
    proof(
        "fireflies",
        len(discovery.transcripts),
        corpus["counts"]["fireflies"],
        objects,
        broker,
        digests,
        discovery.pages,
    )


def test_drive_native_scale(corpus):
    authority = drive.GoogleDriveInstallationAuthorityV1(
        **{k: v for k, v in common("google-drive").items() if k != "credential_reference"},
        provider_principal_id="permission:scale-000@alpenlabs.io",
        selected_roots=(
            drive.GoogleDriveTrustedRootV1(
                root_file_id="ingestion-scale-drive",
                shared_drive_id="ingestion-scale-drive",
                display_name="Scale",
                access_ceiling=AccessLabel(
                    tenant_id="tenant-scale", required_compartments=frozenset()
                ),
            ),
        ),
    )
    config = drive.GoogleDriveProviderFreeConfigV1(
        authority=authority,
        drive_base_url="http://127.0.0.1:7007",
        docs_base_url="http://127.0.0.1:7007",
        http_limits=SourceHttpLimitsV1(),
    )
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    client = drive.GoogleDriveProviderFreeClientV1(
        config, credential(corpus["token"]), current_authority=lambda: authority
    )
    capture = client.capture_selected_root_consistently("ingestion-scale-drive")
    root = drive.custody_google_drive_root_capture_v1(
        capture, authority, objects=objects, broker=broker
    )
    client = drive.GoogleDriveProviderFreeClientV1(
        config,
        credential(corpus["token"]),
        current_authority=lambda: authority,
        current_custody=lambda _: root,
    )
    digests = []
    files = tuple(
        file
        for file in capture.stable_inventory.inventory.files
        if file.mime_type != "application/vnd.google-apps.folder"
    )
    assert len(files) == corpus["counts"]["drive"]
    assert len(capture.pages) > 20
    for file in files[:25]:
        read = client.read_custodied_file(root, objects, file.file_id)
        receipt = drive.custody_google_drive_file_read_v1(
            read, root, authority, objects=objects, broker=broker
        )
        normalized = drive.normalize_google_drive_mixed_file_custody_v1(
            receipt, root, authority, objects=objects
        )
        assert normalized == drive.normalize_google_drive_mixed_file_custody_v1(
            receipt, root, authority, objects=objects
        )
        digests.append(hashlib.sha256(normalized.model_dump_json().encode()).hexdigest())
    proof(
        "drive",
        len(digests),
        min(25, corpus["counts"]["drive"]),
        objects,
        broker,
        digests,
        len(capture.pages),
        inventory_records=len(files),
    )


def test_grafana_native_scale(corpus):
    config = grafana.GrafanaInstallationConfigV1(
        **common("grafana"),
        base_url="http://127.0.0.1:7010",
        expected_organization_id=corpus["gf"]["org_id"],
        expected_organization_name=corpus["gf"]["org_name"],
        api_profile=grafana.GrafanaApiProfileV1.LEGACY_V11,
        expected_major_version=11,
        selected_dashboard_uids=("aGz3kPq7x", "bH7lMt2wz", "cQ9rNv5ka", "dW1sPx8mb"),
        annotation_scopes=(
            *(
                grafana.GrafanaAnnotationScopeV1(dashboard_uid=uid)
                for uid in ("aGz3kPq7x", "bH7lMt2wz", "cQ9rNv5ka", "dW1sPx8mb")
            ),
            grafana.GrafanaAnnotationScopeV1(tags=("deploy",)),
            grafana.GrafanaAnnotationScopeV1(tags=("incident",)),
        ),
        limits=grafana.GrafanaAcquisitionLimitsV1(
            annotation_page_size=100, max_annotation_slice_milliseconds=2592000000
        ),
    )
    client = grafana.GrafanaReadOnlyClientV1(config, credential(corpus["gf"]["sa_token"]))
    client.verify_installation()
    objects, broker = InMemoryRawObjectStore(), InMemoryRawBroker()
    seen, digests, pages = set(), [], 0
    for page in (
        page
        for scope in config.annotation_scopes
        for page in client.iter_annotation_window(
            scope, from_milliseconds=1577836800000, to_milliseconds=1798761600000
        )
    ):
        receipt = grafana.capture_grafana_raw_page_v1(
            config, page, current_configuration=lambda: config, objects=objects, broker=broker
        )
        raw = objects.read(receipt.object_receipt.object_key)
        replay = grafana.replay_grafana_raw_page_custody_v1(raw, config)
        assert replay == page
        pages += 1
        if page.saturated:
            continue
        normalized = grafana.normalize_grafana_annotation_page_v1(config, replay, poll_revision=1)
        for annotation in normalized:
            seen.add(annotation.annotation_id)
        digests.append(hashlib.sha256(repr(normalized).encode()).hexdigest())
    proof("grafana", len(seen), corpus["counts"]["grafana"], objects, broker, digests, pages)
