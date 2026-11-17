"""E1 signed hints must durably wake selected REST owners before successful acknowledgement."""

import json
from datetime import UTC, datetime, timedelta

from fyralis.app.notion_event_reconciliation import NotionEventReconcilerV1
from fyralis.app.notion_installation_authority import notion_authority_digest_v1
from fyralis.connectors.notion.managed_acquisition import (
    managed_notion_acquisition_installation_v2,
    managed_notion_selected_resources_v2,
)
from fyralis.connectors.runtime import AcquisitionLaneV1, PostgresAcquisitionState, RawCustodyError
from tests.app import test_source_notion_webhook_postgres as w

NOW = datetime(2026, 11, 16, tzinfo=UTC)


def test_e1_selected_data_source_hint_custody_requires_durable_native_wake():
    grant = w.authority(managed=True)
    reference = w.SourceSecretReferenceV1(secret_id="secret://kubernetes/fixture/notion/pair")

    class Objects(w.InMemoryRawObjectStore):
        fail = True

        def put_if_absent(self, *args):
            if self.fail:
                raise RawCustodyError("synthetic control custody unavailable")
            return super().put_if_absent(*args)

    objects = Objects()
    with w._disposable_database() as (dsn, roles, passwords):

        def connect():
            connection = w.psycopg.connect(
                dsn, user=roles["source-runtime"], password=passwords["source-runtime"]
            )
            w.bind_tenant_session(connection, str(grant.tenant_id))
            return connection

        store = w.PostgresSourceConnectionStoreV1(connect, tenant_id=str(grant.tenant_id))
        generation = grant.installation_generation
        lifecycle = w.SourceConnectionLifecycleV1(
            connector_installation_id=grant.connector_installation_id,
            installation_generation=generation,
            canary_item_limit=2,
            commit_transition=store.commit_transition,
        )
        lifecycle.record_authorization_ready(
            installation_generation=generation, secret_reference=reference
        )
        lifecycle.record_authority_verified(
            installation_generation=generation, authority_reference=w.WORKSPACE
        )
        lifecycle.record_scope_selected(
            installation_generation=generation, scope_ids=w.managed_notion_scope_ids_v2(grant)
        )
        lifecycle.record_bounded_canary_passed(installation_generation=generation, item_count=1)
        lifecycle.record_ready(installation_generation=generation)
        lifecycle.activate(installation_generation=generation)
        state = PostgresAcquisitionState(connect)
        installation = managed_notion_acquisition_installation_v2(
            grant,
            authority_digest=notion_authority_digest_v1(grant),
            credential_reference=reference.secret_id,
        )
        state.register_installation(installation, now=NOW)
        resources = managed_notion_selected_resources_v2(installation, grant)
        query = next(r for r in resources if r.resource_id.endswith("/query"))
        for resource in resources:
            state.register_resource(resource, now=NOW + timedelta(minutes=5))
        handler = w.NotionWebhookCustodyHandlerV1(
            tenant_id=str(grant.tenant_id),
            load_current_authority=lambda: grant,
            load_lifecycle=lambda _: store.load(
                connector_installation_id=grant.connector_installation_id,
                installation_generation=generation,
            ),
            latest_generation=lambda connector: store.latest_generation(
                connector_installation_id=connector, minimum_generation=generation
            ),
            source_secret_reference=reference,
            resolve_verification_token=lambda: w.TOKEN,
            expected_workspace_id=w.WORKSPACE,
            expected_integration_id=w.INTEGRATION,
            expected_subscription_id=w.SUBSCRIPTION,
            objects=objects,
            reconcile=NotionEventReconcilerV1(
                state,
                credential_reference=reference.secret_id,
                current_authority=lambda: grant,
                clock=lambda: NOW,
            ),
        )
        body = json.dumps(w.payload("data_source.content_updated")).encode()
        with w.serve(handler) as post:
            assert post(body, "sha256=" + "0" * 64) == (503, b"")
            assert post(body) == (503, b"")
            assert state.cursor(installation, query).next_eligible_at == NOW + timedelta(minutes=5)
            assert objects.write_count == 0
            objects.fail = False
            assert post(body) == (200, b"")
            saved_cursor = state.cursor(installation, query)
            lifecycle.disconnect(installation_generation=generation)
            store.start_successor(
                connector_installation_id=grant.connector_installation_id,
                predecessor_generation=generation,
            )
            assert post(body) == (503, b"")
            assert state.cursor(installation, query) == saved_cursor
        assert objects.write_count == 1
        cursor = state.cursor(installation, query)
        assert cursor.cursor_version == 0 and cursor.cursor_value is None
        assert cursor.next_eligible_at <= NOW, (
            "E1 acknowledged custody did not durably wake native selected REST query"
        )


