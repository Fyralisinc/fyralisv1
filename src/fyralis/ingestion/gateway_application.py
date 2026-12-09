"""SourcePort composition inside existing SAP acquisition; no second ingestion owner."""

from __future__ import annotations

import ssl
from collections.abc import Callable
from dataclasses import replace

from fyralis.app.sap_b1_source_composition import authority_digest
from fyralis.connectors.sap_b1 import acquisition
from fyralis.connectors.sap_b1.acquisition import SapB1CloudExecutorV1
from fyralis.connectors.sap_b1.types import SapB1ConfigV1, SapB1PageV1
from fyralis.gateway.contracts.shared import InstallationIdentity
from fyralis.gateway.core import GatewayCore
from fyralis.gateway.registry import TrustedRegistry


class SapB1IngestionApplication:
    """Source application port; the public function remains the same native binding owner."""

    def bind_native_reads(
        self, owners: tuple[SapB1CloudExecutorV1, ...]
    ) -> tuple[SapB1CloudExecutorV1, ...]:
        return bind_sap_b1_source_executors(owners)


def bind_sap_b1_source_executors(
    executors: tuple[SapB1CloudExecutorV1, ...],
) -> tuple[SapB1CloudExecutorV1, ...]:
    """Bind approved native installations once; read callbacks retain native admission.

    Import the selected plugin only for enabled SAP composition. Raw/canonical/grounding
    workers remain unchanged and require no plugin or optional vendor client import.
    """
    from fyralis_sap_b1 import SapB1SourceAdapter

    groups: dict[InstallationIdentity, list[SapB1CloudExecutorV1]] = {}
    for executor in executors:
        installation = executor.installation
        if (
            installation.source_type != "sap_b1"
            or installation.authority_digest != authority_digest(executor.config)
            or installation.credential_reference != executor.config.credential_ref
            or executor.fresh_page_reader is not None
        ):
            raise ValueError("SAP native source binding differs or is already bound")
        identity = InstallationIdentity(
            str(installation.tenant_id),
            installation.connector_installation_id,
            installation.installation_generation,
        )
        groups.setdefault(identity, []).append(executor)
    registry = TrustedRegistry()
    core = GatewayCore(registry)
    callbacks = {}
    for identity, selected in groups.items():
        source = str(selected[0].installation.source_instance_id)
        if any(str(item.installation.source_instance_id) != source for item in selected):
            raise ValueError("SAP native source instance differs")
        adapter = SapB1SourceAdapter(
            identity,
            source,
            tuple((item.config, _native_page_reader(item)) for item in selected),
        )
        binding = registry.source(identity, adapter)
        for item in selected:
            callbacks[id(item)] = adapter.native_reader(core, binding, item.config)
    return tuple(replace(item, fresh_page_reader=callbacks[id(item)]) for item in executors)


def _native_page_reader(
    executor: SapB1CloudExecutorV1,
) -> Callable[[str, Callable[[], None]], SapB1PageV1]:
    config = executor.config
    if not isinstance(config, SapB1ConfigV1):
        if executor.alternate_page_reader is None:
            raise ValueError("SAP native alternate reader is not configured")
        return executor.alternate_page_reader

    def read(cursor: str, check: Callable[[], None]) -> SapB1PageV1:
        return acquisition.read_page(
            config,
            cursor,
            executor.resolve_credential,
            executor.provider_ssl_context or ssl.create_default_context(),
            executor.bounds,
            check_authority=check,
        )

    return read
