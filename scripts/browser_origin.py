"""Explicit public browser origin for the existing loopback product launchers."""

import argparse
from urllib.parse import urlsplit


def https_origin(value: str) -> str:
    """Accept an HTTPS origin, never credentials or a URL into the application."""
    message = "Use an HTTPS origin such as https://alpen.fyralis.xyz, without credentials or a path"
    try:
        parsed = urlsplit(value)
        port = parsed.port
        if (
            parsed.scheme != "https"
            or not parsed.hostname
            or parsed.username is not None
            or parsed.password is not None
            or parsed.path not in {"", "/"}
            or parsed.query
            or parsed.fragment
            or any(character.isspace() for character in value)
            or parsed.netloc.endswith(":")
        ):
            raise ValueError(message)
        host = parsed.hostname.encode("idna").decode("ascii")
    except ValueError as error:
        raise argparse.ArgumentTypeError(message) from error
    if ":" in host:
        host = f"[{host}]"
    return f"https://{host}" + (f":{port}" if port not in {None, 443} else "")
