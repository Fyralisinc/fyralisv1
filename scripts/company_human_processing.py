"""Explicit team processing configuration; one finite allowance and native worker."""

from functools import partial
from pathlib import Path
from typing import Any

from pydantic import Field, model_validator

from fyralis.app import GoalHostPolicy
from fyralis.app.runtime_settings import AutomationSettings, ProviderSettings
from fyralis.foundation import (
    Contract,
    ObjectId,
    PostgresSessionLocks,
    PrincipalContext,
    PrincipalId,
)


class TeamHumanProcessing(Contract):
    principal: PrincipalContext
    owner_object_ids: frozenset[ObjectId] = Field(min_length=1)
    ask_principal_ids: frozenset[PrincipalId] = frozenset()
    automation: AutomationSettings
    provider: ProviderSettings = Field(default_factory=ProviderSettings)
    process_media: bool = Field(default=False, exclude_if=lambda value: not value)

    @model_validator(mode="after")
    def finite_reports(self) -> "TeamHumanProcessing":
        if (
            not self.automation.enabled
            or self.automation.run_work
            or not self.automation.run_learning
        ):
            raise ValueError("Team processing requires enabled finite reports-only polling")
        return self


def validate_processing(config: TeamHumanProcessing, operators: Any, *, tenant: str) -> None:
    policies = [op.policy for op, _ in operators]
    if config.principal.tenant_id != tenant or config.principal.principal_id in {
        p.principal.principal_id for p in policies
    }:
        raise ValueError("Use a separate processing identity in the selected tenant")
    if not config.ask_principal_ids <= {p.principal.principal_id for p in policies}:
        raise ValueError("Every Ask principal must be in the explicit team roster")
    if any(
        (p.principal.compartments, p.principal.policy_version)
        != (config.principal.compartments, config.principal.policy_version)
        for p in policies
    ):
        raise ValueError("This slice requires one shared source access cohort")
    if not config.owner_object_ids <= set().union(
        *(p.human_report_owner_object_ids for p in policies)
    ):
        raise ValueError("Processing owners must be inside the team's reporting scope")
    if any(not p.human_report_owner_object_ids <= config.owner_object_ids for p in policies):
        raise ValueError("Every report owner must be included in the explicit processing scope")


def install_processing(
    connect: Any,
    config: TeamHumanProcessing,
    *,
    model: Any,
    gate: Any,
    compose: Any,
    record: Any,
    model_version: str = "authored-team-processing",
    media_reader_factory: Any = None,
    human_inquiry_authorizer: Any = None,
) -> tuple[Any, Any]:
    from fyralis.app.pilot_worker import PilotAutomationLoop
    from fyralis.semantic_loop import (
        INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
        INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
        SemanticExecutionConfig,
    )

    gate()
    semantic = SemanticExecutionConfig(
        provider_id="codex-cli",
        model_version=model_version,
        prompt_version=INLINE_SEARCH_STATE_ONLY_PROMPT_VERSION,
        protocol_version=INLINE_SEARCH_STATE_ONLY_PROTOCOL_VERSION,
    )
    # No company-action grants or per-person autonomous learners are installed.
    runtime = compose(
        connect,
        model,
        GoalHostPolicy(principal=config.principal),
        semantic_config=semantic,
        goal_gap_config=semantic,
        scientific_learning_model=model,
        identity_model=model,
        human_intake_model=model,
        human_processing_gate=gate,
        human_processing_authorized=True,
        human_processing_owner_object_ids=config.owner_object_ids,
        **(
            {
                "media_processing_authorized": True,
                "media_reader_factory": media_reader_factory,
                "human_inquiry_authorizer": human_inquiry_authorizer,
            }
            if config.process_media
            else {}
        ),
    )
    loop = PilotAutomationLoop(
        runtime,
        config.principal,
        config.automation,
        authorized=True,
        record=record,
        human_reports_only=True,
    )
    return runtime, loop


def _canonical(value: Any) -> Any:
    """Stable restart binding for typed sets; ordered lists retain their meaning."""
    if isinstance(value, dict):
        return {k: _canonical(v) for k, v in value.items()}
    if isinstance(value, (set, frozenset)):
        return sorted(_canonical(v) for v in value)
    if isinstance(value, (tuple, list)):
        return [_canonical(v) for v in value]
    return value


