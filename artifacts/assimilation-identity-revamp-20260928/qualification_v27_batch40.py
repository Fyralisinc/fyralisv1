"""One live mechanical screen of batch 40 on an isolated completed batch-39 clone."""

import json
import importlib.util
import shutil
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import EvidenceId, PrincipalContext, PrincipalId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.native_joint_wire import expand
from fyralis.semantic_loop import RunCapability, SemanticExecutionConfig

spec = importlib.util.spec_from_file_location(
    "qualification_v26_five", Path(__file__).with_name("qualification_v26_five.py")
)
assert spec and spec.loader
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)

SOURCE = "fyralis_alpen_state_diag2_20260928"
DATABASE = "fyralis_alpen_v27_b40_screen_20260928"
OUT = Path("/Users/rachinkalakheti/fyralis-company-trial-alpen/v27-b40-screen-20260928-01")


def main() -> None:
    assert not OUT.exists()
    with psycopg.connect("postgresql:///postgres", autocommit=True) as connection:
        assert not connection.execute(
            "SELECT 1 FROM pg_database WHERE datname=%s", (DATABASE,)
        ).fetchone()
        assert not connection.execute(
            "SELECT 1 FROM pg_stat_activity WHERE datname=%s", (SOURCE,)
        ).fetchone()
    with psycopg.connect("postgresql:///" + SOURCE) as connection:
        assert connection.execute(
            "SELECT count(*) FROM workflow_assimilation.batches WHERE status='complete'"
        ).fetchone()[0] == 38
        assert connection.execute(
            "SELECT count(*) FROM evidence.route_outbox "
            "WHERE tenant_id='tenant-alpen' AND status='published'"
        ).fetchone()[0] == 600
    with psycopg.connect("postgresql:///postgres", autocommit=True) as connection:
        connection.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                sql.Identifier(DATABASE), sql.Identifier(SOURCE)
            )
        )
    original = json.loads(
        Path("/Users/rachinkalakheti/fyralis-company-trial-alpen/v26-five-20260928-01/manifest.json").read_text()
    )
    saved = json.loads(
        Path("/Users/rachinkalakheti/fyralis-company-trial-alpen/v26-five-20260928-01/batch-0039/call-1-response.json").read_text()
    )
    proposal = expand(saved["result"])
    proposal["identity_batch"]["sources"][0]["decisions"]["proposals"][5]["mention"][
        "occurrence"
    ] = 1

    class ReplayProvider(CodexCliProvider):
        def __init__(self) -> None:
            super().__init__(CodexCliConfig(model="gpt-6-sol", reasoning_effort="high"))
            self.calls = 0

        def propose_atomic_joint_batch(self, *args, **kwargs):
            self.calls += 1
            return proposal

    provider = ReplayProvider()
    config = SemanticExecutionConfig.model_validate(original["configuration"])
    app = compose_runtime(
        lambda: psycopg.connect("postgresql:///" + DATABASE),
        provider,
        identity_model=provider,
        semantic_config=config,
        normal_write_capabilities=frozenset(
            {RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL}
        ),
    )
    batch39 = original["batches"][1]
    principal = PrincipalContext(
        tenant_id=TenantId("tenant-alpen"),
        principal_id=PrincipalId("source-trial-live-think"),
        policy_version=1,
    )
    result = SharedIdentityBatchRunner(app, provider, config).run(
        principal,
        tuple(EvidenceId(item) for item in batch39["evidence_ids"]),
        route_event_ids=tuple(batch39["route_event_ids"]),
    )
    assert result.batch.status.value == "complete" and provider.calls == 1
    with psycopg.connect("postgresql:///" + DATABASE) as connection:
        assert connection.execute(
            "SELECT count(*) FROM evidence.route_outbox "
            "WHERE tenant_id='tenant-alpen' AND status='published'"
        ).fetchone()[0] == 612
        before = q.counts(connection)
    OUT.mkdir()
    for base in ("src/fyralis", "migrations"):
        shutil.copytree(
            q.ROOT / base,
            OUT / "runtime" / base,
            ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
        )
    (OUT / "runtime/scripts").mkdir(parents=True)
    shutil.copy2(q.ROOT / "scripts/migrate.py", OUT / "runtime/scripts/migrate.py")
    shutil.copy2(Path(__file__), OUT / "qualification_v27_batch40.py")
    manifest = {
        **original,
        "database": DATABASE,
        "source_database": SOURCE,
        "batches": [original["batches"][2]],
        "batch_ordinals": [40],
        "before_counts": before,
        "qualification_note": "Mechanical calls and publication only; answers are not reviewed.",
        "runtime_file_hashes": {
            str(path.relative_to(q.ROOT)): q.digest(path) for path in q.runtime_files()
        },
    }
    q.write(OUT / "manifest.json", manifest)
    q.write(OUT / "progress.json", {"status": "ready", "next_ordinal": 40})
    q.DATABASE = DATABASE
    q.OUT = OUT
    q.run()


if __name__ == "__main__":
    main()
