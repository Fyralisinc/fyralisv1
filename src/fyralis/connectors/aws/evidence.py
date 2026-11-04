from fyralis.connectors.mcp import McpIngestionError
from fyralis.evidence import EvidenceCandidate, EvidenceKind
from fyralis.foundation import AccessLabel

from .types import AwsMcpAuthorityV1, AwsNormalizedRecordV1, AwsRecordKind


def aws_evidence_candidate_v1(
    authority: AwsMcpAuthorityV1,
    record: AwsNormalizedRecordV1,
) -> EvidenceCandidate:
    generic = authority.generic
    if record.account_id != authority.account_id or record.region not in authority.regions:
        raise McpIngestionError("AWS normalized record escaped account or region authority")
    try:
        stack = authority.stack(record.stack_id)
    except ValueError as error:
        raise McpIngestionError("AWS normalized record escaped selected stack authority") from error
    if record.stack_name != stack.stack_name:
        raise McpIngestionError("AWS normalized record changed selected stack identity")
    if record.kind is AwsRecordKind.STACK_RESOURCE:
        logical_id = record.source_item_key.rsplit("/", 1)[-1]
        if logical_id not in stack.resource_logical_ids:
            raise McpIngestionError("AWS normalized resource escaped selected authority")
    kind = EvidenceKind.EVENT if record.kind is AwsRecordKind.STACK_EVENT else EvidenceKind.DOCUMENT
    return EvidenceCandidate(
        tenant_id=generic.tenant_id,
        source_instance_id=generic.source_instance_id,
        source_item_key=record.source_item_key,
        revision_key=record.revision_key,
        kind=kind,
        content=record.content,
        source_created_at=record.source_created_at,
        source_updated_at=record.source_updated_at,
        source_locator=f"aws://{record.account_id}/{record.region}/{record.source_item_key}",
        access=AccessLabel(
            tenant_id=generic.tenant_id,
            required_compartments=authority.required_compartments,
        ),
        attributes=(
            ("aws_account_id", record.account_id),
            ("aws_region", record.region),
            ("aws_stack_id", record.stack_id),
            ("aws_record_kind", record.kind.value),
            ("aws_payload_digest", record.payload_digest),
        ),
    )
