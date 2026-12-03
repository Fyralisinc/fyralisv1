import asyncio
import copy
import json
import subprocess
from pathlib import Path

import pytest

from fyralis.providers.codex_transport import CodexCliExecutionError
from fyralis.providers.conversation_usage import ConversationBudget
from fyralis.semantic_loop import INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION, RunCapability
from scripts import run_current
from tests.providers.state_review_fixture import ScriptedReviewProvider
from tests.support.app_shared_identity_batch import TwoSources, staged
from tests.support.draft_edit_choices import assess_fixture_support, draft_choice
from tests.support.native_mcp import client


@pytest.mark.parametrize("failure", [KeyboardInterrupt, RuntimeError, None])
def test_current_runner_receipt_fault_keeps_primary_error_and_finishes_charge(
    tmp_path,
    monkeypatch,
    failure,
):
    primary = failure("original transport failure") if failure is not None else None
    captured = []
    armed = False
    receipts = tmp_path / "receipts"
    real_open = Path.open

    def faulted_open(path, *args, **kwargs):
        if armed and path.is_relative_to(receipts):
            raise OSError("receipt disk unavailable")
        return real_open(path, *args, **kwargs)

    def budget_factory(**kwargs):
        budget = ConversationBudget(**kwargs)
        captured.append(budget)
        return budget

    def transport(command, *args, **kwargs):
        nonlocal armed
        Path(command[-1]).write_text('{"checkpoint":"retained"}')
        armed = True
        if primary is not None:
            raise primary
        return subprocess.CompletedProcess(command, 0)

    class Provider:
        def __init__(self, config, **kwargs):
            schema, output = tmp_path / "schema.json", tmp_path / "response.json"
            schema.write_text("{}")
            kwargs["tool_runner"](
                ("fixture", "--output-schema", str(schema), "--output-last-message", str(output)),
                "prompt",
                tmp_path,
                1,
            )

    monkeypatch.setattr(Path, "open", faulted_open)
    monkeypatch.setattr(run_current, "ConversationBudget", budget_factory)
    monkeypatch.setattr(run_current, "_run_process", transport)
    monkeypatch.setattr(run_current, "CodexCliProvider", Provider)
    monkeypatch.setenv("FYRALIS_DATABASE_URL", "postgresql://unused-provider-free")
    with pytest.raises(type(primary) if primary is not None else OSError) as caught:
        run_current.main(
            [
                "assimilate",
                "--authorize-live",
                "--tenant",
                "tenant",
                "--principal",
                "principal",
                "--source",
                "source",
                "--receipts",
                str(receipts),
            ]
        )
    if primary is not None:
        assert caught.value is primary
        assert any("receipt also failed: OSError" in note for note in primary.__notes__)
    assert len(captured) == 1
    usage = captured[0].snapshot()
    assert usage["physical_calls"] == 1 and usage["in_flight_calls"] == 0
    assert usage["unknown_input_calls"] == 1


@pytest.mark.parametrize("goals", (False, True))
def test_inspect_exposes_resolved_selection_without_database_or_provider(
    monkeypatch, capsys, goals
):
    def forbidden(*args, **kwargs):
        raise AssertionError("inspection must not contact external dependencies")

    monkeypatch.setattr(run_current.psycopg, "connect", forbidden)
    monkeypatch.setattr(run_current, "_run_process", forbidden)
    assert run_current.main(["inspect", *(["--goals"] if goals else [])]) == 0
    config = json.loads(capsys.readouterr().out)
    assert config["semantic_config"]["prompt_version"] == INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION
    assert config["normal_write_capabilities"] == sorted(
        ["search", "object_state", *(["goal"] if goals else [])]
    )
    assert config["goal_contract_version"] == ("goal-v2" if goals else None)
    assert config["embeddings"] == "disabled"
    assert config["learning"].startswith("native research and Goal reasoning")
    assert config["identity_and_assimilation"].endswith(" -> propose_atomic_joint_batch")


