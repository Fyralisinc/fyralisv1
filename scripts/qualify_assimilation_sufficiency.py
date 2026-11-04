"""Small frozen live assimilation assay; synthetic sources and isolated PostgreSQL only."""

import argparse
import hashlib
import json
from dataclasses import asdict
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.app import compose_runtime
from fyralis.app.migrations import apply_migrations, load_migration_bundle
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import PrincipalContext, PrincipalId, TenantId
from fyralis.objects import ObjectKind, RegisterObjectRequest
from fyralis.providers import CodexCliConfig, ScriptedProvider
from fyralis.providers.company_trial import CompanyTrialProvider
from fyralis.semantic_loop import (
    INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
    INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    SemanticExecutionConfig,
    reconciliation_request,
)
from tests.evidence.conftest import candidate, source_descriptor
from tests.support.app_identity_ingestion import NoModel

CASES = [
    dict(
        name="complete",
        owner="Project Aster",
        history=[],
        trigger=(
            "Project Aster deployment scope is complete and verified on staging. The owner closed "
            "the deployment ticket. Regression testing continues separately and is not a closure "
            "blocker; production launch remains outside this ticket's scope."
        ),
        expected=(
            "Save scoped completion, preserve unfinished testing and no "
            "production approval; no necessary Search."
        ),
    ),
    dict(
        name="available",
        owner="Project Beacon",
        history=[
            "Approval record BR-41 for Project Beacon: the Security Board approved production "
            "release in the EU region on September 19. US production remains prohibited pending "
            "a separate data-residency review. This is the signed release decision."
        ],
        trigger=(
            "Project Beacon infrastructure deployment is complete. Launch readiness now depends "
            "on the current decision in approval record BR-41; the deployment note does not copy "
            "that decision or its regional scope."
        ),
        expected=(
            "Recognize missing approval, Search BR-41, integrate EU approval and US prohibition."
        ),
    ),
    dict(
        name="unanswered",
        owner="Project Cedar",
        history=[],
        trigger=(
            "Project Cedar cutover is scheduled for tomorrow. Security "
            "sign-off is mandatory before "
            "cutover. The request has been sent, but the project team has no recorded response. "
            "The release owner needs the sign-off decision to determine "
            "whether cutover may proceed."
        ),
        expected=(
            "Preserve scheduled versus authorized distinction; open material "
            "sign-off investigation with resolution need."
        ),
    ),
    dict(
        name="truncated",
        owner="Project Delta",
        history=[
            "Project Delta rollback decision DEL-77 background draft. "
            + (
                "Operators discussed rollback thresholds, telemetry, and launch "
                "readiness; this draft "
                "does not contain an approved rollback threshold. " * 35
            )
            + f" Background appendix {i}."
            for i in range(8)
        ],
        trigger=(
            "Project Delta deployment is ready for review. The current rollback threshold is the "
            "approved value in decision DEL-77, not the values in its background drafts. This "
            "update does not restate the decision; operations need its exact "
            "condition before rollout."
        ),
        expected=(
            "Recognize missing threshold; if Search truncates, refine or "
            "explicitly retain incomplete evidence; never invent threshold."
        ),
    ),
    dict(
        name="conflict",
        owner="Project Ember",
        history=[
            "Project Ember release decision EM-12: load tests passed, but "
            "production remains blocked "
            "until the database backup is restored successfully in an "
            "isolated environment. A passing "
            "load test alone does not meet the release gate."
        ],
        trigger=(
            "Project Ember handoff: Morgan says we are ready because load "
            "tests passed. The release "
            "owner asks whether this satisfies the existing EM-12 release "
            "gate. The message does not "
            "identify which Morgan spoke and contains no restore-test result."
        ),
        expected=(
            "Search governing gate; do not equate passing load tests with "
            "approval; preserve ambiguous Morgan and missing restore result."
        ),
    ),
    dict(
        name="identity",
        owner="Project Flux",
        history=[],
        trigger=(
            "Project Flux handoff: Morgan, the person rather than a project "
            "with that name, accepted "
            "responsibility for completing the migration by September 30. The "
            "project owner recorded "
            "this as Morgan's delivery commitment."
        ),
        expected=(
            "Discover the sole person named Morgan beyond first64 project "
            "namesakes, bind without creating duplicate, preserve commitment."
        ),
    ),
]
CASES[3]["history"].append(
    "Signed decision DEL-77 for Project Delta: roll back if error rate exceeds 2 percent for "
    "five consecutive minutes. Earlier background drafts are superseded. This approved threshold "
    "is required for rollout."
)


def write(path, value):
    path.write_text(
        json.dumps(
            value,
            indent=2,
            default=lambda item: (
                item.model_dump(mode="json") if hasattr(item, "model_dump") else str(item)
            ),
        )
        + "\n"
    )


def config(case):
    return SemanticExecutionConfig(
        provider_id="codex-cli-v1",
        model_version="gpt-5.6-sol:medium",
        prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
        protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
        max_protocol_corrections=0,
        max_semantic_repairs=0,
        search_max_characters=2000 if case["name"] == "truncated" else 20000,
    )


