from urllib.parse import urlsplit

import fyralis.connectors.discord as discord
import fyralis.connectors.signal as signal
from fyralis.connectors.aws import AWS_READ_TOOLS
from fyralis.connectors.figma import FIGMA_MCP_ENDPOINT, FIGMA_READ_TOOLS
from fyralis.connectors.miro import MIRO_ENDPOINT, MIRO_READ_TOOLS
from fyralis.connectors.runtime import ingestion_topic_v1


def test_source_names_keep_distinct_raw_custody_topics() -> None:
    sources = ("aws", "figma", "miro", "discord", "signal")
    assert {source: ingestion_topic_v1("raw", source) for source in sources} == {
        "aws": "fyralis.v1.raw.aws",
        "figma": "fyralis.v1.raw.figma",
        "miro": "fyralis.v1.raw.miro",
        "discord": "fyralis.v1.raw.discord",
        "signal": "fyralis.v1.raw.signal",
    }
    assert ingestion_topic_v1("raw", "signal") == signal.SIGNAL_RAW_STREAM_V1


def test_mcp_and_native_trust_classes_stay_separate() -> None:
    provider_mcp_endpoints = (
        "https://aws-mcp.us-east-1.api.aws/mcp",
        FIGMA_MCP_ENDPOINT,
        MIRO_ENDPOINT,
    )
    assert all(urlsplit(endpoint).scheme == "https" for endpoint in provider_mcp_endpoints)
    assert discord.DISCORD_API_BASE == "https://discord.com/api/v10"
    assert discord.DISCORD_API_BASE not in provider_mcp_endpoints


def test_only_provider_mcp_sources_keep_profiles() -> None:
    profiles = (AWS_READ_TOOLS, FIGMA_READ_TOOLS, MIRO_READ_TOOLS)
    assert all(profile for profile in profiles)
    assert len({tool for profile in profiles for tool in profile}) == sum(map(len, profiles))
    assert not any(name.startswith("DiscordMcp") for name in discord.__all__)
    assert not any(name.startswith("SignalMcp") for name in signal.__all__)
    assert discord.DISCORD_NATIVE_INTENTS
