from __future__ import annotations

import hashlib
import io
import json
from datetime import UTC, datetime
from typing import Any

import boto3
import pytest
from botocore.awsrequest import AWSResponse
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError
from pydantic import SecretStr, ValidationError

from fyralis.connectors.aws.native import (
    AwsBootstrapCredentialsV1,
    AwsCheckpointV1,
    AwsInstallationV1,
    AwsRawNormalizerV1,
    AwsReadOnlyClientV1,
    AwsRejected,
    activate_after_canary,
    authority_digest,
    capture_next,
    replay_control,
    trusted_aws_authority_v1,
)
from fyralis.connectors.runtime.custody import RawCustodyError
from fyralis.connectors.runtime.fakes import (
    InMemoryNormalizationBroker,
    InMemoryRawBroker,
    InMemoryRawObjectStore,
    InMemoryRawOffsetStore,
)
from fyralis.connectors.runtime.normalization import deliver_raw_message_v1
from fyralis.connectors.runtime.types import RawDeliveryV1
from fyralis.foundation import SourceInstanceId, TenantId
from fyralis.ingestion import deserialize_normalized_envelope

NOW = datetime(2026, 11, 6, tzinfo=UTC)
ARN = "arn:aws:ec2:us-east-1:123456789012:instance/i-123"


class OfficialSdk:
    request_errors = (ClientError, BotoCoreError)

    def configuration(self, **kwargs: Any) -> Any:
        assert kwargs == {
            "retries": {"total_max_attempts": 1},
            "connect_timeout": 5,
            "read_timeout": 20,
        }
        return Config(**kwargs)

    def client(self, service_name: str, **kwargs: Any) -> Any:
        return boto3.client(service_name, **kwargs)

    def session(self, **kwargs: Any) -> Any:
        return boto3.Session(**kwargs)


def authority(**changes: Any) -> AwsInstallationV1:
    values: dict[str, Any] = {
        "tenant_id": TenantId("tenant-test"),
        "source_instance_id": SourceInstanceId("aws:test"),
        "connector_installation_id": "install-test",
        "installation_generation": 1,
        "account_id": "123456789012",
        "role_arn": "arn:aws:iam::123456789012:role/read",
        "credential_reference": "secret-ref:aws/test",
        "selected_regions": ("us-east-1",),
        "selected_resource_types": ("ec2:instance",),
        "required_compartments": frozenset({"infra"}),
    }
    return AwsInstallationV1(**(values | changes))


def test_trusted_aws_authority_preserves_account_region_type_and_access_scope() -> None:
    trusted = trusted_aws_authority_v1(authority(enabled=True))
    scope = dict(trusted.scope_attributes)
    assert trusted.installation.active
    assert scope["aws_account_id"] == "123456789012"
    assert scope["aws_selected_regions"] == '["us-east-1"]'
    assert trusted.required_compartments == frozenset({"infra"})


def page(*, token: str = "", arn: str = ARN, value: str = "production") -> bytes:
    # Deliberately noncanonical whitespace must survive custody byte for byte.
    return (
        json.dumps(
            {
                "PaginationToken": token,
                "ResourceTagMappingList": [
                    {"ResourceARN": arn, "Tags": [{"Key": "env", "Value": value}]}
                ],
            },
            indent=3,
        ).encode()
        + b"\n"
    )


class Checkpoints:
    def __init__(self, initial: AwsCheckpointV1) -> None:
        self.current = initial
        self.fail = False

    def advance(self, previous: AwsCheckpointV1, successor: AwsCheckpointV1) -> None:
        if self.fail:
            raise RuntimeError("checkpoint crash")
        assert previous == self.current
        self.current = successor


class Client:
    def __init__(self, config: AwsInstallationV1) -> None:
        self.authority_digest = authority_digest(config)
        self.raw = page()
        self.calls: list[tuple[str, str]] = []

    def read(self, region: str, token: str, capture: Any) -> None:
        self.calls.append((region, token))
        capture(self.raw)


