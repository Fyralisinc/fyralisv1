"""Shared scenario builders; contains no test cases."""

from datetime import timedelta

from fyralis.ingestion import NormalizedObservationV2


def _comment_copy(value: NormalizedObservationV2, ordinal: int) -> NormalizedObservationV2:
    payload = value.payload
    if payload.kind != "jira_comment":
        raise AssertionError("comment fixture required")
    updated_at = payload.updated_at + timedelta(seconds=ordinal)
    comment_id = str(30_001 + ordinal)
    revision = updated_at.isoformat(timespec="microseconds")
    data = value.model_dump(mode="python")
    data.update(
        provider_item_id=f"jira:comment:{comment_id}",
        provider_revision_id=revision,
        immutable_event_id=f"jira:comment:{comment_id}:{revision}",
        source_created_at=updated_at,
        source_updated_at=updated_at,
        payload=payload.model_copy(
            update={
                "comment_id": comment_id,
                "created_at": updated_at,
                "updated_at": updated_at,
            }
        ),
    )
    return NormalizedObservationV2.model_validate(data, strict=True)
