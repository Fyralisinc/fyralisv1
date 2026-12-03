"""Owned synthetic data for the built team release; never copies a company database."""

import argparse
import hashlib
import json
import uuid
from pathlib import Path

import psycopg
from psycopg import sql
from pydantic import SecretStr

from fyralis.answering import QuestionRequest
from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.migrations import apply_migrations
from fyralis.foundation import PrincipalContext, RunId, TenantId
from fyralis.objects import ObjectKind
from fyralis.product import ProductGoalApiHttpApp
from fyralis.semantic_loop import SemanticExecutionConfig
from scripts.serve_company_preview import NoModel, compose_company_profile
from tests.answering.test_question_service import ContextAnswerProvider
from tests.product.test_browser_product_e2e import invoke
from tests.retrieval.conftest import bind_objects, commit_evidence, register_object


def prepare(directory: Path) -> None:
    directory = directory.resolve()
    directory.mkdir(parents=True, exist_ok=False, mode=0o700)
    name = "fyralis_team_release_" + uuid.uuid4().hex[:12]
    with psycopg.connect(dbname="postgres", autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        oid = admin.execute("SELECT oid FROM pg_database WHERE datname=%s", (name,)).fetchone()[0]
    state = {
        "database": name,
        "oid": oid,
        "company": "Synthetic team qualification",
        "tenant": "synthetic-team-release",
        "provider_contacts": 0,
        "source": "fresh empty synthetic database; no company copy",
    }
    state_path = directory / "state.json"
    state_path.write_text(json.dumps(state, indent=2) + "\n")

    def connect():
        return psycopg.connect(dbname=name, application_name="fyralis-team-fixture")

    with connect() as connection:
        apply_migrations(connection)
    runtime = compose_runtime(connect, NoModel())
    tenant = TenantId(state["tenant"])
    owner = register_object(
        runtime.objects, tenant, "Synthetic company", "company", kind=ObjectKind.ORGANIZATION
    )
    project = register_object(runtime.objects, tenant, "Atlas", "project")
    values, policies = [], []
    for person in ("Alice", "Bob"):
        actor = register_object(
            runtime.objects, tenant, person + " Pilot", person, kind=ObjectKind.PERSON
        )
        principal = PrincipalContext(
            tenant_id=tenant,
            principal_id=person.lower(),
            policy_version=1,
            compartments=frozenset({"private"}) if person == "Alice" else frozenset(),
        )
        policy = GoalHostPolicy(
            principal=principal,
            company_name=state["company"],
            actor_object_id=actor.object_id,
            product_goal_owner_object_ids=frozenset({owner.object_id}),
        )
        policies.append(policy)
        secret_file = directory / (person.lower() + ".token")
        secret_file.write_text("synthetic-" + person.lower() + "-access-012345678901234567890")
        secret_file.chmod(0o600)
        values.append({"policy": policy.model_dump(mode="json"), "secret_file": str(secret_file)})
        # Seed an explicitly human-declared Goal through its real native command.
        author = policy.model_copy(
            update={"declaration_owner_object_ids": frozenset({owner.object_id})}
        )
        disabled = SemanticExecutionConfig(provider_id="disabled", model_version="disabled")
        declaring = compose_company_profile(
            connect, NoModel(), author, semantic_config=disabled, goal_gap_config=disabled
        )
        token = "synthetic-declaration-only-012345678901234567890"
        app = ProductGoalApiHttpApp(declaring, bearer_secret=SecretStr(token), policy=author)
        code, _, raw = invoke(
            app,
            method="POST",
            path="/goals",
            headers=(
                (b"authorization", f"Bearer {token}".encode()),
                (b"content-type", b"application/json"),
            ),
            body={
                "command_id": f"declare-{person.lower()}",
                "owner_object_id": str(owner.object_id),
                "desired_state": "Launch Atlas with verified "
                + ("private financing." if person == "Alice" else "public readiness."),
                "grounded_object_ids": [str(project.object_id)],
            },
        )
        assert code == 201, raw
        state[person.lower() + "_goal"] = json.loads(raw)["goal"]["goal_id"]
    (directory / "operators.json").write_text(json.dumps({"operators": values}, indent=2) + "\n")
    original = commit_evidence(
        runtime.evidence,
        tenant,
        source="synthetic-approval",
        item="approval",
        content="Atlas is approved. Authored synthetic fixture, not company status.",
    )
    bind_objects(runtime.objects, original, (project,), policies[0].principal)
    # Existing deterministic test adapter creates an archived native receipt. It is
    # never installed in the team process and performs no external/model contact.
    authored = compose_runtime(connect, ContextAnswerProvider())
    question = QuestionRequest(
        tenant_id=tenant,
        principal=policies[0].principal,
        question_run_id=RunId("product-ask:synthetic-alice-saved"),
        question="Is Atlas approved?",
    )
    store = authored.answering.product_requests
    store.submit(question, hashlib.sha256(question.model_dump_json().encode()).hexdigest(), None)
    store.run(authored.answering, policies[0].principal, str(question.question_run_id))
    assert store.read(policies[0].principal, str(question.question_run_id))["status"] == "completed"
    pending = question.model_copy(
        update={"question_run_id": RunId("product-ask:synthetic-pending")}
    )
    store.submit(pending, hashlib.sha256(pending.model_dump_json().encode()).hexdigest(), None)
    state.update(
        saved_answer=str(question.question_run_id),
        pending_answer=str(pending.question_run_id),
        public_evidence_id=str(original.evidence_id),
    )
    state_path.write_text(json.dumps(state, indent=2) + "\n")
    print(
        json.dumps(
            {k: state[k] for k in ("database", "oid", "company", "tenant", "provider_contacts")}
        )
    )


def retire(directory: Path) -> None:
    state = json.loads((directory / "state.json").read_text())
    with psycopg.connect(dbname="postgres", autocommit=True) as admin:
        assert admin.execute(
            "SELECT oid FROM pg_database WHERE datname=%s", (state["database"],)
        ).fetchone() == (state["oid"],)
        assert admin.execute(
            "SELECT count(*) FROM pg_stat_activity WHERE datid=%s", (state["oid"],)
        ).fetchone() == (0,)
        admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(state["database"])))
        assert (
            admin.execute(
                "SELECT 1 FROM pg_database WHERE datname=%s", (state["database"],)
            ).fetchone()
            is None
        )
    print(json.dumps({"database": state["database"], "oid": state["oid"], "retired": True}))
    for credential in directory.glob("*.token"):
        credential.unlink()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("prepare", "retire"))
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    (prepare if args.operation == "prepare" else retire)(args.directory)
