"""Source-bound, separately counted provider contacts for three synthetic follow-on runs."""

import json
import os
import time
from collections import Counter
from contextvars import ContextVar
from functools import partial
from pathlib import Path
from threading import Lock

from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import _run_process
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.semantic_loop import RunMode
from scripts.serve_company_preview import AskCalls
from tests.support.shaurya_tamarind_learning_live import STAGES, _LearningAuditProof, learning_scope
from tests.support.shaurya_tamarind_models import DispatchProof, allowance_claim, sha

ALLOWANCES = {
    "sunday-paid": "shaurya-tamarind-sunday-paid-v1",
    "sunday-no-match": "shaurya-tamarind-sunday-no-match-v1",
    "dispatch-sequential": "shaurya-dispatch-sequential-v1",
}
CONTACTS = {"sunday-paid": 14, "sunday-no-match": 14, "dispatch-sequential": 20}
SUNDAY_LIMITS = {"interpretation": 2, "answering": 4, "assimilation": 8, "learning": 8}
DISPATCH_LIMITS = {"interpretation": 2, "answering": 4, "assimilation": 8, "learning": 10}
SUNDAY = frozenset({"sunday-paid", "sunday-no-match"})
MAX_BYTES = 2_000_000
MAX_TOKENS = 400_000
SEMANTIC_TIMEOUT = 100  # Native Assimilation may add 0.8 of this for its existing MCP window.
MAX_TIMEOUT = 180
RUN_WINDOW = 1800
HUMAN_INTAKE_CONTACTS = 2
SEMANTIC_STAGES = {
    "ask-turn": "interpretation",
    "product-question": "answering",
    "atomic-joint-batch": "assimilation",
    "atomic-joint-batch-repair": "assimilation",
    "atomic-joint-proposal-review": "assimilation",
    "belief-reconciliation": "assimilation",
    "shared-identity-batch": "assimilation",
    "shared-identity-repair": "assimilation",
    "shared-identity-reconciliation": "assimilation",
    "shared-belief-reference-repair": "assimilation",
    "rebased-identity-turn": "assimilation",
}
_semantic_lane = ContextVar("shaurya_followon_semantic_lane", default=None)
_physical_lane = ContextVar("shaurya_followon_physical_lane", default=None)


def qualification_scope(scenario: str, pg_socket: Path, configuration: dict) -> dict:
    if scenario not in ALLOWANCES:
        raise ValueError("Choose a named synthetic follow-on scenario")
    maximum = DISPATCH_LIMITS if scenario == "dispatch-sequential" else SUNDAY_LIMITS
    ask = configuration.get("ask_questions", [])
    if not isinstance(ask, list) or not all(isinstance(q, str) and q.strip() for q in ask):
        raise ValueError("Declare every permitted signed Ask question")
    if len(ask) != len(set(ask)) or len(ask) > maximum["interpretation"]:
        raise ValueError("The scenario has too many distinct Ask questions")
    limits = {
        **maximum,
        "interpretation": min(len(ask), maximum["interpretation"]),
        "answering": maximum["answering"] if ask else 0,
    }
    plan = configuration.get("contact_limits", {})
    if (
        not isinstance(plan, dict)
        or plan.keys() - limits.keys()
        or any(
            type(value) is not int or not 0 <= value <= limits[lane] for lane, value in plan.items()
        )
    ):
        raise ValueError("The declared contacts must fit the approved scenario ceilings")
    limits.update(plan)
    required = configuration.get("required_lanes", [])
    if not isinstance(required, list) or any(not limits.get(lane) for lane in required):
        raise ValueError("Each required model lane needs an admitted contact")
    return learning_scope(pg_socket, json.loads(json.dumps(configuration))) | {
        "scenario": scenario,
        "allowance": ALLOWANCES[scenario],
        "physical_contacts": CONTACTS[scenario],
        "contacts_by_stage": limits,
        "human_intake_contacts": HUMAN_INTAKE_CONTACTS if scenario == "dispatch-sequential" else 0,
        "input_bytes": MAX_BYTES,
        "input_tokens": MAX_TOKENS,
        "semantic_timeout_seconds": SEMANTIC_TIMEOUT,
        "timeout_seconds": MAX_TIMEOUT,
        "window_seconds": RUN_WINDOW,
    }


