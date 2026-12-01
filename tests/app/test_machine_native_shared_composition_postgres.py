"""Exact-role cold/hot Grafana/Figma Evidence and pre-Think factory composition."""

import base64
import hashlib
import json
from datetime import timedelta
from types import SimpleNamespace

import psycopg
import pytest
from psycopg.conninfo import make_conninfo
from pydantic import SecretStr

from fyralis.app import ingestion_runtime, source_activation_figma
from fyralis.app import source_evidence_runtime_environment as evidence_environment
from fyralis.app import source_prethink as prethink_environment
from fyralis.app.database_access import bind_tenant_session
from fyralis.app.evidence_coordinator import PostgresPipelineDeliveryStore
from fyralis.app.figma_ingestion_capability import FIGMA_MANAGED_PRODUCER_VERSIONS
from fyralis.app.grafana_ingestion_capability import GRAFANA_MANAGED_PRODUCER_VERSIONS
from fyralis.app.source_activation_figma import (
    FigmaActivationBindingProviderV1,
    PersistedFigmaRawNormalizerV1,
)
from fyralis.app.source_connection_lifecycle import (
    SourceConnectionLifecycleV1,
    SourceSecretReferenceV1,
)
from fyralis.app.source_connection_postgres import PostgresSourceConnectionStoreV1
from fyralis.app.source_onboarding_machine_runtime import (
    FigmaSourceOnboardingRuntimeConfigV1,
    GrafanaSourceOnboardingRuntimeConfigV1,
)
from fyralis.connectors.figma import FigmaError, decode_page
from fyralis.connectors.grafana import (
    GrafanaRawPageKindV1,
    GrafanaRawPageV1,
    GrafanaResourceAudienceV1,
    GrafanaVerifiedWebhookV1,
    capture_grafana_raw_page_v1,
    capture_grafana_webhook_v1,
    grafana_annotation_scope_resource_id_v1,
    grafana_authority_digest_v1,
    normalize_grafana_raw_capture_v1,
)
from fyralis.connectors.runtime import (
    AcquisitionInstallationV1,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    PostgresAcquisitionState,
    RawDeliveryV1,
    deserialize_raw_capture_message,
)
from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, PrincipalContext, PrincipalId
from fyralis.ingestion import (
    deserialize_normalized_envelope,
    serialize_normalized_envelope_v1,
)
from tests.app.test_source_activation_figma import NOW, Client
from tests.connectors.test_figma_native import FILE, PROJECT, authority
from tests.connectors.test_grafana_governed_runtime import FIXTURES, _delivery
from tests.deployment.test_database_access_postgres import _disposable_database
from tests.ingestion.test_grafana_adapter import _configuration


class QueueKafka:
    def __init__(self, _configuration, *, topics, **_):
        self.topics, self.deliveries, self.commits = topics, [], []
        self.fail_ack = False

    def poll(self):
        return self.deliveries.pop(0) if self.deliveries else None

    def commit_durable(self, receipt):
        if self.fail_ack:
            self.fail_ack = False
            raise RuntimeError("synthetic lost terminal ACK")
        self.commits.append(receipt)

    def check_ready(self):
        return None

    def close(self):
        return None


class OriginalReader:
    def __init__(self):
        self.objects, self.calls = {}, []

    def read(self, key):
        self.calls.append(key)
        return self.objects[key]


