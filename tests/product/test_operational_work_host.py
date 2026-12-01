"""Normal reviewed host uses explicit accounts and the same native action journal."""

import json
from datetime import timedelta

import pytest

from fyralis.app import GoalHostPolicy, compose_runtime
from fyralis.app.operational_accounts import OperationalAccount, operational_bindings
from fyralis.execution import CapabilityBindingRef
from fyralis.foundation import FrozenClock
from fyralis.objects import ObjectPublicationFence
from fyralis.tools import ToolConnection, ToolGrant, ToolInvocation, ToolRef
from fyralis.tools.authority import PostgresToolAuthority
from scripts.company_work_preview import LocalWorkConfig, ReviewedCompanyWork
from tests.execution.test_modular_company_preparation import installed_company
from tests.support.modular_company_seed import NoSemanticCalls
from tests.support.slack_jira_simulator import company


def refs():
    return tuple(
        ToolRef(tool_id=name, version=1)
        for name in (
            "slack.dm.open",
            "slack.dm.post",
            "slack.dm.thread.read",
            "jira.issue.create",
            "jira.issues.search",
        )
    )


def test_reviewed_account_host_corrects_delivers_reconciles_and_rotates_without_implicit_grants(
    connection_factory, tmp_path, tenant, instant, monkeypatch
):
    local = tmp_path / "local"
    local.mkdir()
    source_runtime, _source_host, p, work_model, seed, _upload = installed_company(
        connection_factory, local, tenant, instant
    )
    source = source_runtime.evidence.get(tenant, seed.sources[0], p)
    mention = source.candidate.content.index(seed.company.canonical_name)
    manager = PostgresToolAuthority(
        connection_factory,
        publication_fence=ObjectPublicationFence(),
        can_manage=lambda actor, t: actor == p and t == tenant,
    )
    for provider, actor in (("slack", "UACTOR"), ("jira", "jira-actor")):
        manager.put_connection(
            p,
            ToolConnection(
                connection_id=provider + "-operational",
                tenant_id=tenant,
                provider=provider,
                actor_id=actor,
                generation=1,
            ),
        )
    monkeypatch.setenv("FYRALIS_SIMULATED_WORK_TOKEN", "simulator-only")
    simulator = tmp_path / "simulator"
    simulator.mkdir()
    with company(simulator) as (state, url):
        accounts = [
            OperationalAccount.model_validate_json(
                json.dumps(
                    {
                        "provider": provider,
                        "mode": "simulator",
                        "connection_id": provider + "-operational",
                        "actor_id": actor,
                        "generation": 1,
                        "base_url": url,
                        "credential": {"variable_name": "FYRALIS_SIMULATED_WORK_TOKEN"},
                        "resource_labels": labels,
                        "project_issue_types": types,
                    }
                )
            )
            for provider, actor, labels, types in (
                ("slack", "UACTOR", {"UMINAR": [], "UMINAS": []}, {}),
                ("jira", "jira-actor", {"project:55": [], "100": []}, {"project:55": ["9"]}),
            )
        ]
        config = LocalWorkConfig.model_validate_json(
            json.dumps(
                {
                    "policy_id": "reviewed-operational",
                    "policy_version": 1,
                    "workspaces": [
                        {"resource_id": "company-files", "root": str(local / "workspace")}
                    ],
                    "tools": [r.model_dump(mode="json") for r in refs()],
                    "bindings": [
                        CapabilityBindingRef(
                            capability_id=seed.records[0].capability_id,
                            capability_version=1,
                            binding_version=1,
                        ).model_dump()
                    ],
                    "operational_accounts": [a.model_dump(mode="json") for a in accounts],
                    "references": [
                        {
                            "key": "workspace",
                            "native_kind": "workspace",
                            "native_id": "company-files",
                            "canonical_id": str(seed.company.object_id),
                            "evidence_id": str(source.evidence_id),
                            "payload_digest": source.stable_payload_digest,
                            "mention": {
                                "text": seed.company.canonical_name,
                                "start": mention,
                                "end": mention + len(seed.company.canonical_name),
                            },
                        }
                    ],
                    "max_model_calls": 12,
                    "max_tool_calls": 20,
                    "deadline": (instant + timedelta(hours=1)).isoformat(),
                }
            )
        )
        policy = GoalHostPolicy(
            principal=p,
            actor_object_id=seed.actor.object_id,
            capability_provider_object_id=seed.company.object_id,
        )

        def compose(selected):
            reviewed = ReviewedCompanyWork(
                connection_factory, selected, policy, work_model, clock=FrozenClock(instant)
            )
            runtime = compose_runtime(
                connection_factory,
                NoSemanticCalls(),
                clock=FrozenClock(instant),
                company_work_installation=reviewed.installation,
            )
            reviewed.bind(runtime)
            return reviewed.installation

        def count_grants():
            with connection_factory() as conn:
                return conn.execute("SELECT count(*) FROM tool_execution.grants").fetchone()[0]

        baseline = count_grants()
        host = compose(config)
        assert not state["calls"] and count_grants() == baseline
        assert not {r for r in refs()} & {t.tool for t in host.dispatcher.discover(p)}

        def grant_all(generation=1):
            for ref in refs():
                provider = ref.tool_id.split(".")[0]
                resource_ids = frozenset(
                    {"UMINAR", "UMINAS"} if provider == "slack" else {"project:55", "100"}
                )
                old = manager.grant(p, ref)
                manager.put_grant(
                    p,
                    ToolGrant(
                        grant_id="explicit:" + ref.tool_id,
                        issuer_id=str(p.principal_id),
                        tenant_id=tenant,
                        principal_id=p.principal_id,
                        tool=ref,
                        connection_id=provider + "-operational",
                        connection_generation=generation,
                        effect="write"
                        if ref.tool_id in {"slack.dm.open", "slack.dm.post", "jira.issue.create"}
                        else "read",
                        resource_ids=resource_ids,
                        valid_until=instant + timedelta(hours=1),
                    ),
                    expected=old,
                )

        grant_all()

        def invoke(identity, tool, args, *, reconcile=False, corrects=None):
            return host.dispatcher.invoke(
                p,
                ToolInvocation(
                    command_id=identity,
                    tool=ToolRef(tool_id=tool, version=1),
                    arguments_json=json.dumps(args),
                    corrects_command_id=corrects,
                ),
                reconcile=reconcile,
            )

        opened = invoke("open-recipient", "slack.dm.open", {"resource_id": "UMINAR"})
        assert opened.status == "completed"
        conversation = json.loads(opened.data_json)["conversation_id"]
        before = len(state["writes"])
        wrong = invoke(
            "wrong-conversation",
            "slack.dm.post",
            {"resource_id": "UMINAR", "conversation_id": "DUMINAS", "text": "Native test request"},
        )
        assert wrong.status == "rejected" and len(state["writes"]) == before
        sent = invoke(
            "correct-conversation",
            "slack.dm.post",
            {
                "resource_id": "UMINAR",
                "conversation_id": conversation,
                "text": "Native test request",
            },
            corrects="wrong-conversation",
        )
        assert sent.status == "completed"
        ts = json.loads(sent.data_json)["native_id"]
        state["messages"]["1794000001.000001"] = {
            "ts": "1794000001.000001",
            "channel": conversation,
            "user": "UMINAR",
            "thread_ts": ts,
            "text": "The canary needs forty-eight hours.",
        }
        reply = invoke(
            "read-native-reply",
            "slack.dm.thread.read",
            {"resource_id": "UMINAR", "conversation_id": conversation, "thread_ts": ts},
        )
        assert reply.status == "completed" and "forty-eight hours" in reply.data_json
        state["lose_readback"] = True
        args = {
            "resource_id": "project:55",
            "issue_type_id": "9",
            "summary": "Native request follow-through",
            "description": "Use the confirmed canary requirement.",
        }
        unknown = invoke("create-after-reply", "jira.issue.create", args)
        assert unknown.status == "uncertain"
        writes = len(state["writes"])
        for provider in ("slack", "jira"):
            old = manager.connection(tenant, provider + "-operational")
            manager.put_connection(p, old.model_copy(update={"generation": 2}))
        grant_all(2)
        blocked = invoke(
            "read-after-rotation",
            "slack.dm.thread.read",
            {"resource_id": "UMINAR", "conversation_id": conversation, "thread_ts": ts},
        )
        assert blocked.status == "rejected" and blocked.feedback.code == "connection_changed"
        assert len(state["writes"]) == writes
        monkeypatch.setenv("FYRALIS_SIMULATED_WORK_TOKEN", "rotated-simulator-only")
        rotated = config.model_copy(
            update={
                "operational_accounts": tuple(
                    a.model_copy(update={"generation": 2}) for a in accounts
                )
            }
        )
        host = compose(rotated)
        recovered = invoke("create-after-reply", "jira.issue.create", args, reconcile=True)
        assert recovered.status == "completed" and len(state["writes"]) == writes
        assert len([row for row in state["writes"] if row[0] == "/rest/api/3/issue"]) == 1
        issue_id = json.loads(recovered.data_json)["native_id"]
        assert state["issues"][issue_id]["fields"]["summary"] == args["summary"]


def test_live_or_foreign_account_blocks_before_transport_or_secret_resolution(monkeypatch, tenant):
    account = OperationalAccount.model_validate_json(
        json.dumps(
            {
                "provider": "slack",
                "mode": "live",
                "connection_id": "slack-live",
                "actor_id": "UACTOR",
                "generation": 1,
                "base_url": "https://slack.com",
                "credential": {"variable_name": "FYRALIS_MISSING_TEST_TOKEN"},
                "resource_labels": {"UMINAR": []},
            }
        )
    )
    connection = ToolConnection(
        connection_id="slack-live",
        tenant_id=tenant,
        provider="slack",
        actor_id="UACTOR",
        generation=1,
    )
    with pytest.raises(PermissionError, match="qualification"):
        operational_bindings(account, tenant_id=tenant, read_connection=lambda k: connection)
    with pytest.raises(PermissionError, match="exact configured"):
        operational_bindings(
            account,
            tenant_id=tenant,
            read_connection=lambda k: connection.model_copy(update={"actor_id": "UOTHER"}),
        )
    with pytest.raises(ValueError, match="loopback"):
        OperationalAccount.model_validate_json(
            json.dumps({**account.model_dump(mode="json"), "mode": "simulator"})
        )
