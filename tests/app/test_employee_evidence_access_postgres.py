"""Unwired employee reader proof with actual native custody/READY/visibility and nonowner SQL."""

import json
from dataclasses import replace

import psycopg
import pytest
from pydantic import SecretStr

from fyralis.app.database_access import bind_tenant_session
from fyralis.app.employee_evidence_access import (
    EmployeeEvidenceReaderV1,
    EmployeeSourceBindingV1,
    VerifiedEmployeeIdentityV1,
)
from fyralis.app.employee_provider_access import EmployeeProviderAccessVerifierV1
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding import write_private_contract
from fyralis.app.source_prethink import ManagedSourcePreThinkWorker
from fyralis.connectors.http import SourceRuntimeCredentialV1
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId, TenantId
from tests.app import test_jira_v3_ingestion_capability as jira_pipeline
from tests.app import test_slack_v3_ingestion_capability as slack_pipeline
from tests.app.test_source_activation_jira import _artifact
from tests.connectors.test_source_http import mock_source
from tests.deployment.test_database_access_postgres import _disposable_database


@pytest.mark.postgres
@pytest.mark.parametrize("source_case", ["jira", "slack", "jira_comment"])
def test_employee_native_reads_isolate_subjects_and_revalidate_without_shared_mutation(
    source_case,
    monkeypatch,
    tmp_path,
):
    source_type = "jira" if source_case == "jira_comment" else source_case
    with _disposable_database() as (database_url, roles, passwords):
        pipeline = jira_pipeline if source_type == "jira" else slack_pipeline

        def seed_connect():
            return psycopg.connect(database_url)

        if source_case == "jira_comment":
            page = json.loads(
                (
                    jira_pipeline.ROOT
                    / "tests/connectors/fixtures/jira/trial_v2/comments_20001_page_1.json"
                ).read_bytes()
            )
            page["comments"] = [page["comments"][0]]
            page["total"] = 1
            page["comments"][0].pop("author")
            page["comments"][0].pop("visibility")
            pipeline.seed_jira_v3_capability(
                seed_connect,
                raw_fixture=json.dumps(page).encode(),
                resource_kind="jira_issue_comments",
                resource_id="project/10001/issue/20001",
            )
        elif source_type == "jira":
            pipeline.seed_jira_v3_capability(seed_connect)
        else:
            pipeline.seed_slack_v3_capability(seed_connect, file_capture=False)
        authority = pipeline._authority()
        installation = authority.installation if source_type == "jira" else authority
        tenant = installation.tenant_id
        source = installation.source_instance_id
        connector = installation.connector_installation_id
        primary = "10001" if source_type == "jira" else "C-ALLOWED"
        approved_config = _artifact().model_copy(
            update={
                "tenant_id": tenant,
                "source_instance_id": source,
                "connector_installation_id": connector,
                "installation_generation": 3,
                "allowed_project_ids": frozenset({primary}),
            }
        )
        active_path, approved_path = tmp_path / "active.json", tmp_path / "approved.json"

        def write_pair(value):
            active_path.unlink(missing_ok=True)
            approved_path.unlink(missing_ok=True)
            write_private_contract(active_path, value)
            write_private_contract(approved_path, value.model_copy(update={"enabled": False}))

        if source_type == "jira":
            write_pair(approved_config)

        def load_paths(actual_tenant, actual_source, actual_connector, actual_generation):
            assert (actual_tenant, actual_source, actual_connector, actual_generation) == (
                tenant,
                source,
                connector,
                3,
            )
            return active_path, approved_path

        store = PostgresSourceConnectionStoreV1(seed_connect, tenant_id=tenant)
        lifecycle = SourceConnectionLifecycleV1(
            connector_installation_id=connector,
            installation_generation=3,
            canary_item_limit=3,
            commit_transition=store.commit_transition,
        )
        lifecycle.record_authorization_ready(
            installation_generation=3,
            secret_reference=SourceSecretReferenceV1(secret_id="vault://synthetic/employee-core"),
        )
        lifecycle.record_authority_verified(
            installation_generation=3,
            authority_reference=approved_config.expected_account_id
            if source_type == "jira"
            else authority.workspace_id,
        )
        lifecycle.record_scope_selected(
            installation_generation=3,
            scope_ids=(f"project:{primary}" if source_type == "jira" else f"channel:{primary}",),
        )
        lifecycle.record_bounded_canary_passed(installation_generation=3, item_count=1)
        lifecycle.record_ready(installation_generation=3)
        lifecycle.activate(installation_generation=3)
        lifecycle.record_initial_sync_healthy(installation_generation=3)
        connections = []

        def connect():
            connections.append(True)
            connection = psycopg.connect(
                database_url,
                user=roles["identity-repair-redrive"],
                password=passwords["identity-repair-redrive"],
            )
            bind_tenant_session(connection, tenant)
            return connection

        worker = ManagedSourcePreThinkWorker(
            connect,
            tenant_id=tenant,
            source_instance_id=source,
            connector_installation_id=connector,
            source_type=source_type,
            clock=FrozenClock(pipeline.CAPTURED_AT),
        )
        assert worker.process_one()["ready"] == 1
        with seed_connect() as connection:
            evidence_id = connection.execute(
                "SELECT evidence_id FROM evidence.items WHERE tenant_id=%s",
                (tenant,),
            ).fetchone()[0]

        def identity(user):
            principal = PrincipalContext(
                tenant_id=tenant,
                principal_id=PrincipalId(f"employee:{user}"),
                policy_version=1,
                compartments=frozenset(
                    {
                        f"jira.project:{primary}"
                        if source_type == "jira"
                        else f"slack.channel:{primary}"
                    }
                ),
            )
            return VerifiedEmployeeIdentityV1(
                principal,
                (
                    EmployeeSourceBindingV1(
                        tenant_id=tenant,
                        principal_id=principal.principal_id,
                        source_instance_id=source,
                        source_type=source_type,
                        connector_installation_id=connector,
                        installation_generation=3,
                        provider_tenant_id=authority.workspace_id
                        if source_type == "slack"
                        else approved_config.cloud_id,
                        provider_user_id=user,
                    ),
                ),
            )

        identities = {user: identity(user) for user in ("A", "B")}
        allowed = {"A", "B"}
        calls = []
        callback = [None]

        class Verifier:
            def verify(self, binding, item):
                assert binding.source_instance_id == item.source_instance_id == source
                assert (
                    binding.connector_installation_id == item.connector_installation_id == connector
                )
                assert item.source_type == source_type
                assert not hasattr(item, "content")
                assert item.source_locator.startswith(
                    "jira:issue:" if source_type == "jira" else "slack://"
                )
                assert isinstance(item.attributes, tuple)
                calls.append(binding.provider_user_id)
                result = binding.provider_user_id in allowed
                if callback[0] is not None:
                    callback[0]()
                return result

        readers = {
            user: EmployeeEvidenceReaderV1(
                connect,
                load_identity=lambda user=user: identities[user],
                verifier=Verifier(),
                load_jira_configuration_paths=load_paths if source_type == "jira" else None,
            )
            for user in ("A", "B")
        }
        a, b = readers["A"], readers["B"]

        def assert_readable(reader):
            assert reader.get(tenant, evidence_id) is not None
            assert len(reader.get_many(tenant, (evidence_id,))) == 1
            assert reader.visible_ids(tenant, (evidence_id,)) == frozenset({evidence_id})

        def assert_denied(reader):
            assert reader.get(tenant, evidence_id) is None
            assert reader.get_many(tenant, (evidence_id,)) == ()
            assert reader.visible_ids(tenant, (evidence_id,)) == frozenset()

        def shared_state():
            with seed_connect() as connection:
                return (
                    connection.execute(
                        "SELECT to_jsonb(r) FROM ingestion.grounding_readiness_work r "
                        "ORDER BY grounding_work_id"
                    ).fetchall(),
                    connection.execute(
                        "SELECT to_jsonb(r) FROM evidence.route_outbox r ORDER BY event_id"
                    ).fetchall(),
                    connection.execute(
                        "SELECT to_jsonb(r) FROM evidence.evidence_authorization_heads r "
                        "ORDER BY evidence_id"
                    ).fetchall(),
                )

        baseline = shared_state()
        if source_type == "jira":
            missing_loader = EmployeeEvidenceReaderV1(
                connect, load_identity=lambda: identities["A"], verifier=Verifier()
            )
            assert_denied(missing_loader)
            assert calls == []
            for update in (
                {"cloud_id": "foreign-cloud"},
                {"allowed_project_ids": frozenset({primary, "99999"})},
                {"installation_generation": 4},
                {"expected_account_id": "different-account"},
            ):
                write_pair(approved_config.model_copy(update=update))
                assert_denied(a)
                assert calls == []
            write_pair(approved_config)
            # An approval that differs from the enabled artifact also fails before provider I/O.
            approved_path.unlink()
            write_private_contract(
                approved_path,
                approved_config.model_copy(update={"enabled": False, "cloud_id": "foreign-cloud"}),
            )
            assert_denied(a)
            assert calls == []
            write_pair(approved_config)
        assert_readable(a)
        assert_readable(b)
        # Compose the concrete verifier with actual native metadata/read boundaries. Only HTTP
        # provider responses and server-owned employee credentials are substituted in this gate.
        item = a._metadata(tenant, (evidence_id,), identities["A"].principal)[0]

        def success(user):
            binding = identities[user].bindings[0]
            if source_type == "jira":
                values = [
                    {"accountId": binding.provider_user_id, "active": True},
                    {
                        "id": dict(item.attributes)["jira_issue_id"]
                        if source_case == "jira_comment"
                        else item.source_item_key,
                        "fields": {"project": {"id": item.primary_reference_value}},
                    },
                ]
                if source_case == "jira_comment":
                    values.append({"id": item.source_item_key.removeprefix("comment:")})
            else:
                timestamp = item.source_item_key.partition(":")[2]
                values = [
                    {
                        "ok": True,
                        "team_id": item.provider_tenant_id,
                        "user_id": binding.provider_user_id,
                    },
                    {
                        "ok": True,
                        "user": {
                            "id": binding.provider_user_id,
                            "team_id": item.provider_tenant_id,
                            "deleted": False,
                            "is_bot": False,
                            "is_app_user": False,
                        },
                    },
                    {
                        "ok": True,
                        "channel": {
                            "id": item.primary_reference_value,
                            "is_channel": True,
                            "is_private": False,
                            "is_im": False,
                            "is_mpim": False,
                        },
                    },
                    {"ok": True, "messages": [{"type": "message", "ts": timestamp}]},
                ]
            return [(200, {}, json.dumps(value).encode()) for value in values]

        initial = success("A")
        removed = [*initial[:-1], (404, {}, b"{}")]
        responses = [
            *initial,
            *initial,  # A positive, including post-read provider observation.
            (401, {}, b"{}"),  # A's explicitly revoked credential.
            *success("B"),
            *success("B"),
            *removed,  # Corrected credential, exact provider object access still removed.
            *success("B"),
            *success("B"),
            *success("A"),
            *success("A"),  # Explicit credential/access correction.
        ]
        credential_state = {"A": "subject-A", "B": "subject-B"}
        with mock_source(responses) as (base_url, http_requests):
            verifier = EmployeeProviderAccessVerifierV1(
                lambda binding: SourceRuntimeCredentialV1(
                    secret=SecretStr(credential_state[binding.provider_user_id])
                ),
                provider_free_base_urls={source_type: base_url},
            )
            concrete = {
                user: EmployeeEvidenceReaderV1(
                    connect,
                    load_identity=lambda user=user: identities[user],
                    verifier=verifier,
                    load_jira_configuration_paths=load_paths if source_type == "jira" else None,
                )
                for user in ("A", "B")
            }
            body_reads = []
            for reader in concrete.values():
                native = reader._ledger.get_many

                def observe_native(*args, _native=native, **kwargs):
                    body_reads.append(True)
                    return _native(*args, **kwargs)

                monkeypatch.setattr(reader._ledger, "get_many", observe_native)
            assert concrete["A"].get(tenant, evidence_id) is not None
            assert len(body_reads) == 1
            credential_state["A"] = "revoked-A"
            assert concrete["A"].get(tenant, evidence_id) is None
            assert len(body_reads) == 1
            assert concrete["B"].get(tenant, evidence_id) is not None
            credential_state["A"] = "corrected-A"
            assert concrete["A"].get(tenant, evidence_id) is None
            assert len(body_reads) == 2
            assert concrete["B"].get(tenant, evidence_id) is not None
            assert concrete["A"].get(tenant, evidence_id) is not None
            assert len(body_reads) == 4
            assert responses == []
            assert len(http_requests) == (
                28 if source_case == "jira_comment" else 19 if source_type == "jira" else 37
            )
            if source_case == "jira_comment":
                assert any("/issue/20001/comment/30001" in path for path, _ in http_requests)
        assert shared_state() == baseline
        # Employee A loses provider access; B and shared READY/route state remain intact.
        allowed.remove("A")
        assert_denied(a)
        assert_readable(b)
        assert shared_state() == baseline
        allowed.add("A")
        before_calls = len(calls)
        original_identity = identities["A"]
        invalid = [
            replace(original_identity, bindings=()),
            replace(
                original_identity,
                bindings=(
                    replace(original_identity.bindings[0], provider_tenant_id="foreign-realm"),
                ),
            ),
            replace(
                original_identity,
                bindings=(replace(original_identity.bindings[0], installation_generation=2),),
            ),
            replace(
                original_identity,
                bindings=(
                    replace(original_identity.bindings[0], principal_id=PrincipalId("employee:B")),
                ),
            ),
            replace(
                original_identity,
                bindings=(replace(original_identity.bindings[0], provider_user_id=""),),
            ),
            replace(original_identity, bindings=original_identity.bindings * 2),
            replace(
                original_identity,
                principal=original_identity.principal.model_copy(
                    update={"tenant_id": TenantId("other-tenant")}
                ),
            ),
            replace(
                original_identity,
                principal=original_identity.principal.model_copy(
                    update={"compartments": frozenset()}
                ),
            ),
        ]
        for value in invalid:
            identities["A"] = value
            assert_denied(a)
        identities["A"] = original_identity
        assert len(calls) == before_calls

        # A provider outage is a response-local denial, never a readiness mutation.
        def fail():
            raise RuntimeError("provider unavailable")

        callback[0] = fail
        assert_denied(a)
        callback[0] = None
        assert_readable(b)
        # Provider access removed after the real native content read must withhold the result.
        native_read = a._ledger.get_many

        def revoke_during_native(*args, **kwargs):
            values = native_read(*args, **kwargs)
            allowed.discard("A")
            return values

        monkeypatch.setattr(a._ledger, "get_many", revoke_during_native)
        assert a.get(tenant, evidence_id) is None
        monkeypatch.setattr(a._ledger, "get_many", native_read)
        allowed.add("A")
        # Identity changes during the post-read provider observation also withhold content.
        count = [0]

        def change_after_read():
            count[0] += 1
            if count[0] == 2:
                identities["A"] = identities["B"]

        callback[0] = change_after_read
        assert a.get(tenant, evidence_id) is None
        identities["A"] = original_identity
        callback[0] = None
        assert shared_state() == baseline
        if source_type == "jira":
            count[0] = 0

            def change_approval_after_read():
                count[0] += 1
                if count[0] == 2:
                    write_pair(approved_config.model_copy(update={"cloud_id": "foreign-cloud"}))

            callback[0] = change_approval_after_read
            assert a.get(tenant, evidence_id) is None
            callback[0] = None
            write_pair(approved_config)
        # Source pause after post-read provider I/O is caught by the final native metadata check.
        count[0] = 0

        def pause_after_read():
            count[0] += 1
            if count[0] == 2:
                lifecycle.pause(installation_generation=3)

        callback[0] = pause_after_read
        assert a.get(tenant, evidence_id) is None
        callback[0] = None
        before_calls = len(calls)
        assert_denied(b)
        assert len(calls) == before_calls
        assert shared_state() == baseline
        lifecycle.disconnect(installation_generation=3)
        successor = store.start_successor(
            connector_installation_id=connector, predecessor_generation=3
        )
        assert successor.snapshot.installation_generation == 4
        assert_denied(b)
        assert len(calls) == before_calls
        # Oversized reads are rejected even before identity, SQL or provider work.
        before_connections = len(connections)
        with pytest.raises(ValueError, match="eight"):
            a.get_many(tenant, (evidence_id,) * 9)
        assert len(connections) == before_connections
        assert len(calls) == before_calls