@pytest.mark.parametrize("goals", (False, True))
@pytest.mark.parametrize("frozen", (False, True))
def test_command_uses_shared_identity_service_and_replays(
    connection_factory, postgres_database_url, tenant, tmp_path, monkeypatch, goals, frozen
):
    fixture_app, ids, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern. Its delivery milestone is August 7.",
            "Project Lantern's delivery milestone is August 7.",
        ),
    )
    model = TwoSources()

    class Provider(ScriptedReviewProvider):
        supports_identity_selectors = False  # The scripted response uses the legacy wire.

        def reconcile_identity_batch(self, *args, **kwargs):
            assert (RunCapability.GOAL in args[0].capabilities) == goals
            return model.reconcile_identity_batch(*args)

    monkeypatch.setattr(run_current, "CodexCliProvider", Provider)
    monkeypatch.setenv("FYRALIS_DATABASE_URL", postgres_database_url)
    arguments = [
        "assimilate",
        "--authorize-live",
        "--tenant",
        str(tenant),
        "--principal",
        str(viewer.principal_id),
    ]
    if goals:
        arguments.append("--goals")
    for compartment in viewer.compartments:
        arguments += ["--compartment", compartment]
    for source in ids:
        arguments += ["--source", str(source)]
    if frozen:
        with connection_factory() as connection:
            routes = connection.execute(
                "SELECT event_id FROM evidence.route_outbox WHERE evidence_id=ANY(%s)",
                (list(ids),),
            ).fetchall()
        for (route,) in routes:
            arguments += ["--route-event-id", route]
        with pytest.raises(ValueError, match="claimed frozen routes differ"):
            run_current.main([*arguments, "--receipts", str(tmp_path / "held-rejected")])
        assert model.calls == 0
        for ordinal in range(len(ids)):
            fixture_app.evidence.release_identity_route(tenant, f"held:{ordinal}")
    for attempt in ("first", "replay"):
        output = tmp_path / attempt
        assert run_current.main([*arguments, "--receipts", str(output)]) == 0
        receipt = json.loads((output / "result.json").read_text())
        invocation = json.loads((output / "invocation.json").read_text())
        configuration = json.loads((output / "configuration.json").read_text())
        assert invocation["goals"] == goals
        assert invocation["normal_write_capabilities"] == configuration["normal_write_capabilities"]
        assert ("goal" in configuration["normal_write_capabilities"]) == goals
        assert receipt["acknowledged"]
        assert receipt["replayed"] == (attempt == "replay")
        assert (
            json.loads((output / "configuration.json").read_text())["semantic_config"][
                "prompt_version"
            ]
            == INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION
        )
    changed = [item for item in arguments if item != "--goals"]
    if not goals:
        changed.append("--goals")
    changed_output = tmp_path / "changed-selection"
    with pytest.raises(
        ValueError,
        match=(
            "claimed frozen routes differ"
            if frozen
            else "fresh held sources for this capability selection"
        ),
    ):
        run_current.main([*changed, "--receipts", str(changed_output)])
    assert not (changed_output / "result.json").exists()
    # The rejected selection change does not damage exact replay of the original contract.
    original_again = tmp_path / "original-again"
    assert run_current.main([*arguments, "--receipts", str(original_again)]) == 0
    assert json.loads((original_again / "result.json").read_text())["replayed"]
    assert model.calls == 1


@pytest.mark.parametrize("action", ("learn", "learning-status", "resume-learning"))
def test_goal_selection_rejects_non_assimilation_actions(action, capsys):
    with pytest.raises(SystemExit) as error:
        run_current.main([action, "--goals"])
    assert error.value.code == 2
    assert "--goals applies only to inspect or assimilate" in capsys.readouterr().err


