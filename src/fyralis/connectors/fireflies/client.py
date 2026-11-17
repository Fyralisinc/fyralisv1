from __future__ import annotations

import hashlib
import json
import math
import time
from collections.abc import Callable, Mapping, Sequence
from datetime import UTC, datetime

from pydantic import ValidationError

from fyralis.connectors.fireflies.errors import (
    FirefliesAccessOrExistenceUnknown,
    FirefliesAcquisitionError,
    FirefliesAcquisitionUnavailable,
    FirefliesAuthenticationError,
    FirefliesGraphQLError,
    FirefliesMalformedResponse,
)
from fyralis.connectors.fireflies.types import (
    FirefliesInstallationConfigV1,
    FirefliesPrincipalV1,
    FirefliesTranscriptDiscoveryV1,
    FirefliesTranscriptHydrationV1,
    FirefliesTranscriptPageV1,
    FirefliesTranscriptReferenceV1,
)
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

_PRINCIPAL_QUERY = """\
query FyralisFirefliesPrincipalV1 {
  user {
    user_id
    name
    email
    is_admin
  }
}
"""

_TRANSCRIPTS_QUERY = """\
query FyralisFirefliesTranscriptsV1(
  $fromDate: DateTime!
  $toDate: DateTime!
  $limit: Int!
  $skip: Int!
  $organizers: [String!]
  $participants: [String!]
  $channelId: String
) {
  transcripts(
    fromDate: $fromDate
    toDate: $toDate
    limit: $limit
    skip: $skip
    organizers: $organizers
    participants: $participants
    channel_id: $channelId
  ) {
    id
    date
  }
}
"""

_TRANSCRIPT_QUERY = """\
query FyralisFirefliesTranscriptV1($transcriptId: String!) {
  transcript(id: $transcriptId) {
    id
    title
    organizer_email
    user { user_id email name }
    speakers { id name }
    transcript_url
    participants
    fireflies_users
    workspace_users
    duration
    dateString
    date
    sentences {
      index
      speaker_name
      speaker_id
      text
      raw_text
      start_time
      end_time
    }
    meeting_attendees { displayName email phoneNumber name location }
    meeting_attendance { name join_time leave_time }
    calendar_id
    cal_id
    calendar_type
    summary {
      action_items
      keywords
      outline
      overview
      shorthand_bullet
      notes
      gist
      bullet_gist
      short_summary
      short_overview
      meeting_type
      topics_discussed
      transcript_chapters
    }
    meeting_info { fred_joined silent_meeting summary_status }
    meeting_link
    channels { id title is_private }
    privacy
    is_live
  }
}
"""

_TRANSCRIPT_FIELDS = frozenset(
    {
        "id",
        "title",
        "organizer_email",
        "user",
        "speakers",
        "transcript_url",
        "participants",
        "fireflies_users",
        "workspace_users",
        "duration",
        "dateString",
        "date",
        "sentences",
        "meeting_attendees",
        "meeting_attendance",
        "calendar_id",
        "cal_id",
        "calendar_type",
        "summary",
        "meeting_info",
        "meeting_link",
        "channels",
        "privacy",
        "is_live",
    }
)


def fireflies_transcript_query_digest_v1() -> str:
    return hashlib.sha256(_TRANSCRIPT_QUERY.encode()).hexdigest()


def fireflies_transcripts_query_digest_v1() -> str:
    return hashlib.sha256(_TRANSCRIPTS_QUERY.encode()).hexdigest()


def _exact_object(value: object, *, fields: frozenset[str], label: str) -> dict[str, object]:
    if type(value) is not dict or frozenset(value) != fields:
        raise FirefliesMalformedResponse(f"Fireflies returned malformed {label}")
    return value


def _nonblank_string(value: object, *, label: str, maximum: int = 4096) -> str:
    if type(value) is not str or not value.strip() or len(value) > maximum:
        raise FirefliesMalformedResponse(f"Fireflies returned malformed {label}")
    return value


