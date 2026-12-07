from dataclasses import dataclass
from datetime import datetime
from typing import Literal

from .shared import InstallationIdentity


@dataclass(frozen=True)
class ChannelInput:
    installation: InstallationIdentity
    event_id: str
    sender_reference: str
    conversation_reference: str
    payload: object
    operation: Literal["accept", "read", "run", "cancel", "workspace", "http"]
    original_received_at: datetime | None = None
    authority_cutoff_at: datetime | None = None
    native_request_reference: str | None = None
    native_context_references: tuple[str, ...] = ()
    body_sha256: str | None = None
    trace_reference: str | None = None
    schema_version: Literal["gateway-channel-input-v1"] = "gateway-channel-input-v1"


@dataclass(frozen=True)
class ChannelOutput:
    """Native result, never an inference that transport admission completed business work."""

    native_result: object


@dataclass(frozen=True)
class ChannelCapabilities:
    transport: str
    presentation_assurance: Literal["native_edge_sent", "explicit_native_review"]
    max_render_bytes: int


@dataclass(frozen=True)
class RenderPlan:
    installation: InstallationIdentity
    response_id: str
    destination: str
    payload: bytes
    payload_sha256: str
    native_release_reference: str
    mandatory_review_parts: tuple[str, ...] = ()


@dataclass(frozen=True)
class DeliveryEvidence:
    installation: InstallationIdentity
    response_id: str
    destination: str
    payload_sha256: str
    state: Literal["broker_confirmed", "http_written", "sent", "pending", "ambiguous"]
    assurance: Literal["native_edge_sent", "http_write", "broker_custody"]
    native_receipt_reference: str
    confirmed_at: datetime | None = None
