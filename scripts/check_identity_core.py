"""Three bounded, non-writing live identity cases. No assimilation or database."""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from fyralis.foundation import EvidenceId, ObjectId
from fyralis.objects import IdentityCandidate, IdentityContext, IdentitySource, ObjectKind
from fyralis.providers import CodexCliConfig, CodexCliProvider


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", action="store_true", required=True)
    parser.parse_args()
    out = Path("artifacts/identity-core") / datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    out.mkdir(parents=True)
    candidates = (
        IdentityCandidate(
            object_id=ObjectId("obj_recovery"), name="Checkpoint Recovery", kind=ObjectKind.PROJECT
        ),
        IdentityCandidate(
            object_id=ObjectId("obj_alex1"),
            name="Alex Chen",
            kind=ObjectKind.PERSON,
            aliases=("Alex",),
        ),
        IdentityCandidate(
            object_id=ObjectId("obj_alex2"),
            name="Alex Morgan",
            kind=ObjectKind.PERSON,
            aliases=("Alex",),
        ),
    )
    cases = [
        ("We are starting Project Lantern to replace the coordinator.", "create", "Lantern"),
        ("Alex will review it.", "ambiguous", "Alex"),
        ("I will take over that recovery work.", "match", "that recovery work"),
    ]
    (out / "cases.json").write_text(json.dumps(cases))
    provider = CodexCliProvider(CodexCliConfig(timeout_seconds=60))
    results = []
    try:
        for i, (text, action, mention) in enumerate(cases):
            ctx = IdentityContext(
                trigger=IdentitySource(evidence_id=EvidenceId(f"ev_{i}"), text=text),
                candidates=candidates,
                context=(
                    IdentitySource(
                        evidence_id=EvidenceId("parent"),
                        text="Checkpoint Recovery is blocked on a cancellation race.",
                    ),
                )
                if i == 2
                else (),
            )
            (out / f"{i}-request.json").write_text(ctx.model_dump_json())
            output = provider.identify(ctx)
            (out / f"{i}-response.json").write_text(output.model_dump_json())
            matches = [
                p for p in output.proposals if mention in p.mention.text and p.action == action
            ]
            ok = bool(matches) and (i != 2 or matches[0].targets == ("obj_recovery",))
            results.append({"case": i, "passed": ok})
            if not ok:
                break
        status = "passed" if len(results) == 3 and all(r["passed"] for r in results) else "failed"
    except Exception as error:
        status = "failed"
        results.append({"error_type": type(error).__name__})
    (out / "receipt.json").write_text(
        json.dumps({"status": status, "results": results, "cap": 3, "retries": 0}, indent=2)
    )
    print(json.dumps({"artifact": str(out), "status": status, "results": results}))
    return 0 if status == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