class Run:
    def __init__(self, config: AwsInstallationV1 | None = None) -> None:
        self.config = config or authority()
        self.client: Any = Client(self.config)
        self.objects = InMemoryRawObjectStore()
        self.broker = InMemoryRawBroker()
        self.initial = AwsCheckpointV1(
            authority_digest=authority_digest(self.config),
            run_id="canary-1",
            captured_at=NOW,
        )
        self.checkpoints = Checkpoints(self.initial)

    def step(self, *, canary: bool = True, current_authority: Any = None) -> Any:
        return capture_next(
            self.config,
            self.checkpoints.current,
            client=self.client,
            objects=self.objects,
            reader=self.objects,
            broker=self.broker,
            checkpoints=self.checkpoints,
            current_authority=current_authority or (lambda: self.config),
            canary=canary,
        )


def test_disabled_canary_scope_and_explicit_correction() -> None:
    run = Run()
    with pytest.raises(AwsRejected, match="disabled"):
        run.step(canary=False)
    assert not run.client.calls
    result = run.step()
    assert result.checkpoint.done
    assert result.control.resources[0].arn == ARN
    assert not result.control.inventory_complete
    assert not result.control.deletion_authority
    assert not result.control.history_complete
    assert run.objects.read(result.control.raw_object_key) == page()
    assert (
        replay_control(run.config, run.initial, page(), expected_digest=result.custody.page_digest)[
            0
        ]
        == result.control
    )
    with pytest.raises(AwsRejected, match="complete"):
        run.step()
    # Explicit operator correction uses a new enabled authority/generation and fresh run.
    activated = activate_after_canary(run.config, result)
    assert activated.enabled and activated.installation_generation == 2
    corrected = Run(activated)
    assert corrected.step(canary=False).checkpoint.done
    with pytest.raises(AwsRejected, match="current disabled scope"):
        activate_after_canary(authority(installation_generation=3), result)


def test_canary_is_one_page_even_when_provider_has_more() -> None:
    run = Run()
    run.client.raw = page(token="next")
    assert not run.step().checkpoint.done
    with pytest.raises(AwsRejected, match="canary page budget"):
        run.step()
    assert len(run.client.calls) == 1


def test_pagination_duplicate_and_region_reconciliation() -> None:
    run = Run(authority(enabled=True, selected_regions=("us-east-1", "us-west-2")))
    run.client.raw = page(token="next")
    first = run.step(canary=False)
    run.client.raw = page()
    second = run.step(canary=False)
    assert not second.control.resources  # Identical repeated ARN emits no second observation.
    assert second.checkpoint.region_index == 1
    run.client.raw = page(arn=ARN.replace("us-east-1", "us-west-2"))
    assert run.step(canary=False).checkpoint.done
    assert run.client.calls == [("us-east-1", ""), ("us-east-1", "next"), ("us-west-2", "")]
    assert first.control.resources[0].tags == (("env", "production"),)


@pytest.mark.parametrize("boundary", ["object", "broker", "checkpoint"])
def test_exact_restart_custody_ordering(boundary: str) -> None:
    run = Run()
    if boundary == "object":
        run.objects.fail_writes = True
    elif boundary == "broker":
        run.broker.fail_publishes = True
    else:
        run.checkpoints.fail = True
    with pytest.raises((RawCustodyError, RuntimeError)):
        run.step()
    assert run.checkpoints.current == run.initial
    if boundary == "object":
        assert run.broker.publish_count == 0
    run.objects.fail_writes = False
    run.broker.fail_publishes = False
    run.checkpoints.fail = False
    result = run.step()
    assert result.checkpoint.done
    assert len(run.client.calls) == (2 if boundary == "object" else 1)
    assert run.objects.read(result.control.raw_object_key) == page()


@pytest.mark.parametrize(
    "raw",
    [
        b'{"__type":"AccessDeniedException","Message":"secret diagnostic"}',
        b'{"__type":"PaginationTokenExpiredException"}',
        b"{}",
        b"not-json",
        b'{"ResourceTagMappingList":[],"ResourceTagMappingList":[]}',
        page(arn=ARN.replace("123456789012", "210987654321")),
        page(arn=ARN.replace("us-east-1", "us-west-2")),
        page(arn=ARN.replace("instance/i-123", "volume/vol-1")),
    ],
)
def test_unknown_denied_expired_and_scope_escape_park_without_checkpoint(raw: bytes) -> None:
    run = Run()
    run.client.raw = raw
    with pytest.raises(AwsRejected):
        run.step()
    assert run.checkpoints.current == run.initial
    assert run.objects.write_count == run.broker.publish_count == 1


