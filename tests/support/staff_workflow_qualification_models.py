"""A single shared restricted transport for the six synthetic natural-language trials."""

import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock
from types import SimpleNamespace

import pytest

from tests.support.staff_workflow_qualification import (
    CALL_LIMIT,
    CASES,
    FREEZE_DIR,
    LIVE_DIR,
    NATIVE_DIR,
    PAID_ROOT,
    digest,
    require_native_proof,
)


def pytest_sessionstart(session):
    if os.getenv("FYRALIS_STAFF_TRIAL_MODE") == "native":
        from tests.support.jagadamba_photo_rehearsal import _deny_remote

        sys.addaudithook(_deny_remote)


@pytest.fixture(scope="session")
def staff_trial_models():
    if os.getenv("FYRALIS_STAFF_TRIAL_MODE") != "live":
        yield None
        return

    from fyralis.providers.codex_cli import CodexCliConfig, CodexCliProvider
    from fyralis.providers.product_ask_cli import ProductAskCliProvider
    from fyralis.providers.pursuit_dispatch import (
        PursuitDispatch,
        one_provider_contact,
        pursuit_dispatch,
    )
    from fyralis.providers.workflow_authoring import CodexWorkflowAuthoringModel
    from scripts.serve_company_preview import AskCalls
    from tests.support.jagadamba_model import CONTACT_TIMEOUT_SECONDS, RUN_WINDOW
    from tests.support.staff_teaching_journey import ReplyThenReadModel

    manifest = PAID_ROOT / FREEZE_DIR / "manifest.json"
    proof = PAID_ROOT / NATIVE_DIR / "proof.json"
    if (
        Path(__file__).resolve()
        != manifest.parent / "source/tests/support/staff_workflow_qualification_models.py"
    ):
        raise PermissionError("Load the live model adapter from the frozen qualification harness")
    if Path(os.environ["FYRALIS_STAFF_TRIAL_OUTPUT"]).resolve() != PAID_ROOT / LIVE_DIR:
        raise PermissionError("The paid run requires its original private ledger")
    admitted = require_native_proof(manifest, proof)
    initial = digest(proof)
    provider = admitted["provider"]
    deadline = datetime.now(UTC) + RUN_WINDOW
    state = SimpleNamespace(case=None)

    def guard():
        if not state.case or datetime.now(UTC) >= deadline or digest(proof) != initial:
            raise PermissionError("The paid case, deadline or native proof changed")
        if require_native_proof(manifest, proof) != admitted:
            raise PermissionError("The paid approval no longer matches the frozen run")

    # Creation cannot contact a model. The same canonical directory cannot be reopened.
    state.case = "initializing"
    calls = AskCalls(PAID_ROOT / LIVE_DIR / "ledger", calls=CALL_LIMIT, before_contact=guard)
    try:
        config = CodexCliConfig(
            executable=provider["path"],
            model=provider["model"],
            reasoning_effort=provider["effort"],
            timeout_seconds=CONTACT_TIMEOUT_SECONDS,
        )
        calls.configure_pursuits(config, guard)
        lock = Lock()

        def lane(name):
            transport = calls.pursuit_transport.runner(name)

            def invoke(command, prompt, workspace, timeout, environment=None, abort=None):
                with lock:
                    guard()
                    if state.case not in CASES:
                        raise PermissionError("Model contact requires the active held-out case")
                    pending = set()

                    def reserve(command_id, kind):
                        if kind != "model" or pending:
                            raise PermissionError("Only one read-only model contact is admitted")
                        pending.add(command_id)

                    def settle(command_id, *, known, receipt=None):
                        if command_id not in pending:
                            raise PermissionError("Unexpected paid response")
                        if known:
                            pending.remove(command_id)

                    def allowance():
                        return SimpleNamespace(
                            deadline=deadline,
                            model_limit=CALL_LIMIT,
                            model_calls=calls.budget.snapshot()["physical_calls"],
                            tool_limit=0,
                            tool_calls=0,
                            unsettled=tuple(pending),
                        )

                    scope = PursuitDispatch(
                        "staff-six-" + state.case + "-" + name,
                        reserve,
                        settle,
                        allowance,
                        False,
                        guard,
                        allow_model_tools=False,
                    )
                    with pursuit_dispatch(scope), one_provider_contact():
                        return transport(command, prompt, workspace, timeout, environment, abort)

            return invoke

        ask = lane("ask")
        author = lane("authoring_selection")
        # Every business decision in teaching/selection/activation comes from the real provider.
        # The Work fixture only executes reviewed arguments and waits for authentic staff replies.
        yield SimpleNamespace(
            state=state,
            physical_calls=lambda: calls.budget.snapshot()["physical_calls"],
            ask=ProductAskCliProvider(
                config, runner=ask, tool_runner=ask, stage_preflight=calls.stage_preflight
            ),
            author=CodexWorkflowAuthoringModel(config, runner=author),
            work=ReplyThenReadModel(),
            activation=CodexCliProvider(config, runner=author),
        )
    finally:
        state.case = None
        calls.close()