def _graphql_data(payload: Mapping[str, object], *, field: str) -> object:
    keys = frozenset(payload)
    if "errors" in payload:
        errors = payload["errors"]
        if type(errors) is not list or not errors:
            raise FirefliesMalformedResponse("Fireflies returned malformed GraphQL errors")
        first = errors[0]
        code = "unknown"
        if type(first) is dict:
            extensions = first.get("extensions")
            if type(extensions) is dict and type(extensions.get("code")) is str:
                candidate = extensions["code"]
                if candidate and len(candidate) <= 128 and candidate.replace("_", "").isalnum():
                    code = candidate
        if code == "auth_failed":
            raise FirefliesAuthenticationError("Fireflies GraphQL authentication failed")
        if code in {"object_not_found", "not_in_team"}:
            raise FirefliesAccessOrExistenceUnknown(
                f"Fireflies GraphQL access or existence is unknown ({code})"
            )
        raise FirefliesGraphQLError(f"Fireflies GraphQL request failed ({code})")
    if keys != {"data"}:
        raise FirefliesMalformedResponse("Fireflies returned unexpected GraphQL top-level fields")
    data = payload["data"]
    if type(data) is not dict or frozenset(data) != {field}:
        raise FirefliesMalformedResponse("Fireflies returned malformed GraphQL data")
    return data[field]


