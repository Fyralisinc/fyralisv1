from __future__ import annotations

import base64
import binascii
import hashlib
import json
import re
import unicodedata
from email.message import Message
from html.parser import HTMLParser
from typing import Literal, cast

from .errors import GmailNormalizationError
from .types import (
    GmailAttachmentDescriptorV1,
    GmailAttachmentPayloadV1,
    GmailBodyBlockV1,
    GmailBodyRoleV1,
    GmailHeaderV1,
    GmailMessageDossierV1,
    GmailNormalizationLimitsV1,
)

_BUNDLE_FIELDS = frozenset(
    {
        "attachments",
        "history_id",
        "installation_generation",
        "mailbox_address",
        "message_id",
        "message_response_base64",
        "message_response_sha256",
        "schema_version",
        "thread_id",
    }
)
_MESSAGE_FIELDS = frozenset(
    {
        "historyId",
        "id",
        "internalDate",
        "labelIds",
        "payload",
        "sizeEstimate",
        "snippet",
        "threadId",
    }
)
_PART_REQUIRED = frozenset({"body", "filename", "headers", "mimeType", "partId"})
_ATTACHMENT_FIELDS = frozenset(
    {
        "attachment_id",
        "filename",
        "mime_type",
        "part_id",
        "provider_response_base64",
        "provider_response_sha256",
    }
)
_BLOCK_TAGS = frozenset(
    {
        "address",
        "article",
        "aside",
        "blockquote",
        "br",
        "div",
        "footer",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "header",
        "hr",
        "li",
        "main",
        "p",
        "pre",
        "section",
        "table",
        "td",
        "th",
        "tr",
    }
)
type _TextMime = Literal["text/plain", "text/html"]


def replay_gmail_attachment_payloads_v1(
    raw_bundle: bytes,
    dossier: GmailMessageDossierV1,
    *,
    limits: GmailNormalizationLimitsV1 | None = None,
) -> tuple[GmailAttachmentPayloadV1, ...]:
    """Recover exact child bytes only after replaying the complete sealed message bundle."""

    selected = limits or GmailNormalizationLimitsV1()
    trusted = GmailMessageDossierV1.model_validate(dossier.model_dump(mode="python"), strict=True)
    replay = normalize_gmail_message_bundle_v1(raw_bundle, limits=selected)
    if replay != trusted:
        raise GmailNormalizationError("Gmail attachment dossier does not match sealed custody")
    bundle = _exact(
        _closed_json(raw_bundle, label="raw bundle"), required=_BUNDLE_FIELDS, label="raw bundle"
    )
    descriptors = {item.attachment_id: item for item in trusted.attachments}
    result: list[GmailAttachmentPayloadV1] = []
    attachment_items = bundle["attachments"]
    if type(attachment_items) is not list:
        raise GmailNormalizationError("invalid attachment inventory")
    for item in attachment_items:
        exact = _exact(item, required=_ATTACHMENT_FIELDS, label="attachment inventory")
        attachment_id = _text(exact["attachment_id"], label="attachment identity")
        descriptor = descriptors.get(attachment_id)
        if descriptor is None:
            raise GmailNormalizationError("attachment inventory does not match dossier")
        provider_raw = _decode_base64(
            exact["provider_response_base64"],
            label="attachment response",
            maximum=selected.max_attachment_bytes * 2,
        )
        provider = _exact(
            _closed_json(provider_raw, label="attachment response"),
            required=frozenset({"data", "size"}),
            label="attachment response",
        )
        content = _decode_base64(
            provider["data"], label="attachment data", maximum=selected.max_attachment_bytes
        )
        result.append(GmailAttachmentPayloadV1(descriptor=descriptor, content=content))
    if tuple(item.descriptor.attachment_id for item in result) != tuple(
        item.attachment_id for item in trusted.attachments
    ):
        raise GmailNormalizationError("attachment inventory order does not match dossier")
    return tuple(result)


