"""Governed Slack parents declare manifests; captured files join the same finite media route."""

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from psycopg.types.json import Jsonb

from fyralis.app.media_contributions import SlackMediaSubmission
from fyralis.app.slack_authority import SlackAuthorizationProjector
from fyralis.app.slack_installation_authority import (
    PostgresSlackInstallationAuthorityStore,
    trusted_slack_authority_v1,
)
from fyralis.connectors import capture_media, inspect_media
from fyralis.evidence import DocumentEntitlement, EntitlementCapability
from fyralis.foundation import PrincipalContext, PrincipalId
from fyralis.ingestion import AuthorityAssertionV1


def _id(value: Any) -> Any:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()


def observe_slack_media(service: Any, message: Any, raw: Any, authority: Any) -> Any:
    """Called only after the current pure normalizer validates raw lineage and authority."""
    # Installation generations initialize source authority; capture never rewinds a newer
    # access withdrawal/restoration head.
    with service.connect() as c:
        head = c.execute(
            "SELECT authority_version FROM ingestion.installation_authorization_heads WHERE "
            "tenant_id=%s AND source_instance_id=%s",
            (str(authority.tenant_id), str(authority.source_instance_id)),
        ).fetchone()
    if head is None or head[0] < authority.installation_generation:
        SlackAuthorizationProjector(service.connect).reconcile_authority(
            trusted_slack_authority_v1(authority),
            authority_version=authority.installation_generation,
        )
    if message.resource_kind == "slack_file_event":
        observe_slack_file_event(service, message, raw, authority)
        return
    if message.ingress_kind == "slack_file":
        try:
            inspection = inspect_media(raw)
        except ValueError:
            return
        parts = message.resource_id.split("/")
        channel, ts, file_id = parts[1:4]
        with service.connect() as c:
            rows = c.execute(
                "SELECT command_id,payload,media_context FROM semantic_runs.human_request_events"
                " WHERE tenant_id=%s AND action='media_source' AND "
                "media_context->>'channel_id'=%s AND media_context->>'message_ts'=%s AND "
                "media_context->'authority'->>'source_instance_id'=%s AND "
                "COALESCE((media_context->>'retired')::boolean,false)=false ORDER BY created_at "
                "DESC",
                (str(authority.tenant_id), channel, ts, str(authority.source_instance_id)),
            ).fetchall()
        selected = next((r for r in rows if file_id in r[2]["files"]), None)
        if selected is None:
            raise ValueError("Slack media file requires its durably captured parent manifest")
        command, payload, context = selected
        if message.captured_at < datetime.fromisoformat(context["captured_at"]):
            raise ValueError("Slack file predates the current parent; reacquire it explicitly")
        identifier = context["files"][file_id]
        trusted = next(
            c
            for c in (*authority.public_channels, *authority.restricted_conversations)
            if c.channel_id == channel
        )
        synthetic = PrincipalContext(
            tenant_id=authority.tenant_id,
            principal_id=PrincipalId("slack-source-capture"),
            compartments=trusted.access.required_compartments,
            policy_version=1,
        )
        occurrence = capture_media(
            raw,
            objects=service.objects,
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            media_key=f"slack:{channel}:{ts}:{file_id}:{payload['command_id']}",
            source_revision=inspection.content_digest,
            title=context["titles"].get(file_id, "Slack attachment"),
            source_locator=f"fyralis://media/uploads/{identifier}/original",
            uploader_locator=context.get("uploader"),
            parent_locator=f"slack://{authority.workspace_id}/{channel}/{ts}",
            captured_at=message.captured_at,
            source_created_at=datetime.fromtimestamp(float(ts), UTC),
            access=trusted.access,
            entitlement=DocumentEntitlement(
                capability=EntitlementCapability.COARSE_ORGANIZATION,
                tenant_visible=True,
                observed_at=message.captured_at,
            ),
        )
        service.save_upload(synthetic, identifier, occurrence)
        with service.connect() as c:
            c.execute(
                "UPDATE semantic_runs.media_uploads SET command_id=%s WHERE tenant_id=%s AND "
                "upload_id=%s AND (command_id IS NULL OR command_id=%s)",
                (command, str(authority.tenant_id), identifier, command),
            )
        return
    payload = json.loads(raw)
    if message.ingress_kind == "slack_poll":
        channel = message.resource_id.split("/")[1]
        messages = payload.get("messages", [])
    elif message.ingress_kind == "slack_event":
        event = payload["event"]
        channel = event["channel"]
        if event.get("subtype") == "message_deleted":
            retire_slack_parent(service, authority, channel, event["deleted_ts"])
            return
        messages = [event.get("message", event)]
    else:
        return
    for parent in messages:
        files = [
            f for f in parent.get("files", []) if not str(f.get("mimetype", "")).startswith("text/")
        ]
        ts = parent.get("ts")
        if not ts:
            continue
        if not files:
            retire_slack_parent(service, authority, channel, ts)
            continue
        # File order, provider metadata and edited timestamp bind one source revision/manifest.
        identity = [str(authority.source_instance_id), channel, ts, parent.get("edited"), files]
        submission = _id(identity)
        command = "media:" + submission
        ids = {f["id"]: _id([submission, f["id"]]) for f in files}
        if len(ids) > 4:
            raise ValueError(
                "Slack contribution exceeds four files; explicit smaller capture required"
            )
        request = SlackMediaSubmission(command_id=submission, upload_ids=tuple(ids.values()))
        context = {
            "origin": "slack",
            "authority": authority.model_dump(mode="json"),
            "channel_id": channel,
            "message_ts": ts,
            "files": ids,
            "titles": {
                f["id"]: str(f.get("title") or f.get("name") or "Slack attachment")[:200]
                for f in files
            },
            "uploader": ("slack-user:" + parent["user"]) if parent.get("user") else None,
            "thread_ts": parent.get("thread_ts"),
            "caption": parent.get("text", ""),
            "captured_at": message.captured_at.isoformat(),
            "provider_revision": str(parent.get("edited", {}).get("ts") or ts),
            "processor": None,
            "retired": False,
        }
        with service.connect() as c, c.transaction():
            newer = c.execute(
                "SELECT 1 FROM semantic_runs.human_request_events WHERE tenant_id=%s AND "
                "action='media_source' AND media_context->'authority'->>'source_instance_id'=%s "
                "AND media_context->>'channel_id'=%s AND media_context->>'message_ts'=%s AND COA"
                "LESCE((media_context->>'provider_revision')::numeric,(media_context-"
                ">>'message_ts')::numeric)>%s LIMIT 1",
                (
                    str(authority.tenant_id),
                    str(authority.source_instance_id),
                    channel,
                    ts,
                    context["provider_revision"],
                ),
            ).fetchone()
            if newer:
                continue
            c.execute(
                "INSERT INTO semantic_runs.human_request_events(tenant_id,principal_id,command_i"
                "d,payload_digest,action,payload,media_context,media_state,created_at) "
                "VALUES(%s,'slack-source-capture',%s,%s,'media_source',%s,%s,'queued',%s) ON "
                "CONFLICT DO NOTHING",
                (
                    str(authority.tenant_id),
                    command,
                    _id(request.model_dump(mode="json")),
                    Jsonb(request.model_dump(mode="json")),
                    Jsonb(context),
                    message.captured_at,
                ),
            )
            c.execute(
                "UPDATE semantic_runs.human_request_events SET "
                "media_context=jsonb_set(media_context,'{retired}','true') WHERE tenant_id=%s "
                "AND action='media_source' AND command_id!=%s AND "
                "media_context->>'channel_id'=%s AND media_context->>'message_ts'=%s AND "
                "media_context->'authority'->>'source_instance_id'=%s AND COALESCE((media_contex"
                "t->>'provider_revision')::numeric,(media_context->>'message_ts')::numeric)<=%s",
                (
                    str(authority.tenant_id),
                    command,
                    channel,
                    ts,
                    str(authority.source_instance_id),
                    parent.get("edited", {}).get("ts") or ts,
                ),
            )