def _iso8601_milliseconds(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Fireflies discovery timestamps must be timezone-aware")
    rendered = value.astimezone(UTC).isoformat(timespec="milliseconds")
    return rendered.replace("+00:00", "Z")


def _filters(values: Sequence[str], *, label: str) -> list[str]:
    result: list[str] = []
    seen: set[str] = set()
    for value in values:
        if (
            not value
            or len(value) > 256
            or "@" not in value
            or any(item.isspace() for item in value)
        ):
            raise ValueError(f"Fireflies {label} filter is invalid")
        if value in seen:
            raise ValueError(f"Fireflies {label} filters contain a duplicate")
        seen.add(value)
        result.append(value)
    return result


def _epoch_milliseconds(value: object) -> int:
    if type(value) is int:
        result = value
    elif type(value) is float and math.isfinite(value) and value.is_integer():
        result = int(value)
    else:
        raise FirefliesMalformedResponse("Fireflies returned malformed transcript date")
    if result < 0:
        raise FirefliesMalformedResponse("Fireflies returned malformed transcript date")
    return result


def parse_fireflies_transcript_page_v1(
    raw_response: bytes,
    configuration: FirefliesInstallationConfigV1,
    *,
    from_date: datetime,
    to_date: datetime,
    skip: int,
) -> FirefliesTranscriptPageV1:
    """Revalidate one exact transcript-index response without a credential or provider I/O."""

    try:
        payload = json.loads(raw_response)
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        raise FirefliesMalformedResponse("Fireflies returned malformed JSON") from error
    if type(payload) is not dict:
        raise FirefliesMalformedResponse("Fireflies returned malformed JSON")
    references = _parse_transcript_references_v1(payload, configuration)
    complete = len(references) < configuration.limits.page_size
    return FirefliesTranscriptPageV1(
        installation_generation=configuration.installation_generation,
        from_date=from_date.astimezone(UTC),
        to_date=to_date.astimezone(UTC),
        request_skip=skip,
        next_skip=None if complete else skip + configuration.limits.page_size,
        complete=complete,
        transcripts=references,
        raw_response=raw_response,
        raw_digest=hashlib.sha256(raw_response).hexdigest(),
    )


def _parse_transcript_references_v1(
    payload: Mapping[str, object], configuration: FirefliesInstallationConfigV1
) -> tuple[FirefliesTranscriptReferenceV1, ...]:
    transcripts = _graphql_data(payload, field="transcripts")
    if type(transcripts) is not list or len(transcripts) > configuration.limits.page_size:
        raise FirefliesMalformedResponse("Fireflies returned malformed transcript page")
    references: list[FirefliesTranscriptReferenceV1] = []
    seen: dict[str, FirefliesTranscriptReferenceV1] = {}
    for raw_item in transcripts:
        item = _exact_object(
            raw_item,
            fields=frozenset({"id", "date"}),
            label="transcript reference",
        )
        try:
            reference = FirefliesTranscriptReferenceV1(
                transcript_id=_nonblank_string(item["id"], label="transcript ID"),
                created_at_milliseconds=_epoch_milliseconds(item["date"]),
            )
        except ValidationError as error:
            raise FirefliesMalformedResponse(
                "Fireflies returned malformed transcript reference"
            ) from error
        previous = seen.get(reference.transcript_id)
        if previous is not None:
            if previous != reference:
                raise FirefliesMalformedResponse(
                    "Fireflies returned conflicting duplicate transcript ID"
                )
            continue
        seen[reference.transcript_id] = reference
        references.append(reference)
    return tuple(references)


class FirefliesGraphQLClientV1:
    """Read-only bounded Fireflies GraphQL contract for provider-free FF1 qualification."""

    def __init__(
        self,
        configuration: FirefliesInstallationConfigV1,
        credential: SourceRuntimeCredentialV1,
        *,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._configuration = configuration
        self._http = SourceHttpClient(
            base_url=configuration.api_url,
            credential=credential,
            limits=configuration.http_limits,
            request_budget=configuration.limits.max_requests,
            sleep=sleep,
        )

    def __repr__(self) -> str:
        return (
            "FirefliesGraphQLClientV1("
            f"api_url={self._configuration.api_url!r}, credential=**********)"
        )

    @property
    def configuration(self) -> FirefliesInstallationConfigV1:
        return self._configuration

    def discover_principal(self) -> FirefliesPrincipalV1:
        """Return the credential owner without assuming an operator-supplied user ID."""

        payload = self._execute(
            operation_name="FyralisFirefliesPrincipalV1",
            query=_PRINCIPAL_QUERY,
            variables={},
        )
        user = _graphql_data(payload, field="user")
        item = _exact_object(
            user,
            fields=frozenset({"user_id", "name", "email", "is_admin"}),
            label="principal",
        )
        if type(item["is_admin"]) is not bool:
            raise FirefliesMalformedResponse("Fireflies returned malformed principal")
        try:
            principal = FirefliesPrincipalV1(
                user_id=_nonblank_string(item["user_id"], label="user ID"),
                name=_nonblank_string(item["name"], label="user name"),
                email=_nonblank_string(item["email"], label="user email"),
                is_admin=item["is_admin"],
            )
        except ValidationError as error:
            raise FirefliesMalformedResponse("Fireflies returned malformed principal") from error
        return principal

    def verify_principal(self) -> FirefliesPrincipalV1:
        principal = self.discover_principal()
        if principal.user_id != self._configuration.expected_user_id:
            raise FirefliesAcquisitionError("Fireflies provider principal does not match authority")
        return principal

    def discover_transcripts(
        self,
        *,
        from_date: datetime,
        to_date: datetime,
        organizers: Sequence[str] = (),
        participants: Sequence[str] = (),
        channel_id: str | None = None,
    ) -> FirefliesTranscriptDiscoveryV1:
        from_value = _iso8601_milliseconds(from_date)
        to_value = _iso8601_milliseconds(to_date)
        if from_date.astimezone(UTC) >= to_date.astimezone(UTC):
            raise ValueError("Fireflies discovery window must be strictly ordered")
        organizer_values = _filters(organizers, label="organizer")
        participant_values = _filters(participants, label="participant")
        if channel_id is not None and (
            not channel_id or len(channel_id) > 256 or any(item.isspace() for item in channel_id)
        ):
            raise ValueError("Fireflies channel filter is invalid")
        found: list[FirefliesTranscriptReferenceV1] = []
        seen: dict[str, FirefliesTranscriptReferenceV1] = {}
        page_size = self._configuration.limits.page_size
        for page_number in range(1, self._configuration.limits.max_pages + 1):
            if page_number == 1:
                self.verify_principal()
            response = self._execute_response(
                operation_name="FyralisFirefliesTranscriptsV1",
                query=_TRANSCRIPTS_QUERY,
                variables=self._transcript_page_variables(
                    from_value=from_value,
                    to_value=to_value,
                    skip=(page_number - 1) * page_size,
                    organizers=organizer_values,
                    participants=participant_values,
                    channel_id=channel_id,
                ),
            )
            references = _parse_transcript_references_v1(response.payload, self._configuration)
            for reference in references:
                transcript_id = reference.transcript_id
                previous = seen.get(transcript_id)
                if previous is not None:
                    if previous != reference:
                        raise FirefliesMalformedResponse(
                            "Fireflies returned conflicting duplicate transcript ID"
                        )
                    continue
                seen[transcript_id] = reference
                found.append(reference)
                if len(found) > self._configuration.limits.max_transcripts:
                    raise FirefliesAcquisitionError("Fireflies transcript bound exceeded")
            if len(references) < page_size:
                return FirefliesTranscriptDiscoveryV1(
                    transcripts=tuple(found),
                    pages=page_number,
                )
        raise FirefliesAcquisitionError("Fireflies transcript-page bound exhausted")

    def fetch_transcript_page(
        self,
        *,
        from_date: datetime,
        to_date: datetime,
        skip: int,
    ) -> FirefliesTranscriptPageV1:
        """Fetch one exact bounded page for restartable governed acquisition."""

        from_value = _iso8601_milliseconds(from_date)
        to_value = _iso8601_milliseconds(to_date)
        if from_date.astimezone(UTC) >= to_date.astimezone(UTC):
            raise ValueError("Fireflies discovery window must be strictly ordered")
        page_size = self._configuration.limits.page_size
        if skip < 0 or skip % page_size != 0:
            raise ValueError("Fireflies transcript-page skip is invalid")
        if skip // page_size >= self._configuration.limits.max_pages:
            raise FirefliesAcquisitionError("Fireflies transcript-page bound exhausted")
        self.verify_principal()
        response = self._execute_response(
            operation_name="FyralisFirefliesTranscriptsV1",
            query=_TRANSCRIPTS_QUERY,
            variables=self._transcript_page_variables(
                from_value=from_value,
                to_value=to_value,
                skip=skip,
                organizers=[],
                participants=[],
                channel_id=None,
            ),
        )
        references = _parse_transcript_references_v1(response.payload, self._configuration)
        if skip + len(references) > self._configuration.limits.max_transcripts:
            raise FirefliesAcquisitionError("Fireflies transcript bound exceeded")
        complete = len(references) < page_size
        return FirefliesTranscriptPageV1(
            installation_generation=self._configuration.installation_generation,
            from_date=from_date.astimezone(UTC),
            to_date=to_date.astimezone(UTC),
            request_skip=skip,
            next_skip=None if complete else skip + page_size,
            complete=complete,
            transcripts=references,
            raw_response=response.raw,
            raw_digest=hashlib.sha256(response.raw).hexdigest(),
        )

    def parse_transcript_page(
        self,
        raw_response: bytes,
        *,
        from_date: datetime,
        to_date: datetime,
        skip: int,
    ) -> FirefliesTranscriptPageV1:
        """Revalidate an exact custodied list response without provider I/O."""

        return parse_fireflies_transcript_page_v1(
            raw_response,
            self._configuration,
            from_date=from_date,
            to_date=to_date,
            skip=skip,
        )

    def _transcript_page_variables(
        self,
        *,
        from_value: str,
        to_value: str,
        skip: int,
        organizers: list[str],
        participants: list[str],
        channel_id: str | None,
    ) -> dict[str, object]:
        return {
            "fromDate": from_value,
            "toDate": to_value,
            "limit": self._configuration.limits.page_size,
            "skip": skip,
            "organizers": organizers,
            "participants": participants,
            "channelId": channel_id,
        }

    def hydrate_transcript(
        self, reference: FirefliesTranscriptReferenceV1
    ) -> FirefliesTranscriptHydrationV1:
        """Fetch one complete, stable-field transcript response for exact raw custody."""

        return self._hydrate_transcript_id(
            reference.transcript_id,
            discovered_created_at_milliseconds=reference.created_at_milliseconds,
        )

    def hydrate_transcript_id(self, transcript_id: str) -> FirefliesTranscriptHydrationV1:
        """Hydrate an authenticated webhook wake-up and recover its meeting date from the API."""

        if not transcript_id or len(transcript_id) > 4096 or not transcript_id.strip():
            raise ValueError("Fireflies webhook transcript ID is invalid")
        return self._hydrate_transcript_id(
            transcript_id,
            discovered_created_at_milliseconds=None,
        )

    def _hydrate_transcript_id(
        self,
        transcript_id: str,
        *,
        discovered_created_at_milliseconds: int | None,
    ) -> FirefliesTranscriptHydrationV1:
        """Fetch and validate one complete transcript by trusted source identity."""

        self.verify_principal()
        variables = {"transcriptId": transcript_id}
        response = self._execute_response(
            operation_name="FyralisFirefliesTranscriptV1",
            query=_TRANSCRIPT_QUERY,
            variables=variables,
        )
        transcript = _graphql_data(response.payload, field="transcript")
        item = _exact_object(
            transcript,
            fields=_TRANSCRIPT_FIELDS,
            label="transcript fields",
        )
        returned_transcript_id = _nonblank_string(item["id"], label="transcript ID")
        if returned_transcript_id != transcript_id:
            raise FirefliesMalformedResponse("Fireflies returned a substituted transcript ID")
        provider_created_at = _epoch_milliseconds(item["date"])
        if (
            discovered_created_at_milliseconds is not None
            and discovered_created_at_milliseconds != provider_created_at
        ):
            raise FirefliesMalformedResponse("Fireflies returned a changed transcript date")
        return FirefliesTranscriptHydrationV1(
            installation_generation=self._configuration.installation_generation,
            transcript_id=returned_transcript_id,
            discovered_created_at_milliseconds=provider_created_at,
            query_digest=fireflies_transcript_query_digest_v1(),
            variables=variables,
            provider_response=response.raw,
            provider_response_digest=hashlib.sha256(response.raw).hexdigest(),
        )

    def _execute(
        self,
        *,
        operation_name: str,
        query: str,
        variables: Mapping[str, object],
    ) -> dict[str, object]:
        return self._execute_response(
            operation_name=operation_name,
            query=query,
            variables=variables,
        ).payload

    def _execute_response(
        self,
        *,
        operation_name: str,
        query: str,
        variables: Mapping[str, object],
    ) -> SourceJsonResponseV1:
        if not self._configuration.enabled:
            raise FirefliesAcquisitionError("Fireflies connector is disabled")
        try:
            response = self._http.post_json(
                "/graphql",
                {
                    "operationName": operation_name,
                    "query": query,
                    "variables": dict(variables),
                },
            )
        except SourceAuthenticationError as error:
            raise FirefliesAuthenticationError("Fireflies authentication failed") from error
        except SourceAccessOrExistenceUnknown as error:
            raise FirefliesAccessOrExistenceUnknown(
                "Fireflies access or existence is unknown"
            ) from error
        except SourceMalformedResponse as error:
            raise FirefliesMalformedResponse("Fireflies returned malformed JSON") from error
        except SourceHttpUnavailable as error:
            raise FirefliesAcquisitionUnavailable(
                "Fireflies provider transport unavailable",
                retry_after_seconds=error.retry_after_seconds,
            ) from error
        except SourceHttpError as error:
            raise FirefliesAcquisitionError(str(error).replace("source", "Fireflies", 1)) from error
        return response
