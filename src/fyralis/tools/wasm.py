"""Qualified generated integer tools in a no-import, fuel-bounded WebAssembly instance.

No WASI, host callbacks, environment, filesystem or network is linked. Source validation and
Wasmtime itself are trusted infrastructure; fixtures establish only their named semantic cases.
"""

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Annotated, cast

import wasmtime
from pydantic import Field

from fyralis.foundation import AccessLabel, Contract
from fyralis.tools.contracts import ToolRef, ToolResource
from fyralis.tools.dispatch import ToolBinding, ToolContext, ToolRejected, canonical_json

Integer = Annotated[int, Field(ge=-(2**63), le=2**63 - 1)]


class WasmCandidate(Contract):
    tool: ToolRef
    description: str = Field(min_length=1, max_length=200)
    source_wat: str = Field(min_length=1, max_length=16_000)
    arity: int = Field(ge=1, le=16)


class IntegerInput(Contract):
    resource_id: str = Field(min_length=1, max_length=200)
    values: tuple[Integer, ...] = Field(min_length=1, max_length=16)


class IntegerResult(Contract):
    value: Integer


@dataclass(frozen=True)
class WasmFixture:
    values: tuple[int, ...]
    expected: int


@dataclass(frozen=True)
class QualifiedWasm:
    candidate: WasmCandidate
    artifact_sha256: str
    fixture_sha256: str


class _Program:
    def __init__(self, candidate: WasmCandidate):
        config = wasmtime.Config()
        config.consume_fuel = True
        config.wasm_threads = False
        self.engine = wasmtime.Engine(config)
        # Only source/binary validation: never deserialize an untrusted native module cache.
        self.module = wasmtime.Module(self.engine, candidate.source_wat)
        exports = self.module.exports
        if self.module.imports or len(exports) != 1 or exports[0].name != "run":
            raise ValueError("Generated tools must have no imports and export only run")
        signature = exports[0].type
        if (
            not isinstance(signature, wasmtime.FuncType)
            or [str(p) for p in signature.params] != ["i64"] * candidate.arity
            or [str(r) for r in signature.results] != ["i64"]
        ):
            raise ValueError("run must have the issued integer-only signature")
        self.arity = candidate.arity

    def execute(self, values: tuple[int, ...]) -> int:
        if len(values) != self.arity or any(
            type(v) is not int or not -(2**63) <= v < 2**63 for v in values
        ):
            raise ValueError("Use the exact integer arity and signed 64-bit range")
        with wasmtime.Store(self.engine) as store:
            store.set_limits(memory_size=0, table_elements=0, instances=1, tables=0, memories=0)
            store.set_fuel(100_000)
            # Fuel/limits apply to the module's start function as well as run.
            instance = wasmtime.Instance(store, self.module, [])
            function = instance.exports(store)["run"]
            assert isinstance(function, wasmtime.Func)
            result = function(store, *values)
            if type(result) is not int:
                raise ValueError("Generated integer tool returned a different result type")
            return result


def qualify_wasm(candidate: WasmCandidate, fixtures: tuple[WasmFixture, ...]) -> QualifiedWasm:
    """Host-owned cases and expected outcomes; the candidate cannot supply its own tests."""
    if len({f.values for f in fixtures}) < 3 or len({f.expected for f in fixtures}) < 2:
        raise ValueError("Independent qualification needs at least three contrasting cases")
    if any(type(f.expected) is not int or not -(2**63) <= f.expected < 2**63 for f in fixtures):
        raise ValueError("Independent expected results require signed 64-bit integers")
    try:
        program = _Program(candidate)
        for index, fixture in enumerate(fixtures):
            if program.execute(fixture.values) != fixture.expected:
                raise ValueError(f"Generated tool failed independent fixture {index}")
    except (wasmtime.WasmtimeError, wasmtime.Trap) as error:
        raise ValueError("Generated tool failed its sandbox/fixture gate") from error
    return QualifiedWasm(
        candidate,
        hashlib.sha256(candidate.model_dump_json().encode()).hexdigest(),
        hashlib.sha256(
            canonical_json(
                [{"values": f.values, "expected": f.expected} for f in fixtures]
            ).encode()
        ).hexdigest(),
    )


def wasm_binding(
    qualified: QualifiedWasm, connection_id: str, resources: Mapping[str, AccessLabel]
) -> ToolBinding:
    if (
        hashlib.sha256(qualified.candidate.model_dump_json().encode()).hexdigest()
        != qualified.artifact_sha256
    ):
        raise ValueError("The qualified generated artifact changed")
    installed = dict(resources)
    program = _Program(qualified.candidate)

    def resolve(context: ToolContext, value: Contract) -> tuple[ToolResource, ...]:
        args = cast(IntegerInput, value)
        if args.resource_id not in installed:
            raise ToolRejected("generated_scope_missing", "Choose an installed computation scope.")
        return (
            ToolResource(
                connection_id=connection_id,
                resource_id=args.resource_id,
                role="input",
                label=installed[args.resource_id],
                revision=qualified.artifact_sha256,
            ),
        )

    def invoke(context: ToolContext, value: Contract) -> IntegerResult:
        try:
            return IntegerResult(value=program.execute(cast(IntegerInput, value).values))
        except ValueError:
            raise ToolRejected(
                "generated_input_invalid", "Use the issued integer arity.", fields=("values",)
            ) from None
        except (wasmtime.Trap, wasmtime.WasmtimeError):
            raise ToolRejected(
                "generated_tool_trapped", "The generated tool exceeded its execution boundary."
            ) from None

    return ToolBinding(
        qualified.candidate.tool,
        qualified.candidate.description,
        "read",
        connection_id,
        IntegerInput,
        IntegerResult,
        resolve,
        invoke,
    )
