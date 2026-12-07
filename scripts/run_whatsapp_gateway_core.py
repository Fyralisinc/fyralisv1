"""Run metadata-only WhatsApp core, or explicitly enabled bounded Product Ask."""

import hashlib
import json
import os
from pathlib import Path
from typing import Any, NoReturn

from fyralis.app.whatsapp_workspace_outcomes import WhatsAppWorkspaceOutcomeWorker

from fyralis.app import compose_runtime
from fyralis.app.whatsapp_gateway_runtime import (
    attach_environment_whatsapp_media_v1,
    compose_environment_whatsapp_question_gateway_v1,
    main,
    run_whatsapp_gateway_core_v1,
    whatsapp_tenant_connection_factory,
)
from fyralis.evidence import signal_type_catalog
from fyralis.product.ask import ProductAskApplication
from fyralis.product.conversation import ProductConversation
from fyralis.product.workspace_actions import WorkspaceActions
from fyralis.providers.codex_cli import CodexCliProvider
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.release_profile import WHATSAPP_INTAKE_ONLY
from fyralis.semantic_loop import SemanticExecutionConfig
from scripts.serve_company_preview import AskCalls


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ValueError(f"{name} is required when WhatsApp Ask is enabled")
    return value


def _positive(name: str) -> int:
    raw = _required(name)
    try:
        value = int(raw)
    except ValueError as error:
        raise ValueError(f"{name} must be a positive integer") from error
    if value < 1:
        raise ValueError(f"{name} must be a positive integer")
    return value


def _boolean(name: str) -> bool:
    value = _required(name)
    if value not in {"true", "false"}:
        raise ValueError(f"{name} must be true or false")
    return value == "true"


def run_questions(
    *, application: ProductAskApplication | None = None, workspace_actions: Any = None
) -> NoReturn:
    if WHATSAPP_INTAKE_ONLY:
        raise PermissionError("The Jagadamba gateway accepts inbound media only")
    if _required("FYRALIS_WHATSAPP_MODE") not in {"bot", "self-chat"}:
        raise ValueError("WhatsApp Ask requires restricted bot admission mode or paired self-chat")
    _required("FYRALIS_WHATSAPP_ALLOWED_USERS")
    _required("FYRALIS_WHATSAPP_ASK_PRINCIPAL_ID")
    if application is not None:
        core, consumer, publisher, worker = compose_environment_whatsapp_question_gateway_v1(
            application.answering, application=application, workspace_actions=workspace_actions
        )
        media_worker = attach_environment_whatsapp_media_v1(
            core, publisher, questions=worker.questions
        )
        run_whatsapp_gateway_core_v1(
            core,
            consumer,
            publisher,
            question_worker=worker,
            media_worker=media_worker,
            outcome_worker=WhatsAppWorkspaceOutcomeWorker.from_question_worker(worker),
        )
        raise RuntimeError("WhatsApp question gateway stopped")
    database = _required("FYRALIS_DATABASE_URL")
    model = _required("FYRALIS_WHATSAPP_ASK_MODEL")
    effort = _required("FYRALIS_WHATSAPP_ASK_REASONING_EFFORT")
    timeout = _positive("FYRALIS_WHATSAPP_ASK_TIMEOUT_SECONDS")
    max_calls = _positive("FYRALIS_WHATSAPP_ASK_MAX_CALLS")
    receipts = Path(_required("FYRALIS_WHATSAPP_ASK_RECEIPTS"))
    resume = _boolean("FYRALIS_WHATSAPP_ASK_RESUME")
    settings = {
        "database_authority_sha256": hashlib.sha256(database.encode()).hexdigest(),
        "tenant": _required("FYRALIS_TENANT_ID"),
        "installation": _required("FYRALIS_WHATSAPP_INSTALLATION_ID"),
        "generation": _positive("FYRALIS_WHATSAPP_INSTALLATION_GENERATION"),
        "principal": _required("FYRALIS_WHATSAPP_ASK_PRINCIPAL_ID"),
        "workspace_sender_digest": os.environ.get("FYRALIS_WHATSAPP_WORKSPACE_SENDER_DIGEST"),
        "compartments": os.environ.get("FYRALIS_WHATSAPP_ASK_COMPARTMENTS", ""),
        "policy_version": _positive("FYRALIS_WHATSAPP_ASK_POLICY_VERSION"),
        "model": model,
        "reasoning_effort": effort,
        "transport": "codex-cli-chatgpt-auth",
        "timeout_seconds": timeout,
    }
    if resume and (
        not receipts.is_dir() or json.loads((receipts / "host.json").read_text()) != settings
    ):
        raise ValueError("WhatsApp Ask restart must preserve provider and authority settings")
    calls = AskCalls(receipts, calls=max_calls, resume=resume)
    if not resume:
        calls.save("host.json", settings)
    try:
        config = CodexCliConfig(
            model=model,
            reasoning_effort=effort,
            timeout_seconds=timeout,
            executable=os.environ.get("CODEX_CLI_PATH", "codex"),
        )
        provider = CodexCliProvider(
            config,
            runner=calls.invoke,
            tool_runner=calls.invoke,
            mcp_event_sink=calls.event,
            mcp_tool_result_sink=calls.event,
        )

        connect = whatsapp_tenant_connection_factory(database, _required("FYRALIS_TENANT_ID"))

        signal_type_catalog()
        runtime = compose_runtime(
            connect,
            provider,
            semantic_config=SemanticExecutionConfig(
                provider_id="codex-cli-chatgpt-auth",
                model_version=f"{model}:{effort}",
            ),
        )
        if application is None:
            if workspace_actions is None:
                workspace_actions = WorkspaceActions(
                    work=runtime.work, authoring=runtime.workflow_authoring
                )
            # Bare runtime has no configured company/Goal host. Reuse its available native
            # Work and workflow owners; absent host-specific readers remain unavailable.
            application = ProductAskApplication(
                runtime.answering,
                work=runtime.work,
                conversation=ProductConversation(
                    runtime.goal_clarifications,
                    owners=frozenset(),
                    goal_reader=lambda *_: (_ for _ in ()).throw(
                        PermissionError("Goal reader requires a configured company host")
                    ),
                    work=runtime.work,
                    workflow_authoring=runtime.workflow_authoring,
                    workflow_references=(
                        runtime.workflow_authoring.conversation_references
                        if runtime.workflow_authoring
                        else lambda *_: frozenset()
                    ),
                ),
                workspace_actions=workspace_actions,
            )
        core, consumer, publisher, worker = compose_environment_whatsapp_question_gateway_v1(
            runtime.answering, application=application, workspace_actions=workspace_actions
        )
        media_worker = attach_environment_whatsapp_media_v1(
            core, publisher, questions=worker.questions
        )
        run_whatsapp_gateway_core_v1(
            core,
            consumer,
            publisher,
            question_worker=worker,
            media_worker=media_worker,
            outcome_worker=WhatsAppWorkspaceOutcomeWorker.from_question_worker(worker),
        )
    finally:
        calls.close()
    raise RuntimeError("WhatsApp question gateway stopped")


if __name__ == "__main__":
    if os.environ.get("FYRALIS_WHATSAPP_ASK_ENABLED", "false") == "true":
        run_questions()
    else:
        main()
