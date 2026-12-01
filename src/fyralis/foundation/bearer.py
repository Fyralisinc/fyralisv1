"""Shared lexical parser; host/session authority remains with the caller."""

import re

_BEARER = re.compile(r"Bearer +([A-Za-z0-9._~+/-]+=*)", re.ASCII | re.IGNORECASE)


def parse_bearer_authorization(value: str) -> str | None:
    match = _BEARER.fullmatch(value)
    return match[1] if match is not None else None
