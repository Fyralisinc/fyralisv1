"""Source-bound, metered real models for the installed synthetic invoice rehearsal."""

import hashlib
import json
import re
import shutil
from collections import Counter
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Lock
from types import SimpleNamespace

from fyralis.foundation import PursuitDispatchDenied
from fyralis.providers.codex_transport import CodexCliConfig
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.providers.pursuit_dispatch import (
    PursuitDispatch,
    one_provider_contact,
    pursuit_dispatch,
)
from fyralis.providers.work import CodexWorkModel
from fyralis.providers.workflow_authoring import CodexWorkflowAuthoringModel
from scripts.company_release import verify_release
from scripts.serve_company_preview import AskCalls

MODEL = "gpt-6-sol"
REASONING_EFFORT = "medium"
MAX_CALLS = 48
CONTACT_TIMEOUT_SECONDS = 120
RUN_WINDOW = timedelta(minutes=45)
REQUIRED_CHECKS = frozenset(
    {
        "signed_ask",
        "catalog_initially_absent",
        "a_rule_corrected",
        "same_invoice_rejected",
        "b_expectation_submitted",
        "b_failed_save",
        "b_corrected",
        "c_imported_after_publish",
        "c_exact_readback",
        "use_only_restricted",
    }
)


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _is_digest(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def _field(evidence: dict, key: str) -> str:
    value = evidence.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Deterministic invoice proof requires {key}")
    return value


def _check_evidence(evidence: dict) -> None:
    if not isinstance(evidence, dict):
        raise ValueError("The deterministic proof has no invoice evidence")
    checks = evidence.get("checks")
    if evidence.get("interaction") == "shared_ask":
        required = {"company", "analytics", "work", "goals", "workflows", "reopen"}
        if (
            not isinstance(checks, dict)
            or checks.keys() != required
            or any(value is not True for value in checks.values())
            or type(evidence.get("physical_model_calls")) is not int
            or evidence["physical_model_calls"] != 0
            or not evidence.get("work")
            or not all(
                name in (evidence.get("signed_commands") or {})
                for name in (
                    "shared-company",
                    "shared-goal",
                    "shared-work",
                    "shared-workflow-explain",
                    "shared-analytics-which",
                    "shared-analytics-why",
                    "shared-analytics-next",
                )
            )
        ):
            raise ValueError("Shared Ask proof requires five signed scopes and call-free reopening")
        return
    if (
        not isinstance(checks, dict)
        or checks.keys() != REQUIRED_CHECKS
        or any(value is not True for value in checks.values())
        or type(evidence.get("physical_model_calls")) is not int
        or evidence["physical_model_calls"] != 0
    ):
        raise ValueError("The signed invoice journey must pass with zero provider calls")
    for name in ("invoice_keys", "source_revisions"):
        values = evidence.get(name)
        if (
            not isinstance(values, (list, tuple))
            or len(values) != 3
            or any(not isinstance(value, str) or not value.strip() for value in values)
            or len(set(values)) != 3
        ):
            raise ValueError(f"Expected three distinct {name} in the deterministic proof")
    if (
        _field(evidence, "expectation_id") != _field(evidence, "corrected_expectation_id")
        or not _is_digest(evidence.get("expectation_sha256"))
        or evidence["expectation_sha256"] != evidence.get("corrected_expectation_sha256")
        or _field(evidence, "intermediate_work_id") == _field(evidence, "corrected_work_id")
        or _field(evidence, "published_version") != _field(evidence, "reuse_version")
    ):
        raise ValueError("The proof lost expectation, trial, or saved-method identity")


def _scope(
    release_root: Path,
    fixture_sha256: str,
    configuration_sha256: str,
    runner_sources: tuple[Path, ...],
) -> dict:
    if not _is_digest(fixture_sha256) or not _is_digest(configuration_sha256) or not runner_sources:
        raise ValueError("Pin fixtures, configuration, and browser sources in the release proof")
    release_manifest = release_root / "release.json"
    release = verify_release(release_manifest, static_root=release_root / "plugins/web/client/dist")
    if release.profile != "jagadamba":
        raise ValueError("Use the installed Jagadamba release profile for the invoice rehearsal")
    sources = {str(path.resolve()): _digest(path) for path in (*runner_sources, Path(__file__))}
    return {
        "release_sha256": _digest(release_manifest),
        "fixture_sha256": fixture_sha256,
        "configuration_sha256": configuration_sha256,
        "runner_sources": sources,
        "real_model": {
            "model": MODEL,
            "reasoning_effort": REASONING_EFFORT,
            "max_calls": MAX_CALLS,
            "timeout_seconds": CONTACT_TIMEOUT_SECONDS,
            "window_seconds": RUN_WINDOW.total_seconds(),
        },
    }


def write_deterministic_proof(
    path: Path,
    *,
    release_root: Path,
    fixture_sha256: str,
    configuration_sha256: str,
    runner_sources: tuple[Path, ...],
    evidence: dict,
) -> None:
    """Record a completed provider-free browser journey and its installed inputs."""
    _check_evidence(evidence)
    scope = _scope(release_root, fixture_sha256, configuration_sha256, runner_sources)
    with path.open("x", encoding="utf-8") as stream:
        json.dump(
            {"version": 1, "mode": "deterministic", "scope": scope, "evidence": evidence},
            stream,
            indent=2,
            sort_keys=True,
        )
        stream.write("\n")


def require_deterministic_proof(
    path: Path,
    *,
    release_root: Path,
    fixture_sha256: str,
    configuration_sha256: str,
    runner_sources: tuple[Path, ...],
) -> Callable[[], None]:
    """Validate the exact proof before starting, then recheck its pins before contact."""

    def verify(seal: str | None) -> str:
        try:
            payload = path.read_bytes()
            digest = hashlib.sha256(payload).hexdigest()
            receipt = json.loads(payload)
            if (
                (seal is not None and digest != seal)
                or receipt["version"] != 1
                or receipt["mode"] != "deterministic"
                or receipt["scope"]
                != _scope(
                    release_root,
                    fixture_sha256,
                    configuration_sha256,
                    runner_sources,
                )
            ):
                raise ValueError("Different deterministic proof, release, or configuration")
            _check_evidence(receipt["evidence"])
        except (KeyError, OSError, TypeError, ValueError) as error:
            raise PermissionError(
                "Missing, failed, stale, or foreign Jagadamba proof blocks model dispatch"
            ) from error
        return digest

    seal = verify(None)

    def guard() -> None:
        verify(seal)

    return guard


@dataclass(frozen=True)
class RealModels:
    ask: ProductAskCliProvider
    work: CodexWorkModel
    author: CodexWorkflowAuthoringModel
    usage: Callable[[], dict]
    verified_usage: Callable[[], dict]
    routed_messages: list[str]


def _verified_usage(receipt_dir: Path, usage: dict) -> dict:
    contacts: dict[str, str] = {}
    for path in (receipt_dir / "pursuit-http").glob("stage-*/transport.json"):
        stage = json.loads(path.read_bytes())
        events = stage["events"]
        reserved = {row["request_id"]: row["lane"] for row in events if row["event"] == "reserved"}
        settled = {row["request_id"]: row for row in events if row["event"] == "settled"}
        if (
            not stage["closed"]
            or reserved.keys() != settled.keys()
            or contacts.keys() & reserved.keys()
        ):
            raise ValueError("The model gateway has incomplete or duplicate contact evidence")
        for request_id, settlement in settled.items():
            if (
                settlement["known"] is not True
                or _digest(path.parent / (request_id + ".body")) != settlement["response_sha256"]
            ):
                raise ValueError("Model settlement does not match the response receipt")
        contacts.update(reserved)
    counts = Counter(contacts.values())
    if (
        len(contacts) != usage["physical_calls"]
        or len(contacts) > MAX_CALLS
        or set(counts) != {"ask", "authoring_selection", "work_A"}
        or any(
            usage[key]
            for key in ("in_flight_calls", "unknown_input_calls", "reserved_input_tokens")
        )
        or usage["reported_input_calls"] != len(contacts)
    ):
        raise ValueError("The model ledger lacks complete Ask, authoring, and Work settlements")
    return usage | {"contacts_by_lane": counts, "contact_ids": sorted(contacts)}


@contextmanager
def open_real_models(
    *,
    release_root: Path,
    proof_path: Path,
    receipt_dir: Path,
    fixture_sha256: str,
    configuration_sha256: str,
    runner_sources: tuple[Path, ...],
    max_calls: int = MAX_CALLS,
) -> Iterator[RealModels]:
    if not 1 <= max_calls <= MAX_CALLS:
        raise ValueError("Use a positive allowance within the admitted model call limit")
    proof = require_deterministic_proof(
        proof_path,
        release_root=release_root,
        fixture_sha256=fixture_sha256,
        configuration_sha256=configuration_sha256,
        runner_sources=runner_sources,
    )
    discovered = shutil.which(CodexCliConfig().executable)
    if discovered is None:
        raise FileNotFoundError("The configured model CLI is unavailable")
    executable = Path(discovered).resolve(strict=True)
    executable_sha256 = _digest(executable)
    deadline = datetime.now(UTC) + RUN_WINDOW

    def guard() -> None:
        proof()
        if _digest(executable) != executable_sha256:
            raise PermissionError("The admitted model CLI changed after startup")
        if datetime.now(UTC) >= deadline:
            raise PursuitDispatchDenied(
                "The invoice rehearsal contact window ended", reason="deadline"
            )

    config = CodexCliConfig(
        model=MODEL,
        reasoning_effort=REASONING_EFFORT,
        timeout_seconds=CONTACT_TIMEOUT_SECONDS,
        executable=str(executable),
    )
    calls = AskCalls(receipt_dir, calls=max_calls, before_contact=guard)
    try:
        calls.configure_pursuits(config, guard)
        calls.save(
            "provider.json",
            {
                "model": MODEL,
                "reasoning_effort": REASONING_EFFORT,
                "deterministic_proof_sha256": _digest(proof_path),
                "model_cli_sha256": executable_sha256,
                "max_calls": max_calls,
                "deadline": deadline.isoformat(),
            },
        )

        def runner(lane: str):
            transport = calls.pursuit_transport.runner(lane)

            def invoke(command, prompt, workspace, timeout, environment=None, abort=None):
                pending: set[str] = set()
                lock = Lock()

                def reserve(key: str, kind: str) -> None:
                    with lock:
                        if kind != "model" or pending:
                            raise PermissionError("Expected one structured model request")
                        pending.add(key)

                def settle(key: str, *, known: bool, receipt=None) -> None:
                    with lock:
                        if key not in pending:
                            raise PermissionError("Model request has no matching reservation")
                        if known:
                            pending.remove(key)

                def allowance():
                    with lock:
                        return SimpleNamespace(
                            deadline=deadline,
                            model_limit=max_calls,
                            model_calls=calls.budget.snapshot()["physical_calls"],
                            tool_limit=0,
                            tool_calls=0,
                            unsettled=tuple(pending),
                        )

                scope = PursuitDispatch(
                    "jagadamba-abc-" + lane,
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

        ask_transport = runner("ask")
        routed_messages: list[str] = []

        def ask(command, prompt, workspace, timeout, environment=None, abort=None):
            response = ask_transport(command, prompt, workspace, timeout, environment, abort)
            if (workspace / "ask-turn-response.schema.json").is_file():
                _, line, payload = prompt.partition('\n{"message":')
                if not line:
                    raise ValueError("The shared Ask call did not receive the current message")
                routed_messages.append(json.loads('{"message":' + payload)["message"])
            return response

        authoring = runner("authoring_selection")

        def workflow_runner(command, prompt, workspace, timeout, environment=None, abort=None):
            # Conversation interpretation is a real Ask contact, even though it uses
            # the same structured adapter as workflow drafting and saved-method selection.
            route = (workspace / "invoice-conversation-response.schema.json").is_file()
            return (ask if route else authoring)(
                command,
                prompt,
                workspace,
                timeout,
                environment,
                abort,
            )

        yield RealModels(
            ask=ProductAskCliProvider(
                config, runner=ask, tool_runner=ask, stage_preflight=calls.stage_preflight
            ),
            work=CodexWorkModel(config, runner=runner("work_A")),
            author=CodexWorkflowAuthoringModel(config, runner=workflow_runner),
            usage=calls.budget.snapshot,
            verified_usage=lambda: _verified_usage(receipt_dir, calls.budget.snapshot()),
            routed_messages=routed_messages,
        )
    finally:
        calls.close()
