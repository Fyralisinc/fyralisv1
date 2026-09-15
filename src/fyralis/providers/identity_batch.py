"""Model-facing source-ordered shared identity tool envelopes."""

from typing import Any

from pydantic import Field

from fyralis.foundation import Contract
from fyralis.objects import IdentityModelOutput
from fyralis.semantic_loop import SemanticTurnRequest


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


def resolve_initial_state(
    payload: dict[str, Any], result: dict[str, Any], turn: SemanticTurnRequest
) -> bytes:
    """Bind accepted creations in State owners and Investigation focus; parse normally afterward."""
    import json

    from fyralis.foundation import HandleKind
    from fyralis.retrieval import make_run_handle
    from fyralis.semantic_loop import reconciliation_request

    current = reconciliation_request(turn)
    objects = {item.object.token: item for item in current.objects}
    mappings = {
        f"{source}/{local}": make_run_handle(
            turn.context.tenant_id, turn.context.snapshot, HandleKind.OBJECT, identifier
        ).token
        for source, local_ids in result["local_to_object_ids"].items()
        for local, identifier in local_ids.items()
    }
    for row in payload["response"]["objects"]:
        if row["object"] in objects:
            # Issued owners retain ordinary existing-State reconciliation and validation.
            continue
        token = mappings.get(row["object"])
        if token is None or token not in objects or objects[token].beliefs:
            raise ValueError("joint State requires an accepted new Object with empty State")
        if row["remove"] or any(belief["belief"] is not None for belief in row["beliefs"]):
            raise ValueError("joint submission can only establish initial State")
        row["object"] = token
    for opening in payload["response"]["open_investigations"]:
        opening["focus_objects"] = [mappings.get(ref, ref) for ref in opening["focus_objects"]]
    # The ordinary parser checks every resulting focus against the issued Object catalog;
    # unresolved local names and invented handles remain invalid, and citations are never mapped.
    return json.dumps(payload).encode()
