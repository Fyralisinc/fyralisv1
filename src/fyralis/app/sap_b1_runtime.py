"""Static SAP composition for local-simulator qualification with models disabled.

These factories bind existing native owners. They do not activate production
onboarding, environment discovery, live SAP access or a second ingestion stack.
"""

from __future__ import annotations

import ssl
from collections.abc import Callable, Mapping
from datetime import datetime

from fyralis.app.commands import RuntimeRole
from fyralis.app.evidence_coordinator import (
    DurableDeliveryConsumer,
    EvidenceCoordinatorWorker,
    PostgresPipelineDeliveryStore,
    StaticEvidenceCapabilityRegistry,
)
from fyralis.app.raw_normalizer import (
    RawDeliveryConsumer,
    RawNormalizerWorker,
    StaticRawNormalizerRegistry,
)
from fyralis.app.sap_b1_authority import ConnectionFactory
from fyralis.app.sap_b1_ingestion_capability import (
    sap_b1_evidence_registration_v1,
    sap_b1_raw_registration_v1,
)
from fyralis.app.settings import load_role_settings
from fyralis.app.worker import RoleProcess, compose_ingestion_role_process
from fyralis.connectors import (
    SapB1AlternateConfig,
    SapB1CloudExecutorV1,
    SapB1ConfigV1,
    SapB1CredentialsV1,
    SapB1PageV1,
    SapB1RealConfigV2,
)
from fyralis.connectors.runtime import (
    AcquisitionCaptureResultV1,
    AcquisitionInstallationV1,
    NormalizationBroker,
    PostgresAcquisitionState,
    RawBroker,
    RawDeliveryV1,
    RawObjectReader,
    RawObjectStore,
)
from fyralis.connectors.sap_b1.real_types_v3 import SapB1ExpandedConfigV3
from fyralis.connectors.sap_b1.resource_catalog import RESOURCE_CATALOG
from fyralis.connectors.sap_b1.types import SapB1BoundsV1


def _no_cleanup() -> None:
    pass


def _role(
    role: RuntimeRole,
    environment: Mapping[str, str],
    *,
    process_one: Callable[[], object | None],
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
    close: Callable[[], None],
) -> RoleProcess:
    settings = load_role_settings(role, environment)
    if settings.think_enabled or settings.route_release_enabled:
        raise ValueError("SAP simulator roles require Think and route release disabled")
    return compose_ingestion_role_process(
        role,
        environment,
        process_one=process_one,
        shutdown_requested=shutdown_requested,
        idle_wait=idle_wait,
        readiness=readiness,
        close=close,
    )


def compose_sap_b1_poll_role_process(
    environment: Mapping[str, str],
    *,
    state: PostgresAcquisitionState,
    installation: AcquisitionInstallationV1,
    config: SapB1ConfigV1,
    resolve_credential: Callable[[str], SapB1CredentialsV1],
    objects: RawObjectStore,
    reader: RawObjectReader,
    broker: RawBroker,
    clock: Callable[[], datetime],
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
    provider_ssl_context: ssl.SSLContext | None = None,
    bounds: SapB1BoundsV1 | None = None,
    resource_id: str | None = None,
    start_new_cycle: bool = False,
    close: Callable[[], None] = _no_cleanup,
) -> RoleProcess:
    executor = SapB1CloudExecutorV1(
        state=state,
        installation=installation,
        config=config,
        resolve_credential=resolve_credential,
        objects=objects,
        reader=reader,
        broker=broker,
        clock=clock,
        provider_ssl_context=provider_ssl_context,
        bounds=bounds or SapB1BoundsV1(),
    )
    from fyralis.ingestion.gateway_application import bind_sap_b1_source_executors

    (executor,) = bind_sap_b1_source_executors((executor,))
    refresh_pending = start_new_cycle

    def process_one() -> object | None:
        nonlocal refresh_pending
        refresh = refresh_pending
        refresh_pending = False
        return executor.process_one(resource_id=resource_id, start_new_cycle=refresh)

    # Preserve fresh native fences. An explicit refresh is consumed once, including failure.
    return _role(
        RuntimeRole.POLL_BACKFILL,
        environment,
        process_one=process_one,
        shutdown_requested=shutdown_requested,
        idle_wait=idle_wait,
        readiness=readiness,
        close=close,
    )