@pytest.mark.parametrize("mistake", (None, "locator", "state_owner", "goal_owner", "registry"))
def test_current_atomic_cli_wire_publishes_identity_state_goal_and_replays(
    connection_factory, postgres_database_url, tenant, tmp_path, monkeypatch, mistake
):
    import jsonschema

    fixture_app, sources, viewer = staged(
        connection_factory,
        tenant,
        (
            "Start Project Lantern, our continuing recovery engine. "
            "Its delivery milestone is August 7.",
        ),
    )
    stages = []

    def transport(command, prompt, workspace, timeout, **kwargs):
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_text())
        if "NATIVE RUNTIME BINDING (atomic-joint-v3-acquisition)" in prompt:
            stages.append("atomic_joint")
            payload = json.loads(
                prompt.split("BELIEF_RECONCILIATION_REQUEST_JSON_BEGIN\n")[1].split(
                    "\nBELIEF_RECONCILIATION_REQUEST_JSON_END"
                )[0]
            )
            cards = json.loads(prompt.split("identity_sources=")[1].splitlines()[0])
            evidence = payload["trigger_evidence_handles"][0]
            result = {
                "result": {
                    "identity_batch": {
                        "sources": [
                            {
                                "source": "S1",
                                "decisions": {
                                    "proposals": [
                                        {
                                            "action": "create",
                                            "mention": {
                                                "text": "Project Lantern",
                                                "passage": cards[0]["passages"][0]["handle"],
                                                "choice": None,
                                            },
                                            "local_id": "N1",
                                            "name": "Project Lantern",
                                            "kind": "project",
                                            "support": [],
                                            "reason": "The source introduces a continuing project.",
                                            "author_fallback": False,
                                        }
                                    ]
                                },
                                "withdrawal_reason": None,
                            }
                        ],
                        "finish": True,
                    },
                    "response": {
                        "kind": "finalize",
                        "objects": [
                            {
                                "object": "S1/N1",
                                "beliefs": [
                                    {
                                        "decision": "current",
                                        "stable_question": "What is the delivery milestone?",
                                        "current_answer": "Project Lantern's delivery milestone is August 7.",
                                        "admission_path": "direct_durable",
                                        "consequence": "Defines its milestone.",
                                        "basis_evidence_handles": [evidence],
                                        "contextual_objects": [],
                                    }
                                ],
                                "remove": [],
                            }
                        ],
                        "open_investigations": [],
                        "investigation_decisions": [],
                        "goal_updates": [
                            {
                                "operation": "add",
                                "owner": "S1/N1",
                                "desired_state": "Deliver Project Lantern by August 7.",
                                "standing": "inferred",
                                "grounded_objects": ["S1/N1"],
                                "contextual_objects": [],
                                "basis_evidence": [evidence],
                                "reason": "The source establishes its pursuit.",
                            }
                        ],
                    },
                }
            }
            proposal = result["result"]
            wrong = copy.deepcopy(proposal)
            mistakes = {"locator", "state_owner", "goal_owner"}
            if mistake == "locator":
                wrong["identity_batch"]["sources"][0]["decisions"]["proposals"][0]["mention"][
                    "choice"
                ] = "unissued-mention-choice"
            elif mistake == "state_owner":
                wrong["response"]["objects"][0]["object"] = "h_not_issued"
            elif mistake == "goal_owner":
                wrong["response"]["goal_updates"][0]["owner"] = "h_not_issued"

            async def stage():
                async with client(command, kwargs["child_environment"]) as sdk:
                    listed = {t.name: t for t in (await sdk.list_tools()).tools}
                    assert "apply_identity_decisions" not in listed
                    assert "submit_core_goal_participation" not in listed
                    assert "identity_batch" in str(listed["stage_state_changes"].input_schema)
                    packet = (
                        await assess_fixture_support(
                            sdk, await sdk.call_tool("stage_state_changes", {"submission": wrong})
                        )
                    ).structured_content
                    if mistake in mistakes:
                        if "settled" in packet:
                            assert packet["settled"] is False, packet
                            assert packet["canonical_feedback"]["code"], packet
                        else:
                            assert packet["code"] == "unissued_reference", packet
                        with connection_factory() as c:
                            assert c.execute("SELECT count(*) FROM objects.objects").fetchone() == (
                                0,
                            )
                            assert c.execute(
                                "SELECT count(*) FROM semantic_runs.goal_versions"
                            ).fetchone() == (0,)
                        if not packet.get("edit_targets"):
                            # Wire rejection precedes a retained draft. Explicitly
                            # correct the initial envelope with the issued reference.
                            packet = (
                                await assess_fixture_support(
                                    sdk,
                                    await sdk.call_tool(
                                        "stage_state_changes",
                                        {
                                            "submission": proposal,
                                        },
                                    ),
                                )
                            ).structured_content
                            amendment = None
                        elif mistake == "locator":
                            amendment = {
                                "updates": [
                                    {
                                        "target": draft_choice(packet, fields=("text", "passage")),
                                        "fields": {"choice": None},
                                    }
                                ]
                            }
                        else:
                            collection = "objects" if mistake == "state_owner" else "goal_updates"
                            fields = (
                                ("beliefs", "remove")
                                if mistake == "state_owner"
                                else (
                                    "desired_state",
                                    "standing",
                                )
                            )
                            amendment = {
                                "removals": [draft_choice(packet, fields=fields)],
                                "additions": [
                                    {
                                        "target": draft_choice(
                                            packet,
                                            kind="collection",
                                            label=collection,
                                        ),
                                        "value": proposal["response"][collection][0],
                                    }
                                ],
                            }
                        if amendment is not None:
                            packet = (
                                await assess_fixture_support(
                                    sdk,
                                    await sdk.call_tool(
                                        "amend_state_changes",
                                        {
                                            "amendment": amendment,
                                        },
                                    ),
                                )
                            ).structured_content
                    assert packet["settled"], packet
                    with connection_factory() as c:
                        assert c.execute("SELECT count(*) FROM objects.objects").fetchone() == (0,)
                        assert c.execute(
                            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
                        ).fetchone() == (0,)
                    if mistake == "registry":
                        from tests.retrieval.conftest import register_object

                        register_object(
                            fixture_app.objects,
                            tenant,
                            "Concurrent unrelated project",
                            "concurrent-native-staging",
                        )
                    return {"result": {"done": True}}

            result = asyncio.run(stage())
        else:
            raise AssertionError("Current assimilation invoked an independent reviewer")
        jsonschema.validate(result, schema)
        Path(command[command.index("--output-last-message") + 1]).write_text(json.dumps(result))
        kwargs["diagnostic_sink"]({"cli_event": "turn.completed", "usage": {"input_tokens": 0}})
        return subprocess.CompletedProcess(command, 0, "", "")

    class ForbiddenReviewer(run_current.CodexCliProvider):
        # An old plugin advertising review must not reactivate the retired stage.
        requires_core_goal_participation_review = True

        def review_core_goal_participation(self, *args, **kwargs):
            raise AssertionError("Current CLI dispatched the retired core Goal reviewer")

    monkeypatch.setattr(run_current, "CodexCliProvider", ForbiddenReviewer)
    monkeypatch.setattr(run_current, "_run_process", transport)
    monkeypatch.setenv("FYRALIS_DATABASE_URL", postgres_database_url)
    arguments = [
        "assimilate",
        "--goals",
        "--authorize-live",
        "--tenant",
        str(tenant),
        "--principal",
        str(viewer.principal_id),
        "--source",
        str(sources[0]),
        "--max-calls",
        "1",
    ]
    if mistake == "registry":
        from fyralis.objects import IdentityValidationError

        receipts = tmp_path / "registry-changed"
        with pytest.raises(IdentityValidationError, match="registry fence changed"):
            run_current.main([*arguments, "--receipts", str(receipts)])
        assert stages == ["atomic_joint"]
        assert json.loads((receipts / "usage.json").read_text())["physical_calls"] == 1
        with connection_factory() as c:
            assert c.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone() == (0,)
            assert c.execute(
                "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
            ).fetchone() == (0,)
        return
    for label in ("first", "replay"):
        receipts = tmp_path / label
        assert run_current.main([*arguments, "--receipts", str(receipts)]) == 0
        result = json.loads((receipts / "result.json").read_text())
        assert result["acknowledged"] and result["replayed"] == (label == "replay")
        usage = json.loads((receipts / "usage.json").read_text())
        assert usage["physical_calls"] == (1 if label == "first" else 0)
    assert stages == ["atomic_joint"]
    with connection_factory() as c:
        assert c.execute(
            "SELECT count(*) FROM objects.objects WHERE canonical_name='Project Lantern'"
        ).fetchone() == (1,)
        assert c.execute(
            "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions"
        ).fetchone() == (1,)
        assert c.execute("SELECT count(*) FROM semantic_runs.goal_versions").fetchone() == (1,)