def test_generation_fence_token_cycle_and_budgets() -> None:
    run = Run()
    with pytest.raises(AwsRejected, match="authority changed"):
        run.step(current_authority=lambda: authority(installation_generation=2))
    assert not run.client.calls
    run = Run(authority(enabled=True))
    run.client.raw = page(token="cycle")
    run.step(canary=False)
    with pytest.raises(AwsRejected, match="cycle"):
        run.step(canary=False)
    bounded = Run(authority(enabled=True, max_pages=1))
    bounded.client.raw = page(token="next")
    bounded.step(canary=False)
    with pytest.raises(AwsRejected, match="budget"):
        bounded.step(canary=False)
    oversized = Run(authority(max_response_bytes=2))
    with pytest.raises(AwsRejected, match="byte budget"):
        oversized.step()
    assert oversized.objects.write_count == 0


def test_changed_duplicate_requires_a_new_reconciliation_run() -> None:
    run = Run(authority(enabled=True))
    run.client.raw = page(token="next")
    run.step(canary=False)
    before = run.checkpoints.current
    run.client.raw = page(value="changed")
    with pytest.raises(AwsRejected, match="changed during pagination"):
        run.step(canary=False)
    assert run.checkpoints.current == before
    corrected = Run(authority(enabled=True))
    corrected.initial = corrected.initial.model_copy(update={"run_id": "reconciled"})
    corrected.checkpoints = Checkpoints(corrected.initial)
    corrected.client.raw = page(value="changed")
    assert corrected.step(canary=False).control.resources[0].tags == (("env", "changed"),)


def test_shared_delivery_control_and_dlq() -> None:
    run = Run()
    result = run.step()
    message = run.broker.messages[0]
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.aws", partition=0, offset=0, message=message
    )
    broker = InMemoryNormalizationBroker()
    offsets = InMemoryRawOffsetStore()
    receipt = deliver_raw_message_v1(
        delivery,
        objects=run.objects,
        broker=broker,
        offsets=offsets,
        normalizer=AwsRawNormalizerV1(run.config, run.initial),
    )
    assert receipt.outcome == "control"
    assert broker.messages[0].stream_name == "fyralis.v1.control.aws"
    assert result.control.required_compartments == frozenset({"infra"})
    rejected = deliver_raw_message_v1(
        delivery,
        objects=run.objects,
        broker=broker,
        offsets=InMemoryRawOffsetStore(),
        normalizer=AwsRawNormalizerV1(authority(installation_generation=2), run.initial),
    )
    assert rejected.outcome == "dlq"


def test_enabled_raw_replay_emits_deterministic_access_fenced_candidate() -> None:
    run = Run(authority(enabled=True))
    result = run.step(canary=False)
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.aws", partition=3, offset=7, message=run.broker.messages[0]
    )
    broker = InMemoryNormalizationBroker()
    receipt = deliver_raw_message_v1(
        delivery,
        objects=run.objects,
        broker=broker,
        offsets=InMemoryRawOffsetStore(),
        normalizer=AwsRawNormalizerV1(run.config, run.initial),
    )
    assert receipt.outcome == "normalized"
    assert [output.kind.value for output in broker.messages] == ["normalized_envelope", "control"]
    envelope = deserialize_normalized_envelope(broker.messages[0].payload)
    assert envelope.payload.source_item_key == f"aws:tagged-resource:{ARN}"
    assert envelope.payload.access_assertion.required_compartments == frozenset({"infra"})
    assert envelope.payload.primary_object_claim.reference_value == ARN
    assert envelope.raw_lineage.raw_object_key == result.control.raw_object_key
    assert envelope.raw_lineage.partition == 3 and envelope.raw_lineage.offset == 7
    assert envelope.normalized_at == NOW
    assert envelope.producer_versions.normalizer_version == "aws-evidence-v2"
    assert envelope.payload.revision_order == int(NOW.timestamp()) * 1_000_000
    assert envelope.payload.source_updated_at is None
    assert (
        dict(envelope.payload.attributes)["aws_revision_order_basis"]
        == "acquisition_observation_time"
    )
    again = deliver_raw_message_v1(
        delivery,
        objects=run.objects,
        broker=InMemoryNormalizationBroker(),
        offsets=InMemoryRawOffsetStore(),
        normalizer=AwsRawNormalizerV1(run.config, run.initial),
    )
    assert again.publish_receipts == receipt.publish_receipts


