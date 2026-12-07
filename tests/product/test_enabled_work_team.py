"""Two reviewed ordinary operator profiles complete native Work and retain session isolation."""

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from fyralis.app import GoalHostPolicy
from fyralis.app.workflow_authoring import WorkflowAuthoringPolicy, WorkflowOperator
from fyralis.execution import WorkDecision, WorkPlan, WorkPlanStep
from fyralis.execution.preparation_contracts import AskPreparationContext, PreparationCommand
from fyralis.execution.workflow_authoring import (
    TrustedVerificationProfile,
    WorkflowDraft,
    WorkflowSelection,
)
from fyralis.foundation import PrincipalId
from fyralis.objects import ObjectKind, ObjectPublicationFence
from fyralis.providers.workflow_authoring import WorkflowAuthoringProposal
from fyralis.tools import ToolGrant, ToolRef, canonical_json
from fyralis.tools.authority import PostgresToolAuthority
from scripts import serve_company_work_team as team
from scripts import work_system_gate
from tests.execution.test_modular_company_preparation import installed_company
from tests.execution.test_workflow_authoring_native import ProposalWorkModel
from tests.execution.test_workflow_authoring_service import command
from tests.product.test_browser_product_e2e import invoke
from tests.retrieval.conftest import register_object

WRITE = ToolRef(tool_id="artifact.write_text", version=1)
HEAD = ToolRef(tool_id="artifact.head", version=1)


class EchoProposal:
    def select(self, request):
        return WorkflowSelection(status="no_applicable_method")

    def propose(self, request):
        scope = {"slot": "workspace"}
        draft = WorkflowDraft.model_validate_json(
            canonical_json(
                {
                    "draft_id": request.draft_id,
                    "name": "Write and read the requested result",
                    "provider_object_id": request.provider_object_id,
                    "outcome": {
                        "description": "Save the requested eighteen-byte native result",
                        "outputs": ["Original artifact and exact native readback"],
                    },
                    "context": {
                        "applicability": ["One local result under the current operator's grant"],
                        "sources": [
                            {
                                "reference": e.reference,
                                "kind": "instruction",
                                "revision": e.revision,
                            }
                            for e in request.examples
                        ],
                    },
                    "method": {
                        "steps": [
                            {
                                "key": k,
                                "action": k,
                                "tools": [tool.model_dump()],
                                "depends_on": [] if k == "write" else ["write"],
                            }
                            for k, tool in (("write", WRITE), ("read", HEAD))
                        ],
                        "rules": [
                            {
                                "key": "native",
                                "description": "Read back the exact native result",
                                "enforcement": "check",
                                "target": "native",
                                "explanation": "Native byte custody",
                            }
                        ],
                    },
                    "checks": {
                        "coverage": [
                            {
                                "rule_key": "native",
                                "check_key": "native",
                                "profile_id": "native-bytes",
                            }
                        ]
                    },
                    "limits": {
                        "scope": "One granted local workspace",
                        "effects": ["read", "write"],
                        "stop_conditions": ["No grant or no finite allowance"],
                    },
                    "preparation": {
                        "slots": [
                            {
                                "key": "workspace",
                                "type": "reference",
                                "reference_kind": "workspace",
                            },
                            {"key": "output", "type": "string"},
                        ],
                        "resources": [scope],
                        "checks": [
                            {
                                "key": "native",
                                "description": "Eighteen native bytes",
                                "tool": HEAD.model_dump(),
                                "pointer": "/artifacts/0/byte_count",
                                "expected": {"kind": "literal", "value": 18},
                                "resources": [scope],
                            }
                        ],
                        "slot_arguments": [
                            {
                                "target_step": k,
                                "target_tool": tool.model_dump(),
                                "argument_pointer": pointer,
                                "source": source,
                            }
                            for k, tool in (("write", WRITE), ("read", HEAD))
                            for pointer, source in (
                                (
                                    "/resource_id",
                                    {"kind": "slot", "slot": "workspace", "field": "native_id"},
                                ),
                                ("/artifact_id", {"kind": "slot", "slot": "output"}),
                            )
                        ]
                        + [
                            {
                                "target_step": "write",
                                "target_tool": WRITE.model_dump(),
                                "argument_pointer": "/text",
                                "source": {"kind": "literal", "value": "A reviewed result."},
                            }
                        ],
                    },
                }
            )
        )
        return WorkflowAuthoringProposal(
            kind="draft", draft=draft, explanation="Supplied native mechanics control"
        )