def verify_completed_sunday_pair(paths, expected_source):
    verified = {}
    try:
        for path in paths:
            path = path.resolve(strict=True)
            outcome = json.loads(path.read_bytes())
            evidence_path = path.parent / "evidence.json"
            evidence = json.loads(evidence_path.read_bytes())
            scenario, scope, usage = outcome["kind"], outcome["scope"], outcome["usage"]
            if scenario not in SUNDAY or scenario in verified:
                raise ValueError("Use each distinct completed Sunday branch")
            name = ALLOWANCES[scenario]
            claim_path = allowance_claim(name)
            claim = json.loads(claim_path.read_bytes())
            model = path.parent / "model"
            measured = json.loads((model / "usage.json").read_bytes())
            contacts = {receipt.name: sha(receipt) for receipt in model.glob("call-*.json")}
            spent = outcome["physical_calls"]
            if (
                outcome["status"] != "passed"
                or scope["scenario"] != scenario
                or scope["source"] != expected_source
                or scope["allowance"] != name
                or outcome["evidence_sha256"] != sha(evidence_path)
                or not evidence["checks"]
                or any(value is not True for value in evidence["checks"].values())
                or claim["allowance"] != name
                or claim["model_output"] != str(model)
                or claim["scope"] != scope
                or measured != {k: v for k, v in usage.items() if k != "contacts_by_stage"}
                or type(spent) is not int
                or not 0
                < spent
                == measured["reported_input_calls"]
                == measured["physical_calls"]
                <= CONTACTS[scenario]
                or evidence["model_receipts"] != contacts
                or sum(name.endswith("-request.json") for name in contacts) != spent
                or any(
                    f"call-{n:04d}-request.json" not in contacts
                    or not any(
                        f"call-{n:04d}-{end}.json" in contacts for end in ("response", "failure")
                    )
                    for n in range(1, spent + 1)
                )
                or measured["unknown_input_calls"] != 0
                or measured["in_flight_calls"] != 0
                or measured["reserved_input_tokens"] != 0
                or not 0 < measured["input_tokens"] <= MAX_TOKENS
                or sum(usage["contacts_by_stage"].values()) != measured["physical_calls"]
            ):
                raise ValueError("The Sunday result lacks matching settled paid and signed proof")
            verified[scenario] = {
                "result": str(path),
                "result_sha256": sha(path),
                "evidence_sha256": outcome["evidence_sha256"],
                "claim_sha256": sha(claim_path),
                "usage_sha256": sha(model / "usage.json"),
            }
        if verified.keys() != SUNDAY:
            raise ValueError("Both distinct Sunday branches must pass before Dispatch")
    except (KeyError, OSError, ValueError, TypeError) as error:
        raise PermissionError("Dispatch requires both exact completed Sunday runs") from error
    return verified


class _ScenarioSemantic(ProductAskCliProvider):
    def __init__(self, config, ask_questions, **kwargs):
        self.ask_questions = frozenset(ask_questions)
        super().__init__(config, **kwargs)

    def interpret_ask_turn(self, *, message, context):
        if message not in self.ask_questions:
            raise PermissionError("The signed Ask question is outside this scenario")
        return super().interpret_ask_turn(message=message, context=context)

    def _deliberate(self, request, runner):
        if request.mode == RunMode.QUESTION:
            question = request.question_user_message or (request.context.trigger.question or "")
            if question.split("\n", 1)[0] not in self.ask_questions:
                raise PermissionError("The signed Ask question is outside this scenario")
            lane = "answering"
        elif request.mode == RunMode.ASSIMILATE:
            lane = "assimilation"
        else:
            raise PermissionError("This semantic mode is outside the scenario")
        token = _semantic_lane.set(lane)
        try:
            return super()._deliberate(request, runner)
        finally:
            _semantic_lane.reset(token)