def test_disabled_canary_raw_replay_remains_control_only() -> None:
    run = Run()
    run.step()
    delivery = RawDeliveryV1(
        stream_name="fyralis.v1.raw.aws", partition=0, offset=0, message=run.broker.messages[0]
    )
    broker = InMemoryNormalizationBroker()
    receipt = deliver_raw_message_v1(
        delivery,
        objects=run.objects,
        broker=broker,
        offsets=InMemoryRawOffsetStore(),
        normalizer=AwsRawNormalizerV1(run.config, run.initial),
    )
    assert receipt.outcome == "control"
    assert [message.kind.value for message in broker.messages] == ["control"]


def test_authority_rejects_role_account_and_duplicate_selection() -> None:
    with pytest.raises(ValidationError, match="selected account"):
        authority(role_arn="arn:aws:iam::210987654321:role/read")
    with pytest.raises(ValidationError, match="unique"):
        authority(selected_regions=("us-east-1", "us-east-1"))


class Body:
    def __init__(self, raw: bytes) -> None:
        self.body = io.BytesIO(raw)

    def stream(self, **_: Any) -> Any:
        yield self.body.read()


def test_real_sdk_http_exact_preparse_custody(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use the real botocore signing/endpoint/parser; fake only HTTPS send."""
    from botocore.httpsession import URLLib3Session

    run = Run()
    sent: list[Any] = []
    raw = page()

    def send(_: Any, request: Any) -> AWSResponse:
        sent.append(request)
        assert "tagging.us-east-1.amazonaws.com" in request.url
        return AWSResponse(
            request.url, 200, {"content-type": "application/x-amz-json-1.1"}, Body(raw)
        )

    monkeypatch.setattr(URLLib3Session, "send", send)
    session = boto3.Session(
        aws_access_key_id="synthetic",
        aws_secret_access_key="synthetic",
        aws_session_token="synthetic",
        region_name="us-east-1",
    )
    run.client = AwsReadOnlyClientV1(run.config, session=session, sdk=OfficialSdk())
    result = run.step()
    assert len(sent) == 1
    assert run.objects.read(result.control.raw_object_key) == raw
    assert result.custody.page_digest == hashlib.sha256(raw).hexdigest()
    assert json.loads(sent[0].body) == {
        "ResourcesPerPage": 50,
        "ResourceTypeFilters": ["ec2:instance"],
    }


def test_real_sdk_broker_failure_stops_before_parse_and_recovers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from botocore.httpsession import URLLib3Session
    from botocore.parsers import JSONParser

    run = Run()
    raw = page()
    sent: list[object] = []
    parsed: list[object] = []
    original_parse = JSONParser.parse

    def send(_: Any, request: Any) -> AWSResponse:
        sent.append(request)
        return AWSResponse(request.url, 200, {}, Body(raw))

    def parse(self: Any, *args: Any, **kwargs: Any) -> Any:
        parsed.append(args)
        return original_parse(self, *args, **kwargs)

    monkeypatch.setattr(URLLib3Session, "send", send)
    monkeypatch.setattr(JSONParser, "parse", parse)
    session = boto3.Session(
        aws_access_key_id="synthetic",
        aws_secret_access_key="synthetic",
        aws_session_token="synthetic",
        region_name="us-east-1",
    )
    run.client = AwsReadOnlyClientV1(run.config, session=session, sdk=OfficialSdk())
    run.broker.fail_publishes = True
    with pytest.raises(RawCustodyError):
        run.step()
    assert not parsed
    assert run.checkpoints.current == run.initial
    run.broker.fail_publishes = False
    assert run.step().checkpoint.done
    assert len(sent) == 1
    assert not parsed  # Recovery consumes the sealed bytes, never another SDK response.


def test_sts_authority_factory_and_secret_safe_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    config = authority()
    calls: list[dict[str, Any]] = []
    client_calls: list[dict[str, Any]] = []
    secret = AwsBootstrapCredentialsV1(
        access_key_id=SecretStr("access"),
        secret_access_key=SecretStr("private"),
        session_token=SecretStr("session"),
        external_id=SecretStr("external"),
    )

    class STS:
        def assume_role(self, **arguments: Any) -> dict[str, Any]:
            calls.append(arguments)
            return {
                "Credentials": {
                    "AccessKeyId": "temporary",
                    "SecretAccessKey": "temporary",
                    "SessionToken": "temporary",
                }
            }

        def get_caller_identity(self) -> dict[str, str]:
            return {
                "Account": config.account_id,
                "Arn": "arn:aws:sts::123456789012:assumed-role/read/fyralis-1",
            }

        def close(self) -> None:
            pass

    class Session:
        def __init__(self, **_: Any) -> None:
            pass

        def client(self, *args: Any, **kwargs: Any) -> STS:
            return STS()

    def sdk_client(*_args: Any, **kwargs: Any) -> STS:
        client_calls.append(kwargs)
        return STS()

    monkeypatch.setattr(boto3, "client", sdk_client)
    monkeypatch.setattr(boto3, "Session", Session)
    with pytest.raises(AwsRejected, match="disabled"):
        AwsReadOnlyClientV1.assume_role(config, lambda _: secret, sdk=OfficialSdk())
    client = AwsReadOnlyClientV1.assume_role(
        config, lambda _: secret, sdk=OfficialSdk(), canary=True
    )
    assert client.authority_digest == authority_digest(config)
    assert calls[0]["RoleArn"] == config.role_arn
    assert calls[0]["ExternalId"] == "external"
    assert calls[0]["DurationSeconds"] == 900
    assert client_calls[0]["aws_access_key_id"] == "access"
    policy = json.loads(calls[0]["Policy"])
    assert policy["Statement"][0]["Action"] == [
        "ec2:DescribeRegions",
        "tag:GetResources",
    ]
    assert policy["Statement"][0]["Condition"] == {
        "StringEquals": {"aws:RequestedRegion": ["us-east-1"]}
    }
    client_calls.clear()
    workload_secret = AwsBootstrapCredentialsV1(external_id=SecretStr("external"))
    AwsReadOnlyClientV1.assume_role(
        config, lambda _: workload_secret, sdk=OfficialSdk(), canary=True
    )
    assert not {
        "aws_access_key_id",
        "aws_secret_access_key",
        "aws_session_token",
    } & set(client_calls[0])
    monkeypatch.setattr(STS, "get_caller_identity", lambda _: {"Account": "210987654321"})
    with pytest.raises(AwsRejected, match="role/identity verification failed") as failure:
        AwsReadOnlyClientV1.assume_role(config, lambda _: secret, sdk=OfficialSdk(), canary=True)
    assert "private" not in str(failure.value)
    assert "external" not in str(failure.value)


def test_assumed_role_discovers_enabled_regions_with_bounded_sdk_call() -> None:
    calls: list[tuple[str, dict[str, Any]]] = []

    class EC2:
        def describe_regions(self, **values: Any) -> dict[str, Any]:
            calls.append(("describe_regions", values))
            return {
                "Regions": [
                    {"RegionName": "us-west-2", "OptInStatus": "opted-in"},
                    {"RegionName": "us-east-1", "OptInStatus": "opt-in-not-required"},
                ]
            }

        def close(self) -> None:
            calls.append(("close", {}))

    class Session:
        def client(self, service_name: str, **values: Any) -> EC2:
            assert service_name == "ec2"
            assert values["region_name"] == "us-east-1"
            return EC2()

    client = AwsReadOnlyClientV1(authority(), session=Session(), sdk=OfficialSdk())
    assert client.enabled_regions() == ("us-east-1", "us-west-2")
    assert calls == [("describe_regions", {"AllRegions": False}), ("close", {})]