def retire_slack_parent(service: Any, authority: Any, channel: Any, ts: Any) -> Any:
    with service.connect() as c:
        c.execute(
            "UPDATE semantic_runs.human_request_events SET "
            "media_context=jsonb_set(media_context,'{retired}','true') WHERE tenant_id=%s AND "
            "action='media_source' AND media_context->>'channel_id'=%s AND "
            "media_context->>'message_ts'=%s AND "
            "media_context->'authority'->>'source_instance_id'=%s",
            (str(authority.tenant_id), channel, ts, str(authority.source_instance_id)),
        )


def authorize_slack_media(service: Any, principal: Any, context: Any) -> Any:
    if context.get("retired"):
        raise PermissionError("Slack attachment was removed or replaced")
    authority = context["authority"]
    current = PostgresSlackInstallationAuthorityStore(service.connect).load(
        AuthorityAssertionV1(
            tenant_id=authority["tenant_id"],
            source_instance_id=authority["source_instance_id"],
            connector_installation_id=authority["connector_installation_id"],
            installation_generation=authority["installation_generation"],
            source_type="slack",
        )
    )
    if not current.enabled:
        raise PermissionError("Slack installation disabled")
    channel = next(
        (
            c
            for c in (*current.public_channels, *current.restricted_conversations)
            if c.channel_id == context["channel_id"]
        ),
        None,
    )
    if channel is None or not channel.access.required_compartments <= principal.compartments:
        raise PermissionError("Slack conversation unavailable")
    with service.connect() as c:
        allowed = c.execute(
            "SELECT 1 FROM ingestion.installation_authorization_heads i JOIN "
            "ingestion.scope_authorization_heads s USING(tenant_id,source_instance_id) WHERE "
            "i.tenant_id=%s AND i.source_instance_id=%s AND i.installation_generation=%s AND "
            "i.connector_installation_id=%s AND i.active AND s.scope_kind='primary' AND "
            "s.reference_namespace='slack.channel.id' "
            "AND s.reference_value=%s AND s.access_state='allowed' AND s.required_compartments "
            "<@ %s AND NOT EXISTS(SELECT 1 FROM ingestion.item_lifecycle_heads l WHERE "
            "l.tenant_id=i.tenant_id AND l.source_instance_id=i.source_instance_id AND "
            "l.source_item_key=%s AND l.lifecycle_state!='active') AND NOT EXISTS(SELECT 1 "
            "FROM ingestion.primary_lifecycle_heads p WHERE p.tenant_id=i.tenant_id AND "
            "p.source_instance_id=i.source_instance_id AND "
            "p.reference_namespace='slack.channel.id' "
            "AND p.reference_value=s.reference_value AND p.lifecycle_state!='active')",
            (
                str(principal.tenant_id),
                authority["source_instance_id"],
                authority["installation_generation"],
                authority["connector_installation_id"],
                context["channel_id"],
                sorted(principal.compartments),
                context["channel_id"] + ":" + context["message_ts"],
            ),
        ).fetchone()
    if allowed is None:
        raise PermissionError("Slack source authority withdrawn")


