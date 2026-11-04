from urllib.parse import urlsplit

from fyralis.connectors.aws import AWS_CALL_TOOL
from fyralis.connectors.discord import DISCORD_READ_TOOLS, DISCORD_SHIM_ENDPOINT
from fyralis.connectors.figma import FIGMA_MCP_ENDPOINT, FIGMA_READ_TOOLS
from fyralis.connectors.miro import MIRO_ENDPOINT, MIRO_READ_TOOLS
from fyralis.connectors.runtime import ingestion_topic_v1
from fyralis.connectors.signal import SIGNAL_MCP_AVAILABILITY_V1


def test_source_names_keep_distinct_raw_custody_topics() -> None:
    assert {
        source: ingestion_topic_v1("raw", source) for source in ("aws", "figma", "miro", "discord")
    } == {
        "aws": "fyralis.v1.raw.aws",
        "figma": "fyralis.v1.raw.figma",
        "miro": "fyralis.v1.raw.miro",
        "discord": "fyralis.v1.raw.discord",
    }


def test_provider_operated_and_loopback_trust_classes_stay_separate() -> None:
    provider_endpoints = (
        "https://aws-mcp.us-east-1.api.aws/mcp",
        FIGMA_MCP_ENDPOINT,
        MIRO_ENDPOINT,
    )
    assert all(urlsplit(endpoint).scheme == "https" for endpoint in provider_endpoints)
    assert urlsplit(DISCORD_SHIM_ENDPOINT).scheme == "http"
    assert urlsplit(DISCORD_SHIM_ENDPOINT).hostname == "127.0.0.1"
    assert DISCORD_SHIM_ENDPOINT not in provider_endpoints


def test_positive_profiles_are_source_specific_and_signal_has_no_profile() -> None:
    profiles = {
        "aws": (AWS_CALL_TOOL,),
        "figma": FIGMA_READ_TOOLS,
        "miro": MIRO_READ_TOOLS,
        "discord": DISCORD_READ_TOOLS,
    }
    assert all(profile for profile in profiles.values())
    assert len({tool for profile in profiles.values() for tool in profile}) == sum(
        len(profile) for profile in profiles.values()
    )
    assert SIGNAL_MCP_AVAILABILITY_V1.accepted_endpoints == ()
    assert SIGNAL_MCP_AVAILABILITY_V1.accepted_tool_names == ()
    assert SIGNAL_MCP_AVAILABILITY_V1.normalization_authorized is False
    assert SIGNAL_MCP_AVAILABILITY_V1.evidence_authorized is False
