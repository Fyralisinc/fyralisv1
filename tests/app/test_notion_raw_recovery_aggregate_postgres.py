"""R1 actual managed producer, nonowner aggregate, restart and canonical boundaries."""

from datetime import timedelta

import pytest

from tests.app import test_notion_aggregate_fences_postgres as f


@pytest.mark.parametrize("fence_prepared", [False, True])
def test_lost_confirmation_recovery_or_reviewed_successor_reaches_canonical(fence_prepared):
    with f._disposable_database() as (database, roles, passwords):
        tenant = f.TenantId("tenant-notion-r1-canonical")

        def factory(role):
            return f.PostgresConnectionFactoryV1(
                lambda: f.make_conninfo(database, user=roles[role], password=passwords[role]),
                10,
                tenant_id=tenant,
            )

        source, aggregate = factory("source-runtime"), factory("notion-aggregate")
        store = f.PostgresSourceConnectionStoreV1(source, tenant_id=tenant)
        connector, instance = "notion-r1", "notion:r1"
        objects = f.InMemoryRawObjectStore()

        class Broker(f.InMemoryRawBroker):
            lost = False

            def publish_confirmed(self, **kwargs):
                receipt = super().publish_confirmed(**kwargs)
                if not self.lost:
                    self.lost = True
                    self._receipts.clear()
                    raise RuntimeError("R1 lost native broker confirmation")
                return receipt

        broker = Broker()
        moment = [f.NOW]

        def configuration(gen):
            return f.NotionInstallationConfigV1(
                tenant_id=tenant,
                source_instance_id=instance,
                connector_installation_id=connector,
                installation_generation=gen,
                enabled=True,
                base_url="https://api.notion.com",
                expected_workspace_identity="notion-workspace-synthetic",
                credential_reference=f.EnvironmentSecretReferenceV1(variable_name="NOTION_TOKEN"),
                allowed_page_ids=frozenset({"page-root"}),
                selected_pages=(
                    f.NotionTrustedPageV1(
                        page_id="page-root",
                        display_name="Root",
                        access=f.AccessLabel(tenant_id=tenant),
                    ),
                ),
                notion_version="2022-06-28",
                http_limits=f.SourceHttpLimitsV1(),
                limits=f.NotionTrialLimitsV1(page_size=2, max_pages=10),
            )

        def activate(lifecycle):
            gen = lifecycle.snapshot.installation_generation
            lifecycle.record_authorization_ready(
                installation_generation=gen,
                secret_reference=f.SourceSecretReferenceV1(
                    secret_id="secret://synthetic/notion/token"
                ),
            )
            lifecycle.record_authority_verified(
                installation_generation=gen, authority_reference="notion-workspace-synthetic"
            )
            lifecycle.record_scope_selected(installation_generation=gen, scope_ids=("page-root",))
            lifecycle.record_bounded_canary_passed(installation_generation=gen, item_count=1)
            lifecycle.record_ready(installation_generation=gen)
            lifecycle.activate(installation_generation=gen)

        def provider(gen, origin):
            artifact = configuration(gen)
            return f.NotionActivationBindingProviderV1(
                state=f.PostgresAcquisitionState(source),
                authorities=f.PostgresNotionInstallationAuthorityStore(source),
                record_ingestion_authorization=f.NotionIngestionServiceAuthorizationIssuerV1(
                    source
                ).issue,
                load_enabled=lambda: artifact,
                load_lifecycle=lambda _: store.load(
                    connector_installation_id=connector, installation_generation=gen
                ),
                resolve_credential=lambda: f.SourceRuntimeCredentialV1(
                    secret=f.SecretStr("synthetic")
                ),
                credential_reference="secret://synthetic/notion/token",
                objects=objects,
                broker=broker,
                owner_id="r1-native",
                now=lambda: moment[0],
                provider_free_base_url=origin,
            )

        loader = f.PostgresNotionAcquisitionInstallationLoader(
            aggregate, expected_tenant_id=tenant, objects=objects
        )
        capability = f.build_persisted_notion_aggregate_capability(
            aggregate, objects=objects, clock=f.FrozenClock(f.NOW + timedelta(hours=1))
        )

        def consume(delivery):
            queue = f.Queue([delivery])
            result = f.NotionAggregateWorker(
                queue,
                loader,
                capability,
                expected_tenant_id=tenant,
                validate_fenced_delivery=loader.validate_fenced_delivery,
                visibility_observer=capability.visibility_observer,
            ).process_one()
            assert len(queue.commits) == 1
            return result

        def counts():
            with aggregate() as connection:
                return tuple(
                    connection.execute(
                        "SELECT (SELECT count(*) FROM evidence.items),"
                        "(SELECT count(*) FROM evidence.document_revision_sections),"
                        "(SELECT count(*) FROM evidence.document_heads)"
                    ).fetchone()
                )

        first = f.SourceConnectionLifecycleV1(
            connector_installation_id=connector,
            installation_generation=1,
            canary_item_limit=10,
            commit_transition=store.commit_transition,
        )
        activate(first)
        responses = f.responses()
        responses.insert(2, responses[0])  # Fresh client revalidates bot after raw-only resume.
        if fence_prepared:
            responses = responses[:2] + f.responses()
        with f.mock_source(responses) as (origin, requests):
            runner = provider(1, origin)()[0].runner
            with pytest.raises(RuntimeError, match="lost native broker"):
                runner.worker.process_one(now=moment[0])
            old = f.RawDeliveryV1(
                stream_name="fyralis.v1.raw.notion",
                partition=0,
                offset=0,
                message=broker.messages[0],
            )
            pending_queue = f.Queue([old])
            held_worker = f.NotionAggregateWorker(
                pending_queue,
                loader,
                capability,
                expected_tenant_id=tenant,
                validate_fenced_delivery=loader.validate_fenced_delivery,
                visibility_observer=capability.visibility_observer,
            )
            assert held_worker.process_one().status is f.NotionAggregateDeliveryStatusV1.PENDING
            assert held_worker.process_one().status is f.NotionAggregateDeliveryStatusV1.PENDING
            assert not pending_queue.commits and counts() == (0, 0, 0)
            if fence_prepared:
                first.disconnect(installation_generation=1)
                successor = store.start_successor(
                    connector_installation_id=connector, predecessor_generation=1
                )
                before = len(requests)
                assert held_worker.process_one().status is f.NotionAggregateDeliveryStatusV1.FENCED
                assert len(pending_queue.commits) == 1
                assert counts() == (0, 0, 0) and len(requests) == before
                activate(successor)
                generation = 2
                moment[0] += timedelta(minutes=10)
                runner = provider(generation, origin)()[0].runner
                for tick in range(4):
                    assert (
                        runner.worker.process_one(now=moment[0] + timedelta(microseconds=tick))
                        is not None
                    )
            else:
                generation = 1
                runner = provider(generation, origin)()[0].runner
                # Exact accepted metadata resumes before any current-parent check.
                before = len(requests)
                assert (
                    runner.worker.process_one(now=moment[0] + timedelta(microseconds=1)) is not None
                )
                assert len(requests) == before
                for tick in range(2, 5):
                    assert (
                        runner.worker.process_one(now=moment[0] + timedelta(microseconds=tick))
                        is not None
                    )
            assert runner.worker.process_one(now=moment[0] + timedelta(minutes=5)) is not None
            latest = f.RawDeliveryV1(
                stream_name=old.stream_name,
                partition=0,
                offset=len(broker.messages) - 1,
                message=broker.messages[-1],
            )
            trigger = latest
            if not fence_prepared:
                assert (
                    held_worker.process_one().status is f.NotionAggregateDeliveryStatusV1.PROJECTED
                )
                assert len(pending_queue.commits) == 1
            assert consume(trigger).status is f.NotionAggregateDeliveryStatusV1.PROJECTED
            stable = counts()
            assert all(stable)
            assert consume(trigger).status is f.NotionAggregateDeliveryStatusV1.PROJECTED
            assert counts() == stable
            assert consume(old).status is f.NotionAggregateDeliveryStatusV1.FENCED
            assert counts() == stable
            assertion = f.AuthorityAssertionV1(
                tenant_id=tenant,
                source_instance_id=instance,
                connector_installation_id=connector,
                installation_generation=generation,
                source_type="notion",
            )
            authority = f.PostgresNotionInstallationAuthorityStore(aggregate).load_pages(assertion)
            _, principal = f.PostgresNotionSingleOperatorAuthorizationStore(aggregate).load_page(
                authority, "page-root"
            )
            assert (
                f.EvidenceLedger(aggregate).document_manifest(
                    tenant, instance, "notion:page:page-root", principal
                )
                is not None
            )