def build_sap_b1_raw_worker_v1(
    *,
    bindings: dict[
        tuple[str, str],
        tuple[
            SapB1ConfigV1 | SapB1AlternateConfig | SapB1RealConfigV2 | SapB1ExpandedConfigV3, ...
        ],
    ],
    consumer: RawDeliveryConsumer,
    objects: RawObjectReader,
    broker: NormalizationBroker,
    broker_for_delivery: Callable[[RawDeliveryV1], NormalizationBroker],
) -> RawNormalizerWorker:
    """Require the caller's native per-delivery partition binding explicitly."""
    return RawNormalizerWorker(
        consumer=consumer,
        objects=objects,
        broker=broker,
        registry=StaticRawNormalizerRegistry((sap_b1_raw_registration_v1(bindings),)),
        broker_for_delivery=broker_for_delivery,
    )


def compose_sap_b1_raw_role_process(
    environment: Mapping[str, str],
    *,
    worker: RawNormalizerWorker,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
    close: Callable[[], None] = _no_cleanup,
) -> RoleProcess:
    if worker.registry.sources != ("sap_b1",) or worker.broker_for_delivery is None:
        raise ValueError("SAP raw role requires SAP registration and explicit partition binding")
    return _role(
        RuntimeRole.RAW_NORMALIZER,
        environment,
        process_one=worker.process_one,
        shutdown_requested=shutdown_requested,
        idle_wait=idle_wait,
        readiness=readiness,
        close=close,
    )


def build_sap_b1_evidence_worker_v1(
    *,
    connect: ConnectionFactory,
    authority_connect: ConnectionFactory,
    installations: tuple[AcquisitionInstallationV1, ...],
    consumer: DurableDeliveryConsumer,
    cluster_id: str,
    clock: Callable[[], datetime],
    bindings: dict[
        tuple[str, str],
        tuple[
            SapB1ConfigV1 | SapB1AlternateConfig | SapB1RealConfigV2 | SapB1ExpandedConfigV3, ...
        ],
    ]
    | None = None,
) -> EvidenceCoordinatorWorker:
    registration = sap_b1_evidence_registration_v1(
        connect, installations, authority_connect=authority_connect, clock=clock, bindings=bindings
    )
    return EvidenceCoordinatorWorker(
        consumer=consumer,
        registry=StaticEvidenceCapabilityRegistry((registration,)),
        non_evidence_store=PostgresPipelineDeliveryStore(connect, clock=clock),
        cluster_id=cluster_id,
    )


def compose_sap_b1_evidence_role_process(
    environment: Mapping[str, str],
    *,
    worker: EvidenceCoordinatorWorker,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
    close: Callable[[], None] = _no_cleanup,
) -> RoleProcess:
    if worker.registry.sources != ("sap_b1",):
        raise ValueError("SAP evidence role requires SAP registration")
    return _role(
        RuntimeRole.EVIDENCE_COORDINATOR,
        environment,
        process_one=worker.process_one,
        shutdown_requested=shutdown_requested,
        idle_wait=idle_wait,
        readiness=readiness,
        close=close,
    )


def _read_bounded_json(path: str, *, limit: int, private: bool = False) -> object:
    """Bound bytes before parsing; mounted secrets must be regular mode0600 files."""
    import json
    import os
    import stat

    descriptor = -1
    try:
        descriptor = os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NONBLOCK | os.O_NOFOLLOW)
        details = os.fstat(descriptor)
        if (
            not stat.S_ISREG(details.st_mode)
            or details.st_size > limit
            or (private and stat.S_IMODE(details.st_mode) != 0o600)
        ):
            raise ValueError()
        with os.fdopen(descriptor, "rb") as source:
            descriptor = -1
            raw = source.read(limit + 1)
        if len(raw) > limit:
            raise ValueError()
        return json.loads(raw)
    except (OSError, ValueError):
        raise ValueError("SAP configuration file invalid") from None
    finally:
        if descriptor >= 0:
            os.close(descriptor)


