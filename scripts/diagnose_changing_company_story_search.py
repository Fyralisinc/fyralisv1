"""Read-only reconstruction of the frozen Q2 conjunctive-Search failure."""

import argparse
import json
from pathlib import Path

import psycopg

from fyralis.foundation import PrincipalContext, PrincipalId, TenantId
from fyralis.retrieval import PostgresRetrieval, SearchRequest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path)
    args = parser.parse_args()
    output = args.run / "q2-search-diagnosis-v2.json"
    if output.exists():
        raise FileExistsError(output)
    frozen = json.loads((args.run / "frozen.json").read_text())
    state = json.loads((args.run / "state.json").read_text())
    tenant = TenantId(state["tenant_id"])
    run_id = args.run.name + "-Q2"

    def connect():
        return psycopg.connect(
            "postgresql:///" + frozen["database"],
            options="-c default_transaction_read_only=on",
        )

    with connect() as connection:
        row = connection.execute(
            "SELECT request_json FROM semantic_runs.searches "
            "WHERE tenant_id=%s AND semantic_run_id=%s AND search_ordinal=2",
            (str(tenant), run_id),
        ).fetchone()
    if row is None:
        raise ValueError("This run has no frozen Q2 second Search")
    request = SearchRequest.model_validate_json(json.dumps(row[0]))
    principal = PrincipalContext(
        tenant_id=tenant,
        principal_id=PrincipalId("story-reader-" + run_id),
        policy_version=1,
    )
    retrieval = PostgresRetrieval(connect)
    original = retrieval.search(tenant, principal, request)
    separated = request.model_copy(
        update={
            "questions": tuple(
                f"What was the recorded January final approval duration for Project {project} "
                "in its January 1 review episode, with source evidence?"
                for project in ("AAAAAA", "BBBBBB")
            )
        }
    )
    result = retrieval.search(tenant, principal, separated)
    found = tuple(item.content for item in result.results.evidence)
    passed = not original.results.evidence and all(
        any(f"Project {project}" in text and f"duration was {days} days" in text for text in found)
        for project, days in (("AAAAAA", 3), ("BBBBBB", 4))
    )
    with output.open("x") as stream:
        json.dump(
            {
                "external_provider_calls": 0,
                "database_read_only": True,
                "passed": passed,
                "original_request": request.model_dump(mode="json"),
                "original_result": original.model_dump(mode="json"),
                "separated_request": separated.model_dump(mode="json"),
                "separated_result": result.model_dump(mode="json"),
            },
            stream,
            indent=2,
        )
        stream.write("\n")
    print(json.dumps({"passed": passed, "receipt": str(output), "found": found}))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
