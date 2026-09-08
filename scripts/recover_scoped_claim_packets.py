"""Reparse retained development responses without model calls or receipt mutation."""

import argparse
import hashlib
import json
from pathlib import Path

from fyralis.providers.codex_cli import _parse_transport_response
from fyralis.semantic_loop import SemanticTurnRequest
from scripts.scoped_claim_prototype import compile_proposal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    args.destination.mkdir(parents=True, exist_ok=False)
    jobs = json.loads((args.source / "freeze.json").read_text())["jobs"]
    hashes, results = {}, []
    for ordinal, name in enumerate(jobs, 1):
        source = args.source / f"physical-{ordinal:03}" / "semantic-turn-response.json"
        if not source.exists():
            results.append({"name": name, "status": "missing_response"})
            continue
        request_path = args.source / f"{name}-request.json"
        request = SemanticTurnRequest.model_validate_json(request_path.read_text(), strict=False)
        for path in (source, request_path):
            hashes[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
        result = {"name": name, "physical_ordinal": ordinal}
        try:
            raw = source.read_bytes()
            compiled = compile_proposal(request, raw) if name.endswith("-scoped") else raw
            output = _parse_transport_response(request, compiled)
            names = [str(call.tool) for call in output.calls]
            result.update(
                status="search_requested"
                if "search_memory" in names
                else "abstained"
                if "abstain" in names
                else "proposed",
                output=output.model_dump(mode="json"),
            )
            (args.destination / f"{name}-compiled.json").write_bytes(compiled)
        except Exception as error:
            result.update(status="protocol_failure", error=repr(error))
        (args.destination / f"{name}-result.json").write_text(json.dumps(result, indent=2))
        results.append({k: v for k, v in result.items() if k != "output"})
    for path in (Path(__file__), Path(__file__).with_name("scoped_claim_prototype.py")):
        hashes[str(path)] = hashlib.sha256(path.read_bytes()).hexdigest()
        (args.destination / ("frozen-" + path.name)).write_bytes(path.read_bytes())
    (args.destination / "recovery.json").write_text(
        json.dumps(
            {
                "new_model_calls": 0,
                "source": str(args.source),
                "source_hashes": hashes,
                "boundary": (
                    "Recovered proposals only; Search requires continuation; no State admission."
                ),
                "results": results,
            },
            indent=2,
        )
    )
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    main()
