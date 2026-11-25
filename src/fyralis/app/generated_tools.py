"""Qualified integer programs use existing artifacts and the native tool registry."""

from collections.abc import Mapping
from dataclasses import replace
from typing import Annotated, Literal, cast

from pydantic import Field, model_validator

from fyralis.foundation import AccessLabel, Contract
from fyralis.tools import (
    ArtifactRef,
    ArtifactStore,
    ToolBinding,
    ToolContext,
    ToolRef,
    ToolRejected,
    ToolResource,
)
from fyralis.tools.wasm import QualifiedWasm, WasmCandidate, WasmFixture, qualify_wasm, wasm_binding

Key = Annotated[str, Field(min_length=1, max_length=200)]
Integer = Annotated[int, Field(ge=-(2**63), le=2**63 - 1)]
QUALIFY = ToolRef(tool_id="tool.wasm.qualify", version=1)


class IntegerQualificationCase(Contract):
    values: tuple[Integer, ...] = Field(min_length=1, max_length=16)
    expected: Integer


class IntegerQualificationProfile(Contract):
    profile_id: Key
    tool: ToolRef
    description: Key
    cases: tuple[IntegerQualificationCase, ...] = Field(min_length=3, max_length=32)

    @model_validator(mode="after")
    def independent_cases(self) -> "IntegerQualificationProfile":
        if not self.tool.tool_id.startswith("generated."):
            raise ValueError("Generated integer profiles require an explicit generated.* version")
        if len({c.values for c in self.cases}) < 3 or len({c.expected for c in self.cases}) < 2:
            raise ValueError("Independent integer qualification requires contrasting fixed cases")
        return self


class IntegerToolInstallation(Contract):
    source: ArtifactRef
    profile_id: Key
    resources: tuple[Key, ...] = Field(min_length=1, max_length=64)
    enabled: bool = True


class IntegerQualificationInput(Contract):
    source: ArtifactRef
    profile_id: Key


class IntegerQualificationOutput(Contract):
    source: ArtifactRef
    profile_id: Key
    tool: ToolRef
    artifact_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    fixture_sha256: Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
    case_count: Annotated[int, Field(ge=3, le=32)]
    valid: Literal[True] = True


def _qualified(
    store: ArtifactStore,
    ctx: ToolContext,
    source: ArtifactRef,
    profile: IntegerQualificationProfile,
) -> QualifiedWasm:
    raw = store.read(ctx.principal, source)
    if source.media_type != "application/json" or len(raw) > 32000:
        raise ToolRejected(
            "candidate_format", "Use one bounded JSON integer-tool candidate artifact."
        )
    try:
        candidate = WasmCandidate.model_validate_json(raw)
        if candidate.tool != profile.tool:
            raise ValueError(
                f"Use the reviewed target {profile.tool.tool_id} v{profile.tool.version}"
            )
        return qualify_wasm(
            candidate, tuple(WasmFixture(c.values, c.expected) for c in profile.cases)
        )
    except ValueError as error:
        raise ToolRejected("candidate_not_qualified", str(error)[:1500]) from None


def integer_qualification_bindings(
    connection_id: str, store: ArtifactStore, profiles: tuple[IntegerQualificationProfile, ...]
) -> tuple[ToolBinding, ...]:
    installed = {p.profile_id: p for p in profiles}
    if len(installed) != len(profiles):
        raise ValueError("Use unique integer profile identities")
    if not profiles:
        return ()

    def profile(value: Contract) -> IntegerQualificationProfile:
        args = cast(IntegerQualificationInput, value)
        found = installed.get(args.profile_id)
        if found is None:
            raise ToolRejected(
                "qualification_profile_missing", "Choose an installed independent integer profile."
            )
        return found

    def resolve(ctx: ToolContext, value: Contract) -> tuple[ToolResource, ...]:
        profile(value)
        source = cast(IntegerQualificationInput, value).source
        return (
            ToolResource(
                connection_id=connection_id,
                resource_id=source.resource_id,
                role="input",
                label=store.manifest(ctx.principal, source).access,
                revision=source.sha256,
            ),
        )

    def run(ctx: ToolContext, value: Contract) -> IntegerQualificationOutput:
        args = cast(IntegerQualificationInput, value)
        fixed = profile(value)
        proof = _qualified(store, ctx, args.source, fixed)
        return IntegerQualificationOutput(
            source=args.source,
            profile_id=fixed.profile_id,
            tool=fixed.tool,
            artifact_sha256=proof.artifact_sha256,
            fixture_sha256=proof.fixture_sha256,
            case_count=len(fixed.cases),
            valid=True,
        )

    def authorize(ctx: ToolContext, value: Contract, output: Contract) -> bool:
        args = cast(IntegerQualificationInput, value)
        expected = run(ctx, args)
        return expected == output

    description = "Check integer candidate with independent profiles: " + ", ".join(installed)
    if len(description) > 200:
        raise ValueError("Narrow installed integer profile identifiers to fit native disclosure")
    return (
        ToolBinding(
            QUALIFY,
            description,
            "read",
            connection_id,
            IntegerQualificationInput,
            IntegerQualificationOutput,
            resolve,
            run,
            authorize_output=authorize,
            output_is_current=lambda ctx, args, out: store.is_current(
                ctx.principal, cast(IntegerQualificationInput, args).source
            ),
            authoritative_output_currentness=True,
        ),
    )


def installed_integer_binding(
    connection_id: str,
    store: ArtifactStore,
    entry: IntegerToolInstallation,
    profile: IntegerQualificationProfile,
    ctx: ToolContext,
    resources: Mapping[str, AccessLabel],
) -> ToolBinding:
    proof = _qualified(store, ctx, entry.source, profile)
    if entry.profile_id != profile.profile_id or not set(entry.resources) <= resources.keys():
        raise ValueError("Integer installation must retain its exact profile and native scopes")
    binding = wasm_binding(proof, connection_id, {r: resources[r] for r in entry.resources})

    def resolve(context: ToolContext, args: Contract) -> tuple[ToolResource, ...]:
        store.read(context.principal, entry.source)
        code = ToolResource(
            connection_id=connection_id,
            resource_id=entry.source.resource_id,
            role="input",
            label=store.manifest(context.principal, entry.source).access,
            revision=entry.source.sha256,
        )
        return tuple(dict.fromkeys((*binding.resolve(context, args), code)))

    return replace(binding, description=profile.description, resolve=resolve)