def test_e1_native_future_row_edit_move_delete_and_access_correction_use_rest_parent_truth():
    """No event-body parent can issue a resource; current selected REST query does."""
    from uuid import uuid4

    from fyralis.app.source_notion_webhook import NotionWebhookCustodyHandlerV1
    from fyralis.connectors.notion.managed_types import managed_notion_authority_v2
    from fyralis.ingestion import AuthorityAssertionV1
    from tests.app import test_notion_visibility_lifecycle_postgres as n
    from tests.connectors.test_notion_signed_event_signals import OTHER, PAGE, SOURCE

    with n._disposable_database() as (database, roles, passwords):
        tenant = n.TenantId("tenant-notion-events")

        def factory(role):
            return n.PostgresConnectionFactoryV1(
                lambda: n.make_conninfo(database, user=roles[role], password=passwords[role]),
                10,
                tenant_id=tenant,
            )

        source, aggregate = factory("source-runtime"), factory("notion-aggregate")
        store = n.PostgresSourceConnectionStoreV1(source, tenant_id=tenant)
        reference = n.SourceSecretReferenceV1(secret_id="secret://synthetic/notion/token")
        artifact = n.ManagedNotionInstallationConfigV2(
            tenant_id=tenant,
            source_instance_id="notion:events",
            connector_installation_id="notion-events",
            installation_generation=1,
            enabled=True,
            base_url="https://api.notion.com",
            expected_workspace_identity=w.WORKSPACE,
            authorized_bot_id="bot-synthetic",
            credential_reference=n.EnvironmentSecretReferenceV1(variable_name="NOTION_TOKEN"),
            selected_pages=(),
            selected_data_sources=(
                n.NotionTrustedDataSourceV1(
                    data_source_id=SOURCE,
                    display_name="Reviewed table",
                    access=n.AccessLabel(tenant_id=tenant),
                ),
            ),
            http_limits=n.SourceHttpLimitsV1(),
            limits=n.NotionTrialLimitsV1(page_size=2, max_pages=10),
        )
        authority = managed_notion_authority_v2(artifact)
        lifecycle = n.SourceConnectionLifecycleV1(
            connector_installation_id=artifact.connector_installation_id,
            installation_generation=1,
            canary_item_limit=2,
            commit_transition=store.commit_transition,
        )
        lifecycle.record_authorization_ready(installation_generation=1, secret_reference=reference)
        lifecycle.record_authority_verified(
            installation_generation=1, authority_reference=w.WORKSPACE
        )
        lifecycle.record_scope_selected(installation_generation=1, scope_ids=artifact.scope_ids)
        lifecycle.record_bounded_canary_passed(installation_generation=1, item_count=1)
        lifecycle.record_ready(installation_generation=1)
        lifecycle.activate(installation_generation=1)
        objects, broker = n.InMemoryRawObjectStore(), n.InMemoryRawBroker()
        moment = [n.NOW + timedelta(minutes=10)]
        edits = {PAGE: n.NOW + timedelta(minutes=2), OTHER: n.NOW + timedelta(minutes=2)}
        content = {PAGE: "peer remains readable", OTHER: "future row first body"}
        state = PostgresAcquisitionState(source)
        installation = managed_notion_acquisition_installation_v2(
            authority,
            authority_digest=notion_authority_digest_v1(authority),
            credential_reference=reference.secret_id,
        )
        capability = n.build_persisted_notion_aggregate_capability(
            aggregate, objects=objects, clock=n.FrozenClock(n.NOW + timedelta(days=1))
        )
        loader = n.PostgresNotionAcquisitionInstallationLoader(
            aggregate, expected_tenant_id=tenant, objects=objects
        )

        def transform(path, body):
            body = json.loads(
                json.dumps(body)
                .replace("table-alpha", SOURCE)
                .replace("workspace-synthetic", w.WORKSPACE)
            )

            def revise(page):
                identity = page.get("id")
                if identity in edits:
                    page["last_edited_time"] = edits[identity].isoformat()
                    if identity not in provider_state["moved"]:
                        page["parent"] = {"type": "data_source_id", "data_source_id": SOURCE}

            if body.get("object") == "page":
                revise(body)
            if path.endswith("/query"):
                for row in body["results"]:
                    revise(row)
            if path.startswith("/v1/blocks/"):
                row = path.split("/")[3]
                text = content.get(row, "peer")
                body["results"][0]["paragraph"]["rich_text"][0].update(
                    {"plain_text": text, "text": {"content": text}}
                )
            return body

        with n.lifecycle_provider(transform=transform) as (origin, provider_state):
            provider_state["rows"] = [PAGE]

            def provider():
                return n.NotionActivationBindingProviderV1(
                    state=state,
                    authorities=n.PostgresNotionInstallationAuthorityStore(source),
                    record_ingestion_authorization=n.NotionIngestionServiceAuthorizationIssuerV1(
                        source
                    ).issue,
                    load_enabled=lambda: artifact,
                    load_lifecycle=lambda _: store.load(
                        connector_installation_id=artifact.connector_installation_id,
                        installation_generation=1,
                    ),
                    resolve_credential=lambda: n.SourceRuntimeCredentialV1(
                        secret=n.SecretStr("synthetic")
                    ),
                    credential_reference=reference.secret_id,
                    objects=objects,
                    broker=broker,
                    owner_id="events-native",
                    now=lambda: moment[0],
                    provider_free_base_url=origin,
                )

            runner = provider()()[0].runner

            def capture_window():
                first = len(broker.messages)
                for phase in (moment[0], moment[0] + timedelta(minutes=5)):
                    for tick in range(40):
                        runner.worker.process_one(now=phase + timedelta(seconds=tick))
                for offset in range(first, len(broker.messages)):
                    delivery = n.RawDeliveryV1(
                        stream_name="fyralis.v1.raw.notion",
                        partition=0,
                        offset=offset,
                        message=broker.messages[offset],
                    )
                    queue = n.Queue([delivery])
                    n.NotionAggregateWorker(
                        queue,
                        loader,
                        capability,
                        expected_tenant_id=tenant,
                        validate_fenced_delivery=loader.validate_fenced_delivery,
                        visibility_observer=capability.visibility_observer,
                    ).process_one()
                    assert len(queue.commits) == 1

            def visible(row):
                assertion = AuthorityAssertionV1(
                    tenant_id=tenant,
                    source_instance_id=artifact.source_instance_id,
                    connector_installation_id=artifact.connector_installation_id,
                    installation_generation=1,
                    source_type="notion",
                )
                trusted = n.PostgresNotionInstallationAuthorityStore(aggregate).load(assertion)
                principal, _ = n.PostgresNotionSingleOperatorAuthorizationStore(
                    aggregate
                ).load_data_source(trusted, SOURCE)
                return n.EvidenceLedger(aggregate).document_manifest(
                    tenant,
                    artifact.source_instance_id,
                    f"notion:data_source:{SOURCE}:page:{row}",
                    principal,
                )

            capture_window()
            assert visible(PAGE) is not None and visible(OTHER) is None
            reconcile = NotionEventReconcilerV1(
                state,
                credential_reference=reference.secret_id,
                current_authority=lambda: authority,
                clock=lambda: moment[0],
            )
            handler = NotionWebhookCustodyHandlerV1(
                tenant_id=str(tenant),
                load_current_authority=lambda: authority,
                load_lifecycle=lambda _: store.load(
                    connector_installation_id=artifact.connector_installation_id,
                    installation_generation=1,
                ),
                latest_generation=lambda _: 1,
                source_secret_reference=reference,
                resolve_verification_token=lambda: w.TOKEN,
                expected_workspace_id=w.WORKSPACE,
                expected_integration_id=w.INTEGRATION,
                expected_subscription_id=w.SUBSCRIPTION,
                objects=objects,
                reconcile=reconcile,
            )

            def hint(event):
                value = w.payload(event)
                value.update(id=str(uuid4()), timestamp=moment[0].isoformat())
                value["entity"]["id"] = OTHER
                value["data"] = {
                    "parent": {"id": "forged-unselected-parent"},
                    "content": "never canonical",
                }
                return json.dumps(value).encode()

            with w.serve(handler) as post:
                moment[0] += timedelta(minutes=6)
                outside_hint = hint("page.created")
                assert post(outside_hint) == (200, b"")
                capture_window()
                assert visible(OTHER) is None
                assert not any(f"/v1/pages/{OTHER}" in path for path in provider_state["requests"])
                moment[0] += timedelta(minutes=6)
                provider_state["rows"].append(OTHER)
                first_future_offset = len(broker.messages)
                body = hint("page.created")
                before = len(provider_state["requests"])
                before_objects = objects.write_count
                assert post(body) == (200, b"") and post(body) == (200, b"")
                assert objects.write_count == before_objects + 1
                assert len(provider_state["requests"]) == before  # Receiver has no provider client.
                capture_window()
                assert visible(OTHER) is not None
                future_messages = [
                    n.deserialize_raw_capture_message(raw)
                    for raw in broker.messages[first_future_offset:]
                ]
                first_query = next(
                    i
                    for i, m in enumerate(future_messages)
                    if m.resource_id == f"data_source/{SOURCE}/query"
                )
                first_row = next(
                    i for i, m in enumerate(future_messages) if f"/page/{OTHER}/" in m.resource_id
                )
                assert first_query < first_row
                peer_revision = visible(PAGE).revision_key
                for kind in ("edit", "move", "delete", "403", "404", "absence"):
                    moment[0] += timedelta(minutes=6)
                    edits[OTHER] = moment[0]
                    prior_revision = visible(OTHER).revision_key
                    event = "page.content_updated"
                    if kind == "edit":
                        content[OTHER] = "explicit changed canonical body"
                    elif kind in {"move", "delete", "absence"}:
                        provider_state["rows"].remove(OTHER)
                        if kind == "move":
                            provider_state["moved"][OTHER] = "outside-selected-scope"
                        event = "page.moved" if kind == "move" else "page.deleted"
                    else:
                        provider_state["denied"][f"/v1/pages/{OTHER}"] = int(kind)
                    assert post(hint(event)) == (200, b"")
                    capture_window()
                    assert visible(PAGE).revision_key == peer_revision
                    if kind == "edit":
                        assert visible(OTHER).revision_key != prior_revision
                    else:
                        assert visible(OTHER) is None
                        moment[0] += timedelta(minutes=6)
                        provider_state["moved"].pop(OTHER, None)
                        provider_state["denied"].pop(f"/v1/pages/{OTHER}", None)
                        if OTHER not in provider_state["rows"]:
                            provider_state["rows"].append(OTHER)
                        edits[OTHER] = moment[0]
                        assert post(hint("page.undeleted")) == (200, b"")
                        capture_window()
                        assert visible(OTHER) is not None
                before = len(provider_state["requests"])
                query = state.registered_resource(
                    installation,
                    resource_id=f"data_source/{SOURCE}/query",
                    lane=AcquisitionLaneV1.LIVE,
                )
                before_cursor = state.cursor(installation, query)
                assert post(body) == (200, b"")  # Old timestamp coalesces against COMPLETE query.
                assert state.cursor(installation, query) == before_cursor
                assert len(provider_state["requests"]) == before
                lifecycle.disconnect(installation_generation=1)
                assert post(hint("page.content_updated")) == (503, b"")
                assert len(provider_state["requests"]) == before
