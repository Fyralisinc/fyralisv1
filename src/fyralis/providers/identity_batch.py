"""Model-facing source-ordered shared identity tool envelopes."""

from typing import Any

from pydantic import Field

from fyralis.foundation import Contract
from fyralis.objects import IdentityModelOutput


class IdentitySourceDecisions(Contract):
    source: str
    decisions: IdentityModelOutput
    withdrawal_reason: str | None = Field(
        default=None,
        min_length=1,
        description="Explicit reason for withdrawing all or some previously pending proposals; "
        "null otherwise. It grants no identity binding.",
    )


class IdentityBatchDecisions(Contract):
    sources: tuple[IdentitySourceDecisions, ...] = Field(max_length=8)
    finish: bool = True


class IdentitySourceLookup(Contract):
    source: str
    names: tuple[str, ...] = Field(min_length=1, max_length=8)


class IdentityBatchLookup(Contract):
    sources: tuple[IdentitySourceLookup, ...] = Field(min_length=1, max_length=8)


def joint_identity_schema(schema: dict[str, Any]) -> dict[str, Any]:
    """Extend only the batch terminal envelope; tool and semantic contracts stay unchanged."""
    for variant in schema["properties"]["response"]["anyOf"]:
        if "objects" in variant["properties"]:
            variant["properties"]["objects"]["items"]["properties"]["object"] = {
                "type": "string",
                "minLength": 1,
            }
            variant["properties"]["open_investigations"]["items"]["properties"]["focus_objects"][
                "items"
            ] = {"type": "string", "minLength": 1}
            goals = variant["properties"].get("goal_updates")
            if goals is not None:
                for update in goals["items"]["anyOf"]:
                    fields = update["properties"]
                    if fields["owner"].get("type") != "null":
                        fields["owner"] = {"type": "string", "minLength": 1}
                    fields["grounded_objects"]["items"] = {"type": "string", "minLength": 1}
    identity = IdentityBatchDecisions.model_json_schema()

    def strict(node: object) -> None:
        if isinstance(node, dict):
            node.pop("default", None)
            if "properties" in node:
                node["required"] = list(node["properties"])
                node["additionalProperties"] = False
            for value in node.values():
                strict(value)
        elif isinstance(node, list):
            for value in node:
                strict(value)

    strict(identity)
    identity["properties"]["finish"] = {"type": "boolean", "const": True}
    schema["$defs"] = identity.pop("$defs")
    schema["properties"]["identity_batch"] = {"anyOf": [identity, {"type": "null"}]}
    schema["required"].append("identity_batch")
    return schema
