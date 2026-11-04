"""Configuration feedback for the exact origin browsers use through HTTPS."""

import argparse

import pytest

from scripts.browser_origin import https_origin


@pytest.mark.parametrize("value,expected", [
    ("https://alpen.fyralis.xyz", "https://alpen.fyralis.xyz"),
    ("https://Alpen.Fyralis.xyz:443/", "https://alpen.fyralis.xyz"),
    ("https://alpen.fyralis.xyz:8443/", "https://alpen.fyralis.xyz:8443"),
])
def test_https_origin_matches_the_browser_serialization(value, expected):
    assert https_origin(value) == expected


@pytest.mark.parametrize("value", [
    "http://alpen.fyralis.xyz", "alpen.fyralis.xyz", "https://",
    "https://user:password@alpen.fyralis.xyz", "https://alpen.fyralis.xyz/api",
    "https://alpen.fyralis.xyz?token=secret", "https://alpen.fyralis.xyz#secret",
    "https://alpen.fyralis.xyz:wrong", "https://alpen.fyralis.xyz:",
    "https://alpen.fyralis.xyz\n",
])
def test_https_origin_rejects_mistaken_urls_with_actionable_correction(value):
    with pytest.raises(argparse.ArgumentTypeError, match="Use an HTTPS origin"):
        https_origin(value)
    assert https_origin("https://alpen.fyralis.xyz") == "https://alpen.fyralis.xyz"
