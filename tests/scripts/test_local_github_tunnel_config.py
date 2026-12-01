import pytest

from scripts.qualify_local_github_public_ingress import validate_public_origin
from scripts.render_local_github_tunnel_config import tunnel_config


@pytest.mark.parametrize(
    "hostname",
    [
        "https://connect.example.com",
        "*.example.com",
        "connect.example.com/path",
        "Connect.example.com",
        "foo.trycloudflare.com",
        "localhost",
        "bad..example.com",
    ],
)
def test_rejects_urls_wildcards_and_ephemeral_destinations(hostname: str) -> None:
    with pytest.raises(ValueError, match="owned DNS hostname"):
        tunnel_config(hostname)


@pytest.mark.parametrize(
    "origin",
    [
        "http://connect.example.com",
        "https://u:p@example.com",
        "https://connect.example.com/path",
        "https://connect.example.com:443",
        "https://connect.example.com?x=y",
        "https://127.0.0.1",
        "https://bad..example.com",
    ],
)
def test_provider_cutover_rejects_ambiguous_origins(origin: str) -> None:
    with pytest.raises(ValueError, match="exact public HTTPS origin"):
        validate_public_origin(origin)


@pytest.mark.parametrize(
    "origin", ["https://connect.example.com", "https://richard-lib-nursing-rack.trycloudflare.com"]
)
def test_named_origin_and_current_bridge_can_complete_preflight(origin: str) -> None:
    validate_public_origin(origin)