def test_gap_worker_command_requires_explicit_owner_scope():
    with pytest.raises(SystemExit) as error:
        run_current.main(["refresh-gaps"])
    assert error.value.code == 2


def test_operator_reserves_durably_before_transport_and_preserves_failure(
    connection_factory, postgres_database_url, tenant, tmp_path, monkeypatch
):
    _, ids, viewer = staged(connection_factory, tenant, ("Project Lantern has a scope update.",))
    receipts = tmp_path / "reserved-failure"

    def interrupted(*args, **kwargs):
        assert json.loads((receipts / "usage.json").read_text())["physical_calls"] == 1
        assert (receipts / "call-0001-request.json").is_file()
        raise TimeoutError("known test transport failure")

    monkeypatch.setenv("FYRALIS_DATABASE_URL", postgres_database_url)
    monkeypatch.setattr(run_current, "_run_process", interrupted)
    with pytest.raises(CodexCliExecutionError, match="could not be started"):
        run_current.main(
            [
                "assimilate",
                "--authorize-live",
                "--tenant",
                str(tenant),
                "--principal",
                str(viewer.principal_id),
                "--source",
                str(ids[0]),
                "--receipts",
                str(receipts),
                *[
                    arg
                    for compartment in viewer.compartments
                    for arg in ("--compartment", compartment)
                ],
            ]
        )
    assert json.loads((receipts / "usage.json").read_text())["physical_calls"] == 1
    failure = json.loads((receipts / "call-0001-failure.json").read_text())
    assert failure == {"type": "TimeoutError", "message": "known test transport failure"}
    usage = json.loads((receipts / "usage.json").read_text())
    assert usage["unknown_input_calls"] == 1 and usage["in_flight_calls"] == 0
    hold = json.loads((receipts / "budget-hold.json").read_text())
    assert hold["error_code"] == "conversation_unknown_input_usage"
    assert hold["dispatch_attempt_charged"] is True