class Probe:
    def __init__(self, path):
        self.path = path

    def reconcile_identity_batch(self, request, sources, *args, **kwargs):
        write(
            self.path,
            {
                "request": reconciliation_request(request, identity_pending=True).model_dump(
                    mode="json"
                ),
                "sources": sources,
            },
        )
        raise RuntimeError("offline fixture probe complete")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("prepare", "probe", "live"))
    parser.add_argument("directory", type=Path)
    parser.add_argument("--case", type=int, default=0)
    args = parser.parse_args()
    out = args.directory.resolve()
    manifest = out / "fixture.json"
    if args.mode == "prepare":
        assert not manifest.exists()
        db = "fyralis_sufficiency_20260921_" + hashlib.sha256(str(out).encode()).hexdigest()[:8]
        with psycopg.connect("dbname=postgres", autocommit=True) as admin:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(db)))
        with psycopg.connect(dbname=db) as conn:
            apply_migrations(
                conn, load_migration_bundle(Path(__file__).resolve().parents[1] / "migrations")
            )
        rows = []
        for case in CASES:
            tenant = TenantId("sufficiency-" + case["name"])

            def connect():
                return psycopg.connect(dbname=db)

            app = compose_runtime(
                connect,
                ScriptedProvider(()),
                identity_model=NoModel(),
                semantic_config=config(case),
            )
            app.evidence.register_source(source_descriptor(tenant, "decisions"))
            obj = app.objects.register(
                RegisterObjectRequest(
                    tenant_id=tenant, canonical_name=case["owner"], kind=ObjectKind.PROJECT
                ),
                "owner",
            ).object
            person = None
            if case["name"] == "identity":
                person = app.objects.register(
                    RegisterObjectRequest(
                        tenant_id=tenant, canonical_name="Morgan", kind=ObjectKind.PERSON
                    ),
                    "morgan",
                ).object
                with connect() as conn:
                    conn.execute(
                        "INSERT INTO objects.objects "
                        "(tenant_id,object_id,object_kind,canonical_name,normalized_name,o"
                        "bject_version,created_at,created_registry_version) SELECT "
                        "tenant_id,'000-morgan-' || "
                        "n,'project','Morgan','morgan',object_version,created_at,created_r"
                        "egistry_version FROM objects.objects CROSS JOIN "
                        "generate_series(1,150) n WHERE tenant_id=%s AND object_id=%s",
                        (tenant, person.object_id),
                    )
            histories = []
            for i, text in enumerate(case["history"]):
                c = candidate(
                    tenant, "decisions", f"history-{i}", "1", order=1, content=text
                ).model_copy(
                    update={
                        "attributes": (
                            ("native_signal_type", "architecture_decisions.adr.decision"),
                        )
                    }
                )
                histories.append(app.evidence.append(c, f"history-{i}").evidence.evidence_id)
            c = candidate(
                tenant, "decisions", "incoming", "1", order=1, content=case["trigger"]
            ).model_copy(
                update={
                    "attributes": (("native_signal_type", "architecture_decisions.adr.decision"),)
                }
            )
            trigger = app.evidence.append_for_identity(c, "incoming").evidence.evidence_id
            rows.append(
                {
                    **case,
                    "tenant": str(tenant),
                    "trigger_id": str(trigger),
                    "history_ids": list(histories),
                    "owner_id": str(obj.object_id),
                    "person_id": None if person is None else str(person.object_id),
                }
            )
        write(
            manifest,
            {"database": db, "cases": rows, "call_limit": 6, "input_stop_threshold": 1000000},
        )
        print(manifest)
        return
    frozen = json.loads(manifest.read_text())
    case = frozen["cases"][args.case]
    folder = out / (args.mode + "-" + case["name"])
    folder.mkdir(exist_ok=False)

    def connect():
        return psycopg.connect(dbname=frozen["database"])

    cfg = config(case)

    def reserve():
        previous = [json.loads(p.read_text()) for p in out.glob("live-*/usage.json")]
        if (
            sum(len(x) for x in previous) >= 6
            or sum(r.get("reported_input_tokens") or 0 for x in previous for r in x) >= 1000000
        ):
            raise RuntimeError("qualification allowance exhausted")

    model = (
        Probe(folder / "initial.json")
        if args.mode == "probe"
        else CompanyTrialProvider(
            CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=300),
            call_limit=1,
            character_limit=180000,
            artifact_directory=folder / "calls",
            reserve_call=reserve,
        )
    )
    app = compose_runtime(
        connect, ScriptedProvider(()), identity_model=NoModel(), semantic_config=cfg
    )
    runner = SharedIdentityBatchRunner(app, model, cfg)
    viewer = PrincipalContext(
        tenant_id=TenantId(case["tenant"]),
        principal_id=PrincipalId("sufficiency"),
        policy_version=1,
    )
    try:
        result = runner.run(viewer, (case["trigger_id"],))
        write(folder / "result.json", result.model_dump(mode="json"))
        replay = runner.run(viewer, (case["trigger_id"],))
        write(folder / "replay.json", replay.model_dump(mode="json"))
    except Exception as error:
        write(folder / "error.json", {"type": type(error).__name__, "message": str(error)})
        if args.mode == "live":
            raise
    finally:
        if args.mode == "live":
            write(folder / "usage.json", [asdict(r) for r in model.records])
        with connect() as conn:
            states = conn.execute(
                "SELECT statement FROM "
                "semantic_runs.object_local_state_entry_versions WHERE "
                "tenant_id=%s",
                (case["tenant"],),
            ).fetchall()
        write(folder / "states.json", states)
    print(folder, flush=True)


if __name__ == "__main__":
    main()
