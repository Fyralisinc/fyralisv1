"""Selected regional AWS tagged-resource reads; no canonical or deletion authority."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Any, Literal, Protocol

from pydantic import AwareDatetime, Field, SecretStr, model_validator

from fyralis.connectors.runtime.acquisition import AcquisitionInstallationV1
from fyralis.connectors.runtime.custody import RawBroker, RawObjectStore, capture_raw_page_v3
from fyralis.connectors.runtime.normalization import RawObjectReader
from fyralis.connectors.runtime.s3 import RawObjectMissing
from fyralis.connectors.runtime.types import (
    NormalizationOutputKindV1,
    NormalizationOutputV1,
    RawCaptureCommandV3,
    RawCaptureMessage,
    RawCaptureMessageV3,
    RawCustodyReceiptV3,
    RawDeliveryV1,
    raw_object_key_v3,
)
from fyralis.foundation import Contract, SourceInstanceId, TenantId
from fyralis.ingestion import (
    APPEND_COMMAND_DOMAIN_V1,
    DOCUMENT_EVIDENCE_KIND_V1,
    FULL_SNAPSHOT_TOTAL_ORDER_V1,
    AccessAssertionV1,
    AuthorityAssertionV1,
    EvidenceSnapshotEnvelopeV1,
    EvidenceSnapshotPayloadV1,
    NormalizedEnvelopeV1,
    NormalizedRecordKindV1,
    ProducerVersionsV1,
    RawLineageV1,
    SourceGroundedPrimaryObjectClaimV1,
    TrustedBoundedSourceAuthorityV1,
    TrustedSourceAuthorityV1,
    derive_evidence_append_command_assertion_v1,
    serialize_normalized_envelope_v1,
)

Text = Annotated[str, Field(min_length=1, max_length=1024, pattern=r"\S")]
Digest = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
SecretReference = Annotated[str, Field(pattern=r"^secret-ref:[A-Za-z0-9/_.-]{1,200}$")]
Region = Annotated[str, Field(pattern=r"^[a-z]{2}-[a-z]+-[1-9]$")]
ResourceType = Literal["ec2:instance", "rds:db", "lambda:function"]


class AwsRejected(ValueError):
    """Content-free error; provider errors/bodies and credentials must not escape."""


class AwsInstallationV1(Contract):
    tenant_id: TenantId
    source_instance_id: SourceInstanceId
    connector_installation_id: Text
    installation_generation: Annotated[int, Field(ge=1)]
    enabled: bool = False
    account_id: Annotated[str, Field(pattern=r"^[0-9]{12}$")]
    role_arn: Annotated[str, Field(pattern=r"^arn:aws:iam::[0-9]{12}:role/[A-Za-z0-9_+=,.@/-]+$")]
    credential_reference: SecretReference
    selected_regions: Annotated[tuple[Region, ...], Field(min_length=1, max_length=8)]
    selected_resource_types: Annotated[tuple[ResourceType, ...], Field(min_length=1, max_length=3)]
    required_compartments: Annotated[frozenset[Text], Field(min_length=1)]
    page_size: Annotated[int, Field(ge=1, le=100)] = 50
    max_pages: Annotated[int, Field(ge=1, le=100)] = 20
    max_response_bytes: Annotated[int, Field(ge=1, le=8_388_608)] = 1_048_576

    @model_validator(mode="after")
    def selected_scope(self) -> AwsInstallationV1:
        if self.role_arn.split(":")[4] != self.account_id:
            raise ValueError("AWS role must belong to the selected account")
        for values in (self.selected_regions, self.selected_resource_types):
            if values != tuple(sorted(set(values))):
                raise ValueError("AWS selection must be sorted and unique")
        if not self.tenant_id.strip() or not self.source_instance_id.strip():
            raise ValueError("AWS authority identities cannot be blank")
        return self

    def acquisition_installation(self) -> AcquisitionInstallationV1:
        return AcquisitionInstallationV1(
            tenant_id=self.tenant_id,
            source_instance_id=self.source_instance_id,
            connector_installation_id=self.connector_installation_id,
            installation_generation=self.installation_generation,
            source_type="aws",
            authority_digest=authority_digest(self),
            credential_reference=(
                "secret://native/aws/"
                + hashlib.sha256(self.credential_reference.encode()).hexdigest()
            ),
            enabled=self.enabled,
        )


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()


def authority_digest(authority: AwsInstallationV1) -> str:
    value = authority.model_dump(mode="json")
    value["required_compartments"] = sorted(authority.required_compartments)
    return hashlib.sha256(_canonical(value)).hexdigest()


def trusted_aws_authority_v1(authority: AwsInstallationV1) -> TrustedBoundedSourceAuthorityV1:
    return TrustedBoundedSourceAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=authority.enabled,
            tenant_id=authority.tenant_id,
            source_instance_id=authority.source_instance_id,
            connector_installation_id=authority.connector_installation_id,
            installation_generation=authority.installation_generation,
            source_type="aws",
        ),
        authority_digest=authority_digest(authority),
        required_compartments=authority.required_compartments,
        allowed_primary_references=(),
        scope_attributes=(
            ("aws_account_id", authority.account_id),
            ("aws_selected_regions", json.dumps(authority.selected_regions)),
            (
                "aws_selected_resource_types",
                json.dumps(authority.selected_resource_types),
            ),
        ),
    )


class AwsBootstrapCredentialsV1(Contract):
    """Role external ID plus optional legacy explicit session credentials.

    Production BYOC composition uses the workload credential chain and supplies none of the three
    AWS credential values. The all-or-none legacy shape remains readable for retained artifacts and
    isolated qualification only.
    """

    access_key_id: SecretStr | None = None
    secret_access_key: SecretStr | None = None
    session_token: SecretStr | None = None
    external_id: SecretStr

    @model_validator(mode="after")
    def explicit_credentials_are_all_or_none(self) -> AwsBootstrapCredentialsV1:
        values = (self.access_key_id, self.secret_access_key, self.session_token)
        if any(value is not None for value in values) != all(value is not None for value in values):
            raise ValueError("AWS explicit credentials must be complete or omitted")
        if not self.external_id.get_secret_value():
            raise ValueError("AWS role external ID is empty")
        return self


class AwsNativeReadPort(Protocol):
    authority_digest: str

    def read(self, region: str, token: str, capture: Callable[[bytes], None]) -> None: ...


class AwsSdkPort(Protocol):
    """Trusted SDK construction supplied by the external-dependency composition owner.

    Implementations delegate to official Boto3 client/Session and botocore Config. Source code
    owns operation arguments, request bounds and custody ordering; this port owns SDK imports.
    """

    @property
    def request_errors(self) -> tuple[type[Exception], ...]: ...

    def configuration(self, **kwargs: Any) -> Any: ...

    def client(self, service_name: str, **kwargs: Any) -> Any: ...

    def session(self, **kwargs: Any) -> Any: ...


class AwsReadOnlyClientV1:
    """Explicit STS authority, fixed SDK operations, exact pre-parse response custody.

    Instances are single-threaded. No default credential chain or endpoint override is used.
    The SDK has one attempt: retry/reconciliation is explicit at the checkpoint boundary.
    """

    def __init__(self, authority: AwsInstallationV1, *, session: Any, sdk: AwsSdkPort) -> None:
        # The public factory below is the production authority boundary. An injected SDK session
        # is retained for provider-free HTTP qualification, never selected from provider content.
        self.authority = authority
        self.authority_digest = authority_digest(authority)
        self._session = session
        self._sdk = sdk

    @classmethod
    def assume_role(
        cls,
        authority: AwsInstallationV1,
        resolve: Callable[[str], AwsBootstrapCredentialsV1],
        *,
        sdk: AwsSdkPort,
        canary: bool = False,
    ) -> AwsReadOnlyClientV1:
        if not authority.enabled and not canary:
            raise AwsRejected("AWS installation disabled; explicitly request a bounded canary")
        secret = resolve(authority.credential_reference)
        explicit = (secret.access_key_id, secret.secret_access_key, secret.session_token)
        if not secret.external_id.get_secret_value() or any(
            value is not None and not value.get_secret_value() for value in explicit
        ):
            raise AwsRejected("AWS bootstrap credential is incomplete")
        region = authority.selected_regions[0]
        config = sdk.configuration(
            retries={"total_max_attempts": 1}, connect_timeout=5, read_timeout=20
        )
        credential_arguments = {}
        if secret.access_key_id is not None:
            assert secret.secret_access_key is not None and secret.session_token is not None
            credential_arguments = {
                "aws_access_key_id": secret.access_key_id.get_secret_value(),
                "aws_secret_access_key": secret.secret_access_key.get_secret_value(),
                "aws_session_token": secret.session_token.get_secret_value(),
            }
        sts = sdk.client("sts", region_name=region, config=config, **credential_arguments)
        session_name = f"fyralis-{authority.installation_generation}"
        policy = {
            "Version": "2012-10-17",
            "Statement": [
                {
                    "Effect": "Allow",
                    "Action": ["ec2:DescribeRegions", "tag:GetResources"],
                    "Resource": "*",
                    "Condition": {
                        "StringEquals": {"aws:RequestedRegion": authority.selected_regions}
                    },
                }
            ],
        }
        try:
            # This exchange contains credentials and deliberately never enters raw custody.
            response = sts.assume_role(
                RoleArn=authority.role_arn,
                RoleSessionName=session_name,
                ExternalId=secret.external_id.get_secret_value(),
                DurationSeconds=900,
                Policy=_canonical(policy).decode(),
            )
            credentials = response["Credentials"]
            session = sdk.session(
                aws_access_key_id=credentials["AccessKeyId"],
                aws_secret_access_key=credentials["SecretAccessKey"],
                aws_session_token=credentials["SessionToken"],
                region_name=region,
            )
            identity = session.client(
                "sts", region_name=region, config=config
            ).get_caller_identity()
            expected_arn = (
                f"arn:aws:sts::{authority.account_id}:assumed-role/"
                f"{authority.role_arn.rsplit('/', 1)[1]}/{session_name}"
            )
            if identity["Account"] != authority.account_id or identity["Arn"] != expected_arn:
                raise AwsRejected("AWS assumed principal does not match selected role/account")
        except Exception:
            raise AwsRejected(
                "AWS role/identity verification failed; correct the credential reference"
            ) from None
        finally:
            sts.close()
        return cls(authority, session=session, sdk=sdk)

    def enabled_regions(self) -> tuple[str, ...]:
        """Discover regions enabled for the assumed customer account."""
        client = self._session.client(
            "ec2",
            region_name=self.authority.selected_regions[0],
            config=self._sdk.configuration(
                retries={"total_max_attempts": 1}, connect_timeout=5, read_timeout=20
            ),
        )
        try:
            response = client.describe_regions(AllRegions=False)
            values = response.get("Regions")
            if not isinstance(values, list) or len(values) > 64:
                raise AwsRejected("AWS enabled-region discovery returned an invalid result")
            regions = tuple(
                sorted(
                    value["RegionName"]
                    for value in values
                    if isinstance(value, dict)
                    and isinstance(value.get("RegionName"), str)
                    and value["RegionName"]
                )
            )
            if not regions or len(regions) != len(values) or len(set(regions)) != len(regions):
                raise AwsRejected("AWS enabled-region discovery returned an invalid result")
            return regions
        except self._sdk.request_errors:
            raise AwsRejected("AWS enabled-region discovery failed") from None
        finally:
            client.close()

    def read(self, region: str, token: str, capture: Callable[[bytes], None]) -> None:
        if region not in self.authority.selected_regions:
            raise AwsRejected("AWS region exceeds selected authority")
        client = self._session.client(
            "resourcegroupstaggingapi",
            region_name=region,
            config=self._sdk.configuration(
                retries={"total_max_attempts": 1}, connect_timeout=5, read_timeout=20
            ),
        )
        captured = False

        def before_parse(response_dict: dict[str, Any], **_: Any) -> None:
            nonlocal captured
            body = response_dict.get("body")
            if captured or not isinstance(body, bytes):
                raise AwsRejected("AWS transport did not supply one exact response body")
            if len(body) > self.authority.max_response_bytes:
                raise AwsRejected("AWS response exceeds custody byte budget")
            capture(body)
            captured = True

        client.meta.events.register("before-parse.*.GetResources", before_parse)
        try:
            client.get_resources(
                ResourcesPerPage=self.authority.page_size,
                ResourceTypeFilters=list(self.authority.selected_resource_types),
                **({"PaginationToken": token} if token else {}),
            )
        except self._sdk.request_errors:
            if not captured:
                raise AwsRejected("AWS request failed before custody; retry explicitly") from None
            # Provider error bytes are already custodied; replay rejects them without advancing.
        finally:
            client.close()
        if not captured:
            raise AwsRejected("AWS transport supplied no response bytes")


class AwsCheckpointV1(Contract):
    authority_digest: Digest
    run_id: Annotated[str, Field(pattern=r"^[a-z0-9_-]{1,80}$")]
    captured_at: AwareDatetime
    region_index: Annotated[int, Field(ge=0)] = 0
    page_index: Annotated[int, Field(ge=0)] = 0
    token: Annotated[str, Field(max_length=8192)] = ""
    token_digests: tuple[Digest, ...] = ()
    seen_resources: tuple[tuple[Text, Digest], ...] = ()
    done: bool = False


class AwsCheckpointStore(Protocol):
    def advance(self, previous: AwsCheckpointV1, successor: AwsCheckpointV1) -> None: ...


class AwsTaggedResourceV1(Contract):
    arn: Text
    tags: tuple[tuple[str, str], ...]


class AwsControlV1(Contract):
    schema_version: Literal["aws-native-control-v1"] = "aws-native-control-v1"
    authority_digest: Digest
    raw_digest: Digest
    raw_object_key: Text
    tenant_id: Text
    source_instance_id: Text
    connector_installation_id: Text
    installation_generation: int
    required_compartments: frozenset[Text]
    region: Region
    resources: tuple[AwsTaggedResourceV1, ...]
    disposition: Literal["tagged_resources_pending_canonical_mapping"] = (
        "tagged_resources_pending_canonical_mapping"
    )
    inventory_complete: Literal[False] = False
    deletion_authority: Literal[False] = False
    history_complete: Literal[False] = False


class AwsStepV1(Contract):
    checkpoint: AwsCheckpointV1
    custody: RawCustodyReceiptV3
    control: AwsControlV1


def activate_after_canary(authority: AwsInstallationV1, step: AwsStepV1) -> AwsInstallationV1:
    """Explicit operator action: return a new generation for authoritative config persistence.

    No worker, schedule or canonical writer is started. The activated generation needs a fresh
    checkpoint and newly verified STS client; the disabled canary cannot be resumed as production.
    """
    digest = authority_digest(authority)
    if (
        authority.enabled
        or step.control.authority_digest != digest
        or step.checkpoint.authority_digest != digest
        or step.checkpoint.page_index != 1
        or step.control.region != authority.selected_regions[0]
        or step.control.raw_digest != step.custody.page_digest
        or step.control.raw_object_key != step.custody.object_receipt.object_key
        or step.custody.installation_generation != authority.installation_generation
    ):
        raise AwsRejected(
            "AWS activation requires a successful canary for the current disabled scope"
        )
    values = authority.model_dump()
    values.update(enabled=True, installation_generation=authority.installation_generation + 1)
    return AwsInstallationV1.model_validate(values)


class _Page(Contract):
    installation_generation: int
    raw_response: bytes
    raw_digest: str


def _command(authority: AwsInstallationV1, checkpoint: AwsCheckpointV1) -> RawCaptureCommandV3:
    identity = f"{checkpoint.authority_digest}:{checkpoint.run_id}:{checkpoint.page_index}"
    return RawCaptureCommandV3(
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        capture_id=hashlib.sha256(identity.encode()).hexdigest()[:32],
        captured_at=checkpoint.captured_at,
        ingress_kind="native_poll",
        resource_kind="aws_tagged_resources",
        resource_id="selected-tagged-resources",
        stream_name="fyralis.v1.raw.aws",
    )


def aws_capture_command_v1(
    authority: AwsInstallationV1, checkpoint: AwsCheckpointV1
) -> RawCaptureCommandV3:
    """Return the restart-stable command for one selected tagged-resource page."""

    return _command(authority, checkpoint)


def _validate_checkpoint(authority: AwsInstallationV1, checkpoint: AwsCheckpointV1) -> None:
    if checkpoint.authority_digest != authority_digest(authority):
        raise AwsRejected("AWS checkpoint authority changed; start a newly approved run")
    if (
        checkpoint.done
        or checkpoint.region_index >= len(authority.selected_regions)
        or checkpoint.page_index >= authority.max_pages
    ):
        raise AwsRejected("AWS run complete or page budget exhausted")


def _object(value: object) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise AwsRejected("AWS unsupported response shape")
    return value


def _json(raw: bytes) -> dict[str, Any]:
    def pairs(items: list[tuple[str, object]]) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in items:
            if key in result:
                raise AwsRejected("AWS duplicate JSON key")
            result[key] = value
        return result

    try:
        return _object(json.loads(raw, object_pairs_hook=pairs))
    except (ValueError, UnicodeDecodeError, RecursionError):
        raise AwsRejected("AWS malformed JSON; raw response parked for correction") from None


def replay_control(
    authority: AwsInstallationV1,
    checkpoint: AwsCheckpointV1,
    raw: bytes,
    *,
    expected_digest: str,
) -> tuple[AwsControlV1, AwsCheckpointV1]:
    """Credential-free, deterministic page replay; absence never asserts deletion."""
    _validate_checkpoint(authority, checkpoint)
    digest = hashlib.sha256(raw).hexdigest()
    if digest != expected_digest or len(raw) > authority.max_response_bytes:
        raise AwsRejected("AWS raw digest or byte budget mismatch")
    payload = _json(raw)
    if "__type" in payload:
        raise AwsRejected(
            "AWS provider refused page; verify role/quota or restart expired pagination "
            "in a new run"
        )
    if set(payload) - {"PaginationToken", "ResourceTagMappingList"}:
        raise AwsRejected("AWS unsupported response fields")
    mappings = payload.get("ResourceTagMappingList")
    token = payload.get("PaginationToken", "")
    if token is None:
        token = ""
    if not isinstance(mappings, list) or len(mappings) > authority.page_size:
        raise AwsRejected("AWS missing resource inventory or page item budget exceeded")
    if not isinstance(token, str) or len(token) > 8192:
        raise AwsRejected("AWS malformed pagination token")
    region = authority.selected_regions[checkpoint.region_index]
    resources: dict[str, AwsTaggedResourceV1] = {}
    seen = dict(checkpoint.seen_resources)
    for value in mappings:
        mapping = _object(value)
        if set(mapping) != {"ResourceARN", "Tags"}:
            raise AwsRejected("AWS unsupported resource mapping")
        arn = mapping["ResourceARN"]
        if not isinstance(arn, str):
            raise AwsRejected("AWS malformed resource ARN")
        fields = arn.split(":", 5)
        if (
            len(fields) != 6
            or fields[:2] != ["arn", "aws"]
            or (fields[3] != region or fields[4] != authority.account_id)
        ):
            raise AwsRejected("AWS resource escaped selected account/region")
        service, identifier = fields[2], fields[5]
        resource_type = identifier.split("/", 1)[0].split(":", 1)[0]
        if f"{service}:{resource_type}" not in authority.selected_resource_types:
            raise AwsRejected("AWS resource escaped selected capability family")
        tags = mapping["Tags"]
        if not isinstance(tags, list) or len(tags) > 50:
            raise AwsRejected("AWS malformed or oversized tags")
        tag_map: dict[str, str] = {}
        for value in tags:
            tag = _object(value)
            if (
                set(tag) != {"Key", "Value"}
                or any(
                    not isinstance(tag[key], str) or len(tag[key]) > 1024
                    for key in ("Key", "Value")
                )
                or tag["Key"] in tag_map
            ):
                raise AwsRejected("AWS malformed or duplicate tag")
            tag_map[tag["Key"]] = tag["Value"]
        resource = AwsTaggedResourceV1(arn=arn, tags=tuple(sorted(tag_map.items())))
        if arn in resources and resources[arn] != resource:
            raise AwsRejected("AWS conflicting duplicate resource")
        resource_digest = hashlib.sha256(_canonical(resource.model_dump(mode="json"))).hexdigest()
        if arn in seen and seen[arn] != resource_digest:
            raise AwsRejected("AWS resource changed during pagination; reconcile in a new run")
        if arn not in seen:
            resources[arn] = resource
    token_digest = hashlib.sha256(token.encode()).hexdigest()
    if token and token_digest in checkpoint.token_digests:
        raise AwsRejected("AWS pagination cycle; restart reconciliation in a new run")
    next_region = checkpoint.region_index if token else checkpoint.region_index + 1
    successor = checkpoint.model_copy(
        update={
            "region_index": next_region,
            "page_index": checkpoint.page_index + 1,
            "token": token,
            "token_digests": (*checkpoint.token_digests, token_digest) if token else (),
            "seen_resources": tuple(
                sorted(
                    (
                        seen
                        | {
                            arn: hashlib.sha256(
                                _canonical(resource.model_dump(mode="json"))
                            ).hexdigest()
                            for arn, resource in resources.items()
                        }
                    ).items()
                )
            ),
            "done": next_region == len(authority.selected_regions),
        }
    )
    control = AwsControlV1(
        authority_digest=checkpoint.authority_digest,
        raw_digest=digest,
        raw_object_key=raw_object_key_v3(_command(authority, checkpoint)),
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        required_compartments=authority.required_compartments,
        region=region,
        resources=tuple(resources[key] for key in sorted(resources)),
    )
    return control, successor


def capture_next(
    authority: AwsInstallationV1,
    checkpoint: AwsCheckpointV1,
    *,
    client: AwsNativeReadPort,
    objects: RawObjectStore,
    reader: RawObjectReader,
    broker: RawBroker,
    checkpoints: AwsCheckpointStore,
    current_authority: Callable[[], AwsInstallationV1],
    canary: bool = False,
) -> AwsStepV1:
    _validate_checkpoint(authority, checkpoint)
    digest = authority_digest(authority)
    if (not authority.enabled and not canary) or client.authority_digest != digest:
        raise AwsRejected("AWS disabled or mismatched client authority")
    if authority_digest(current_authority()) != digest:
        raise AwsRejected("AWS authority changed before read")
    # The explicit disabled canary is one regional page, never a pagination/discovery sweep.
    if canary and checkpoint.page_index != 0:
        raise AwsRejected("AWS canary page budget exhausted; review receipt before activation")
    command = _command(authority, checkpoint)
    captured: tuple[bytes, RawCustodyReceiptV3] | None = None

    def seal(raw: bytes) -> None:
        nonlocal captured
        if captured is not None or len(raw) > authority.max_response_bytes:
            raise AwsRejected("AWS duplicate capture or byte budget exceeded")
        page = _Page(
            installation_generation=authority.installation_generation,
            raw_response=raw,
            raw_digest=hashlib.sha256(raw).hexdigest(),
        )
        receipt = capture_raw_page_v3(command, page, objects=objects, broker=broker)
        captured = raw, receipt

    try:
        raw = reader.read(raw_object_key_v3(command))
    except (KeyError, RawObjectMissing):
        client.read(authority.selected_regions[checkpoint.region_index], checkpoint.token, seal)
    else:
        seal(raw)
    if captured is None:
        raise AwsRejected("AWS transport did not confirm exact raw custody")
    raw, receipt = captured
    control, successor = replay_control(
        authority, checkpoint, raw, expected_digest=receipt.page_digest
    )
    if authority_digest(current_authority()) != digest:
        raise AwsRejected("AWS authority changed before checkpoint")
    checkpoints.advance(checkpoint, successor)
    return AwsStepV1(checkpoint=successor, custody=receipt, control=control)


def control_output(control: AwsControlV1) -> NormalizationOutputV1:
    value = control.model_dump(mode="json")
    value["required_compartments"] = sorted(control.required_compartments)
    payload = _canonical(value)
    return NormalizationOutputV1(
        stream_name="fyralis.v1.control.aws",
        kind=NormalizationOutputKindV1.CONTROL,
        message_key=hashlib.sha256(payload).hexdigest(),
        payload=payload,
    )


def _evidence_output(
    authority: AwsInstallationV1,
    resource: AwsTaggedResourceV1,
    *,
    message: RawCaptureMessageV3,
    delivery: RawDeliveryV1,
) -> NormalizationOutputV1:
    if not authority.enabled:
        raise AwsRejected("AWS canonical candidates require an active current authority")
    installation = TrustedSourceAuthorityV1(
        active=True,
        tenant_id=authority.tenant_id,
        source_instance_id=authority.source_instance_id,
        connector_installation_id=authority.connector_installation_id,
        installation_generation=authority.installation_generation,
        source_type="aws",
    )
    resource_bytes = _canonical(resource.model_dump(mode="json"))
    resource_digest = hashlib.sha256(resource_bytes).hexdigest()
    source_item_key = f"aws:tagged-resource:{resource.arn}"
    # Order observations by the timestamp sealed in raw custody, never by replay time.
    # AWS supplies no resource change timestamp. Equal-time different observations conflict.
    observed_at = message.captured_at.astimezone(UTC)
    observed = observed_at - datetime(1970, 1, 1, tzinfo=UTC)
    observation_order = (
        observed.days * 86_400 + observed.seconds
    ) * 1_000_000 + observed.microseconds
    revision_key = f"aws-tagged-resource-v2:{observation_order}:{resource_digest}"
    command = derive_evidence_append_command_assertion_v1(
        installation,
        source_item_key=source_item_key,
        revision_key=revision_key,
    )
    tags = "\n".join(f"Tag {key}: {value}" for key, value in resource.tags)
    content = f"AWS tagged resource\nARN: {resource.arn}"
    if tags:
        content = f"{content}\n{tags}"
    envelope = NormalizedEnvelopeV1(
        EvidenceSnapshotEnvelopeV1(
            schema_version=1,
            record_kind=NormalizedRecordKindV1.EVIDENCE_SNAPSHOT,
            authority_assertion=AuthorityAssertionV1(
                tenant_id=authority.tenant_id,
                source_instance_id=authority.source_instance_id,
                connector_installation_id=authority.connector_installation_id,
                installation_generation=authority.installation_generation,
                source_type="aws",
            ),
            raw_lineage=RawLineageV1(
                raw_object_key=message.object_key,
                raw_content_digest_algorithm="sha256",
                raw_content_digest=message.object_content_digest,
                raw_topic=message.stream_name,
                partition=delivery.partition,
                offset=delivery.offset,
                ingress_kind=message.ingress_kind,
                delivery_id=None,
            ),
            producer_versions=ProducerVersionsV1(
                connector_version="aws-native-v1",
                parser_version="aws-tagged-resource-v1",
                normalizer_version="aws-evidence-v2",
            ),
            command_domain=APPEND_COMMAND_DOMAIN_V1,
            command_id_assertion=str(command.command_id),
            normalized_at=message.captured_at,
            payload=EvidenceSnapshotPayloadV1(
                operation="upsert_snapshot",
                source_item_key=source_item_key,
                revision_key=revision_key,
                predecessor_revision_key=None,
                revision_order=observation_order,
                revision_capability=FULL_SNAPSHOT_TOTAL_ORDER_V1,
                kind=DOCUMENT_EVIDENCE_KIND_V1,
                content=content,
                source_created_at=None,
                source_updated_at=None,
                author_locator=None,
                source_locator=resource.arn,
                access_assertion=AccessAssertionV1(
                    tenant_id=authority.tenant_id,
                    required_compartments=authority.required_compartments,
                ),
                attributes=(
                    ("aws_account_id", authority.account_id),
                    ("aws_revision_order_basis", "acquisition_observation_time"),
                    ("aws_observed_at", observed_at.isoformat()),
                    ("aws_authority_digest", authority_digest(authority)),
                    ("aws_region", resource.arn.split(":", 5)[3]),
                    ("aws_resource_arn", resource.arn),
                    ("ingestion_access_mode", "aws_installation_compartments_v1"),
                ),
                primary_object_claim=SourceGroundedPrimaryObjectClaimV1(
                    claim_kind="source_grounded_primary_object",
                    relationship="resource_is_aws_tagged_resource",
                    object_kind="other",
                    reference_namespace="aws.resource.arn",
                    reference_value=resource.arn,
                ),
            ),
        )
    )
    payload = serialize_normalized_envelope_v1(envelope)
    return NormalizationOutputV1(
        stream_name="fyralis.v1.normalized.aws",
        kind=NormalizationOutputKindV1.NORMALIZED_ENVELOPE,
        message_key=hashlib.sha256(payload).hexdigest(),
        payload=payload,
    )


class AwsRawNormalizerV1:
    """Trusted raw replay into controls and active-authority canonical candidates."""

    def __init__(self, authority: AwsInstallationV1, checkpoint: AwsCheckpointV1) -> None:
        self.authority = authority
        self.checkpoint = checkpoint

    def __call__(
        self,
        message: RawCaptureMessage,
        raw_page: bytes,
        delivery: RawDeliveryV1,
    ) -> tuple[NormalizationOutputV1, ...]:
        expected = _command(self.authority, self.checkpoint)
        if (
            not isinstance(message, RawCaptureMessageV3)
            or any(getattr(message, name) != value for name, value in expected.model_dump().items())
            or message.stream_name != delivery.stream_name
        ):
            raise AwsRejected("AWS raw normalization authority mismatch")
        control, _ = replay_control(
            self.authority,
            self.checkpoint,
            raw_page,
            expected_digest=message.object_content_digest,
        )
        if control.raw_object_key != message.object_key:
            raise AwsRejected("AWS raw object identity mismatch")
        candidates = (
            tuple(
                _evidence_output(self.authority, resource, message=message, delivery=delivery)
                for resource in control.resources
            )
            if self.authority.enabled
            else ()
        )
        return (*candidates, control_output(control))