@pytest.mark.parametrize("status", ["budget_paused", "publication_pending"])
def test_learning_watch_uses_bounded_cycles_and_stops_at_required_attention(
    postgres_database_url, tmp_path, monkeypatch, status
):
    from fyralis.app.learning_worker import BackgroundLearningWorker

    calls = []

    def tick(self, principal, **kwargs):
        calls.append(kwargs)
        return {"status": status}

    monkeypatch.setenv("FYRALIS_DATABASE_URL", postgres_database_url)
    monkeypatch.setattr(BackgroundLearningWorker, "run_once", tick)
    monkeypatch.setattr(
        run_current.time,
        "sleep",
        lambda _: (_ for _ in ()).throw(AssertionError("Paused work must stop watch")),
    )
    receipts = tmp_path / "bounded-learning"
    assert (
        run_current.main(
            [
                "learn",
                "--watch",
                "--authorize-live",
                "--tenant",
                "bounded-learning",
                "--principal",
                "operator",
                "--receipts",
                str(receipts),
            ]
        )
        == 1
    )
    assert calls == [{"max_passes": 1, "fallback_owner_object_id": None}]
    assert json.loads((receipts / "poll-0001.json").read_text())["status"] == status


def test_recurring_goal_worker_keeps_receipts_and_stops_on_attention(
    connection_factory, postgres_database_url, tmp_path, monkeypatch
):
    from fyralis.app.goal_gap_worker import GoalGapWorker, GoalGapWorkerResult

    calls = []
    original = GoalGapWorker.run_once

    def tick(self, principal, **kwargs):
        calls.append(principal)
        if len(calls) == 1:
            return original(self, principal, **kwargs)
        return GoalGapWorkerResult(goal_review={"status": "needs_attention"})

    monkeypatch.setenv("FYRALIS_DATABASE_URL", postgres_database_url)
    monkeypatch.setattr(GoalGapWorker, "run_once", tick)
    monkeypatch.setattr(run_current.time, "sleep", lambda _: None)
    monkeypatch.setattr(
        run_current,
        "_run_process",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("No model call")),
    )
    receipts = tmp_path / "goal-watch"
    assert (
        run_current.main(
            [
                "refresh-gaps",
                "--watch",
                "--authorize-live",
                "--tenant",
                "goal-watch",
                "--principal",
                "operator",
                "--gap-owner-object-id",
                "owner",
                "--receipts",
                str(receipts),
            ]
        )
        == 1
    )
    assert len(calls) == 2
    assert json.loads((receipts / "poll-0001.json").read_text())["processed"] == 0
    assert (
        json.loads((receipts / "poll-0002.json").read_text())["goal_review"]["status"]
        == "needs_attention"
    )
    assert (receipts / "usage.json").exists()