def _approved_configuration(
    config_path: str,
) -> tuple[
    AcquisitionInstallationV1,
    tuple[SapB1ConfigV1 | SapB1AlternateConfig | SapB1RealConfigV2 | SapB1ExpandedConfigV3, ...],
]:
    from fyralis.app.sap_b1_source_composition import authority_digest, parse_config

    public = _read_bounded_json(config_path, limit=8192 * len(RESOURCE_CATALOG))
    if not isinstance(public, dict) or set(public) != {"installation", "configs"}:
        raise ValueError("SAP public configuration requires installation and configs")
    if not isinstance(public["configs"], list):
        raise ValueError("SAP configs must be a resource list")
    try:
        installation = AcquisitionInstallationV1.model_validate(public["installation"])
        configs = tuple(parse_config(value) for value in public["configs"])
    except ValueError:
        raise ValueError("SAP approved configuration binding differs") from None
    if (
        not configs
        or len(configs) > len(RESOURCE_CATALOG)
        or len({c.resource for c in configs}) != len(configs)
        or len({type(c) for c in configs}) != 1
        or installation.source_type != "sap_b1"
        or any(
            installation.authority_digest != authority_digest(c)
            or installation.credential_reference != c.credential_ref
            for c in configs
        )
    ):
        raise ValueError("SAP approved configuration binding differs")

    return installation, configs


