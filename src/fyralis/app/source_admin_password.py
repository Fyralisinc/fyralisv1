"""Single-operator credential for deployments without an identity provider.

Only the salted verifier is deployed. No plaintext credential is persisted or logged.
"""

from __future__ import annotations

import hashlib
import re
import secrets

from pydantic import SecretStr

_PATTERN = re.compile(r"pbkdf2_sha256\$600000\$([a-f0-9]{32})\$([a-f0-9]{64})")


def create_source_admin_password_hash(password: SecretStr) -> SecretStr:
    value = password.get_secret_value()
    if not 16 <= len(value) <= 1024:
        raise ValueError("operator password must contain 16 to 1024 characters")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", value.encode(), salt, 600_000).hex()
    return SecretStr(f"pbkdf2_sha256$600000${salt.hex()}${digest}")


class SourceAdminPasswordVerifier:
    def __init__(self, encoded: SecretStr) -> None:
        match = _PATTERN.fullmatch(encoded.get_secret_value())
        if match is None:
            raise ValueError("invalid operator password hash")
        self._salt = bytes.fromhex(match[1])
        self._digest = bytes.fromhex(match[2])

    def verify(self, supplied: str) -> bool:
        if not 16 <= len(supplied) <= 1024:
            return False
        actual = hashlib.pbkdf2_hmac("sha256", supplied.encode(), self._salt, 600_000)
        return secrets.compare_digest(actual, self._digest)