@pytest.mark.postgres
def test_native_shared_factories_cold_hot_successor_and_source_isolation(tmp_path, monkeypatch):
    with _disposable_database() as (dsn, roles, passwords):

        def connection(role):
            def connect():
                c = psycopg.connect(dsn, user=roles[role], password=passwords[role])
                bind_tenant_session(c, "tenant-synthetic")
                return c

            return connect

        source = connection("source-runtime")
        authority_connection = connection("identity-repair-redrive")
        canonical = connection("evidence-coordinator")
        for role in ("source-runtime", "identity-repair-redrive", "evidence-coordinator"):
            with connection(role)() as c:
                assert c.execute("SELECT current_user").fetchone() == (roles[role],)
        store = PostgresSourceConnectionStoreV1(source, tenant_id="tenant-synthetic")
        current = {
            "grafana": _configuration(
                resource_audiences=tuple(
                    GrafanaResourceAudienceV1(
                        resource_kind=kind,
                        resource_uid=uid,
                        required_compartments=frozenset({"grafana.organization:42"}),
                    )
                    for kind, uid in (
                        ("folder", "folder-ops"),
                        ("dashboard", "dashboard-checkout"),
                        ("alert_rule", "rule-checkout-latency"),
                    )
                )
            ),
            "figma": authority(
                enabled=True,
                file_keys=(),
                project_ids=("Folder",),
                selected_scopes=("file_content:read", "folders:read"),
                credential_reference="secret://kubernetes/fixture/figma/credential",
            ),
        }
        configurations = {}
        common = dict(
            canary_item_limit=4, secret_namespace="fixture", webhook_secret_namespace="fixture"
        )
        for kind in ("grafana", "figma"):
            a = current[kind]
            values = dict(
                common,
                source_instance_id=a.source_instance_id,
                connector_installation_id=a.connector_installation_id,
                installation_generation=a.installation_generation,
                secret_name=kind,
                secret_mount_root=tmp_path / kind / "mount",
                artifact_directory=tmp_path / kind / "artifacts",
                webhook_secret_name=kind + "-webhook",
                webhook_secret_mount_root=tmp_path / kind / "aux",
            )
            if kind == "grafana":
                configurations[kind] = GrafanaSourceOnboardingRuntimeConfigV1(
                    **values,
                    credential_variable_name="FYRALIS_GRAFANA_TOKEN",
                    webhook_signing_secret_variable_name="FYRALIS_GRAFANA_WEBHOOK_SECRET",
                )
            else:
                configurations[kind] = FigmaSourceOnboardingRuntimeConfigV1(
                    **values,
                    required_compartments=a.required_compartments,
                    operator_id="admin",
                    cycle_id="a" * 32,
                )
        runtime_config = SimpleNamespace(
            tenant_id="tenant-synthetic",
            github=None,
            jira=None,
            slack_notion=None,
            discord=None,
            telegram=None,
            machine_sources=tuple(configurations.values()),
        )
        monkeypatch.setattr(
            evidence_environment,
            "load_source_onboarding_runtime_config_v1",
            lambda _: runtime_config,
        )
        monkeypatch.setattr(
            prethink_environment,
            "load_source_onboarding_runtime_config_v1",
            lambda _: runtime_config,
        )
        consumers = []

        def kafka(*args, **kwargs):
            consumer = QueueKafka(*args, **kwargs)
            consumers.append(consumer)
            return consumer

        monkeypatch.setattr(ingestion_runtime, "KafkaManualConsumer", kafka)
        file_body = [FILE]

        class ScopedClient(Client):
            def read(self, read, *, project_inventory=None, inventory_custody=None):
                return decode_page(
                    self.authority,
                    read,
                    PROJECT if read.kind == "project" else file_body[0],
                    project_inventory=project_inventory,
                )

        monkeypatch.setattr(source_activation_figma, "FigmaClientV1", ScopedClient)
        originals = OriginalReader()
        clock = FrozenClock(NOW)
        environment = {
            "FYRALIS_ROLE_ENABLED": "true",
            "FYRALIS_RELEASE_VERSION": "0.1.0",
            "FYRALIS_SOURCE_INTAKE_ENABLED": "false",
            "FYRALIS_ROUTE_RELEASE_ENABLED": "false",
            "FYRALIS_THINK_ENABLED": "false",
            "FYRALIS_DATABASE_CONNECTIONS_PER_POD": "1",
            "FYRALIS_SOURCE_ONBOARDING_CONFIG": "/not-read.json",
            "FYRALIS_KAFKA_CLUSTER_ID": "fyralis-native",
            "FYRALIS_RAW_KAFKA_BOOTSTRAP_SERVERS": "unused:9093",
            "FYRALIS_RAW_KAFKA_SECURITY_PROTOCOL": "SSL",
            "FYRALIS_DATABASE_URL": make_conninfo(
                dsn, user=roles["evidence-coordinator"], password=passwords["evidence-coordinator"]
            ),
            "FYRALIS_AUTHORITY_DATABASE_URL": make_conninfo(
                dsn,
                user=roles["identity-repair-redrive"],
                password=passwords["identity-repair-redrive"],
            ),
        }
        shared = dict(
            clock=clock,
            shutdown_requested=lambda: True,
            idle_wait=lambda: None,
            readiness=lambda: True,
        )
        evidence_process = evidence_environment.compose_environment_native_evidence_role_process(
            dict(environment, FYRALIS_ROLE="evidence-coordinator"),
            retired_raw_reader=originals,
            **shared,
        )
        eager_failures = []

        def blocked_miro():
            eager_failures.append(True)
            raise PermissionError("unavailable current optional Miro authority")

        prethink_process = prethink_environment.compose_managed_prethink_role_process(
            dict(
                environment,
                FYRALIS_ROLE="identity-repair-redrive",
                FYRALIS_DATABASE_URL=environment["FYRALIS_AUTHORITY_DATABASE_URL"],
            ),
            load_miro_authority=blocked_miro,
            **shared,
        )
        assert evidence_process.runtime is not None and prethink_process.runtime is not None
        consumer = consumers[0]
        assert set(consumer.topics) == {
            "fyralis.v1.normalized.grafana",
            "fyralis.v1.control.grafana",
            "fyralis.v1.normalized.figma",
            "fyralis.v1.control.figma",
        }
        assert evidence_process.runtime.process_one() is None
        assert prethink_process.runtime.process_one() is True  # cold: no artifacts/lifecycles
        assert eager_failures
        state = PostgresAcquisitionState(source)
        lifecycles = {}

        def write_pair(kind):
            a, c = current[kind], configurations[kind]
            directory = c.artifact_directory
            if a.installation_generation != c.installation_generation:
                directory = directory / f"generation-{a.installation_generation}"
            directory.mkdir(parents=True, exist_ok=True)
            for name, value in (
                ("disabled.json", a.model_copy(update={"enabled": False})),
                ("enabled.json", a),
            ):
                path = directory / name
                path.write_text(value.model_dump_json())
                path.chmod(0o600)
            return directory

        def activate(kind):
            a = current[kind]
            g = a.installation_generation
            lifecycle = store.load(
                connector_installation_id=a.connector_installation_id, installation_generation=g
            )
            if lifecycle is None:
                lifecycle = SourceConnectionLifecycleV1(
                    connector_installation_id=a.connector_installation_id,
                    installation_generation=g,
                    canary_item_limit=4,
                    commit_transition=store.commit_transition,
                )
            lifecycle.record_authorization_ready(
                installation_generation=g,
                secret_reference=SourceSecretReferenceV1(
                    secret_id=f"secret://kubernetes/fixture/{kind}/credential"
                ),
            )
            lifecycle.record_authority_verified(
                installation_generation=g,
                authority_reference="org:42"
                if kind == "grafana"
                else f"organization:{a.organization_id}",
            )
            lifecycle.record_scope_selected(
                installation_generation=g,
                scope_ids=(
                    (
                        "alert:rule-checkout-latency",
                        "dashboard:dashboard-checkout",
                        "folder:folder-ops",
                    )
                    if kind == "grafana"
                    else ("project:Folder",)
                ),
            )
            lifecycle.record_bounded_canary_passed(installation_generation=g, item_count=1)
            lifecycle.record_ready(installation_generation=g)
            lifecycle.activate(installation_generation=g)
            lifecycles[kind] = lifecycle
            write_pair(kind)
            if kind == "grafana":
                state.register_installation(
                    AcquisitionInstallationV1(
                        tenant_id=a.tenant_id,
                        source_instance_id=a.source_instance_id,
                        connector_installation_id=a.connector_installation_id,
                        installation_generation=g,
                        source_type=kind,
                        authority_digest=grafana_authority_digest_v1(a),
                        credential_reference="secret://kubernetes/fixture/grafana/credential",
                        enabled=True,
                    ),
                    now=NOW,
                )

        offsets = {}

        def queue(output):
            offset = offsets.get(output.stream_name, 0)
            offsets[output.stream_name] = offset + 1
            delivery = RawDeliveryV1(
                stream_name=output.stream_name, partition=0, offset=offset, message=output.payload
            )
            consumer.deliveries.append(delivery)
            return delivery

        def grafana_capture(*, pending=False, annotation=False):
            a, objects, delivery, message = _delivery(current["grafana"])
            if pending or annotation:
                broker = InMemoryRawBroker()
                if annotation:
                    raw = (FIXTURES / "annotations.json").read_bytes()
                    page = GrafanaRawPageV1(
                        installation_generation=a.installation_generation,
                        authority_digest=grafana_authority_digest_v1(a),
                        kind=GrafanaRawPageKindV1.ANNOTATIONS,
                        resource_id=grafana_annotation_scope_resource_id_v1(a.annotation_scopes[0]),
                        window_from_milliseconds=1_793_699_000_000,
                        window_to_milliseconds=1_793_701_000_000,
                        item_count=1,
                        raw_response=raw,
                        raw_digest=hashlib.sha256(raw).hexdigest(),
                    )
                    receipt = capture_grafana_raw_page_v1(
                        a, page, current_configuration=lambda: a, objects=objects, broker=broker
                    )
                else:
                    body = json.loads(
                        base64.b64decode(
                            json.loads(objects.read(message.object_key))["body_base64"]
                        )
                    )
                    body["alerts"][0]["annotations"]["summary"] = "Unseen retired provider revision"
                    raw = json.dumps(body).encode()
                    verified = GrafanaVerifiedWebhookV1(
                        installation_generation=a.installation_generation,
                        authority_digest=grafana_authority_digest_v1(a),
                        ingress_request_id="pending",
                        signature_timestamp=1_800_000_010,
                        received_at_seconds=1_800_000_011,
                        signed_payload_digest=hashlib.sha256(b"1800000010:" + raw).hexdigest(),
                        delivery_identity_digest=hashlib.sha256(b"pending:" + raw).hexdigest(),
                        raw_body=raw,
                        raw_digest=hashlib.sha256(raw).hexdigest(),
                    )
                    receipt = capture_grafana_webhook_v1(
                        a, verified, current_configuration=lambda: a, objects=objects, broker=broker
                    )
                delivery = RawDeliveryV1(
                    stream_name=receipt.broker_receipt.stream_name,
                    partition=0,
                    offset=0,
                    message=broker.messages[0],
                )
                message = deserialize_raw_capture_message(delivery.message)
            originals.objects[message.object_key] = objects.read(message.object_key)
            return normalize_grafana_raw_capture_v1(
                message,
                objects.read(message.object_key),
                delivery,
                configuration=a,
                producer_versions=GRAFANA_MANAGED_PRODUCER_VERSIONS,
                normalized_at=NOW,
            )[0]

        figma_objects = InMemoryRawObjectStore()

        def figma_capture():
            objects, raw = figma_objects, InMemoryRawBroker()
            provider = FigmaActivationBindingProviderV1(
                state=state,
                load_enabled=lambda: current["figma"],
                load_lifecycle=lambda _: lifecycles["figma"],
                resolve_credential=lambda _: SecretStr("synthetic"),
                objects=objects,
                reader=objects,
                broker=raw,
                owner_id="factory-gate",
                now=clock.now,
            )
            runner = provider()[0].runner
            for _ in range(3):
                runner.process_once(on_initial_backfill_complete=lambda: None)
            normalizer = PersistedFigmaRawNormalizerV1(
                state=state,
                reader=objects,
                load_authority=lambda: current["figma"],
                producer_versions=FIGMA_MANAGED_PRODUCER_VERSIONS,
            )
            outputs = []
            for index, wire in enumerate(raw.messages):
                message = deserialize_raw_capture_message(wire)
                originals.objects[message.object_key] = objects.read(message.object_key)
                outputs.extend(
                    normalizer(
                        message,
                        objects.read(message.object_key),
                        RawDeliveryV1(
                            stream_name=message.stream_name, partition=0, offset=index, message=wire
                        ),
                    )
                )
            return outputs

        def process(output):
            delivery = queue(output)
            before = len(consumer.commits)
            outcome = evidence_process.runtime.process_one()
            assert len(consumer.commits) == before + 1
            return delivery, outcome

        def readiness():
            with authority_connection() as c:
                return dict(
                    c.execute(
                        "SELECT source_instance_id,current_state "
                        "FROM ingestion.grounding_readiness_work"
                    ).fetchall()
                )

        for kind in current:
            activate(kind)
        old_grafana, outcome = process(grafana_capture())
        assert outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        figma_outputs = figma_capture()
        controls = [o for o in figma_outputs if o.kind.value == "control"]
        files = [o for o in figma_outputs if o.kind.value == "normalized_envelope"]
        assert len(controls) == len(files) == 1
        old_control, control_outcome = process(controls[0])
        assert control_outcome.outcome == "CONTROL_COMPLETE"  # actual factory control callback
        # Per-worker authority rejection must not stop an independent native source.
        directory = write_pair("figma")
        (directory / "enabled.json").write_text(
            current["figma"].model_copy(update={"tenant_id": "foreign"}).model_dump_json()
        )
        assert prethink_process.runtime.process_one() is True
        assert readiness()[current["grafana"].source_instance_id] == "READY_FOR_THINK"
        write_pair("figma")
        old_figma, outcome = process(files[0])
        assert outcome.outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        directory = write_pair("grafana")
        (directory / "enabled.json").write_text(
            current["grafana"]
            .model_copy(update={"base_url": "https://foreign.invalid"})
            .model_dump_json()
        )
        assert prethink_process.runtime.process_one() is True
        assert readiness()[current["figma"].source_instance_id] == "READY_FOR_THINK"
        write_pair("grafana")
        prethink_process.runtime.process_one()
        with canonical() as c:
            original_ids = set(
                r[0] for r in c.execute("SELECT evidence_id FROM evidence.items").fetchall()
            )
        assert len(original_ids) == 2
        pending_grafana = grafana_capture(pending=True)
        pending_annotation = grafana_capture(annotation=True)
        file_body[0] = FILE.replace(b'"version": "7"', b'"version": "8"').replace(
            b"hello", b"unseen retired"
        )
        clock = FrozenClock(NOW + timedelta(minutes=10))
        pending_figma_outputs = figma_capture()
        pending_figma = next(
            o for o in pending_figma_outputs if o.kind.value == "normalized_envelope"
        )
        pending_project = next(o for o in pending_figma_outputs if o.kind.value == "control")
        file_body[0] = FILE
        for kind in current:
            a = current[kind]
            lifecycles[kind].disconnect(installation_generation=a.installation_generation)
            store.start_successor(
                connector_installation_id=a.connector_installation_id,
                predecessor_generation=a.installation_generation,
            )
            current[kind] = a.model_copy(
                update={"installation_generation": a.installation_generation + 1}
            )
        assert (
            prethink_process.runtime.process_one() is True
        )  # SETUP successors, original factories stay alive
        for old in (old_grafana, old_figma):
            before = len(consumer.commits)
            consumer.deliveries.append(old)
            with pytest.raises((PermissionError, FigmaError)):
                evidence_process.runtime.process_one()
            assert len(consumer.commits) == before  # old frame rejected, never falsely ACKed
        before = len(consumer.commits)
        consumer.deliveries.append(old_control)
        with pytest.raises((PermissionError, FigmaError)):
            evidence_process.runtime.process_one()
        assert (
            len(consumer.commits) == before
        )  # SETUP is not an approved successor for control retirement
        for kind in current:
            activate(kind)
        assert process(grafana_capture())[1].outcome == "EVIDENCE_STORED_PENDING_GROUNDING"
        figma_outputs = figma_capture()
        assert (
            prethink_process.runtime.process_one() is True
        )  # missing new folder witness fences only Figma
        for output in figma_outputs:
            process(output)
        assert prethink_process.runtime.process_one() is True
        assert set(readiness().values()) == {"READY_FOR_THINK"}
        # Exact already seen old wires retire with their immutable receipt, without S3.
        before_reads = len(originals.calls)
        for old in (old_grafana, old_figma):
            before = len(consumer.commits)
            consumer.deliveries.append(old)
            assert evidence_process.runtime.process_one().outcome == "QUARANTINED"
            assert len(consumer.commits) == before + 1
        assert len(originals.calls) == before_reads

        # Old project controls must not poison the same owner or mutate retired/current heads.
        with canonical() as c:
            metadata_before = c.execute(
                "SELECT installation_generation,folder_id,capture_id,control_digest "
                "FROM connector_runtime.figma_folder_inventory_heads "
                "ORDER BY installation_generation"
            ).fetchall()
        before_reads = len(originals.calls)
        consumer.deliveries.append(old_control)
        assert evidence_process.runtime.process_one().outcome == "CONTROL_COMPLETE"
        assert len(originals.calls) == before_reads
        project_frame = queue(pending_project)
        consumer.deliveries.clear()
        malformed = json.loads(project_frame.message)
        malformed["file_keys"] = ["Foreign"]
        consumer.deliveries.append(
            project_frame.model_copy(
                update={
                    "message": json.dumps(malformed, sort_keys=True, separators=(",", ":")).encode()
                }
            )
        )
        before = len(consumer.commits)
        with pytest.raises((PermissionError, ValueError, FigmaError)):
            evidence_process.runtime.process_one()
        assert len(consumer.commits) == before

        def reject_control_journal(*_args, **_kwargs):
            raise RuntimeError("synthetic control terminal journal failure")

        with monkeypatch.context() as fault:
            fault.setattr(PostgresPipelineDeliveryStore, "complete_control", reject_control_journal)
            consumer.deliveries.append(project_frame)
            with pytest.raises(RuntimeError, match="control terminal journal failure"):
                evidence_process.runtime.process_one()
        assert len(consumer.commits) == before
        consumer.fail_ack = True
        consumer.deliveries.append(project_frame)
        with pytest.raises(RuntimeError, match="lost terminal ACK"):
            evidence_process.runtime.process_one()
        assert len(consumer.commits) == before
        after_control_reads = len(originals.calls)
        consumer.deliveries.append(project_frame)
        assert evidence_process.runtime.process_one().outcome == "CONTROL_COMPLETE"
        assert len(originals.calls) == after_control_reads
        with canonical() as c:
            assert (
                c.execute(
                    "SELECT installation_generation,folder_id,capture_id,control_digest "
                    "FROM connector_runtime.figma_folder_inventory_heads "
                    "ORDER BY installation_generation"
                ).fetchall()
                == metadata_before
            )
        # All pending old source surfaces replay immutable original provider custody.
        pending = [pending_grafana, pending_annotation, pending_figma]
        frames = [queue(output) for output in pending]
        consumer.deliveries.clear()
        for frame in frames:
            root = deserialize_normalized_envelope(frame.message).root
            for patch in (
                {"content": "forged retired body"},
                {
                    "primary_object_claim": root.payload.primary_object_claim.model_copy(
                        update={"reference_value": "foreign"}
                    )
                },
            ):
                altered_root = root.model_copy(
                    update={"payload": root.payload.model_copy(update=patch)}
                )
                altered = frame.model_copy(
                    update={
                        "message": serialize_normalized_envelope_v1(
                            type(deserialize_normalized_envelope(frame.message))(altered_root)
                        )
                    }
                )
                consumer.deliveries.append(altered)
                before = len(consumer.commits)
                with pytest.raises((PermissionError, ValueError, FigmaError)):
                    evidence_process.runtime.process_one()
                assert len(consumer.commits) == before
            foreign = root.model_copy(
                update={
                    "authority_assertion": root.authority_assertion.model_copy(
                        update={"tenant_id": "foreign"}
                    ),
                    "payload": root.payload.model_copy(
                        update={
                            "access_assertion": root.payload.access_assertion.model_copy(
                                update={"tenant_id": "foreign"}
                            )
                        }
                    ),
                }
            )
            additional = [
                foreign,
                root.model_copy(update={"command_id_assertion": "evappend_v1_" + "0" * 64}),
                root.model_copy(
                    update={
                        "producer_versions": root.producer_versions.model_copy(
                            update={"parser_version": "forged-parser-v9"}
                        )
                    }
                ),
            ]
            for lineage_patch in (
                {"raw_content_digest": "0" * 64},
                {
                    "raw_topic": "fyralis.v1.raw.foreign",
                    "delivery_id": (
                        f"fyralis.v1.raw.foreign:{root.raw_lineage.partition}:"
                        f"{root.raw_lineage.offset}"
                    ),
                },
            ):
                additional.append(
                    root.model_copy(
                        update={"raw_lineage": root.raw_lineage.model_copy(update=lineage_patch)}
                    )
                )
            for altered_root in additional:
                altered = frame.model_copy(
                    update={
                        "message": serialize_normalized_envelope_v1(
                            type(deserialize_normalized_envelope(frame.message))(altered_root)
                        )
                    }
                )
                consumer.deliveries.append(altered)
                before = len(consumer.commits)
                with pytest.raises((PermissionError, ValueError, FigmaError)):
                    evidence_process.runtime.process_one()
                assert len(consumer.commits) == before
            if frame is frames[0]:
                observed_lineage = root.raw_lineage.model_copy(
                    update={
                        "partition": 7,
                        "offset": 901,
                        "delivery_id": f"{root.raw_lineage.raw_topic}:7:901",
                    }
                )
                observed_wire = serialize_normalized_envelope_v1(
                    type(deserialize_normalized_envelope(frame.message))(
                        root.model_copy(update={"raw_lineage": observed_lineage})
                    )
                )
                observation = queue(
                    SimpleNamespace(stream_name=frame.stream_name, payload=observed_wire)
                )
                before_observation_reads = len(originals.calls)
                assert evidence_process.runtime.process_one().outcome == "QUARANTINED"
                assert len(originals.calls) > before_observation_reads
                # These are typed normalization-authored coordinates for a retired noop,
                # not an independently authenticated original Kafka-position attestation.
                before_observation_reads = len(originals.calls)
                consumer.deliveries.append(observation)
                assert evidence_process.runtime.process_one().outcome == "QUARANTINED"
                assert len(originals.calls) == before_observation_reads  # full wire now journaled
            # A forged normalizer clock cannot inherit the immutable source clock.
            altered = frame.model_copy(
                update={
                    "message": serialize_normalized_envelope_v1(
                        type(deserialize_normalized_envelope(frame.message))(
                            root.model_copy(
                                update={"normalized_at": root.normalized_at + timedelta(seconds=1)}
                            )
                        )
                    )
                }
            )
            consumer.deliveries.append(altered)
            before = len(consumer.commits)
            with pytest.raises((PermissionError, ValueError, FigmaError)):
                evidence_process.runtime.process_one()
            assert len(consumer.commits) == before
            kind = root.authority_assertion.source_type
            latest = lifecycles[kind]
            generation = latest.snapshot.installation_generation
            latest.pause(installation_generation=generation)
            consumer.deliveries.append(frame)
            with pytest.raises((PermissionError, FigmaError)):
                evidence_process.runtime.process_one()
            assert len(consumer.commits) == before
            if kind == "figma":
                consumer.deliveries.append(project_frame)
                with pytest.raises((PermissionError, FigmaError)):
                    evidence_process.runtime.process_one()
                assert len(consumer.commits) == before
            latest.resume_to_ready(installation_generation=generation)
            latest.activate(installation_generation=generation)
            if frame is frames[0]:

                def reject_journal(*_args, **_kwargs):
                    raise RuntimeError("synthetic terminal journal failure")

                with monkeypatch.context() as fault:
                    fault.setattr(PostgresPipelineDeliveryStore, "quarantine", reject_journal)
                    consumer.deliveries.append(frame)
                    with pytest.raises(RuntimeError, match="terminal journal failure"):
                        evidence_process.runtime.process_one()
                assert len(consumer.commits) == before
                with canonical() as c:
                    assert c.execute(
                        "SELECT count(*) FROM ingestion.pipeline_delivery_receipts "
                        "WHERE cluster_id='fyralis-native' AND stream_name=%s AND partition_id=%s "
                        "AND offset_id=%s",
                        (frame.stream_name, frame.partition, frame.offset),
                    ).fetchone() == (0,)
            consumer.deliveries.append(frame)
            consumer.fail_ack = True
            with pytest.raises(RuntimeError, match="lost terminal ACK"):
                evidence_process.runtime.process_one()
            assert len(consumer.commits) == before
            after_original_reads = len(originals.calls)
            consumer.deliveries.append(frame)  # same consumer after commit-before-ACK failure
            assert evidence_process.runtime.process_one().outcome == "QUARANTINED"
            assert len(originals.calls) == after_original_reads  # exact durable terminal journal
        assert len(originals.calls) > before_reads
        evidence_process.close()
        evidence_process = evidence_environment.compose_environment_native_evidence_role_process(
            dict(environment, FYRALIS_ROLE="evidence-coordinator"),
            retired_raw_reader=originals,
            **dict(shared, shutdown_requested=lambda: not consumers[-1].deliveries),
        )
        consumer = consumers[-1]
        consumer.deliveries.extend([project_frame, *frames])
        queue(grafana_capture())
        evidence_process.run()  # actual restarted role loop drains terminal frames and fresh peer
        assert len(consumer.commits) == len(frames) + 2
        assert len(originals.calls) == after_original_reads
        assert prethink_process.runtime.process_one() is True
        with canonical() as c:
            assert (
                set(r[0] for r in c.execute("SELECT evidence_id FROM evidence.items").fetchall())
                == original_ids
            )
        with canonical() as c:
            assert dict(
                c.execute(
                    "SELECT descriptor.source_type,work.source_grounding_policy_version "
                    "FROM ingestion.grounding_readiness_work work "
                    "JOIN evidence.source_descriptors descriptor "
                    "ON descriptor.tenant_id=work.tenant_id "
                    "AND descriptor.source_instance_id=work.source_instance_id "
                    "AND descriptor.descriptor_version=1"
                ).fetchall()
            ) == {"grafana": "grafana-occurrence-v1", "figma": "figma-file-v1"}
        reader = EvidenceLedger(authority_connection, clock=clock)
        for kind in current:
            a = current[kind]
            principal = PrincipalContext(
                tenant_id=a.tenant_id,
                principal_id=PrincipalId(kind + "-ingestion"),
                compartments=frozenset({"grafana.organization:42"})
                if kind == "grafana"
                else a.required_compartments,
                policy_version=1,
            )
            with canonical() as c:
                ids = tuple(
                    r[0]
                    for r in c.execute(
                        "SELECT evidence_id FROM evidence.items WHERE source_instance_id=%s",
                        (a.source_instance_id,),
                    ).fetchall()
                )
            assert len(reader.get_many(a.tenant_id, ids, principal)) == 1
        # run() closed its consumer; fault fences must be tested on a newly opened owner.
        evidence_process = evidence_environment.compose_environment_native_evidence_role_process(
            dict(environment, FYRALIS_ROLE="evidence-coordinator"),
            retired_raw_reader=originals,
            **shared,
        )
        consumer = consumers[-1]
        for kind, frame in (("grafana", frames[0]), ("figma", frames[-1])):
            latest = lifecycles[kind]
            latest.require_action(installation_generation=latest.snapshot.installation_generation)
            before = len(consumer.commits)
            consumer.deliveries.append(frame)
            with pytest.raises((PermissionError, FigmaError)):
                evidence_process.runtime.process_one()
            assert (
                len(consumer.commits) == before
            )  # even cached terminal facts cannot bypass current fault fences
        consumer.deliveries.append(project_frame)
        before = len(consumer.commits)
        with pytest.raises((PermissionError, FigmaError)):
            evidence_process.runtime.process_one()
        assert (
            len(consumer.commits) == before
        )  # cached old control cannot bypass current ACTION_REQUIRED
        evidence_process.close()
        prethink_process.close()
