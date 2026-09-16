"""Shared scenario builders; contains no test cases."""

from datetime import UTC, datetime
from pathlib import Path

from fyralis.connectors.runtime import (
    JiraTrialObservationSpoolV2,
    TrialCaptureAuthorityV1,
    TrialCaptureManifestV1,
)
from fyralis.ingestion import NormalizedObservationV2, deserialize_normalized_observation_v2

FIXTURES = (
    (Path(__file__).resolve().parents[2] / "tests/app/test_jira_trial_import_postgres.py").parents[
        1
    ]
    / "ingestion"
    / "fixtures"
    / "jira"
    / "trial_observation_v2"
)


def _observation(name: str) -> NormalizedObservationV2:
    return deserialize_normalized_observation_v2((FIXTURES / name).read_bytes().rstrip(b"\n"))


def _authority(value: NormalizedObservationV2, marker: str) -> TrialCaptureManifestV1:
    assertion = value.authority_assertion
    return TrialCaptureManifestV1(
        authority=TrialCaptureAuthorityV1(
            tenant_id=assertion.tenant_id,
            source_instance_id=assertion.source_instance_id,
            connector_installation_id=assertion.connector_installation_id,
            installation_generation=assertion.installation_generation,
            configuration_digest=marker * 64,
        ),
        source_type="jira",
        resource_ids=("10001",),
        receipt_digests=(marker * 64,),
        raw_object_digests=(marker * 64,),
        capture_digest=marker * 64,
    )


def _spool(
    root: Path,
    values: tuple[NormalizedObservationV2, ...],
    *,
    marker: str = "a",
    skips: tuple[str, ...] = (),
) -> JiraTrialObservationSpoolV2:
    spool = JiraTrialObservationSpoolV2(root, _authority(values[0], marker))
    for value in values:
        spool.stage(value)
    spool.seal(skips=skips, truncations=())
    return spool


def _replace(
    value: NormalizedObservationV2,
    *,
    tenant_id: str | None = None,
    issue_key: str | None = None,
    updated_at: datetime | None = None,
    actor_account_id: str | None = None,
    actor_display_name: str | None = None,
    source_instance_id: str | None = None,
) -> NormalizedObservationV2:
    data = value.model_dump(mode="python")
    authority_changes: dict[str, object] = {}
    if tenant_id is not None:
        authority_changes["tenant_id"] = tenant_id
    if source_instance_id is not None:
        authority_changes.update(
            source_instance_id=source_instance_id,
            connector_installation_id=f"installation:{source_instance_id}",
        )
    if authority_changes:
        data["authority_assertion"] = value.authority_assertion.model_copy(update=authority_changes)
    payload = value.payload
    changes: dict[str, object] = {}
    if issue_key is not None:
        changes["issue_key"] = issue_key
        data["subject_claim"] = value.subject_claim.model_copy(
            update={"display_name": f"{issue_key} Café deployment"}
        )
    if updated_at is not None:
        changes["updated_at"] = updated_at
        data["source_updated_at"] = updated_at
        revision = updated_at.astimezone(UTC).isoformat(timespec="microseconds")
        data["provider_revision_id"] = revision
        data["immutable_event_id"] = f"{value.provider_item_id}:{revision}"
    if actor_account_id is not None:
        if payload.kind != "jira_comment":
            raise AssertionError("actor replacement helper expects a comment")
        if payload.author is None:
            raise AssertionError("actor replacement helper expects an authored comment")
        author = payload.author.model_copy(
            update={
                "account_id": actor_account_id,
                "display_name": actor_display_name or payload.author.display_name,
            }
        )
        changes["author"] = author
        data["author_locator"] = f"jira:user:{actor_account_id}"
    data["payload"] = payload.model_copy(update=changes)
    return NormalizedObservationV2.model_validate(data, strict=True)
