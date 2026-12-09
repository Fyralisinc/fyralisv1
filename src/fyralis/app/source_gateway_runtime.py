"""Separate SAP source-worker entrypoint using native disabled-model role owners."""

from collections.abc import Callable

from fyralis.app.sap_b1_sync import SapB1SyncRunnerV1
from fyralis.connectors.sap_b1.acquisition import SapB1CloudExecutorV1
from fyralis.gateway.ports.application import SourceApplicationPort
from fyralis.ingestion.gateway_application import SapB1IngestionApplication


def compose_sap_b1_source_sync(
    executors: tuple[SapB1CloudExecutorV1, ...],
    *,
    deliver_pending: Callable[[], object],
    ground_and_authorize: Callable[[], object],
    shutdown_requested: Callable[[], bool] = lambda: False,
    max_pages: int = 256,
) -> SapB1SyncRunnerV1:
    application: SourceApplicationPort[SapB1CloudExecutorV1] = SapB1IngestionApplication()
    return SapB1SyncRunnerV1(
        application.bind_native_reads(executors),
        deliver_pending,
        ground_and_authorize,
        shutdown_requested,
        max_pages,
    )


def main(argv: list[str] | None = None) -> int:
    # Native CLI validates the same role settings before composing enabled dependencies.
    from fyralis.app.sap_b1_runtime import main as native_main

    return native_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