class SlackMediaCapture:
    def __init__(self, connect: Any, objects: Any) -> None:
        self.connect, self.objects = connect, objects

    def save_upload(self, principal: Any, identifier: Any, occurrence: Any) -> Any:
        from fyralis.app.media_contributions import save_media_upload

        save_media_upload(self.connect, principal, identifier, occurrence)

    def observe(self, message: Any, raw: Any, authority: Any) -> Any:
        observe_slack_media(self, message, raw, authority)


def observe_slack_file_event(service: Any, message: Any, raw: bytes, authority: Any) -> None:
    from datetime import timedelta

    from fyralis.connectors import (
        AcquisitionLaneV1,
        AcquisitionResourceV1,
        PostgresAcquisitionState,
    )

    payload = json.loads(raw)
    event = payload["event"]
    kind = event["type"]
    file_id = event.get("file_id") or (
        event.get("file", {}).get("id")
        if isinstance(event.get("file"), dict)
        else event.get("file")
    )
    channel = event.get("channel_id") or event.get("channel")
    revision = str(event.get("event_ts") or payload["event_time"])
    with service.connect() as c:
        if c.execute(
            "SELECT 1 FROM semantic_runs.human_request_events WHERE tenant_id=%s AND "
            "action='media_source' AND media_context->'authority'->>'source_instance_id'=%s AND "
            "media_context->>'refresh_event_id'=%s LIMIT 1",
            (str(authority.tenant_id), str(authority.source_instance_id), payload["event_id"]),
        ).fetchone():
            return
        rows = c.execute(
            "SELECT command_id,payload,media_context FROM semantic_runs.human_request_events "
            "WHERE tenant_id=%s AND action='media_source' AND "
            "media_context->'authority'->>'source_instance_id'=%s AND media_context->'files' ? "
            "%s AND (%s::text IS NULL OR media_context->>'channel_id'=%s) ORDER BY created_at "
            "DESC LIMIT 101",
            (
                str(authority.tenant_id),
                str(authority.source_instance_id),
                file_id,
                channel,
                channel,
            ),
        ).fetchall()
    if len(rows) > 100:
        raise ValueError(
            "Slack file event exceeds 100 captured contexts; explicit reconciliation required"
        )
    seen = set()
    state = PostgresAcquisitionState(service.connect)
    for old_command, _old_payload, old_context in rows:
        parent = (old_context["channel_id"], old_context["message_ts"])
        if parent in seen:
            continue
        seen.add(parent)
        if float(old_context.get("provider_revision") or parent[1]) > float(revision):
            continue
        if parent[0] not in {
            c.channel_id for c in (*authority.public_channels, *authority.restricted_conversations)
        }:
            continue
        with service.connect() as c:
            c.execute(
                "UPDATE semantic_runs.human_request_events SET "
                "media_context=jsonb_set(media_context,'{retired}','true') WHERE tenant_id=%s "
                "AND action='media_source' AND "
                "media_context->'authority'->>'source_instance_id'=%s AND "
                "media_context->>'channel_id'=%s AND media_context->>'message_ts'=%s AND COALESC"
                "E((media_context->>'provider_revision')::numeric,(media_context-"
                ">>'message_ts')::numeric)<=%s",
                (str(authority.tenant_id), str(authority.source_instance_id), *parent, revision),
            )
        if kind in {"file_deleted", "file_unshared"}:
            continue
        submission = _id([old_command, payload["event_id"]])
        command = "media:" + submission
        ids = {old_file: _id([submission, old_file]) for old_file in old_context["files"]}
        request = SlackMediaSubmission(command_id=submission, upload_ids=tuple(ids.values()))
        context = {
            **old_context,
            "authority": authority.model_dump(mode="json"),
            "files": ids,
            "processor": None,
            "retired": False,
            "captured_at": message.captured_at.isoformat(),
            "provider_revision": revision,
            "refresh_event_id": payload["event_id"],
        }
        with service.connect() as c:
            c.execute(
                "INSERT INTO semantic_runs.human_request_events(tenant_id,principal_id,command_i"
                "d,payload_digest,action,payload,media_context,media_state,created_at) "
                "VALUES(%s,'slack-source-capture',%s,%s,'media_source',%s,%s,'queued',%s) ON "
                "CONFLICT DO NOTHING",
                (
                    str(authority.tenant_id),
                    command,
                    _id(request.model_dump(mode="json")),
                    Jsonb(request.model_dump(mode="json")),
                    Jsonb(context),
                    message.captured_at,
                ),
            )
        start = datetime.fromtimestamp(float(parent[1]), UTC) - timedelta(microseconds=1)
        end = datetime.fromtimestamp(float(revision), UTC) + timedelta(microseconds=1)
        lo, hi = int(start.timestamp() * 1000000), int(end.timestamp() * 1000000)
        for selected in ids:
            state.register_resource(
                AcquisitionResourceV1(
                    tenant_id=authority.tenant_id,
                    source_instance_id=authority.source_instance_id,
                    connector_installation_id=authority.connector_installation_id,
                    installation_generation=authority.installation_generation,
                    resource_id=f"file/{parent[0]}/{parent[1]}/{selected}/window/{lo}/{hi}",
                    lane=AcquisitionLaneV1.BACKFILL,
                    range_start=start,
                    range_end=end,
                ),
                now=message.captured_at,
            )
