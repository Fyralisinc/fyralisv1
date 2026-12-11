"""Installed synthetic Ask to Work rehearsal with exact authority and recovery checks."""

import hashlib
import json
import os
import sys
import time
from contextlib import ExitStack
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest

from fyralis.app import GoalHostPolicy
from fyralis.foundation import PrincipalId, TenantId
from fyralis.objects import ObjectKind
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.semantic_loop import SemanticExecutionConfig
from scripts.company_release import verify_release
from scripts.serve_company_preview import compose_company_profile
from tests.product import test_goal_work_recovery_journey as native
from tests.support.semantic_loop_state_discovery import seed

from . import pilot_inputs as inputs
from .database import owned
from .pilot_host import Host, Session


def write(path, body):
    path.write_text(json.dumps(body, indent=2, default=str) + "\n")


def rehearse(
    root: Path,
    directory: Path,
    *,
    native_only: bool,
    exercise_permissions: bool = True,
    lose_jira_response: bool = False,
):
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    os.umask(0o077)
    release = verify_release(root / "release.json", static_root=root / "plugins/web/client/dist")
    receipts = {
        "release_id": release.release_id,
        "source_inventory_digest": release.source_inventory_digest,
        "manifest_sha256": hashlib.sha256((root / "release.json").read_bytes()).hexdigest(),
        "mode": "native" if native_only else "browser",
        "permission_scenarios_selected": exercise_permissions,
        "physical_model_calls": 0,
        "external_company_account_calls": 0,
        "executed": [],
        "ask_stages": [],
        "scope": "controlled semantic choices and loopback adapters",
    }
    write(directory / "result.json", receipts)
    from scripts.serve_company_preview import NoModel

    def scope_guard(event, values):
        if event == "socket.connect":
            endpoint = values[1]
            if isinstance(endpoint, tuple) and endpoint[0] not in ("127.0.0.1", "::1"):
                raise PermissionError(f"QA accepts only local network services: {endpoint[0]}")
        if event == "subprocess.Popen":
            name = Path(values[0]).name
            if name not in ("node",):
                raise PermissionError(f"QA model and system process execution disabled: {name}")

    sys.addaudithook(scope_guard)
    session = Host(directory, release, root)
    browser = None
    local = {}
    config = SemanticExecutionConfig(provider_id="controlled", model_version="fixture")

    def capture():
        write(directory / "result.json", receipts)

    def native_request(role):
        return Session(session, role)

    def compose(connect, model, role, installed=None):
        # Both signed-in profiles share one simulated time, including the exact review timestamp.
        # The reviewer still has no installed Work authority.
        work = SimpleNamespace(
            clock=local["clock"],
            installation=installed,
            demonstration_authorizer=None,
            bind=lambda runtime: None,
        )
        return compose_company_profile(
            connect,
            model,
            role,
            semantic_config=config,
            goal_gap_config=config,
            reviewed_work=work,
            scientific_learning_model=NoModel(),
            identity_model=NoModel(),
        )

    def start_profiles(operator_runtime):
        operator, reviewer = local["roles"]
        reviewer_runtime = compose(local["connect"], local["model"], reviewer)
        session.start(
            [("operator", operator, operator_runtime), ("reviewer", reviewer, reviewer_runtime)]
        )
        local["api"] = {role: native_request(role) for role in ("operator", "reviewer")}
        identities = [client.identity for client in local["api"].values()]
        assert (
            len({i["principal_id"] for i in identities})
            == len({i["actor_object_id"] for i in identities})
            == 2
        )
        receipts["identities"] = identities

    old_setup, old_compose = native.setup, native.compose_runtime

    def setup(
        connect,
        tmp,
        tenant,
        clock,
        operator,
        reviewer,
        url,
        model,
        *,
        existing_goal_id=None,
        **kwargs,
    ):
        nonlocal browser
        local.update(
            connect=connect, clock=clock, roles=(operator, reviewer), model=model, tenant=tenant
        )
        runtime, host, goal, source = old_setup(
            connect,
            tmp,
            tenant,
            clock,
            operator,
            reviewer,
            url,
            model,
            goal_statement=inputs.TITLE,
            existing_goal_id=existing_goal_id,
            **kwargs,
        )
        # The native recovery fixture does not install a browser Work context.
        # Use its existing operator and workspace grants for the resource screen.
        host.context = lambda principal: {
            "actor_object_id": str(operator.actor_object_id),
            "provider_object_id": str(next(iter(operator.product_goal_owner_object_ids))),
            "workspace_ids": [
                resource
                for resource in ("company-files",)
                if host._can_read_workspace(principal, resource)
            ],
        }
        local.update(runtime=runtime, host=host, goal=goal, source=source)
        if existing_goal_id is None:
            for label, key, text in [
                ("CementCo B-042 dock note", "dock", inputs.HISTORY),
                ("CementCo B-042 Noora correction", "correction", inputs.CORRECTION),
            ]:
                obj = native.register_object(
                    runtime.objects, tenant, label, key, kind=ObjectKind.DOCUMENT
                )
                item = seed(
                    connect,
                    runtime.evidence,
                    runtime.objects,
                    tenant,
                    obj,
                    text,
                    viewer=operator.principal,
                    source_locator=f"source://synthetic-manufacturing/{key}",
                )
                receipts.setdefault("manufacturing_sources", {})[key] = str(item.evidence_id)
            local["url"] = url
        if existing_goal_id is None:
            tick = host.work.tick

            def tick_with_steering(principal, work_id, *args_tick, **kwargs_tick):
                frame = host.work.store.read(principal, work_id)
                if (
                    not receipts.get("steering")
                    and frame.plan_needs_revision
                    and frame.plan_history
                    and not frame.pending
                    and any(item.key.startswith("provider-reply:") for item in frame.inputs)
                ):
                    assignment = receipts["assignment_id"]
                    text = "Keep the bill hold open pending reconciliation."
                    api = local["api"]["operator"]
                    endpoint = "/api/work/" + work_id + "/control"
                    if local.get("ui"):
                        command = observe(
                            "steering",
                            runtime,
                            local["roles"],
                            goal,
                            local["asks"][-1]["conversation_id"],
                            assignment,
                        )
                    else:
                        command = dict(
                            kind="steer",
                            message=text,
                            expected_version=frame.version,
                            command_id="qa-steer-reconciled-reply",
                        )
                        api.request("POST", endpoint, command)
                    changed = api.request("GET", "/api/work/" + work_id)["work"]
                    assert (
                        command["expected_version"] == frame.version
                        and command["kind"] == "steer"
                        and command["message"] == text
                    )
                    assert "Requester steer: " + text in changed["messages"]
                    receipts["steering"] = dict(
                        command=command, work_id=work_id, version=changed["version"]
                    )
                    capture()
                try:
                    return tick(principal, work_id, *args_tick, **kwargs_tick)
                except PermissionError:
                    import traceback

                    print("Native tick denied before worker handling", work_id, flush=True)
                    traceback.print_exc()
                    raise

            patch.setattr(host.work, "tick", tick_with_steering)
        start_profiles(runtime)
        if not native_only and existing_goal_id is None:
            from .browser.browser_probe import PilotBrowser
            from .browser.pilot_journey import PilotJourney

            browser = PilotBrowser(
                directory / "browser",
                {
                    "origin": session.origin,
                    **{
                        role: {"credential_file": str(path)}
                        for role, path in session.credentials.items()
                    },
                },
            )
            local["ui"] = PilotJourney(browser, release.release_id)
        return runtime, host, goal, source

    def integrated_compose(connect, model, **kwargs):
        if "company_work_installation" not in kwargs:
            return old_compose(connect, model, **kwargs)
        return compose(connect, model, local["roles"][0], kwargs["company_work_installation"])

    roles = []

    def role_policy(**kwargs):
        if roles:
            kwargs["principal"] = kwargs["principal"].model_copy(
                update={"principal_id": PrincipalId("pilot-reviewer")}
            )
            for key in (
                "declaration_owner_object_ids",
                "refresh_owner_object_ids",
                "next_owner_object_ids",
                "outcome_owner_object_ids",
            ):
                kwargs[key] = frozenset()
        policy = GoalHostPolicy(**kwargs)
        roles.append(policy)
        return policy

    def ask_api(goal):
        client = local["api"]["operator"]
        previous, thread, rows = None, "pilot-manufacturing-receiving", []
        for i, question in enumerate([inputs.QUESTION, inputs.FOLLOWUP, inputs.INSTRUCTION]):
            params = dict(
                request_id="qa-turn-" + str(i),
                question=question,
                message_text=question,
                thread_id=thread,
                goal_id=goal.goal_id,
                goal_version_id=goal.version_id,
            )
            if previous:
                params["parent_request_id"] = previous
            row = client.request("POST", "/api/ask", params, status=(200, 202))
            previous = row["conversation_id"]
            for _ in range(160):
                if row.get("status") not in ("pending", "running"):
                    break
                time.sleep(0.1)
                row = client.request("GET", "/api/ask/" + previous, status=(200, 202))
            if row.get("status") != "completed":
                with local["connect"]() as conn:
                    errors = conn.execute(
                        "SELECT request_id, status, error_code "
                        "FROM semantic_runs.product_ask_requests"
                    ).fetchall()
                    receipts["ask_errors"] = errors
                capture()
            assert row.get("status") == "completed", row
            rows.append(row)
        return thread, rows

    def check_answers(thread, rows):
        reviewer = local["api"]["reviewer"]
        assert len(rows) == 3 and len({r["conversation_id"] for r in rows}) == 3
        observed = []
        for i, row in enumerate(rows):
            rid = row["conversation_id"]
            typed = local["runtime"].answering.product_requests.read(roles[0].principal, rid)[
                "question_request"
            ]
            assert typed["thread_id"] == thread, typed
            assert typed.get("parent_request_id") == (
                None if i == 0 else rows[i - 1]["conversation_id"]
            )
            assert typed["config"]["prompt_version"] == "product-ask-v37-answer-basis", typed[
                "config"
            ]
            observed.append(
                dict(
                    conversation_id=rid,
                    prompt_version=typed["config"]["prompt_version"],
                    parent=typed.get("parent_request_id"),
                )
            )
        assert inputs.HISTORY_ANSWER in json.dumps(rows[0], ensure_ascii=False)
        assert inputs.CORRECTION_ANSWER in json.dumps(rows[1], ensure_ascii=False), rows[1]
        assert all(
            row.get("citations")
            or any(
                seg.get("citations") or seg.get("citation_ids") for seg in row.get("segments", [])
            )
            for row in rows[:2]
        ), rows[:2]
        assert set(receipts["manufacturing_sources"].values()) <= {
            str(cid) for r in rows[:2] for cid in source_ids(r)
        }, rows[1]
        if exercise_permissions:
            denial = reviewer.request("GET", "/api/ask/threads/" + thread, status=(403, 404))
            assert "messages" not in denial and "answer" not in denial
            receipts["foreign_thread_rejection"] = denial["error"]
            reviewer.request(
                "POST",
                "/api/ask",
                {
                    "request_id": "reviewer-denied",
                    "question": inputs.QUESTION,
                    "message_text": inputs.QUESTION,
                },
                status=403,
            )
        local["thread"], local["asks"] = thread, rows
        receipts.update(thread_id=thread, turns=observed)
        write(directory / "ask-answers.json", rows)
        capture()
        return rows[-1]

    def source_ids(data):
        if isinstance(data, dict):
            for k, v in data.items():
                if k in ("evidence_id", "source_id") and isinstance(v, str):
                    yield v
                elif k.endswith("evidence_ids") and isinstance(v, list):
                    yield from v
                else:
                    yield from source_ids(v)
        elif isinstance(data, list):
            for v in data:
                yield from source_ids(v)

    def ask_ui(goal):
        result = local["ui"].ask(
            goal_id=goal.goal_id,
            goal_version=goal.version_id,
            title=inputs.TITLE,
            question=inputs.QUESTION,
            correction=inputs.FOLLOWUP,
            delegate=inputs.INSTRUCTION,
            earlier_source=inputs.HISTORY,
            corrected_source=inputs.CORRECTION,
        )
        return result["thread_id"], [
            local["api"]["operator"].request("GET", "/api/ask/" + rid)
            for rid in result["conversation_ids"]
        ]

    class NativeRoutes:
        def __init__(self, runtime, policy, directory):
            self.role = "operator" if policy.principal == roles[0].principal else "reviewer"

        def request(self, method, path, payload=None, **kwargs):
            if (
                local.get("ui")
                and method == "POST"
                and path.endswith("/commands")
                and kwargs.get("status", 200) == 200
                and (payload or {}).get("kind") in ("pause", "resume")
            ):
                stage = payload["kind"] + "-assignment"
                browser_command = observe(
                    stage,
                    local["runtime"],
                    local["roles"],
                    local["goal"],
                    local["asks"][-1]["conversation_id"],
                    receipts["assignment_id"],
                )
                assert (
                    browser_command["kind"] == payload["kind"]
                    and browser_command["expected_version"] == payload["expected_version"]
                )
                payload = browser_command
            reply = local["api"][self.role].request(method, path, payload, **kwargs)
            if path.startswith("/api/decisions/") and reply.get("status") == "committed":
                issued = datetime.fromisoformat(reply["committed_at"])
                worker_time = local["clock"].now()
                assert issued <= worker_time, (
                    "The reviewer and the worker must share the synthetic clock"
                )
                receipts["approval"] = {
                    "decision_id": reply["decision_id"],
                    "actor": reply["committed_by"],
                    "chosen_option_id": reply["chosen_option_id"],
                    "reviewer_time": issued,
                    "worker_time": worker_time,
                }
                capture()
            return reply

        def ask(
            self,
            goal=None,
            *,
            work_id=None,
            message=native.ASK,
            request_id="recover-on-original-work-link",
            timeout=30,
        ):
            if work_id is None:
                return check_answers(*(ask_api(goal) if native_only else ask_ui(goal)))
            client = local["api"][self.role]
            row = client.request(
                "POST",
                "/api/ask",
                {
                    "request_id": request_id,
                    "question": message,
                    "message_text": message,
                    "work_id": work_id,
                },
                status=(200, 202),
            )
            deadline = time.monotonic() + timeout
            while row.get("status") in ("pending", "running") and time.monotonic() < deadline:
                time.sleep(0.1)
                row = client.request("GET", "/api/ask/" + row["conversation_id"], status=(200, 202))
            assert row.get("status") == "completed", row
            return row

    def observe(stage, runtime, policies, goal, last_turn, assignment_id):
        receipts["executed"].append(stage)
        receipts["assignment_id"] = assignment_id
        receipts["goal_id"] = goal.goal_id
        print(stage, flush=True)
        capture()
        ui = local.get("ui")
        ret = None
        if ui:
            ret = ui.work(
                stage,
                goal_id=goal.goal_id,
                thread_id=local["thread"],
                assignment_id=assignment_id,
                latest_turn=last_turn,
                exact_text=inputs.COMMENT,
                title=inputs.TITLE,
            )
        return ret

    with ExitStack() as cleanup:
        cleanup.callback(capture)
        connect = cleanup.enter_context(owned(directory))
        for path in session.credentials.values():
            cleanup.callback(path.unlink, missing_ok=True)

        def record_failure():
            with connect() as db:
                receipts["native_attempt_errors"] = db.execute(
                    "SELECT semantic_run_id, status, error_code FROM semantic_runs.attempts "
                    "WHERE status='failed'"
                ).fetchall()
                receipts["native_run_failures"] = db.execute(
                    "SELECT semantic_run_id, terminal_outcome->>'disposition', "
                    "terminal_outcome->>'error_code' FROM semantic_runs.runs "
                    "WHERE terminal_outcome->>'disposition' LIKE 'failed%'"
                ).fetchall()

        cleanup.callback(record_failure)
        cleanup.callback(session.stop)

        def close_browser():
            if browser:
                browser.close()

        cleanup.callback(close_browser)
        patch = cleanup.enter_context(pytest.MonkeyPatch.context())
        patch.setattr(native, "compose_runtime", integrated_compose)
        patch.setattr(native, "setup", setup)
        patch.setattr(native, "GoalHostPolicy", role_policy)
        patch.setattr(
            native,
            "ControlledModel",
            inputs.native_ask_model(
                ProductAskCliProvider, native.ControlledModel, receipts["ask_stages"]
            ),
        )
        patch.setattr(native, "ANSWER", inputs.REPLY)
        patch.setattr(native, "COMMENT", inputs.COMMENT)
        patch.setattr(native, "BrowserRoutes", NativeRoutes)
        native.test_goal_ask_recovers_and_verifies_on_original_assignment(
            connect,
            directory,
            TenantId("synthetic-pilot"),
            datetime.now(UTC).replace(microsecond=0),
            patch,
            "product-resume-lost-ack" if lose_jira_response else "product-resume",
            observe_assignment=observe,
            exercise_permissions=exercise_permissions,
        )
        state = json.loads((directory / "company-state.json").read_bytes())
        jira_writes = [w for w in state["writes"] if w[0].startswith("/rest")]
        assert len(jira_writes) == 1 and inputs.COMMENT in json.dumps(state["comments"])
        if lose_jira_response:
            assert state["drop_next_comment_response"] is False
            posts = [
                index
                for index, call in enumerate(state["calls"])
                if call[0] == "POST"
                and call[1].startswith("/rest/api/3/issue/")
                and call[1].endswith("/comment")
            ]
            (post,) = posts
            assert any(
                method == "GET" and path.endswith("/properties/fyralis.effect.v1")
                for method, path, *_ in state["calls"][post + 1 :]
            )
            receipts["lost_jira_response_reconciled"] = True
        proof = json.loads((directory / "native-verification-proof.json").read_bytes())
        expected = local["api"]["operator"].request("GET", proof["original_path"])
        contacts_before = len(receipts["ask_stages"])
        session.stop()
        session.reserve(session.port)
        for name in ("deliberate", "propose", "next"):

            def deny(*args, **kwargs):
                raise AssertionError("Cold views may not invoke a model")

            patch.setattr(local["model"], name, deny)
        setup(
            connect,
            directory,
            local["tenant"],
            local["clock"],
            *roles,
            local["url"],
            local["model"],
            existing_goal_id=local["goal"].goal_id,
            verification_profiles=(native.PROFILES[0], native.EXACT_COMMENT_PROFILE),
        )
        api = local["api"]["operator"]
        assert api.request("GET", proof["original_path"]) == expected
        cold = api.request("GET", "/api/ask/threads/" + local["thread"])
        assert [m["conversation_id"] for m in cold["messages"]] == [
            r["conversation_id"] for r in local["asks"]
        ]
        assert len(receipts["ask_stages"]) == contacts_before
        if browser:
            local["ui"].cold(
                goal_id=local["goal"].goal_id,
                thread_id=local["thread"],
                assignment_id=receipts["assignment_id"],
                latest_turn=local["asks"][-1]["conversation_id"],
                title=inputs.TITLE,
                exact_text=inputs.COMMENT,
            )
        write(directory / "cold-thread.json", cold)
        receipts.update(
            native_write_count=len(jira_writes),
            cold_reopened=True,
            final_goal_status=local["runtime"]
            .goal_gaps.read_goal(roles[0].principal, local["goal"].goal_id)
            .close_reason,
            verification=proof["result"],
        )
        assert receipts["final_goal_status"] == "achieved"
        imported = {
            name: str(Path(mod.__file__).resolve())
            for name, mod in sys.modules.items()
            if (name.startswith("fyralis.") or name.startswith("scripts."))
            and getattr(mod, "__file__", None)
        }
        assert all(Path(path).is_relative_to(root) for path in imported.values()), {
            k: v for k, v in imported.items() if not Path(v).is_relative_to(root)
        }
        assert receipts.get("steering"), "The saved Work plan did not consume the user steering"
        receipts["installed_imports_verified"] = len(imported)
        receipts["passed"] = True
    capture()
    print(f"PASS: {directory}", flush=True)