class EchoModel:
    def next(self, context):
        f = context.frame
        if not f.plan_history:
            return WorkDecision(
                kind="plan",
                plan=WorkPlan(
                    version=1,
                    reason="Follow the reviewed local result",
                    steps=tuple(
                        WorkPlanStep(key=s.key, action=s.local_step_key)
                        for s in f.request.step_bindings
                    ),
                    completion_keys=("native",),
                ),
            )
        return ProposalWorkModel(None).next(context)


class NoModel:
    def close(self):
        pass

    def deliberate(self, request):
        pytest.fail("No Ask/provider contact belongs to this native host gate")


def test_enabled_team_native_jobs_correct_inputs_isolate_and_reopen(
    connection_factory, tmp_path, tenant, monkeypatch
):
    now = datetime.now(UTC)
    seed_root = tmp_path / "seed"
    seed_root.mkdir()
    runtime, original, teacher, _, seed, _ = installed_company(
        connection_factory, seed_root, tenant, now
    )
    second_actor = register_object(
        runtime.objects, tenant, "Second operator", "work-team-second", kind=ObjectKind.PERSON
    )
    second = teacher.model_copy(update={"principal_id": PrincipalId("work-team-second")})
    source = runtime.evidence.get(tenant, seed.sources[0], teacher)
    name = seed.company.canonical_name
    start = source.candidate.content.index(name)
    profile = TrustedVerificationProfile(
        profile_id="native-bytes",
        tool=HEAD,
        pointer="/artifacts/0/byte_count",
        expected={"kind": "literal", "value": 18},
        semantics="Read back this independently specified local byte count",
    )
    policies = [
        GoalHostPolicy(
            principal=p,
            company_name="Native Work team",
            actor_object_id=actor,
            capability_provider_object_id=seed.company.object_id,
        )
        for p, actor in ((teacher, seed.actor.object_id), (second, second_actor.object_id))
    ]
    manager = PostgresToolAuthority(
        connection_factory,
        publication_fence=ObjectPublicationFence(),
        can_manage=lambda p, t: p == teacher and t == tenant,
    )
    roster = []
    for i, policy in enumerate(policies):
        resource = "company-files" if i == 0 else "second-files"
        root = seed_root / "workspace" if i == 0 else tmp_path / "second-workspace"
        root.mkdir(exist_ok=True)
        authoring = WorkflowAuthoringPolicy(
            policy_id="team-authoring-" + str(i),
            version=1,
            provider_object_id=str(seed.company.object_id),
            operators=(
                WorkflowOperator(
                    principal_id=str(policy.principal.principal_id),
                    actor_object_id=str(policy.actor_object_id),
                    rights=("author", "use"),
                ),
            ),
            tools=(WRITE, HEAD),
            resource_ids=frozenset({resource}),
            profiles=(profile,),
            expires_at=now + timedelta(hours=1),
        )
        config = {
            "policy_id": "work-team-" + str(i),
            "policy_version": 1,
            "workspaces": [{"resource_id": resource, "root": str(root)}],
            "tools": [WRITE.model_dump(), HEAD.model_dump()],
            "workflow_authoring": authoring.model_dump(mode="json"),
            "references": [
                {
                    "key": "workspace",
                    "native_kind": "workspace",
                    "native_id": resource,
                    "canonical_id": str(seed.company.object_id),
                    "evidence_id": str(source.evidence_id),
                    "payload_digest": source.stable_payload_digest,
                    "mention": {"text": name, "start": start, "end": start + len(name)},
                }
            ],
            "max_model_calls": 8,
            "max_tool_calls": 4,
            "deadline": (now + timedelta(hours=1)).isoformat(),
        }
        path = tmp_path / f"work-{i}.json"
        path.write_text(canonical_json(config))
        secret = tmp_path / f"operator-{i}.token"
        secret.write_text("native-work-team-" + str(i) + "-abcdefghijklmnopqrstuvwxyz0123456789")
        secret.chmod(0o600)
        roster.append(
            {
                "policy": policy.model_dump(mode="json"),
                "secret_file": str(secret),
                "work_config": str(path),
            }
        )
        if i:
            for tool in (WRITE, HEAD):
                manager.put_grant(
                    teacher,
                    ToolGrant(
                        grant_id="team-second:" + tool.tool_id,
                        issuer_id=str(teacher.principal_id),
                        tenant_id=tenant,
                        principal_id=second.principal_id,
                        tool=tool,
                        connection_id=original.connection_id,
                        connection_generation=1,
                        effect="write" if tool == WRITE else "read",
                        resource_ids=frozenset({resource}),
                        valid_until=now + timedelta(hours=1),
                    ),
                    expected=None,
                )
    reviewer_actor = register_object(
        runtime.objects, tenant, "Decision reviewer", "work-team-reviewer", kind=ObjectKind.PERSON
    )
    reviewer = GoalHostPolicy(
        principal=teacher.model_copy(update={"principal_id": PrincipalId("work-team-reviewer")}),
        company_name="Native Work team",
        actor_object_id=reviewer_actor.object_id,
        decision_owner_object_ids=frozenset({reviewer_actor.object_id}),
    )
    reviewer_secret = tmp_path / "reviewer.token"
    reviewer_secret.write_text("review-only-abcdefghijklmnopqrstuvwxyz0123456789")
    reviewer_secret.chmod(0o600)
    roster.append({"policy": reviewer.model_dump(mode="json"), "secret_file": str(reviewer_secret)})
    roster_path = tmp_path / "operators.json"
    roster_path.write_text(canonical_json({"operators": roster}))
    proof = tmp_path / "proof.json"
    monkeypatch.setattr(work_system_gate, "source_manifest", lambda: {"controlled-native": "team"})
    proof.write_text(
        work_system_gate.NativeWorkProof(
            run_id="native-team",
            source_manifest={"controlled-native": "team"},
            configuration_sha256=frozenset(
                work_system_gate.config_digest(p)
                for p in (roster_path, tmp_path / "work-0.json", tmp_path / "work-1.json")
            ),
            checks={k: True for k in work_system_gate.REQUIRED},
            evidence={k: "supplied-mechanics-control" for k in work_system_gate.REQUIRED},
        ).model_dump_json()
    )
    static = tmp_path / "plugins/web/client/dist"
    static.mkdir(parents=True)
    (static / "index.html").write_text("<html>Native Work host fixture</html>")
    monkeypatch.setattr(team, "ROOT", tmp_path)
    monkeypatch.setattr(team, "CodexWorkModel", lambda *a, **k: EchoModel())
    monkeypatch.setattr(team, "CodexWorkflowAuthoringModel", lambda *a, **k: EchoProposal())
    monkeypatch.setattr(team, "ProductAskCliProvider", lambda *a, **k: NoModel())
    runtimes, saved = {}, {}
    native_compose = team.compose_company_profile

    def compose(*args, **kwargs):
        current = native_compose(*args, **kwargs)
        runtimes[str(args[2].principal.principal_id)] = current
        return current

    monkeypatch.setattr(team, "compose_company_profile", compose)
    origin = "http://127.0.0.1:5279"

    def serve(app, **options):
        sessions = []
        for row in roster:
            code, headers, body = invoke(
                app,
                method="POST",
                path="/api/session",
                headers=(
                    (b"origin", origin.encode()),
                    (b"authorization", ("Bearer " + Path(row["secret_file"]).read_text()).encode()),
                ),
            )
            assert code == 201, body
            view = json.loads(body)
            if row.get("work_config") is None:
                assert view["operations"]["decision_commit"]
                assert not view["operations"]["ask"] and not view["operations"]["work"]
                assert runtimes[str(reviewer.principal.principal_id)].work_installation is None
            sessions.append(
                (
                    (b"cookie", headers["set-cookie"].split(";", 1)[0].encode()),
                    (b"origin", origin.encode()),
                    (b"x-fyralis-csrf", view["csrf_token"].encode()),
                    (b"x-fyralis-session-context", view["session_context"].encode()),
                )
            )
        for i, policy in enumerate(policies):
            session = sessions[i]
            current = runtimes[str(policy.principal.principal_id)]
            if i in saved:
                code, _, body = invoke(
                    app, method="GET", path="/api/work/" + saved[i]["work_id"], headers=session
                )
                assert code == 200 and json.loads(body)["work"] == saved[i]["frame"]
                continue
            identity = "team-job-" + str(i)
            workflow = current.workflow_authoring.begin(
                policy.principal,
                PreparationCommand(
                    command_id=identity,
                    instruction="Write and verify the requested local result.",
                    outcome="Save the requested eighteen-byte native result",
                    context=AskPreparationContext(question_run_id=identity),
                    values={"output": identity + ".txt"},
                ),
            )
            path = "/api/workflows/authoring/" + workflow["authoring_id"]
            # Another person's session cannot inspect or replay this private review.
            assert invoke(app, method="GET", path=path, headers=sessions[1 - i])[0] == 404
            for n in range(3):
                if workflow["phase"] == "review":
                    break
                code, _, body = invoke(
                    app,
                    method="POST",
                    path=path + "/commands",
                    headers=session,
                    body=command(workflow, "advance:" + str(n), "advance").model_dump(mode="json"),
                )
                assert code == 200, body
                workflow = json.loads(body)["workflow"]
            assert workflow["phase"] == "review", workflow
            # The native reference has no silent default. Review it explicitly.
            resource = "company-files" if i == 0 else "second-files"
            code, _, body = invoke(
                app,
                method="POST",
                path=path + "/commands",
                headers=session,
                body=command(
                    workflow,
                    "invalid-case-field",
                    "revise_case",
                    message="Invalid field",
                    values={"undeclared": "cannot become authority"},
                ).model_dump(mode="json"),
            )
            assert code == 422, body
            assert (
                current.workflow_authoring.read(policy.principal, workflow["authoring_id"])
                == workflow
            )
            code, _, body = invoke(
                app,
                method="POST",
                path=path + "/commands",
                headers=session,
                body=command(
                    workflow,
                    "choose-workspace",
                    "revise_case",
                    message="Use this exact workspace",
                    values={"output": identity + ".txt", "workspace": resource},
                ).model_dump(mode="json"),
            )
            assert code == 200, body
            workflow = json.loads(body)["workflow"]
            for n in range(3):
                if workflow["phase"] == "review":
                    break
                code, _, body = invoke(
                    app,
                    method="POST",
                    path=path + "/commands",
                    headers=session,
                    body=command(workflow, "corrected-advance:" + str(n), "advance").model_dump(
                        mode="json"
                    ),
                )
                assert code == 200, body
                workflow = json.loads(body)["workflow"]
            code, _, body = invoke(
                app,
                method="POST",
                path=path + "/commands",
                headers=session,
                body=command(workflow, "approve-case", "approve_trial").model_dump(mode="json"),
            )
            assert code == 200, body
            workflow = json.loads(body)["workflow"]
            work_id = workflow["trial_work_id"]
            for _ in range(4):
                done = current.work.tick(policy.principal, work_id)
            assert done.status == "completed", done.model_dump_json()
            ref = current.work_installation.artifacts.head(
                policy.principal, resource, identity + ".txt"
            )
            assert (
                current.work_installation.artifacts.read(policy.principal, ref)
                == b"A reviewed result."
            )
            assert (
                invoke(app, method="GET", path="/api/work/" + work_id, headers=sessions[1 - i])[0]
                == 404
            )
            saved[i] = {"work_id": work_id, "frame": done.model_dump(mode="json")}
        assert (
            invoke(app, method="GET", path="/api/work/" + saved[0]["work_id"], headers=sessions[1])[
                0
            ]
            == 404
        )

    monkeypatch.setattr(team.uvicorn, "run", serve)
    with connection_factory() as conn:
        database = conn.info.dbname
    args = [
        "team",
        "--database",
        database,
        "--tenant",
        str(tenant),
        "--company",
        "Native Work team",
        "--model",
        "controlled-native",
        "--operators-config",
        str(roster_path),
        "--proof",
        str(proof),
        "--proof-run-id",
        "native-team",
        "--receipts",
        str(tmp_path / "allowance"),
        "--static-root",
        str(static),
        "--authorize-work",
        "--max-calls",
        "16",
    ]
    monkeypatch.setattr("sys.argv", args)
    team.main()
    assert len(saved) == 2
    monkeypatch.setattr("sys.argv", [*args, "--resume"])
    team.main()


