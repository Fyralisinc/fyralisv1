from fyralis.entity_resolution.scenario_ai import (
    ScenarioAICluster,
    ScenarioAIMention,
    ScenarioAIModelOutput,
    ScenarioAIRecord,
    _validate_output,
)
from fyralis.objects import ObjectKind


def test_cannot_link_constraint_blocks_otherwise_qualified_cluster() -> None:
    records = tuple(
        ScenarioAIRecord(
            record_id=index,
            source_type=source,
            source_instance=source,
            source_item=f"item-{index}",
            content=surface,
        )
        for index, (source, surface) in enumerate(
            (("slack", "Stripe"), ("jira", "Production Stripe"), ("github", "Stripe")),
            start=1,
        )
    )
    output = ScenarioAIModelOutput(
        mentions=tuple(
            ScenarioAIMention(
                record_id=record.record_id,
                surface=record.content,
                object_kind=ObjectKind.SYSTEM,
                cluster_key="stripe",
            )
            for record in records
        ),
        clusters=(
            ScenarioAICluster(
                cluster_key="stripe",
                canonical_name="Stripe",
                object_kind=ObjectKind.SYSTEM,
            ),
        ),
    )

    _, clusters, _ = _validate_output(
        records,
        output,
        (("Stripe", "Production Stripe"),),
    )

    assert clusters[0].state == "conflict"
    assert clusters[0].constraint_conflicts == ("Stripe != Production Stripe",)
