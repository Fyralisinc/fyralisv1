from __future__ import annotations

import base64
import binascii
import hashlib
import time
from collections.abc import Callable, Mapping
from urllib.parse import quote

from pydantic import ValidationError

from fyralis.connectors.http import (
    SourceAccessOrExistenceUnknown,
    SourceAuthenticationError,
    SourceHttpClient,
    SourceHttpError,
    SourceHttpUnavailable,
    SourceJsonResponseV1,
    SourceMalformedResponse,
    SourceRuntimeCredentialV1,
)
from fyralis.foundation import PrincipalId

from .errors import (
    GmailAcquisitionError,
    GmailAcquisitionUnavailable,
    GmailHistoryExpired,
    GmailMalformedResponse,
)
from .types import (
    GmailAttachmentHydrationV1,
    GmailHistoryPageV1,
    GmailHistoryRecordV1,
    GmailInstallationConfigV1,
    GmailLabelChangeV1,
    GmailMailboxV1,
    GmailMessageHydrationV1,
    GmailMessagePageV1,
    GmailMessageReferenceV1,
    GmailProfileV1,
)

_MESSAGE_FIELDS = "messages(id,threadId),nextPageToken,resultSizeEstimate"
_HISTORY_FIELDS = (
    "history(id,messagesAdded(message(id,threadId)),"
    "messagesDeleted(message(id,threadId)),"
    "labelsAdded(message(id,threadId),labelIds),"
    "labelsRemoved(message(id,threadId),labelIds)),nextPageToken,historyId"
)
_FULL_MESSAGE_FIELDS = "id,threadId,labelIds,snippet,historyId,internalDate,sizeEstimate,payload"


def _exact_fields(
    value: object,
    *,
    required: frozenset[str],
    optional: frozenset[str] = frozenset(),
    label: str,
) -> dict[str, object]:
    if type(value) is not dict:
        raise GmailMalformedResponse(f"Gmail returned malformed {label}")
    keys = frozenset(value)
    if not required <= keys or not keys <= required | optional:
        raise GmailMalformedResponse(f"Gmail returned malformed {label} fields")
    return value


def _nonblank_string(value: object, *, label: str, maximum: int = 4096) -> str:
    if type(value) is not str or not value.strip() or len(value) > maximum:
        raise GmailMalformedResponse(f"Gmail returned malformed {label}")
    return value


def _nonnegative_integer(value: object, *, label: str) -> int:
    if type(value) is not int or value < 0:
        raise GmailMalformedResponse(f"Gmail returned malformed {label}")
    return value


def _message_reference(value: object) -> GmailMessageReferenceV1:
    item = _exact_fields(
        value,
        required=frozenset({"id", "threadId"}),
        label="message reference",
    )
    try:
        return GmailMessageReferenceV1(
            message_id=_nonblank_string(item["id"], label="message ID"),
            thread_id=_nonblank_string(item["threadId"], label="thread ID"),
        )
    except ValidationError as error:
        raise GmailMalformedResponse("Gmail returned malformed message reference") from error


def _references(value: object, *, label: str) -> tuple[GmailMessageReferenceV1, ...]:
    if type(value) is not list:
        raise GmailMalformedResponse(f"Gmail returned malformed {label}")
    result: list[GmailMessageReferenceV1] = []
    by_id: dict[str, GmailMessageReferenceV1] = {}
    for raw in value:
        reference = _message_reference(raw)
        previous = by_id.get(reference.message_id)
        if previous is not None and previous != reference:
            raise GmailMalformedResponse("Gmail returned conflicting duplicate message")
        if previous is None:
            by_id[reference.message_id] = reference
            result.append(reference)
    return tuple(result)


def _change_references(value: object, *, label: str) -> tuple[GmailMessageReferenceV1, ...]:
    if type(value) is not list:
        raise GmailMalformedResponse(f"Gmail returned malformed {label}")
    return _references(
        [
            _exact_fields(item, required=frozenset({"message"}), label=label)["message"]
            for item in value
        ],
        label=label,
    )


