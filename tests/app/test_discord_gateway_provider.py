"""A provider remains inert while native reviewed activation is unavailable."""

from datetime import timedelta
from types import SimpleNamespace

from fyralis.app.source_activation_discord_gateway import DiscordManagedGatewayBindingProviderV1
from fyralis.connectors.http import SourceHttpLimitsV1
from fyralis.connectors.runtime import InMemoryRawBroker, InMemoryRawObjectStore
from tests.connectors.test_chat_native_transport import NOW


def test_managed_provider_has_no_sdk_or_resource_work_without_current_reviewed_scope():
    def forbidden(*args, **kwargs):
        raise AssertionError("Unreviewed source cannot perform SDK or resource work")

    objects = InMemoryRawObjectStore()
    provider = DiscordManagedGatewayBindingProviderV1(
        state=SimpleNamespace(),
        connect=forbidden,
        load_current=lambda: None,
        load_lifecycle=forbidden,
        resolve_token=forbidden,
        confirm_projection=forbidden,
        new_client=forbidden,
        credential_reference="secret://fixture/discord",
        objects=objects,
        reader=objects,
        broker=InMemoryRawBroker(),
        backfill_start=NOW - timedelta(days=1),
        backfill_end=NOW,
        owner_id="inert-managed-discord",
        limits=SourceHttpLimitsV1(),
        now=lambda: NOW,
        dial=forbidden,
    )
    assert not provider() and provider.loop is None
    provider.close()
    assert objects.write_count == 0