def compose_configured_sap_b1_role_process(
    role: RuntimeRole,
    environment: Mapping[str, str],
    *,
    config_path: str,
    refresh: bool = False,
    credential_file: str | None,
    ca_file: str | None,
    adapter_file: str | None = None,
    shutdown_requested: Callable[[], bool],
    idle_wait: Callable[[], None],
    readiness: Callable[[], bool],
) -> RoleProcess:
    """Runnable static configuration; installations/resources must already be approved.

    Public JSON is {"installation": AcquisitionInstallationV1, "configs":
    [SapB1ConfigV1, ...]}. It carries no credential value. Poll credentials are
    mounted JSON with credential_reference, CompanyDB, UserName and Password.
    Existing FYRALIS role, database, raw S3/Kafka and authority DSN settings apply.
    No installation/resource registration or permission grant is performed here.
    """
    from contextlib import ExitStack
    from datetime import UTC

    from fyralis.app.ingestion_runtime import PostgresConnectionFactoryV1
    from fyralis.app.sap_b1_ingestion_capability import sap_b1_broker_for_delivery_v1
    from fyralis.app.source_poll_runtime_environment import (
        _kafka_configuration,
        _object_configuration,
    )
    from fyralis.connectors.runtime import (
        KafkaConfirmedPublisher,
        KafkaManualConsumer,
        KafkaNormalizationBroker,
        S3RawObjectStore,
    )

    if role not in (
        RuntimeRole.POLL_BACKFILL,
        RuntimeRole.RAW_NORMALIZER,
        RuntimeRole.EVIDENCE_COORDINATOR,
    ):
        raise ValueError("unsupported SAP process role")
    if refresh and role != RuntimeRole.POLL_BACKFILL:
        raise ValueError("SAP refresh is only supported by poll-backfill")
    settings = load_role_settings(role, environment)
    if settings.think_enabled or settings.route_release_enabled:
        raise ValueError("SAP simulator roles require Think and route release disabled")
    if not settings.execution_enabled:
        return RoleProcess(settings=settings)
    installation, configs = _approved_configuration(config_path)

    def clock() -> datetime:
        return datetime.now(UTC)

    resources = ExitStack()
    try:
        kafka = _kafka_configuration(environment)
        raw_password = environment.get("FYRALIS_RAW_TRANSPORT_CREDENTIAL")
        normalized_password = environment.get(
            "FYRALIS_NORMALIZED_TRANSPORT_CREDENTIAL", raw_password
        )
        if role == RuntimeRole.RAW_NORMALIZER:
            # This role intentionally receives neither database nor SAP credentials.
            consumer = KafkaManualConsumer(
                kafka,
                topics=("fyralis.v1.raw.sap_b1",),
                group_id=environment.get(
                    "FYRALIS_RAW_NORMALIZER_CONSUMER_GROUP", "fyralis-sap-b1-normalizer-v1"
                ),
                sasl_password=raw_password,
            )
            resources.callback(consumer.close)
            objects = S3RawObjectStore(_object_configuration(environment))
            resources.callback(objects.close)
            publisher = KafkaConfirmedPublisher(kafka, sasl_password=normalized_password)
            resources.callback(publisher.close)
            worker = build_sap_b1_raw_worker_v1(
                bindings={
                    (str(installation.tenant_id), str(installation.source_instance_id)): configs
                },
                consumer=consumer,
                objects=objects,
                broker=KafkaNormalizationBroker(publisher),
                broker_for_delivery=lambda delivery: sap_b1_broker_for_delivery_v1(
                    publisher, delivery, topic_partitions=kafka.topic_partitions
                ),
            )
            return compose_sap_b1_raw_role_process(
                environment,
                worker=worker,
                shutdown_requested=shutdown_requested,
                idle_wait=idle_wait,
                readiness=readiness,
                close=resources.close,
            )
        database_url = environment["FYRALIS_DATABASE_URL"]
        connect = PostgresConnectionFactoryV1(
            lambda: database_url, 10, tenant_id=str(installation.tenant_id)
        )
        if role == RuntimeRole.EVIDENCE_COORDINATOR:
            authority_url = environment["FYRALIS_AUTHORITY_DATABASE_URL"]
            if not authority_url.strip() or authority_url == database_url:
                raise ValueError("SAP evidence requires a separate authority database principal")
            authority_connect = PostgresConnectionFactoryV1(
                lambda: authority_url, 10, tenant_id=str(installation.tenant_id)
            )
            consumer = KafkaManualConsumer(
                kafka,
                topics=("fyralis.v1.normalized.sap_b1", "fyralis.v1.control.sap_b1"),
                accepted_stages=("normalized", "control"),
                group_id=environment.get(
                    "FYRALIS_EVIDENCE_CONSUMER_GROUP", "fyralis-sap-b1-evidence-v1"
                ),
                sasl_password=normalized_password,
            )
            resources.callback(consumer.close)
            worker_evidence = build_sap_b1_evidence_worker_v1(
                connect=connect,
                authority_connect=authority_connect,
                installations=(installation,),
                consumer=consumer,
                cluster_id=environment.get("FYRALIS_KAFKA_CLUSTER_ID", "fyralis-native"),
                clock=clock,
                bindings={
                    (str(installation.tenant_id), str(installation.source_instance_id)): configs
                },
            )
            return compose_sap_b1_evidence_role_process(
                environment,
                worker=worker_evidence,
                shutdown_requested=shutdown_requested,
                idle_wait=idle_wait,
                readiness=readiness,
                close=resources.close,
            )

        # Read inside the existing fresh native credential fence on every call.
        def resolve(reference: str) -> SapB1CredentialsV1:
            if credential_file is None:
                raise ValueError("SAP poll requires mounted credential file")
            value = _read_bounded_json(credential_file, limit=16384, private=True)
            if (
                not isinstance(value, dict)
                or set(value) != {"credential_reference", "CompanyDB", "UserName", "Password"}
                or value["credential_reference"] != reference
            ):
                raise ValueError("SAP mounted credential binding differs")
            if not all(isinstance(value[key], str) for key in value):
                raise ValueError("SAP mounted credential shape differs")
            return SapB1CredentialsV1(value["CompanyDB"], value["UserName"], value["Password"])

        objects = S3RawObjectStore(_object_configuration(environment))
        resources.callback(objects.close)
        publisher = KafkaConfirmedPublisher(kafka, sasl_password=raw_password)
        resources.callback(publisher.close)

        def alternate_reader(
            config: SapB1AlternateConfig | SapB1RealConfigV2 | SapB1ExpandedConfigV3,
        ) -> Callable[[str, Callable[[], None]], SapB1PageV1]:
            def read(cursor: str, check: Callable[[], None]) -> SapB1PageV1:
                from fyralis.app.sap_b1_source_composition import read_source_page
                from fyralis.connectors import SapB1Failure

                check()
                if adapter_file is None:
                    raise SapB1Failure("local_adapter_configuration_required")
                try:
                    adapter = _read_bounded_json(adapter_file, limit=65536)
                except ValueError:
                    raise SapB1Failure("local_adapter_configuration_invalid") from None
                return read_source_page(
                    config, cursor, resolve, check_authority=check, adapter=adapter
                )

            return read

        executors = tuple(
            SapB1CloudExecutorV1(
                state=PostgresAcquisitionState(connect),
                installation=installation,
                config=config,
                resolve_credential=resolve,
                objects=objects,
                reader=objects,
                broker=publisher,
                clock=clock,
                provider_ssl_context=(
                    ssl.create_default_context(cafile=ca_file)
                    if isinstance(config, SapB1ConfigV1)
                    else None
                ),
                alternate_page_reader=(
                    None if isinstance(config, SapB1ConfigV1) else alternate_reader(config)
                ),
            )
            for config in configs
        )
        from fyralis.ingestion.gateway_application import bind_sap_b1_source_executors

        executors = bind_sap_b1_source_executors(executors)
        position = 0
        refresh_pending = refresh

        def process_one() -> object | None:
            nonlocal position, refresh_pending
            executor = executors[position % len(executors)]
            position += 1
            start_new_cycle = refresh_pending
            refresh_pending = False
            result = executor.process_one(start_new_cycle=start_new_cycle)
            if isinstance(result, AcquisitionCaptureResultV1) and result.attempt.provider_condition:
                import json

                print(
                    json.dumps(
                        {
                            "source": "sap_b1",
                            "condition": result.attempt.provider_condition,
                            "capture_id": result.attempt.capture_id,
                            "cursor_version": result.cursor.cursor_version,
                        },
                        sort_keys=True,
                    )
                )
            return result

        return _role(
            role,
            environment,
            process_one=process_one,
            shutdown_requested=shutdown_requested,
            idle_wait=idle_wait,
            readiness=readiness,
            close=resources.close,
        )
    except BaseException:
        resources.close()
        raise


