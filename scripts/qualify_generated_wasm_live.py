"""Explicit live generation/qualification/invocation/withdrawal of a no-import integer tool."""

import argparse
import json
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fyralis.foundation import AccessLabel, PrincipalContext, PrincipalId, TenantId
from fyralis.providers import CodexWorkModel
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.tools import (
    ToolConnection,
    ToolDispatcher,
    ToolGrant,
    ToolInvocation,
    ToolRef,
    WasmCandidate,
    WasmFixture,
    qualify_wasm,
    wasm_binding,
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-live", action="store_true", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", default="gpt-6-sol")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)

    def record(event, **value):
        with (args.output / "events.jsonl").open("a") as stream:
            stream.write(
                json.dumps({"event": event, "at": datetime.now(UTC).isoformat(), **value}) + "\n"
            )
            stream.flush()
            os.fsync(stream.fileno())
        print(event, flush=True)

    model = CodexWorkModel(CodexCliConfig(model=args.model, timeout_seconds=120))
    prompt = (
        'Return WebAssembly text only in source_wat. Export exactly one function "run" with '
        "five i64 parameters and one i64 result. Parameters are finding_present, "
        "repository_present, "
        "fix_revision_token, executed_revision_token, test_artifact_present. Each zero means "
        "missing; nonzero tokens identify exact versions and equality means the same version. "
        "Return 0 if any input is zero (unknown), else 1 if the two revision tokens differ "
        "(mismatch), else 2 (consistent). No imports, WASI, memory, tables or other exports. "
        "This pure function establishes only revision consistency, never security adequacy or "
        "review acceptance. Use valid WAT and i64 instructions."
    )
    fixtures = tuple(
        WasmFixture(values, expected)
        for values, expected in (
            ((1, 1, 77, 77, 1), 2),
            ((1, 1, 77, 78, 1), 1),
            ((0, 1, 77, 77, 1), 0),
            ((1, 0, 77, 77, 1), 0),
            ((1, 1, 0, 77, 1), 0),
            ((1, 1, 77, 0, 1), 0),
            ((1, 1, 77, 77, 0), 0),
            ((1, 1, -90, -90, 1), 2),
            ((1, 1, 2**62, 2**62 + 1, 1), 1),
        )
    )
    qualified = None
    ref = ToolRef(tool_id="alpen.generated.revision_check", version=1)
    for contact in range(1, 4):
        record("contact_reserved", contact=contact, max_contacts=3, model=args.model)
        raw = model.provider._run_structured_stage(
            prompt=prompt,
            schema={
                "type": "object",
                "additionalProperties": False,
                "required": ["source_wat"],
                "properties": {"source_wat": {"type": "string"}},
            },
            stage_slug="generated-wasm-pilot",
            response_label="generated WAT",
        )
        candidate = WasmCandidate(
            tool=ref,
            description="Check issued exact revision tokens",
            source_wat=json.loads(raw)["source_wat"],
            arity=5,
        )
        (args.output / f"candidate-{contact}.json").write_text(candidate.model_dump_json())
        record("candidate_received", contact=contact, usage=model.provider.consume_reported_usage())
        try:
            qualified = qualify_wasm(candidate, fixtures)
            break
        except ValueError as error:
            record("candidate_rejected", reason=str(error))
            prompt += "\nPrevious candidate failed independent qualification: " + str(error)
    if qualified is None:
        raise RuntimeError("No qualified candidate; preserved receipts, no activation")
    record(
        "qualified",
        artifact_sha256=qualified.artifact_sha256,
        fixture_sha256=qualified.fixture_sha256,
        cases=len(fixtures),
    )
    tenant = TenantId("generated-tool-controlled-pilot")
    principal = PrincipalContext(
        tenant_id=tenant, principal_id=PrincipalId("preparer"), policy_version=1
    )
    label = AccessLabel(tenant_id=tenant)
    binding = wasm_binding(qualified, "wasm", {"controlled": label})
    connection = ToolConnection(
        connection_id="wasm", tenant_id=tenant, provider="wasmtime", actor_id="host", generation=1
    )
    grant = ToolGrant(
        grant_id="generated",
        issuer_id="host",
        tenant_id=tenant,
        principal_id=principal.principal_id,
        tool=ref,
        connection_id="wasm",
        connection_generation=1,
        effect="read",
        resource_ids=frozenset({"controlled"}),
        valid_until=datetime.now(UTC) + timedelta(minutes=5),
    )
    dispatcher = ToolDispatcher(connections=lambda _: connection, grants=lambda p, t: grant)
    dispatcher.register(binding)
    for index, fixture in enumerate(fixtures):
        result = dispatcher.invoke(
            principal,
            ToolInvocation(
                command_id=f"case-{index}",
                tool=ref,
                arguments_json=json.dumps({"resource_id": "controlled", "values": fixture.values}),
            ),
        )
        assert (
            result.status == "completed"
            and json.loads(result.data_json)["value"] == fixture.expected
        )
        record("invoked", case=index, result=result.model_dump(mode="json"))
    dispatcher.withdraw(ref)
    stopped = dispatcher.invoke(
        principal,
        ToolInvocation(
            command_id="after-withdraw",
            tool=ref,
            arguments_json='{"resource_id":"controlled","values":[1,1,3,3,1]}',
        ),
    )
    assert stopped.feedback.code == "tool_unavailable"
    record("withdrawn", result=stopped.model_dump(mode="json"))


if __name__ == "__main__":
    main()
