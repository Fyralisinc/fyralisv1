"""Bounded page binding invoked inside the native acquisition fresh-read branch."""

from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass

from fyralis.app.sap_b1_source_composition import Config, authority_digest
from fyralis.connectors import SapB1PageV1
from fyralis.connectors.sap_b1.resource_catalog import RESOURCE_CATALOG
from fyralis.gateway.contracts.shared import InstallationIdentity
from fyralis.gateway.contracts.source import SourceOperation, SourceResult
from fyralis.gateway.core import GatewayCore
from fyralis.gateway.registry import SourceBinding

from .registration import source_profile

PageReader = Callable[[str, Callable[[], None]], SapB1PageV1]


@dataclass
class _NativeRead:
    source_instance_id: str
    config: Config
    cursor: str
    check: Callable[[], None]
    consumed: bool = False


class SapB1SourceAdapter:
    plugin_id = "sap_b1"
    contract_version = "gateway-v1"

    def __init__(
        self,
        installation: InstallationIdentity,
        source_instance_id: str,
        readers: tuple[tuple[Config, PageReader], ...],
    ) -> None:
        if not source_instance_id or not 1 <= len(readers) <= len(RESOURCE_CATALOG):
            raise ValueError("SAP binding requires an explicit source and a bounded resource set")
        self.installation = installation
        self.source_instance_id = source_instance_id
        self.method, self.profile = source_profile(readers[0][0])
        digest = authority_digest(readers[0][0])
        self._readers: dict[str, tuple[Config, PageReader]] = {}
        for config, reader in readers:
            if (
                source_profile(config) != (self.method, self.profile)
                or authority_digest(config) != digest
                or config.resource in self._readers
            ):
                raise ValueError("SAP approved resource profiles differ")
            self._readers[config.resource] = config, reader
        self._active: ContextVar[_NativeRead | None] = ContextVar("sap_native_read", default=None)

    def native_reader(
        self, core: GatewayCore, binding: SourceBinding, config: Config
    ) -> PageReader:
        """Compose once; the executor alone invokes this callback after native admission."""
        if binding.port is not self or binding.installation != self.installation:
            raise PermissionError("SAP native installation differs")
        selected = self._readers.get(config.resource)
        if selected is None or selected[0] != config:
            raise PermissionError("SAP native resource configuration differs")

        def read(cursor: str, check: Callable[[], None]) -> SapB1PageV1:
            if self._active.get() is not None:
                raise PermissionError("SAP native read is already active")
            native = _NativeRead(self.source_instance_id, config, cursor, check)
            token = self._active.set(native)
            try:
                result = core.read(
                    binding,
                    SourceOperation(self.installation, self.method, self.profile, native),
                    check,
                )
                if not isinstance(result.native_result, SapB1PageV1):
                    raise ValueError("SAP reader did not return a native page")
                return result.native_result
            finally:
                self._active.reset(token)

        return read

    def read(self, operation: SourceOperation, check_authority: Callable[[], None]) -> SourceResult:
        native = self._active.get()
        if (
            native is None
            or operation.native_operation is not native
            or native.consumed
            or native.check is not check_authority
            or operation.installation != self.installation
            or (operation.method, operation.profile) != (self.method, self.profile)
            or native.source_instance_id != self.source_instance_id
        ):
            raise PermissionError("SAP read requires the active native acquisition callback")
        native.consumed = True
        config, reader = self._readers[native.config.resource]
        if native.config != config:
            raise PermissionError("SAP native resource configuration differs")
        check_authority()
        return SourceResult(reader(native.cursor, check_authority))
