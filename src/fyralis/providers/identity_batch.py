"""Model-facing source-ordered shared identity tool envelopes."""

from typing import Any, Literal

from pydantic import Field, model_validator

from fyralis.foundation import Contract
from fyralis.objects import (
    IdentityModelOutput,
    IdentitySupport,
    IdentityValidationError,
    ObjectKind,
)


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
    # A frozen company batch may contain up to 100 sources; the host still checks
    # unique issued references and commits them in source order.
    sources: tuple[IdentitySourceDecisions, ...] = Field(max_length=100)
    finish: bool = True


def creation_local_id(source: str, value: str) -> str:
    """Use one source-local spelling at precheck and canonical conversion."""
    local = value.removeprefix(f"{source}/")
    if not local or "/" in local:
        raise IdentityValidationError("creation local reference must belong to its source")
    return local


class IdentityWireMention(Contract):
    """The host locates a mention in an issued passage or a legacy quote."""

    text: str = Field(min_length=1)
    passage: str | None = Field(default=None, min_length=1)
    quote: str | None = Field(default=None, min_length=1)
    occurrence: int | None = Field(default=None, ge=1)
    choice: str | None = Field(default=None, min_length=1, exclude_if=lambda value: value is None)

    @model_validator(mode="after")
    def anchored(self) -> "IdentityWireMention":
        if self.passage is not None and self.quote is not None:
            raise ValueError("select a passage or provide a legacy quote, not both")
        if self.choice is not None and (self.passage is None or self.occurrence is not None):
            raise ValueError("a mention choice needs its issued passage, without occurrence")
        if self.passage is None and self.quote is None and self.occurrence is None:
            raise ValueError("identity mention requires a source quote or occurrence, or passage")
        return self


class IdentityWireProposal(Contract):
    action: Literal["match", "create", "ambiguous", "unresolved", "not_entity"]
    mention: IdentityWireMention
    targets: tuple[str, ...] = ()
    local_id: str | None = None
    name: str | None = None
    kind: ObjectKind | None = None
    support: tuple[IdentitySupport, ...] = ()
    reason: str = Field(min_length=1)
    author_fallback: bool = False
    distinct_from: tuple[str, ...] = ()


class IdentityWireOutput(Contract):
    proposals: tuple[IdentityWireProposal, ...] = Field(max_length=100)


class IdentityWireSourceDecisions(Contract):
    source: str
    decisions: IdentityWireOutput
    withdrawal_reason: str | None = Field(default=None, min_length=1)


class IdentityWireBatchDecisions(Contract):
    """Canonical selector envelope, also decoding saved quote/occurrence proposals."""

    sources: tuple[IdentityWireSourceDecisions, ...] = Field(max_length=100)
    finish: bool = True


def identity_wire_model_schema() -> dict[str, Any]:
    """Current model choices; canonical validators still decode historical proposals."""
    schema = IdentityWireBatchDecisions.model_json_schema()
    mention = schema["$defs"]["IdentityWireMention"]
    mention["properties"] = {
        "text": {"type": "string", "minLength": 1},
        "passage": {"type": "string", "minLength": 1},
        "choice": {"type": "string", "minLength": 1},
    }
    mention["required"] = ["text", "passage"]
    # The optional incremental adapter retains explicit finish=False prefix
    # intent. Atomic joint issuance removes its operation-fixed finish=True in
    # native_joint_wire.schema instead of changing this distinct operation.
    return schema


class IdentitySourceLookup(Contract):
    source: str
    names: tuple[str, ...] = Field(min_length=1, max_length=12)
    questions: tuple[str, ...] = Field(
        default=(),
        max_length=8,
        exclude_if=lambda value: not value,
        description="Exact existing State questions to read for the named Objects, "
        "even if their current answer does not match this source's topic.",
    )


class IdentityBatchLookup(Contract):
    sources: tuple[IdentitySourceLookup, ...] = Field(min_length=1, max_length=12)

    @model_validator(mode="after")
    def bounded_total_names(self) -> "IdentityBatchLookup":
        # Redistribute the old 8 x 8 ceiling so a source with eleven names or a
        # ten-source request does not force another model round.
        if sum(len(source.names) for source in self.sources) > 64:
            raise ValueError("lookup_objects accepts at most 64 source/name pairs")
        if sum(len(source.questions) for source in self.sources) > 8:
            raise ValueError("lookup_objects accepts at most eight exact State questions")
        if any(
            not question.strip() or len(question) > 200
            for source in self.sources
            for question in source.questions
        ):
            raise ValueError("State questions must contain 1..200 characters")
        return self


def joint_identity_schema(
    schema: dict[str, Any],
    *,
    allow_terminal_identity: bool = True,
    selector_mode: bool = False,
    passage_mode: bool = False,
) -> dict[str, Any]:
    """Extend the batch envelope without exposing unreachable terminal identity shapes."""
    if not allow_terminal_identity:
        schema["properties"]["identity_batch"] = {"type": "null"}
        schema["required"].append("identity_batch")
        return schema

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
                    if "contextual_objects" in fields:
                        fields["contextual_objects"]["items"] = {"type": "string", "minLength": 1}
    identity = (
        IdentityWireBatchDecisions.model_json_schema()
        if selector_mode
        else IdentityBatchDecisions.model_json_schema()
    )
    if selector_mode and not passage_mode:
        identity["$defs"]["IdentityWireMention"]["properties"].pop("passage")
        identity["$defs"]["IdentityWireMention"]["properties"].pop("choice")
    if passage_mode:
        mention = identity["$defs"]["IdentityWireMention"]["properties"]
        mention["passage"] = {"type": "string", "minLength": 1}
        mention["quote"] = {"type": "null"}
        # Canonical/saved decoding keeps historical occurrence numbers. The
        # native model schema below exposes only the host-issued choice.
        mention["occurrence"] = {
            "anyOf": [
                {"type": "integer", "minimum": 1},
                {"type": "null"},
            ]
        }
        mention["choice"] = {
            "anyOf": [
                {"type": "string", "minLength": 1},
                {"type": "null"},
            ]
        }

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
    if passage_mode:
        # Old saved proposals predate the optional choice field.
        identity["$defs"]["IdentityWireMention"]["required"].remove("choice")
    identity["properties"]["finish"] = {"type": "boolean", "const": True}
    schema["$defs"] = identity.pop("$defs")
    schema["properties"]["identity_batch"] = {"anyOf": [identity, {"type": "null"}]}
    schema["required"].append("identity_batch")
    return schema
