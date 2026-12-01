"""Cold managed composition must recognize its durable selected hydration jobs."""

import pytest

from fyralis.app.discord_gateway_hydration_runtime import DiscordHydrationTargetV1
from fyralis.connectors.runtime import AcquisitionLaneV1, AcquisitionResourceV1
from tests.app.test_discord_gateway_confirmation_race_postgres import provider
from tests.app.test_discord_gateway_hydration_postgres import gateway
from tests.app.test_discord_gateway_ingestion_postgres import native
from tests.app.test_discord_gateway_runtime_postgres import dispatch
from tests.app.test_source_onboarding_discord_runtime import ENGINEERING, GUILD
from tests.connectors.test_chat_native_transport import NOW


@pytest.mark.postgres
def test_cold_managed_provider_accepts_original_selected_hydration_resource(tmp_path):
    with native(tmp_path) as n:
        worker = gateway(n)
        dispatch(
            worker,
            {
                "op": 0,
                "t": "MESSAGE_UPDATE",
                "s": 2,
                "d": {"id": "300000000000000001", "guild_id": GUILD, "channel_id": ENGINEERING},
            },
            0.2,
        )
        jobs = [
            resource
            for resource in n.state.registered_resources(n.installation)
            if resource.resource_id.startswith("discord-hydrate:")
        ]
        assert len(jobs) == 1
        assert DiscordHydrationTargetV1.from_resource(jobs[0].resource_id).channel_id == ENGINEERING
        # A new process reconstructs REST/backfill before discovery or Resume.
        cold = provider(n, n.confirm)
        before_requests = len(n.requests)
        before_raw = len(n.raw_broker.messages)
        try:
            assert len(cold.rest()) == 1
            assert len(n.requests) == before_requests
            assert len(n.raw_broker.messages) == before_raw
            assert cold.loop is None
        finally:
            cold.close()


@pytest.mark.postgres
@pytest.mark.parametrize(
    "resource_id",
    [
        ENGINEERING,
        "discord-hydrate:invalid",
        "discord-hydrate:200000000000000099:300000000000000001:" + "a" * 32,
    ],
)
def test_cold_managed_provider_rejects_legacy_malformed_or_unselected_live_resource(
    tmp_path, resource_id
):
    with native(tmp_path) as n:
        n.state.register_resource(
            AcquisitionResourceV1(
                tenant_id=n.installation.tenant_id,
                source_instance_id=n.installation.source_instance_id,
                connector_installation_id=n.installation.connector_installation_id,
                installation_generation=n.installation.installation_generation,
                resource_id=resource_id,
                lane=AcquisitionLaneV1.LIVE,
            ),
            now=NOW,
        )
        cold = provider(n, n.confirm)
        before = len(n.requests)
        try:
            with pytest.raises(PermissionError):
                cold.rest()
            assert len(n.requests) == before
            assert cold.loop is None
        finally:
            cold.close()
