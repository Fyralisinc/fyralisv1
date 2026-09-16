"""Shared scenario builders; contains no test cases."""

from fyralis.foundation import AccessLabel, SourceInstanceId, TenantId
from fyralis.ingestion import (
    TrustedJiraAuthorityV1,
    TrustedJiraProjectAccessV1,
    TrustedSourceAuthorityV1,
)


def _authority(*, generation: int = 7) -> TrustedJiraAuthorityV1:
    tenant_id = TenantId("tenant-synthetic")
    return TrustedJiraAuthorityV1(
        installation=TrustedSourceAuthorityV1(
            active=True,
            tenant_id=tenant_id,
            source_instance_id=SourceInstanceId("jira:synthetic"),
            connector_installation_id="installation-synthetic",
            installation_generation=generation,
            source_type="jira",
        ),
        allowed_project_ids=frozenset({"10001"}),
        accepted_project_access=(
            TrustedJiraProjectAccessV1(
                project_id="10001",
                access=AccessLabel(
                    tenant_id=tenant_id,
                    required_compartments=frozenset({"jira.project:10001"}),
                ),
            ),
        ),
        native_signal_type=None,
    )