def test_gap_worker_idle_command_is_bounded_and_makes_no_provider_call(
    postgres_database_url,
    tenant,
    tmp_path,
    monkeypatch,
):
    def forbidden(*args, **kwargs):
        raise AssertionError("idle gap worker must not invoke a model")

    monkeypatch.setattr(run_current, "_run_process", forbidden)
    monkeypatch.setenv("FYRALIS_DATABASE_URL", postgres_database_url)
    receipts = tmp_path / "idle-gap-worker"
    assert (
        run_current.main(
            [
                "refresh-gaps",
                "--authorize-live",
                "--tenant",
                str(tenant),
                "--principal",
                "gap-worker-test",
                "--gap-owner-object-id",
                "known-owner",
                "--max-gap-refreshes",
                "1",
                "--max-calls",
                "2",
                "--receipts",
                str(receipts),
            ]
        )
        == 0
    )
    result = json.loads((receipts / "result.json").read_text())
    assert result["processed"] == result["failed"] == 0
    configuration = json.loads((receipts / "configuration.json").read_text())
    assert configuration["gap_owner_object_ids"] == ["known-owner"]


def test_goal_host_requires_secret_and_attributed_write_scope(monkeypatch, tmp_path):
    monkeypatch.delenv("FYRALIS_GOAL_API_TOKEN", raising=False)
    with pytest.raises(SystemExit):
        run_current.main(["serve-goals"])
    monkeypatch.setenv("FYRALIS_GOAL_API_TOKEN", "a" * 40)
    with pytest.raises(SystemExit):
        run_current.main(["serve-goals", "--declare-goal-owner-object-id", "owner"])