def main(argv: list[str] | None = None) -> int:
    """python -m fyralis.app.sap_b1_runtime --role ROLE --config PUBLIC_JSON [--once]."""
    import argparse
    import os
    import signal
    import time
    from dataclasses import replace

    parser = argparse.ArgumentParser(
        description="Configured SAP native roles with explicit approved acquisition methods"
    )
    parser.add_argument(
        "--role", required=True, choices=["poll-backfill", "raw-normalizer", "evidence-coordinator"]
    )
    parser.add_argument("--config", required=True)
    parser.add_argument("--credential-file")
    parser.add_argument("--ca-file")
    parser.add_argument("--adapter-file", help="closed local source artifact manifest; read lazily")
    parser.add_argument("--once", action="store_true")
    parser.add_argument(
        "--check-provider-readiness",
        action="store_true",
        help="verify local artifacts only; never connect, import a client, launch SDK or resolve secrets",
    )
    parser.add_argument(
        "--refresh",
        action="store_true",
        help="explicitly restart the first configured completed live resource once",
    )
    args = parser.parse_args(argv)
    if args.check_provider_readiness:
        import json

        from fyralis.app.sap_b1_source_composition import verify_local_artifacts
        from fyralis.connectors import SapB1Failure

        try:
            _, configs = _approved_configuration(args.config)
            if args.adapter_file is None:
                raise SapB1Failure("local_adapter_configuration_required")
            adapter = _read_bounded_json(args.adapter_file, limit=65536)
            for config in configs:
                verify_local_artifacts(config, adapter)
        except (ValueError, SapB1Failure):
            print(json.dumps({"source": "sap_b1", "local_artifacts_verified": False}))
            return 2
        print(json.dumps({"source": "sap_b1", "local_artifacts_verified": True}))
        return 0
    stopped = False

    def stop(signum: int, frame: object) -> None:
        nonlocal stopped
        stopped = True

    previous = {number: signal.signal(number, stop) for number in (signal.SIGINT, signal.SIGTERM)}
    try:
        process = compose_configured_sap_b1_role_process(
            RuntimeRole(args.role),
            os.environ,
            config_path=args.config,
            refresh=args.refresh,
            credential_file=args.credential_file,
            ca_file=args.ca_file,
            adapter_file=args.adapter_file,
            shutdown_requested=lambda: stopped,
            idle_wait=lambda: time.sleep(0.1),
            readiness=lambda: True,
        )
        if args.once and process.runtime is not None:
            original = process.runtime.process_one

            def once() -> object | None:
                nonlocal stopped
                try:
                    return original()
                finally:
                    stopped = True

            process = replace(process, runtime=replace(process.runtime, process_one=once))
        process.run()
        return 0
    finally:
        for number, handler in previous.items():
            signal.signal(number, handler)


if __name__ == "__main__":
    raise SystemExit(main())