class ScenarioProviders:
    def __init__(
        self,
        output,
        native_proof,
        audit_proof,
        fingerprint,
        required_checks,
        *,
        scenario,
        allowance,
        required_checkpoints=(),
        completed_sunday=(),
    ):
        if scenario not in ALLOWANCES or allowance != ALLOWANCES[scenario]:
            raise PermissionError("Use the named one-time allowance for this scenario")
        self.claim = allowance_claim(allowance)
        if self.claim.exists():
            raise PermissionError("This synthetic scenario allowance was already used")
        self._fingerprint = fingerprint
        self.scope = json.loads(json.dumps(fingerprint()))
        if self.scope["scenario"] != scenario or self.scope["allowance"] != allowance:
            raise PermissionError("The source-bound scope belongs to another scenario")
        self.audit = _LearningAuditProof(audit_proof, self.scope["source"])
        self.proof = DispatchProof(
            native_proof,
            lambda: self.scope,
            required_checks,
            kind=scenario,
            required_checkpoints=required_checkpoints,
        )
        self.sunday_paths = tuple(completed_sunday)
        self.sunday = (
            verify_completed_sunday_pair(self.sunday_paths, self.scope["source"])
            if scenario == "dispatch-sequential"
            else None
        )
        self.deadline = time.monotonic() + RUN_WINDOW
        self._counts, self._reserved = Counter(), Counter()
        self._intake_count = 0
        self._lock = Lock()
        self._claimed = False
        self.calls = AskCalls(
            (output / "model").resolve(),
            calls=CONTACTS[scenario],
            input_bytes=MAX_BYTES,
            input_tokens=MAX_TOKENS,
            before_contact=self.check,
            runner=self._counted_runner,
        )
        model_config = {
            "executable": self.scope["executable"],
            "model": self.scope["model"],
            "reasoning_effort": self.scope["effort"],
        }
        self.semantic = _ScenarioSemantic(
            CodexCliConfig(**model_config, timeout_seconds=SEMANTIC_TIMEOUT),
            self.scope["configuration"].get("ask_questions", []),
            runner=partial(self._invoke, "semantic"),
            tool_runner=partial(self._invoke, "semantic"),
            stage_preflight=partial(self._preflight, "semantic"),
        )
        self.learning = CodexCliProvider(
            CodexCliConfig(**model_config, timeout_seconds=MAX_TIMEOUT),
            runner=partial(self._invoke, "learning"),
            tool_runner=partial(self._invoke, "learning"),
            stage_preflight=partial(self._preflight, "learning"),
        )
        self.human_intake = (
            _ScenarioSemantic(
                CodexCliConfig(**model_config, timeout_seconds=SEMANTIC_TIMEOUT),
                (),
                runner=partial(self._invoke, "human_intake"),
                tool_runner=partial(self._invoke, "human_intake"),
                stage_preflight=partial(self._preflight, "human_intake"),
            )
            if self.scope["human_intake_contacts"]
            else None
        )

    def check(self):
        if time.monotonic() >= self.deadline:
            raise PermissionError("This synthetic scenario's provider window expired")
        if self._fingerprint() != self.scope:
            raise PermissionError("The signed scenario source or configuration changed")
        self.proof.check()
        self.audit.check()
        if self.sunday is not None and self.sunday != verify_completed_sunday_pair(
            self.sunday_paths,
            self.scope["source"],
        ):
            raise PermissionError("A completed Sunday prerequisite changed")

    def admit_background(self, lane):
        if lane not in {"assimilation", "learning", "human_intake"}:
            raise PermissionError("Unknown background scenario lane")
        self.calls.check_host_contact()
        if lane == "human_intake":
            self._require_intake()
        self._require_lane("assimilation" if lane == "human_intake" else lane)

    def _require_intake(self):
        if self._reserved["human_intake"] >= self.scope["human_intake_contacts"]:
            raise PermissionError("Signed human reply intake has reached this scenario's limit")

    def _require_lane(self, lane):
        if self._reserved[lane] >= self.scope["contacts_by_stage"].get(lane, 0):
            raise PermissionError("The model stage has reached this scenario's limit")
        self.calls.budget.require_calls(1, lane)

    def _preflight(self, model, stage):
        if model == "learning":
            lane = "learning" if stage in STAGES else None
        else:
            lane = _semantic_lane.get() if stage == "semantic-turn" else SEMANTIC_STAGES.get(stage)
        if model == "human_intake":
            self._require_intake()
            if lane != "assimilation":
                raise PermissionError("Signed human intake can only run native Assimilation")
        if lane is None:
            raise PermissionError("The model stage is outside this scenario")
        self._require_lane(lane)
        return lane

    def _counted_runner(self, command, prompt, workspace, timeout, **kwargs):
        lane, model = _physical_lane.get()
        with self._lock:
            self._counts[lane] += 1
            self._intake_count += model == "human_intake"
        return _run_process(command, prompt, workspace, timeout, **kwargs)

    def _invoke(self, model, command, prompt, workspace, timeout, environment=None, abort=None):
        schema = Path(command[command.index("--output-schema") + 1])
        stage = schema.name.removesuffix("-response.schema.json")
        if (
            tuple(command[:2]) != (self.scope["executable"], "exec")
            or not 0 < timeout <= MAX_TIMEOUT
        ):
            raise PermissionError("The model command is outside this synthetic scenario")

        def check_abort():
            if abort is not None:
                abort()
            if time.monotonic() >= self.deadline:
                raise PermissionError("This synthetic scenario's provider window expired")

        with self._lock:
            self.calls.check_host_contact()
            lane = self._preflight(model, stage)
            if not self._claimed:
                self.claim.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                try:
                    lease = os.open(self.claim, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                    with os.fdopen(lease, "w") as stream:
                        json.dump(
                            {
                                "allowance": self.scope["allowance"],
                                "model_output": str(self.calls.directory),
                                "audit_proof_sha256": self.audit.seal,
                                "native_proof_sha256": sha(self.proof.path),
                                "scope": self.scope,
                                "completed_sunday": self.sunday,
                            },
                            stream,
                        )
                        stream.flush()
                        os.fsync(stream.fileno())
                except FileExistsError as error:
                    raise PermissionError(
                        "This synthetic scenario allowance was already used"
                    ) from error
                self._claimed = True
            self._reserved[lane] += 1
            if model == "human_intake":
                self._reserved["human_intake"] += 1
        token = _physical_lane.set((lane, model))
        try:
            return self.calls.invoke(command, prompt, workspace, timeout, environment, check_abort)
        finally:
            _physical_lane.reset(token)

    def usage(self):
        with self._lock:
            receipt = self.calls.budget.snapshot() | {"contacts_by_stage": dict(self._counts)}
            if self.human_intake is not None:
                receipt["human_intake_calls"] = self._intake_count
            return receipt

    def assert_settled(self):
        usage = self.usage()
        if (
            not 0
            < usage["physical_calls"]
            == usage["reported_input_calls"]
            == sum(usage["contacts_by_stage"].values())
            or usage["in_flight_calls"] != 0
            or usage["unknown_input_calls"] != 0
            or usage["reserved_input_tokens"] != 0
            or not 0 < usage["input_tokens"] <= MAX_TOKENS
            or any(
                not usage["contacts_by_stage"].get(lane)
                for lane in self.scope["configuration"].get("required_lanes", ())
            )
            or sum(
                usage.get(key, 0)
                for key in (
                    "prompt_bytes",
                    "response_schema_bytes",
                    "mcp_response_bytes",
                    "media_input_bytes",
                )
            )
            > MAX_BYTES
        ):
            raise PermissionError("The physical scenario contacts were not fully settled")

    def close(self):
        self.calls.close()
