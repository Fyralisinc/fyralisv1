import json

from fyralis.connectors.mcp import McpIngestionError
from fyralis.evidence import EvidenceCandidate, EvidenceKind
from fyralis.foundation import AccessLabel

from .collectors import aws_collector_v2
from .types import AwsCoverageReceiptV2, AwsMcpAuthorityV2, AwsObservationV2


def aws_evidence_candidate_v2(
    authority: AwsMcpAuthorityV2,
    coverage: AwsCoverageReceiptV2,
    observation: AwsObservationV2,
) -> EvidenceCandidate:
    generic = authority.generic
    try:
        profile = authority.account(observation.profile_name, observation.account_id)
    except ValueError as error:
        raise McpIngestionError("AWS observation escaped profile/account authority") from error
    collector = aws_collector_v2(observation.collector_id)
    if collector.scope.value == "regional" and observation.region_name in profile.excluded_regions:
        raise McpIngestionError("AWS observation escaped an excluded region")
    if (
        observation.collector_id in profile.excluded_collectors
        or observation.service_name in profile.excluded_services
    ):
        raise McpIngestionError("AWS observation escaped an explicit source exclusion")
    if (
        coverage.installation_generation != generic.installation_generation
        or coverage.observed_at != observation.observed_at
        or observation.coverage_key not in coverage.observed_keys
        or observation.coverage_key in coverage.excluded_keys
        or observation.coverage_key in coverage.inaccessible_keys
        or observation.coverage_key in coverage.unsupported_keys
    ):
        raise McpIngestionError("AWS observation lacks current observed coverage")
    content = json.dumps(
        observation.payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return EvidenceCandidate(
        tenant_id=generic.tenant_id,
        source_instance_id=generic.source_instance_id,
        source_item_key=observation.source_item_key,
        revision_key=observation.payload_digest,
        kind=EvidenceKind.DOCUMENT,
        content=content,
        source_created_at=None,
        source_updated_at=observation.observed_at,
        source_locator=(
            f"aws://{observation.account_id}/{observation.region_name}/"
            f"{observation.service_name}/{observation.operation_name}"
        ),
        access=AccessLabel(
            tenant_id=generic.tenant_id,
            required_compartments=authority.required_compartments,
        ),
        attributes=(
            ("aws_account_id", observation.account_id),
            ("aws_profile_name", observation.profile_name),
            ("aws_region", observation.region_name),
            ("aws_collector_id", observation.collector_id),
            ("aws_service", observation.service_name),
            ("aws_operation", observation.operation_name),
            ("aws_payload_digest", observation.payload_digest),
        ),
    )