@pytest.mark.parametrize("changed", ["roster", "work"])
def test_startup_binds_reviewed_policy_to_bytes_actually_parsed(tmp_path, monkeypatch, changed):
    roster = json.loads(Path("deploy/alpen/operators.example.json").read_bytes())
    roster["operators"] = [roster["operators"][0] | {"work_config": "work.json"}]
    roster_file = tmp_path / "roster.json"
    roster_file.write_text(json.dumps(roster))
    work_file = tmp_path / "work.json"
    work_file.write_text(
        json.dumps(
            {
                "policy_id": "first",
                "policy_version": 1,
                "workspaces": [{"resource_id": "files", "root": str(tmp_path)}],
                "tools": [{"tool_id": "artifact.head", "version": 1}],
                "bindings": [
                    {"capability_id": "ability", "capability_version": 1, "binding_version": 1}
                ],
                "references": [
                    {
                        "key": "workspace",
                        "native_kind": "workspace",
                        "native_id": "files",
                        "canonical_id": "company",
                        "evidence_id": "source",
                        "payload_digest": "a" * 64,
                        "mention": {"text": "Company", "start": 0, "end": 7},
                    }
                ],
                "max_model_calls": 1,
                "max_tool_calls": 1,
                "deadline": "2027-01-01T00:00:00Z",
            }
        )
    )
    native_read = team.read_work_config

    def read_then_edit(path):
        parsed = native_read(path)
        changed_path = roster_file if changed == "roster" else work_file
        changed_path.write_bytes(changed_path.read_bytes() + b"\n")
        return parsed

    monkeypatch.setattr(team, "ROOT", tmp_path)
    monkeypatch.setattr(team, "read_work_config", read_then_edit)
    monkeypatch.setattr(
        "sys.argv",
        [
            "work",
            "--database",
            "unused",
            "--tenant",
            "unused",
            "--company",
            "unused",
            "--model",
            "unused",
            "--proof-run-id",
            "unused",
            "--operators-config",
            str(roster_file),
            "--proof",
            str(tmp_path / "absent-proof"),
            "--receipts",
            str(tmp_path / "allowance"),
            "--static-root",
            str(tmp_path / "plugins/web/client/dist"),
            "--authorize-work",
            "--max-calls",
            "1",
        ],
    )
    with pytest.raises(PermissionError, match="configuration changed"):
        team.main()
    assert not (tmp_path / "allowance").exists()