def _label_changes(value: object, *, label: str) -> tuple[GmailLabelChangeV1, ...]:
    if type(value) is not list:
        raise GmailMalformedResponse(f"Gmail returned malformed {label}")
    result: list[GmailLabelChangeV1] = []
    for raw in value:
        item = _exact_fields(
            raw,
            required=frozenset({"message", "labelIds"}),
            label=label,
        )
        reference = _message_reference(item["message"])
        label_ids = item["labelIds"]
        if type(label_ids) is not list or not label_ids:
            raise GmailMalformedResponse(f"Gmail returned malformed {label}")
        try:
            result.append(
                GmailLabelChangeV1(
                    message_id=reference.message_id,
                    thread_id=reference.thread_id,
                    label_ids=tuple(
                        _nonblank_string(value, label="label ID") for value in label_ids
                    ),
                )
            )
        except ValidationError as error:
            raise GmailMalformedResponse(f"Gmail returned malformed {label}") from error
    return tuple(result)


class GmailReadOnlyClientV1:
    """Strict bounded Gmail read boundary for provider-free GM1 qualification."""

    def __init__(
        self,
        configuration: GmailInstallationConfigV1,
        credential: SourceRuntimeCredentialV1,
        *,
        credential_mailbox_address: str,
        credential_refresh: Callable[[], SourceRuntimeCredentialV1] | None = None,
        current_configuration: Callable[[], GmailInstallationConfigV1] | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._configuration = configuration
        self._current_configuration = current_configuration or (lambda: configuration)
        try:
            self._credential_mailbox_address = GmailMailboxV1(
                email_address=credential_mailbox_address,
                owner_principal_id=PrincipalId("credential-binding-validation"),
            ).email_address
        except ValidationError as error:
            raise GmailAcquisitionError("Gmail credential mailbox binding is malformed") from error
        self._http = SourceHttpClient(
            base_url=configuration.api_url,
            credential=credential,
            credential_refresh=credential_refresh,
            limits=configuration.http_limits,
            request_budget=configuration.limits.max_requests,
            sleep=sleep,
        )

    def __repr__(self) -> str:
        return (
            f"GmailReadOnlyClientV1(api_url={self._configuration.api_url!r}, credential=**********)"
        )

    @property
    def configuration(self) -> GmailInstallationConfigV1:
        return self._configuration

    @property
    def credential_mailbox_address(self) -> str:
        return self._credential_mailbox_address

    def verify_mailbox(self, mailbox_address: str) -> GmailProfileV1:
        mailbox = self._selected_mailbox(mailbox_address)
        try:
            response = self._get(mailbox.email_address, "profile")
        except SourceAccessOrExistenceUnknown as error:
            raise GmailAcquisitionError("Gmail mailbox access or existence is unknown") from error
        item = _exact_fields(
            response.payload,
            required=frozenset({"emailAddress", "messagesTotal", "threadsTotal", "historyId"}),
            label="profile",
        )
        try:
            profile = GmailProfileV1(
                email_address=_nonblank_string(item["emailAddress"], label="profile email"),
                messages_total=_nonnegative_integer(item["messagesTotal"], label="message total"),
                threads_total=_nonnegative_integer(item["threadsTotal"], label="thread total"),
                history_id=_nonblank_string(item["historyId"], label="history ID"),
            )
        except ValidationError as error:
            raise GmailMalformedResponse("Gmail returned malformed profile") from error
        if profile.email_address != mailbox.email_address:
            raise GmailAcquisitionError("Gmail provider profile does not match selected mailbox")
        self._assert_current()
        return profile

    def list_messages_page(
        self, mailbox_address: str, *, page_token: str | None = None
    ) -> GmailMessagePageV1:
        mailbox = self._selected_mailbox(mailbox_address)
        query: dict[str, str | int | tuple[str, ...]] = {
            "maxResults": self._configuration.limits.page_size,
            "includeSpamTrash": str(self._configuration.include_spam_trash).lower(),
        }
        if self._configuration.query is not None:
            query["q"] = self._configuration.query
        if self._configuration.label_ids:
            query["labelIds"] = self._configuration.label_ids
        if page_token is not None:
            query["pageToken"] = self._page_token(page_token)
        query["fields"] = _MESSAGE_FIELDS
        try:
            response = self._get(mailbox.email_address, "messages", query=query)
        except SourceAccessOrExistenceUnknown as error:
            raise GmailAcquisitionError("Gmail mailbox access or existence is unknown") from error
        payload = _exact_fields(
            response.payload,
            required=frozenset({"resultSizeEstimate"}),
            optional=frozenset({"messages", "nextPageToken"}),
            label="message-page",
        )
        messages = _references(payload.get("messages", []), label="messages")
        if len(messages) > self._configuration.limits.page_size:
            raise GmailMalformedResponse("Gmail message page exceeded configured page size")
        next_page_token = payload.get("nextPageToken")
        result = GmailMessagePageV1(
            raw_response=response.raw,
            messages=messages,
            next_page_token=(
                None
                if next_page_token is None
                else _nonblank_string(next_page_token, label="next page token")
            ),
            result_size_estimate=_nonnegative_integer(
                payload["resultSizeEstimate"], label="result size estimate"
            ),
        )
        self._assert_current()
        return result

    def list_history_page(
        self,
        mailbox_address: str,
        *,
        start_history_id: str,
        page_token: str | None = None,
    ) -> GmailHistoryPageV1:
        if not start_history_id or not start_history_id.isascii() or not start_history_id.isdigit():
            raise ValueError("Gmail history ID must be decimal")
        mailbox = self._selected_mailbox(mailbox_address)
        query: dict[str, str | int | tuple[str, ...]] = {
            "maxResults": self._configuration.limits.page_size,
            "startHistoryId": start_history_id,
        }
        if page_token is not None:
            query["pageToken"] = self._page_token(page_token)
        query["fields"] = _HISTORY_FIELDS
        try:
            response = self._get(mailbox.email_address, "history", query=query)
        except SourceAccessOrExistenceUnknown as error:
            if error.status_code == 404:
                raise GmailHistoryExpired(
                    "Gmail history cursor expired; bounded full resync is required"
                ) from error
            raise GmailAcquisitionError("Gmail mailbox access or existence is unknown") from error
        payload = _exact_fields(
            response.payload,
            required=frozenset({"historyId"}),
            optional=frozenset({"history", "nextPageToken"}),
            label="history-page",
        )
        raw_records = payload.get("history", [])
        if type(raw_records) is not list:
            raise GmailMalformedResponse("Gmail returned malformed history records")
        if len(raw_records) > self._configuration.limits.page_size:
            raise GmailMalformedResponse("Gmail history page exceeded configured page size")
        records: list[GmailHistoryRecordV1] = []
        for raw in raw_records:
            item = _exact_fields(
                raw,
                required=frozenset({"id"}),
                optional=frozenset(
                    {"messagesAdded", "messagesDeleted", "labelsAdded", "labelsRemoved"}
                ),
                label="history record",
            )
            records.append(
                GmailHistoryRecordV1(
                    history_id=_nonblank_string(item["id"], label="history ID"),
                    messages_added=_change_references(
                        item.get("messagesAdded", []), label="messagesAdded"
                    ),
                    messages_deleted=_change_references(
                        item.get("messagesDeleted", []), label="messagesDeleted"
                    ),
                    labels_added=_label_changes(item.get("labelsAdded", []), label="labelsAdded"),
                    labels_removed=_label_changes(
                        item.get("labelsRemoved", []), label="labelsRemoved"
                    ),
                )
            )
        numeric_history_ids = [int(item.history_id) for item in records]
        if (
            numeric_history_ids != sorted(numeric_history_ids)
            or len(numeric_history_ids) != len(set(numeric_history_ids))
            or any(value <= int(start_history_id) for value in numeric_history_ids)
        ):
            raise GmailMalformedResponse(
                "Gmail history records are not strictly increasing after the requested cursor"
            )
        next_page_token = payload.get("nextPageToken")
        current_history_id = _nonblank_string(payload["historyId"], label="history ID")
        if not current_history_id.isascii() or not current_history_id.isdigit():
            raise GmailMalformedResponse("Gmail returned malformed history ID")
        if numeric_history_ids and int(current_history_id) < numeric_history_ids[-1]:
            raise GmailMalformedResponse("Gmail current history ID precedes returned records")
        result = GmailHistoryPageV1(
            raw_response=response.raw,
            records=tuple(records),
            next_page_token=(
                None
                if next_page_token is None
                else _nonblank_string(next_page_token, label="next page token")
            ),
            history_id=current_history_id,
        )
        self._assert_current()
        return result

    def hydrate_message(self, mailbox_address: str, message_id: str) -> GmailMessageHydrationV1:
        mailbox = self._selected_mailbox(mailbox_address)
        message_id = _nonblank_string(message_id, label="message ID", maximum=2048)
        try:
            response = self._get(
                mailbox.email_address,
                f"messages/{quote(message_id, safe='')}",
                query={"format": "full", "fields": _FULL_MESSAGE_FIELDS},
            )
        except SourceAccessOrExistenceUnknown as error:
            raise GmailAcquisitionError("Gmail message access or existence is unknown") from error
        item = _exact_fields(
            response.payload,
            required=frozenset(
                {
                    "id",
                    "threadId",
                    "labelIds",
                    "snippet",
                    "historyId",
                    "internalDate",
                    "sizeEstimate",
                    "payload",
                }
            ),
            label="full message",
        )
        returned_id = _nonblank_string(item["id"], label="message ID")
        if returned_id != message_id:
            raise GmailMalformedResponse("Gmail returned a substituted message ID")
        for field in ("historyId", "internalDate"):
            marker = _nonblank_string(item[field], label=field)
            if not marker.isascii() or not marker.isdigit():
                raise GmailMalformedResponse(f"Gmail returned malformed {field}")
        _nonnegative_integer(item["sizeEstimate"], label="message size estimate")
        if type(item["snippet"]) is not str or len(item["snippet"]) > 100_000:
            raise GmailMalformedResponse("Gmail returned malformed message snippet")
        label_ids = item["labelIds"]
        if type(label_ids) is not list or any(
            type(value) is not str or not value for value in label_ids
        ):
            raise GmailMalformedResponse("Gmail returned malformed message labels")
        references = self._attachment_references(item["payload"])
        attachments: list[GmailAttachmentHydrationV1] = []
        for part_id, attachment_id, filename, mime_type in references:
            try:
                attachment_response = self._get(
                    mailbox.email_address,
                    f"messages/{quote(message_id, safe='')}/attachments/"
                    f"{quote(attachment_id, safe='')}",
                    query={"fields": "size,data"},
                )
            except SourceAccessOrExistenceUnknown as error:
                raise GmailAcquisitionError(
                    "Gmail attachment access or existence is unknown"
                ) from error
            attachment_payload = _exact_fields(
                attachment_response.payload,
                required=frozenset({"size", "data"}),
                label="attachment response",
            )
            size = _nonnegative_integer(attachment_payload["size"], label="attachment size")
            data = _nonblank_string(
                attachment_payload["data"], label="attachment data", maximum=90_000_000
            )
            try:
                decoded = base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))
            except (ValueError, binascii.Error) as error:
                raise GmailMalformedResponse("Gmail returned malformed attachment data") from error
            if len(decoded) != size:
                raise GmailMalformedResponse("Gmail attachment size does not match data")
            attachments.append(
                GmailAttachmentHydrationV1(
                    part_id=part_id,
                    attachment_id=attachment_id,
                    filename=filename,
                    mime_type=mime_type,
                    provider_response=attachment_response.raw,
                    provider_response_digest=hashlib.sha256(attachment_response.raw).hexdigest(),
                )
            )
        self._assert_current()
        return GmailMessageHydrationV1(
            mailbox_address=mailbox.email_address,
            message_id=message_id,
            thread_id=_nonblank_string(item["threadId"], label="thread ID"),
            history_id=_nonblank_string(item["historyId"], label="history ID"),
            installation_generation=self._configuration.installation_generation,
            provider_response=response.raw,
            provider_response_digest=hashlib.sha256(response.raw).hexdigest(),
            attachments=tuple(attachments),
        )

    def _attachment_references(self, payload: object) -> tuple[tuple[str, str, str, str], ...]:
        found: list[tuple[str, str, str, str]] = []
        pending = [payload]
        seen_parts = 0
        while pending:
            raw = pending.pop()
            part = _exact_fields(
                raw,
                required=frozenset({"partId", "mimeType", "filename", "headers", "body"}),
                optional=frozenset({"parts"}),
                label="message part",
            )
            seen_parts += 1
            if seen_parts > 10_000:
                raise GmailMalformedResponse("Gmail message exceeded MIME part bound")
            body = _exact_fields(
                part["body"],
                required=frozenset({"size"}),
                optional=frozenset({"data", "attachmentId"}),
                label="message part body",
            )
            _nonnegative_integer(body["size"], label="message part size")
            if "data" in body and type(body["data"]) is not str:
                raise GmailMalformedResponse("Gmail returned malformed inline part data")
            filename = part["filename"]
            if type(filename) is not str or len(filename) > 4096:
                raise GmailMalformedResponse("Gmail returned malformed attachment filename")
            headers = part["headers"]
            if type(headers) is not list:
                raise GmailMalformedResponse("Gmail returned malformed message headers")
            for raw_header in headers:
                header = _exact_fields(
                    raw_header,
                    required=frozenset({"name", "value"}),
                    label="message header",
                )
                if type(header["name"]) is not str or type(header["value"]) is not str:
                    raise GmailMalformedResponse("Gmail returned malformed message header")
            attachment_id = body.get("attachmentId")
            if attachment_id is not None:
                found.append(
                    (
                        _nonblank_string(part["partId"], label="part ID"),
                        _nonblank_string(attachment_id, label="attachment ID"),
                        filename,
                        _nonblank_string(part["mimeType"], label="MIME type"),
                    )
                )
                if len(found) > 1_000:
                    raise GmailMalformedResponse("Gmail message exceeded attachment bound")
            children = part.get("parts", [])
            if type(children) is not list:
                raise GmailMalformedResponse("Gmail returned malformed message parts")
            pending.extend(reversed(children))
        identifiers = [item[1] for item in found]
        if len(identifiers) != len(set(identifiers)):
            raise GmailMalformedResponse("Gmail returned duplicate attachment identity")
        return tuple(found)

    def _selected_mailbox(self, mailbox_address: str) -> GmailMailboxV1:
        self._assert_current()
        if not self._configuration.enabled:
            raise GmailAcquisitionError("Gmail connector is disabled")
        try:
            normalized = GmailMailboxV1(
                email_address=mailbox_address,
                owner_principal_id=PrincipalId("validation-only"),
            ).email_address
        except ValidationError as error:
            raise GmailAcquisitionError("Gmail mailbox address is malformed") from error
        mailbox = next(
            (
                item
                for item in self._configuration.selected_mailboxes
                if item.email_address == normalized
            ),
            None,
        )
        if mailbox is None:
            raise GmailAcquisitionError("Gmail mailbox is not selected")
        if mailbox.email_address != self._credential_mailbox_address:
            raise GmailAcquisitionError("Gmail credential is not bound to requested mailbox")
        return mailbox

    def _get(
        self,
        mailbox_address: str,
        resource: str,
        *,
        query: Mapping[str, str | int | tuple[str, ...]] | None = None,
    ) -> SourceJsonResponseV1:
        path = f"/gmail/v1/users/{quote(mailbox_address, safe='')}/{resource}"
        try:
            return self._http.get(path, query=query)
        except SourceAccessOrExistenceUnknown:
            raise
        except SourceAuthenticationError as error:
            raise GmailAcquisitionError("Gmail authentication failed") from error
        except SourceMalformedResponse as error:
            raise GmailMalformedResponse("Gmail returned malformed JSON") from error
        except SourceHttpUnavailable as error:
            raise GmailAcquisitionUnavailable(
                "Gmail provider temporarily unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except SourceHttpError as error:
            raise GmailAcquisitionError("Gmail provider request failed") from error

    def _assert_current(self) -> None:
        if self._current_configuration() != self._configuration:
            raise GmailAcquisitionError("Gmail installation authority changed during acquisition")

    @staticmethod
    def _page_token(value: str) -> str:
        if not value or len(value) > 2048 or any(character.isspace() for character in value):
            raise ValueError("Gmail page token is malformed")
        return value
