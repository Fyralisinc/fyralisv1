"""Authorized, bounded original attachment bytes, never local or arbitrary-host files.

SAP Service Layer guide section 3.17.3 documents Attachments2(id)/$value
and the filename selector. Metadata alone is not original content.
"""

from __future__ import annotations

import hashlib
import ssl
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any, cast
from urllib.parse import urlencode

from .service_layer import _authenticated_read
from .types import SapB1BoundsV1, SapB1ConfigV1, SapB1CredentialsV1, SapB1Failure

_DEFAULT_BOUNDS = SapB1BoundsV1()


@dataclass(frozen=True)
class SapB1AttachmentContent:
    content: bytes = field(repr=False)
    content_digest: str
    attachment_entry: int
    filename: str
    physical_contacts: int = 0
    login_contacts: int = 0
    read_contacts: int = 0
    logout_contacts: int = 0
    session_cleanup_required: bool = False


def attachment_content_url(
    config: SapB1ConfigV1, metadata: Mapping[str, Any], filename: str
) -> str:
    entry = metadata.get("AbsoluteEntry")
    lines = metadata.get("Attachments2_Lines")
    if (
        config.resource != "Attachments2"
        or type(entry) is not int
        or entry < 0
        or not isinstance(lines, list)
        or not 1 <= len(lines) <= 64
        or not isinstance(filename, str)
        or not 1 <= len(filename) <= 255
        or any(c in filename for c in ("/", "\\", "%", "'", "?", "#", ":"))
        or filename in (".", "..")
        or any(ord(c) < 32 or ord(c) == 127 for c in filename)
    ):
        raise SapB1Failure("invalid_attachment_reference")
    matches = [
        line
        for line in lines
        if isinstance(line, dict)
        and isinstance(line.get("FileName"), str)
        and isinstance(line.get("FileExtension"), str)
        and line["FileName"] + ("." + line["FileExtension"] if line["FileExtension"] else "")
        == filename
    ]
    if len(matches) != 1:
        raise SapB1Failure("invalid_attachment_reference")
    return (
        config.service_root
        + f"/Attachments2({entry})/$value?"
        + urlencode({"filename": "'" + filename + "'"})
    )


def read_attachment_content(
    config: SapB1ConfigV1,
    metadata: Mapping[str, Any],
    filename: str,
    resolve_credential: Callable[[str], SapB1CredentialsV1],
    ssl_context: ssl.SSLContext,
    bounds: SapB1BoundsV1 = _DEFAULT_BOUNDS,
    *,
    check_authority: Callable[[], None],
) -> SapB1AttachmentContent:
    """Fetch one exact approved metadata line, under fresh caller-owned authority.

    The mandatory callback must bind current installation/company/resource and the
    exact metadata/filename being read; call sites must not use a no-op callback.
    One login, one binary GET and one logout consume the same three-contact bound
    as a page. SourcePath/TargetPath/URLs in SAP metadata are never followed.
    """
    url = attachment_content_url(config, metadata, filename)
    return cast(
        SapB1AttachmentContent,
        _authenticated_read(
            config,
            "",
            resolve_credential,
            ssl_context,
            bounds,
            check_authority=check_authority,
            url=url,
            binary=True,
            decode=lambda raw: SapB1AttachmentContent(
                raw, hashlib.sha256(raw).hexdigest(), metadata["AbsoluteEntry"], filename
            ),
        ),
    )
