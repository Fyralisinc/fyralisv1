"""Provider-free replay of the saved first batch-40 proposal on a failed-run clone."""

import json
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.app import compose_runtime
from fyralis.app.shared_identity_batch import SharedIdentityBatchRunner
from fyralis.foundation import EvidenceId, PrincipalContext, PrincipalId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.native_joint_wire import expand
from fyralis.semantic_loop import RunCapability, SemanticExecutionConfig

SOURCE = "fyralis_alpen_v27_b40_screen_20260928"
TARGET = "fyralis_alpen_v27_b40_replay_20260928"
BUNDLE = Path("/Users/rachinkalakheti/fyralis-company-trial-alpen/v27-b40-screen-20260928-01")


class ReplayProvider(CodexCliProvider):
    def __init__(self, proposal: dict) -> None:
        super().__init__(CodexCliConfig(model="gpt-6-sol", reasoning_effort="high"))
        self.proposal = proposal
        self.calls = 0

    def propose_atomic_joint_batch(self, *args, **kwargs):
        self.calls += 1
        return self.proposal


def main() -> None:
    with psycopg.connect("postgresql:///postgres", autocommit=True) as connection:
        assert not connection.execute(
            "SELECT 1 FROM pg_database WHERE datname=%s", (TARGET,)
        ).fetchone()
        assert not connection.execute(
            "SELECT 1 FROM pg_stat_activity WHERE datname=%s", (SOURCE,)
        ).fetchone()
        connection.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                sql.Identifier(TARGET), sql.Identifier(SOURCE)
            )
        )
    with psycopg.connect("postgresql:///" + TARGET) as connection:
        row = connection.execute(
            "SELECT tenant_id,batch_id,recovery_json FROM "
            "workflow_assimilation.shared_identity_sessions WHERE batch_id=("
            "SELECT batch_id FROM workflow_assimilation.batches "
            "ORDER BY created_at DESC LIMIT 1)"
        ).fetchone()
        assert row is not None and row[2]["state_draft"]["attempt"] == 2
        recovery = dict(row[2])
        recovery["state_draft"] = {}
        connection.execute(
            "UPDATE workflow_assimilation.shared_identity_sessions SET recovery_json=%s "
            "WHERE tenant_id=%s AND batch_id=%s",
            (json.dumps(recovery), row[0], row[1]),
        )
    proposal = expand(
        json.loads((BUNDLE / "batch-0040/call-1-response.json").read_text())["result"]
    )
    provider = ReplayProvider(proposal)
    manifest = json.loads((BUNDLE / "manifest.json").read_text())
    config = SemanticExecutionConfig.model_validate(manifest["configuration"])
    app = compose_runtime(
        lambda: psycopg.connect("postgresql:///" + TARGET),
        provider,
        identity_model=provider,
        semantic_config=config,
        normal_write_capabilities=frozenset(
            {RunCapability.SEARCH, RunCapability.OBJECT_STATE, RunCapability.GOAL}
        ),
    )
    batch = manifest["batches"][0]
    principal = PrincipalContext(
        tenant_id=TenantId("tenant-alpen"),
        principal_id=PrincipalId("source-trial-live-think"),
        policy_version=1,
    )
    result = SharedIdentityBatchRunner(app, provider, config).run(
        principal,
        tuple(EvidenceId(item) for item in batch["evidence_ids"]),
        route_event_ids=tuple(batch["route_event_ids"]),
    )
    print(json.dumps({
        "status": result.batch.status.value,
        "calls": provider.calls,
        "acknowledged": result.acknowledged,
    }))


if __name__ == "__main__":
    main()