def start_processing(
    connect: Any,
    config: TeamHumanProcessing,
    *,
    gate: Any,
    audit_proof: Path,
    receipts: Path,
    max_calls: int,
    resume: bool,
    release: Any,
    operators: Any,
    model_name: str,
    effort: str,
    database: str,
    session_locks: PostgresSessionLocks | None = None,
) -> tuple[Any, Any, Any]:
    import json
    import time

    from fyralis.app.human_inquiry_qualification import source_files
    from fyralis.providers.codex_transport import CodexCliConfig
    from fyralis.providers.product_ask_cli import ProductAskCliProvider
    from scripts.serve_company_preview import AskCalls, compose_company_profile

    root = Path(__file__).resolve().parents[1]

    def check() -> None:
        gate()
        audit = json.loads(audit_proof.read_bytes())
        if audit.get("exit_code") != 0 or audit.get(
            "installed_source_files" if gate.installed else "source_files"
        ) != source_files(root, installed=gate.installed):
            raise PermissionError("Team inference requires passing audit proof for this source")

    check()
    if max_calls <= 0:
        raise ValueError("Use a positive finite contact allowance")
    host = {
        "database": database,
        "release_id": release.release_id,
        "source": release.source_inventory_digest,
        "processing": _canonical(config.model_dump()),
        "model": model_name,
        "effort": effort,
        "operators": [_canonical(op.policy.model_dump()) for op, _ in operators],
    }
    if resume and json.loads((receipts / "host.json").read_bytes()) != host:
        raise PermissionError("Restart must preserve the original team and execution configuration")
    loop = None
    calls = AskCalls(
        receipts,
        calls=max_calls,
        resume=resume,
        input_bytes=config.provider.input_bytes,
        input_tokens=config.provider.input_tokens,
    )
    try:
        if not resume:
            calls.save("host.json", host)
        deadline = time.monotonic() + config.automation.lifetime_seconds

        def guarded(*args: Any, **kwargs: Any) -> Any:
            check()  # Before AskCalls reserves the physical contact.
            if loop is not None and loop.stopping.is_set():
                raise PermissionError("Team processing has stopped; no new contact is authorized")
            if time.monotonic() >= deadline:
                raise PermissionError("Team processing lifetime has ended")
            return calls.invoke(*args, **kwargs)

        provider = ProductAskCliProvider(
            CodexCliConfig(
                model=model_name,
                reasoning_effort=effort,
                timeout_seconds=config.provider.timeout_seconds,
                native_context_characters=config.provider.native_context_characters,
                native_tool_calls=config.provider.native_tool_calls,
                response_bytes=config.provider.response_bytes,
            ),
            runner=guarded,
            tool_runner=guarded,
            mcp_event_sink=calls.event,
            mcp_tool_result_sink=calls.event,
            stage_preflight=calls.stage_preflight,
        )
        # Media shares the same durable contact ledger, lifetime and stop checks.
        # Native catalog admission happens before this hook reserves a charged CLI turn.
        from fyralis.app.media_reading import CliMediaReader
        from fyralis.providers.codex_media import CodexMediaTransport

        class AccountedMediaTransport(CodexMediaTransport):
            def read(self, **request: Any) -> Any:
                ordinal = None

                def reserve() -> None:
                    nonlocal ordinal
                    check()
                    if loop is not None and loop.stopping.is_set():
                        raise PermissionError("Team processing stopped; no media contact")
                    if time.monotonic() >= deadline:
                        raise PermissionError("Team processing lifetime ended")
                    with calls._dispatch_lock, calls._receipt_lock:
                        schema = json.dumps(request["schema"]).encode()
                        file_bytes = sum(path.stat().st_size for _, path in request["files"])
                        reservation = (
                            len(request["prompt"].encode())
                            + len(schema)
                            + 1024
                            + sum(max(65536, path.stat().st_size) for _, path in request["files"])
                        )
                        ordinal = calls.budget.begin_call(
                            request["prompt"],
                            schema,
                            media_input_bytes=file_bytes,
                            input_token_reservation=reservation,
                        )
                        calls.save_budget()
                        calls.save(
                            f"call-{ordinal:04d}-request.json",
                            {
                                "transport": "codex-cli-media-v1",
                                "prompt": request["prompt"],
                                "schema": request["schema"],
                                "files": [
                                    {
                                        "kind": kind,
                                        "sha256": __import__("hashlib")
                                        .sha256(path.read_bytes())
                                        .hexdigest(),
                                    }
                                    for kind, path in request["files"]
                                ],
                            },
                        )

                self.before_model_turn = reserve
                try:
                    result = super().read(**request)
                    if ordinal is None:
                        raise RuntimeError("CLI media completed without reserved contact")
                    calls.save(
                        f"call-{ordinal:04d}-response.json",
                        {
                            "text": result.text,
                            "model": result.model,
                            "input_tokens": result.input_tokens,
                            "output_tokens": result.output_tokens,
                        },
                    )
                    calls.event(
                        {
                            "event": "provider_completed",
                            "ordinal": ordinal,
                            "usage": {
                                "input_tokens": result.input_tokens,
                                "output_tokens": result.output_tokens,
                            },
                            "model": result.model,
                        }
                    )
                    return result
                except BaseException as error:
                    if ordinal is not None:
                        calls.save(
                            f"call-{ordinal:04d}-failure.json", {"type": type(error).__name__}
                        )
                    raise
                finally:
                    if ordinal is not None:
                        calls.budget.finish_call(ordinal)
                        calls.save_budget()

        def media_reader_factory(**kwargs: Any) -> Any:
            check()
            return CliMediaReader(
                transport=AccountedMediaTransport(
                    CodexCliConfig(
                        model=model_name,
                        reasoning_effort=effort,
                        timeout_seconds=config.provider.timeout_seconds,
                    )
                ),
                **kwargs,
            )

        def inquiry_authorizer(principal: Any, owner: Any) -> Any:
            return next(
                (
                    grant
                    for operator, _ in operators
                    if (grant := operator.policy.human_inquiry_authorizer(principal, owner))
                    is not None
                ),
                None,
            )

        _runtime, loop = install_processing(
            connect,
            config,
            model=provider,
            gate=gate,
            compose=partial(compose_company_profile, session_locks=session_locks),
            record=lambda value: calls.save("automation-status.json", value),
            model_version=f"{model_name}:{effort}",
            media_reader_factory=media_reader_factory if config.process_media else None,
            human_inquiry_authorizer=inquiry_authorizer,
        )
        return calls, provider, loop
    except BaseException:
        calls.close()
        raise
