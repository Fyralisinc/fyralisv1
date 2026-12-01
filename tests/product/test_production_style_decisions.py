"""Disconnected demo choices use native product reads/commits and preserve human input."""

import json
from types import SimpleNamespace

import pytest
from pydantic import SecretStr

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.authority_bindings import AuthorityBindingDenied, AuthorityBindingWriteRequest
from fyralis.app.goal_declarations import CreateGoalRequest, GoalDeclarationGrant
from fyralis.foundation import FrozenClock, PrincipalId
from fyralis.objects import ObjectKind
from fyralis.product import ProductGoalApiHttpApp
from fyralis.semantic_loop import AuthorityBinding
from tests.product.test_goal_projections import TOKEN, invoke
from tests.retrieval.conftest import commit_evidence, principal, register_object
from tests.support.modular_company_seed import NoSemanticCalls
from tests.support.production_style_decisions import install_production_style_decisions


def test_synthetic_decisions_native_api_commit_replay_scope_and_readonly(
    connection_factory, tmp_path, tenant, instant
):
    p = principal(tenant)
    runtime = compose_runtime(connection_factory, NoSemanticCalls(), clock=FrozenClock(instant))
    company = register_object(
        runtime.objects,
        tenant,
        "Synthetic Demo Co",
        "production-style-company",
        kind=ObjectKind.ORGANIZATION,
    )
    actor = register_object(
        runtime.objects, tenant, "Preparer", "production-style-operator", kind=ObjectKind.PERSON
    )
    seed = SimpleNamespace(actor=actor, company=company)
    runtime.goal_declarations._authorizer = lambda who, owner: (
        GoalDeclarationGrant(actor_object_id=actor.object_id)
        if who == p and owner == actor.object_id
        else None
    )
    sources, goals = {}, {}
    for key in ("release", "supplier", "unrelated"):
        original = commit_evidence(
            runtime.evidence,
            tenant,
            source="synthetic-production-style",
            item=key,
            content=(
                f"SYNTHETIC DEMO ORIGINAL — {key}. Preparer may record the bounded "
                "local review/evidence choice for this demo. No external send, actual release, "
                "stock update, delivery, capacity commitment or standing policy is authorized."
                + (
                    " The completed accepted-quantity audit has PA6kg/PE7kg overdue, PBfuture, "
                    "and PC4kg with unknown due date."
                    if key == "supplier"
                    else " R3 code still has an R2 test report; the designated "
                    "local reviewer must be replied as 'Reviewer: Preparer'."
                    if key == "release"
                    else ""
                )
            ),
            author="synthetic:scenario-author",
            source_created_at=instant,
        )
        sources[key] = str(original.evidence_id)
        declared = runtime.goal_declarations.create(
            p,
            CreateGoalRequest(
                command_id="production-style-goal:" + key,
                owner_object_id=actor.object_id,
                desired_state="Synthetic " + key + " local review is ready.",
                grounded_object_ids=(company.object_id,),
            ),
        )
        goals[key] = declared.goal.goal_id
    context = {
        "goal_ids": goals,
        "source_ids": sources,
        "owner_ids": [str(actor.object_id)],
        "people": {actor.canonical_name: str(actor.object_id)},
    }

    def counts():
        with connection_factory() as connection:
            return {
                table: connection.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
                for table in (
                    "semantic_runs.authority_binding_versions",
                    "semantic_runs.decision_versions",
                    "semantic_runs.goal_versions",
                    "evidence.items",
                    "tool_execution.work",
                )
            }

    before = counts()
    readonly_path = tmp_path / "readonly-before-seed"
    absent = install_production_style_decisions(
        runtime, p, seed, context, readonly_path, read_only=True
    )
    assert all(not item["available"] for item in absent["decisions"].values())
    assert counts() == before and not readonly_path.exists()
    seeded = install_production_style_decisions(runtime, p, seed, context, tmp_path / "receipts")
    assert set(seeded["decisions"]) == {"release", "supplier"}
    assert all(item["status"] == "open" for item in seeded["decisions"].values())
    after_seed = counts()
    assert after_seed["semantic_runs.authority_binding_versions"] == 2
    assert after_seed["semantic_runs.decision_versions"] == 2
    assert after_seed["evidence.items"] == before["evidence.items"]
    assert after_seed["semantic_runs.goal_versions"] == before["semantic_runs.goal_versions"]
    assert after_seed["tool_execution.work"] == 0
    product = ProductGoalApiHttpApp(
        runtime,
        bearer_secret=SecretStr(TOKEN),
        policy=GoalHostPolicy(
            principal=p,
            actor_object_id=actor.object_id,
            product_goal_owner_object_ids=frozenset({actor.object_id}),
        ),
    )
    status, queue = invoke(product, path="/waiting-on-you")
    assert status == 200 and len(queue["items"]) == 2
    release = seeded["decisions"]["release"]
    release_path = "/decisions/" + release["decision_id"]
    status, detail = invoke(product, path=release_path)
    assert status == 200 and detail["status"] == "open" and len(detail["options"]) == 2
    assert detail["basis_evidence_ids"] == [sources["release"]]
    assert "R2" in " ".join(detail["constraints"])
    assert "Preparer" in detail["options"][0]["description"]
    assert "R3" in detail["options"][0]["description"]
    source_status, source = invoke(product, path="/evidence/" + sources["release"])
    assert source_status == 200 and "SYNTHETIC DEMO ORIGINAL" in source["content"]
    assert source["source_created_at"] is not None

    denied_p = p.model_copy(update={"principal_id": PrincipalId("not-the-demo-operator")})
    denied_product = ProductGoalApiHttpApp(
        runtime,
        bearer_secret=SecretStr(TOKEN),
        policy=GoalHostPolicy(principal=denied_p, actor_object_id=actor.object_id),
    )
    command = {
        "command_id": "human-local-review-choice",
        "expected_version": detail["version"],
        "chosen_option_id": "local-evidence-review",
    }
    assert invoke(denied_product, path="/waiting-on-you") == (200, {"items": []})
    assert invoke(denied_product, path=release_path)[0] == 403
    assert (
        invoke(denied_product, path=release_path + "/commit", method="POST", body=command)[0] == 403
    )
    assert counts() == after_seed
    with pytest.raises(AuthorityBindingDenied):
        runtime.authority_binding_service.write(
            p,
            AuthorityBindingWriteRequest(
                command_id="outside-demo-decision-scope",
                expected_version=0,
                binding=AuthorityBinding(
                    binding_id="outside-demo-scope",
                    subject_object_id=actor.object_id,
                    scope="decision",
                    target_goal_ids=(goals["unrelated"],),
                    rationale="This deliberately exceeds the fixture's exact two-goal scope.",
                    basis_evidence_ids=(sources["unrelated"],),
                ),
            ),
        )
    assert counts() == after_seed
    assert (
        invoke(
            product,
            path=release_path + "/commit",
            method="POST",
            body={**command, "command_id": "stale-human-choice", "expected_version": 99},
        )[0]
        == 409
    )
    assert counts() == after_seed
    status, committed = invoke(product, path=release_path + "/commit", method="POST", body=command)
    assert status == 200 and committed["status"] == "committed" and committed["version"] == 2
    assert committed["committed_by"] == str(actor.object_id)
    after_choice = counts()
    assert invoke(product, path=release_path + "/commit", method="POST", body=command) == (
        status,
        committed,
    )
    assert counts() == after_choice
    assert len(invoke(product, path="/waiting-on-you")[1]["items"]) == 1
    current = runtime.decision_service.get(p, release["decision_id"])
    feedback_id = runtime.decisions.feedback_evidence_id(p, current)
    feedback = runtime.evidence.get(tenant, feedback_id, p)
    assert feedback.candidate.author_locator == "person-object:" + str(actor.object_id)
    assert "not established" in feedback.candidate.content
    assert after_choice["tool_execution.work"] == 0
    assert after_choice["semantic_runs.goal_versions"] == before["semantic_runs.goal_versions"]
    assert after_choice["evidence.items"] == after_seed["evidence.items"] + 1

    reopened = install_production_style_decisions(runtime, p, seed, context, tmp_path / "receipts")
    assert reopened["decisions"]["release"]["status"] == "committed"
    assert reopened["decisions"]["release"]["version"] == 2
    assert reopened["decisions"]["release"]["chosen_option_id"] == "local-evidence-review"
    assert counts() == after_choice
    readonly_path = tmp_path / "readonly-after-choice"
    assert (
        install_production_style_decisions(runtime, p, seed, context, readonly_path, read_only=True)
        == reopened
    )
    assert not readonly_path.exists() and counts() == after_choice
    (tmp_path / "native-decision-proof.json").write_text(
        json.dumps(
            {
                "meaning": "Native synthetic choice/API/replay proof; zero model/company contacts",
                "metadata": reopened,
                "committed": committed,
                "source_id": sources["release"],
                "before": before,
                "after_seed": after_seed,
                "after_choice": after_choice,
                "source_content": source["content"],
            },
            indent=2,
        )
    )