@pytest.mark.parametrize("shutdown_signal", (False, True))
def test_goal_host_command_binds_loopback_with_private_server_owned_grants(
    monkeypatch, tmp_path, capsys, shutdown_signal
):
    import uvicorn

    captured = []
    secret = "test-only-bearer-secret-" + "x" * 32
    monkeypatch.setenv("FYRALIS_GOAL_API_TOKEN", secret)
    monkeypatch.setenv("FYRALIS_DATABASE_URL", "unused-startup-database")

    def forbidden(*args, **kwargs):
        raise AssertionError("host startup does not read a database or invoke a model")

    def serve(application, **kwargs):
        captured.append(kwargs)
        assert kwargs["host"] == "127.0.0.1"
        assert kwargs["proxy_headers"] is False
        assert kwargs["access_log"] is False
        assert secret not in repr(application)
        if shutdown_signal:
            raise SystemExit(0)

    monkeypatch.setattr(uvicorn, "run", serve)
    monkeypatch.setattr(run_current.psycopg, "connect", forbidden)
    monkeypatch.setattr(run_current, "_run_process", forbidden)
    receipts = tmp_path / "server"
    arguments = [
        "serve-goals",
        "--authorize-live",
        "--tenant",
        "pilot-tenant",
        "--principal",
        "pilot-operator",
        "--goal-actor-object-id",
        "person-1",
        "--declare-goal-owner-object-id",
        "owner-a",
        "--gap-owner-object-id",
        "owner-b",
        "--max-calls",
        "8",
        "--receipts",
        str(receipts),
    ]
    if shutdown_signal:
        with pytest.raises(SystemExit):
            run_current.main(arguments)
    else:
        assert run_current.main(arguments) == 0
    config = json.loads((receipts / "configuration.json").read_text())
    policy = config["goal_host_policy"]
    assert policy["principal"]["principal_id"] == "pilot-operator"
    assert policy["declaration_owner_object_ids"] == ["owner-a"]
    assert policy["refresh_owner_object_ids"] == ["owner-b"]
    assert policy["clarification_owner_object_ids"] == []
    assert json.loads((receipts / "usage.json").read_text())["physical_calls"] == 0
    assert captured and secret not in capsys.readouterr().out
    assert all(secret not in p.read_text() for p in receipts.glob("*.json"))


def test_inspect_preserves_explicit_campaign_bounds_without_dependencies(monkeypatch, capsys):
    def forbidden(*args, **kwargs):
        raise AssertionError("inspection must not contact external dependencies")

    monkeypatch.setattr(run_current.psycopg, "connect", forbidden)
    monkeypatch.setattr(run_current, "_run_process", forbidden)
    assert (
        run_current.main(
            [
                "inspect",
                "--goals",
                "--bootstrap-max-characters",
                "60000",
                "--max-open-investigations",
                "100",
                "--company-state-owner-object-id",
                "obj_company",
            ]
        )
        == 0
    )
    config = json.loads(capsys.readouterr().out)["semantic_config"]
    assert config["bootstrap_max_characters"] == 60000
    assert config["max_open_investigations_per_tenant"] == 100
    assert config["company_state_owner_object_id"] == "obj_company"


@pytest.mark.parametrize(
    "extra",
    [
        ["--route-event-id", "r1", "--route-event-id", "r1"],
        ["--route-event-id", "r1", "--route-event-id", "r2"],
    ],
)
def test_exact_route_cli_rejects_incomplete_or_duplicate_membership_before_contact(
    monkeypatch, tmp_path, extra
):
    def forbidden(*args, **kwargs):
        raise AssertionError("invalid membership must not contact dependencies")

    monkeypatch.setattr(run_current.psycopg, "connect", forbidden)
    monkeypatch.setattr(run_current, "_run_process", forbidden)
    monkeypatch.setenv("FYRALIS_DATABASE_URL", "postgresql:///unused")
    receipts = tmp_path / "refused"
    with pytest.raises(SystemExit) as error:
        run_current.main(
            [
                "assimilate",
                "--authorize-live",
                "--tenant",
                "alpen",
                "--principal",
                "worker",
                "--source",
                "e1",
                "--receipts",
                str(receipts),
                *extra,
            ]
        )
    assert error.value.code == 2 and not receipts.exists()