def _canonical_bytes(value: object) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def _digest(value: object) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def _closed_json(raw: bytes, *, label: str) -> dict[str, object]:
    def reject_duplicates(pairs: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate field")
            result[key] = value
        return result

    try:
        value = json.loads(raw, object_pairs_hook=reject_duplicates)
    except (UnicodeDecodeError, json.JSONDecodeError, ValueError) as error:
        raise GmailNormalizationError(f"invalid {label} JSON") from error
    if type(value) is not dict:
        raise GmailNormalizationError(f"invalid {label} object")
    return value


def _exact(
    value: object,
    *,
    required: frozenset[str],
    label: str,
    optional: frozenset[str] = frozenset(),
) -> dict[str, object]:
    if (
        type(value) is not dict
        or not required <= value.keys()
        or not value.keys() <= required | optional
    ):
        raise GmailNormalizationError(f"invalid {label} fields")
    return cast(dict[str, object], value)


def _text(value: object, *, label: str, blank: bool = False, maximum: int = 1_000_000) -> str:
    if type(value) is not str or len(value) > maximum or (not blank and not value):
        raise GmailNormalizationError(f"invalid {label}")
    return unicodedata.normalize("NFC", value)


def _integer(value: object, *, label: str) -> int:
    if type(value) is not int or value < 0:
        raise GmailNormalizationError(f"invalid {label}")
    return value


def _decimal(value: object, *, label: str) -> str:
    result = _text(value, label=label)
    if not result.isascii() or not result.isdigit():
        raise GmailNormalizationError(f"invalid {label}")
    return result


def _decode_base64(value: object, *, label: str, maximum: int) -> bytes:
    encoded = _text(value, label=label, maximum=maximum * 2 + 16)
    try:
        decoded = base64.urlsafe_b64decode(encoded + "=" * (-len(encoded) % 4))
    except (ValueError, binascii.Error) as error:
        raise GmailNormalizationError(f"invalid {label}") from error
    if len(decoded) > maximum:
        raise GmailNormalizationError(f"{label} byte bound exceeded")
    return decoded


class _SafeHtmlText(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._ignored_depth = 0
        self._pieces: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        tag = tag.casefold()
        if tag in {"script", "style", "template", "svg", "math"}:
            self._ignored_depth += 1
        elif self._ignored_depth == 0 and tag in _BLOCK_TAGS:
            self._pieces.append("\n")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.casefold()
        if tag in {"script", "style", "template", "svg", "math"} and self._ignored_depth:
            self._ignored_depth -= 1
        elif self._ignored_depth == 0 and tag in _BLOCK_TAGS:
            self._pieces.append("\n")

    def handle_data(self, data: str) -> None:
        if self._ignored_depth == 0:
            self._pieces.append(data)

    def text(self) -> str:
        lines: list[str] = []
        for raw_line in "".join(self._pieces).splitlines():
            line = re.sub(r"[\t\f\v ]+", " ", raw_line).strip()
            if line:
                lines.append(line)
        return "\n".join(lines)


def _headers(value: object, limits: GmailNormalizationLimitsV1) -> tuple[GmailHeaderV1, ...]:
    if type(value) is not list or len(value) > limits.max_headers:
        raise GmailNormalizationError("invalid message headers")
    result: list[GmailHeaderV1] = []
    for ordinal, raw in enumerate(value):
        item = _exact(raw, required=frozenset({"name", "value"}), label="message header")
        result.append(
            GmailHeaderV1(
                ordinal=ordinal,
                name=_text(item["name"], label="header name", maximum=1_000),
                value=_text(item["value"], label="header value", blank=True),
            )
        )
    return tuple(result)


def _charset(headers: tuple[GmailHeaderV1, ...]) -> str:
    content_type = next(
        (item.value for item in headers if item.name.casefold() == "content-type"), None
    )
    if content_type is None:
        return "utf-8"
    message = Message()
    message["content-type"] = content_type
    return message.get_content_charset() or "utf-8"


def _body_blocks(
    text: str,
    *,
    part_id: str,
    mime_type: _TextMime,
    starting_ordinal: int,
) -> tuple[GmailBodyBlockV1, ...]:
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    while lines and not lines[0].strip():
        lines.pop(0)
    while lines and not lines[-1].strip():
        lines.pop()
    if not lines:
        return ()
    groups: list[tuple[GmailBodyRoleV1, int, int, list[str]]] = []
    quoted = False
    signature = False
    current_role: GmailBodyRoleV1 | None = None
    current_start = 1
    current_lines: list[str] = []

    def flush(last_line: int) -> None:
        nonlocal current_lines
        while current_lines and not current_lines[-1].strip():
            current_lines.pop()
        if current_role is not None and current_lines:
            content = "\n".join(current_lines)
            groups.append((current_role, current_start, last_line, [content]))
        current_lines = []

    for index, raw_line in enumerate(lines, start=1):
        stripped = raw_line.strip()
        if stripped in {"--", "-- "}:
            signature = True
            quoted = False
            role = GmailBodyRoleV1.SIGNATURE
            line = "-- "
        elif signature:
            role = GmailBodyRoleV1.SIGNATURE
            line = raw_line.rstrip()
        elif re.match(r"^On .+ wrote:$", stripped, flags=re.IGNORECASE):
            quoted = True
            role = GmailBodyRoleV1.QUOTED
            line = stripped
        elif quoted or stripped.startswith(">"):
            role = GmailBodyRoleV1.QUOTED
            line = raw_line.lstrip().rstrip()
        else:
            role = GmailBodyRoleV1.AUTHORED
            line = raw_line.rstrip()
        if role != current_role:
            flush(index - 1)
            current_role = role
            current_start = index
        current_lines.append(line)
    flush(len(lines))
    return tuple(
        GmailBodyBlockV1(
            ordinal=starting_ordinal + offset,
            part_id=part_id,
            mime_type=mime_type,
            role=role,
            first_line=first,
            last_line=last,
            content=content[0],
        )
        for offset, (role, first, last, content) in enumerate(groups)
    )


def _selected_text_parts(
    root: object,
    limits: GmailNormalizationLimitsV1,
) -> tuple[tuple[str, _TextMime, tuple[GmailHeaderV1, ...], bytes], ...]:
    seen = 0
    total_bytes = 0

    def walk(
        raw: object, depth: int
    ) -> list[tuple[str, _TextMime, tuple[GmailHeaderV1, ...], bytes]]:
        nonlocal seen, total_bytes
        if depth > limits.max_mime_depth:
            raise GmailNormalizationError("MIME depth bound exceeded")
        item = _exact(
            raw,
            required=_PART_REQUIRED,
            optional=frozenset({"parts"}),
            label="message part",
        )
        seen += 1
        if seen > limits.max_mime_parts:
            raise GmailNormalizationError("MIME part bound exceeded")
        part_id = _text(item["partId"], label="part ID", blank=True, maximum=2_048)
        mime_type = _text(item["mimeType"], label="MIME type", maximum=1_000).casefold()
        _text(item["filename"], label="part filename", blank=True, maximum=4_096)
        headers = _headers(item["headers"], limits)
        body = _exact(
            item["body"],
            required=frozenset({"size"}),
            optional=frozenset({"attachmentId", "data"}),
            label="message part body",
        )
        size = _integer(body["size"], label="message part size")
        children = item.get("parts", [])
        if type(children) is not list:
            raise GmailNormalizationError("invalid message child parts")
        child_results = [walk(child, depth + 1) for child in children]
        if mime_type == "multipart/alternative":
            flattened = [entry for result in child_results for entry in result]
            plain = [entry for entry in flattened if entry[1] == "text/plain"]
            return plain or [entry for entry in flattened if entry[1] == "text/html"]
        if mime_type.startswith("multipart/"):
            return [entry for result in child_results for entry in result]
        if "attachmentId" in body or mime_type not in {"text/plain", "text/html"}:
            return []
        data = body.get("data")
        if data is None:
            if size:
                raise GmailNormalizationError("message body bytes are missing")
            return []
        decoded = _decode_base64(data, label="message body data", maximum=limits.max_body_bytes)
        if len(decoded) != size:
            raise GmailNormalizationError("message body size does not match data")
        total_bytes += len(decoded)
        if total_bytes > limits.max_body_bytes:
            raise GmailNormalizationError("message body byte bound exceeded")
        return [(part_id, cast(_TextMime, mime_type), headers, decoded)]

    return tuple(walk(root, 1))


def normalize_gmail_message_bundle_v1(
    raw_bundle: bytes,
    *,
    limits: GmailNormalizationLimitsV1 | None = None,
) -> GmailMessageDossierV1:
    limits = limits or GmailNormalizationLimitsV1()
    if len(raw_bundle) > limits.max_raw_bundle_bytes:
        raise GmailNormalizationError("raw bundle byte bound exceeded")
    bundle = _exact(
        _closed_json(raw_bundle, label="raw bundle"),
        required=_BUNDLE_FIELDS,
        label="raw bundle",
    )
    if bundle["schema_version"] != "gmail-raw-message-bundle-v1":
        raise GmailNormalizationError("invalid raw bundle schema version")
    generation = _integer(bundle["installation_generation"], label="installation generation")
    if generation == 0:
        raise GmailNormalizationError("invalid installation generation")
    mailbox = _text(bundle["mailbox_address"], label="mailbox address", maximum=320)
    message_id = _text(bundle["message_id"], label="message identity", maximum=2_048)
    thread_id = _text(bundle["thread_id"], label="thread identity", maximum=2_048)
    history_id = _decimal(bundle["history_id"], label="history identity")
    message_raw = _decode_base64(
        bundle["message_response_base64"],
        label="message response",
        maximum=limits.max_message_response_bytes,
    )
    message_digest = _text(bundle["message_response_sha256"], label="message response digest")
    if hashlib.sha256(message_raw).hexdigest() != message_digest:
        raise GmailNormalizationError("message response digest does not match bytes")
    message = _exact(
        _closed_json(message_raw, label="message response"),
        required=_MESSAGE_FIELDS,
        label="message response",
    )
    if _text(message["id"], label="message identity") != message_id:
        raise GmailNormalizationError("message identity does not match raw bundle")
    if _text(message["threadId"], label="thread identity") != thread_id:
        raise GmailNormalizationError("thread identity does not match raw bundle")
    if _decimal(message["historyId"], label="history identity") != history_id:
        raise GmailNormalizationError("history identity does not match raw bundle")
    labels = message["labelIds"]
    if type(labels) is not list or any(type(item) is not str or not item for item in labels):
        raise GmailNormalizationError("invalid message labels")
    label_ids = tuple(sorted(set(cast(list[str], labels))))
    if len(label_ids) != len(labels):
        raise GmailNormalizationError("duplicate message label")
    payload = _exact(
        message["payload"],
        required=_PART_REQUIRED,
        optional=frozenset({"parts"}),
        label="message payload",
    )
    headers = _headers(payload["headers"], limits)
    body_blocks: list[GmailBodyBlockV1] = []
    for part_id, mime_type, part_headers, body_bytes in _selected_text_parts(payload, limits):
        try:
            decoded = body_bytes.decode(_charset(part_headers), errors="strict")
        except (LookupError, UnicodeDecodeError) as error:
            raise GmailNormalizationError("message body charset decoding failed") from error
        if mime_type == "text/html":
            parser = _SafeHtmlText()
            try:
                parser.feed(decoded)
                parser.close()
            except ValueError as error:
                raise GmailNormalizationError("invalid HTML body") from error
            decoded = parser.text()
        blocks = _body_blocks(
            unicodedata.normalize("NFC", decoded),
            part_id=part_id,
            mime_type=mime_type,
            starting_ordinal=len(body_blocks),
        )
        body_blocks.extend(blocks)
        if len(body_blocks) > limits.max_body_blocks:
            raise GmailNormalizationError("body block bound exceeded")

    raw_attachments = bundle["attachments"]
    if type(raw_attachments) is not list or len(raw_attachments) > limits.max_attachments:
        raise GmailNormalizationError("invalid attachment inventory")
    referenced: dict[str, tuple[str, str, str, int]] = {}
    pending = [payload]
    while pending:
        part = _exact(
            pending.pop(),
            required=_PART_REQUIRED,
            optional=frozenset({"parts"}),
            label="message part",
        )
        part_body = _exact(
            part["body"],
            required=frozenset({"size"}),
            optional=frozenset({"attachmentId", "data"}),
            label="message part body",
        )
        if "attachmentId" in part_body:
            attachment_id = _text(part_body["attachmentId"], label="attachment identity")
            if attachment_id in referenced:
                raise GmailNormalizationError("duplicate attachment inventory")
            referenced[attachment_id] = (
                _text(part["partId"], label="part ID"),
                _text(part["filename"], label="attachment filename", blank=True, maximum=4_096),
                _text(part["mimeType"], label="attachment MIME type"),
                _integer(part_body["size"], label="attachment size"),
            )
        children = part.get("parts", [])
        if type(children) is not list:
            raise GmailNormalizationError("invalid message child parts")
        pending.extend(reversed(children))
    attachments: list[GmailAttachmentDescriptorV1] = []
    seen_attachment_ids: set[str] = set()
    for ordinal, raw in enumerate(raw_attachments):
        item = _exact(raw, required=_ATTACHMENT_FIELDS, label="attachment inventory")
        attachment_id = _text(item["attachment_id"], label="attachment identity")
        part_id = _text(item["part_id"], label="part ID")
        filename = _text(item["filename"], label="attachment filename", blank=True, maximum=4_096)
        attachment_mime_type = _text(item["mime_type"], label="attachment MIME type")
        reference = referenced.get(attachment_id)
        if (
            attachment_id in seen_attachment_ids
            or reference is None
            or reference[:3] != (part_id, filename, attachment_mime_type)
        ):
            raise GmailNormalizationError("attachment inventory does not match message")
        seen_attachment_ids.add(attachment_id)
        provider_raw = _decode_base64(
            item["provider_response_base64"],
            label="attachment response",
            maximum=limits.max_attachment_bytes * 2,
        )
        provider_digest = _text(
            item["provider_response_sha256"], label="attachment response digest"
        )
        if hashlib.sha256(provider_raw).hexdigest() != provider_digest:
            raise GmailNormalizationError("attachment response digest does not match bytes")
        provider = _exact(
            _closed_json(provider_raw, label="attachment response"),
            required=frozenset({"data", "size"}),
            label="attachment response",
        )
        attachment_bytes = _decode_base64(
            provider["data"], label="attachment data", maximum=limits.max_attachment_bytes
        )
        if len(attachment_bytes) != _integer(provider["size"], label="attachment size"):
            raise GmailNormalizationError("attachment size does not match data")
        assert reference is not None
        if len(attachment_bytes) != reference[3]:
            raise GmailNormalizationError("attachment size does not match message part")
        attachments.append(
            GmailAttachmentDescriptorV1(
                ordinal=ordinal,
                part_id=part_id,
                attachment_id=attachment_id,
                filename=filename,
                mime_type=attachment_mime_type,
                decoded_size=len(attachment_bytes),
                decoded_content_sha256=hashlib.sha256(attachment_bytes).hexdigest(),
                provider_response_sha256=provider_digest,
            )
        )
    if seen_attachment_ids != referenced.keys():
        raise GmailNormalizationError("attachment inventory does not match message")

    internal_date_milliseconds = int(_decimal(message["internalDate"], label="internal date"))
    content_revision = {
        "attachments": [
            {
                "attachment_id": item.attachment_id,
                "decoded_content_sha256": item.decoded_content_sha256,
                "decoded_size": item.decoded_size,
                "filename": item.filename,
                "mime_type": item.mime_type,
                "ordinal": item.ordinal,
                "part_id": item.part_id,
            }
            for item in attachments
        ],
        "body_blocks": [item.model_dump(mode="json") for item in body_blocks],
        "headers": [item.model_dump(mode="json") for item in headers],
        "installation_generation": generation,
        "internal_date_milliseconds": internal_date_milliseconds,
        "mailbox_address": mailbox,
        "message_id": message_id,
        "thread_id": thread_id,
    }
    mailbox_state_revision = {
        "history_id": history_id,
        "installation_generation": generation,
        "label_ids": label_ids,
        "mailbox_address": mailbox,
        "message_id": message_id,
    }
    content_revision_sha256 = _digest(content_revision)
    mailbox_state_revision_sha256 = _digest(mailbox_state_revision)
    return GmailMessageDossierV1(
        installation_generation=generation,
        mailbox_address=mailbox,
        message_id=message_id,
        thread_id=thread_id,
        history_id=history_id,
        internal_date_milliseconds=internal_date_milliseconds,
        message_size_estimate=_integer(message["sizeEstimate"], label="message size estimate"),
        provider_snippet=_text(
            message["snippet"], label="message snippet", blank=True, maximum=100_000
        ),
        label_ids=label_ids,
        headers=headers,
        body_blocks=tuple(body_blocks),
        attachments=tuple(attachments),
        message_response_sha256=message_digest,
        content_revision_sha256=content_revision_sha256,
        mailbox_state_revision_sha256=mailbox_state_revision_sha256,
        semantic_revision_sha256=_digest(
            {
                "content_revision_sha256": content_revision_sha256,
                "mailbox_state_revision_sha256": mailbox_state_revision_sha256,
            }
        ),
        raw_bundle_sha256=hashlib.sha256(raw_bundle).hexdigest(),
    )
