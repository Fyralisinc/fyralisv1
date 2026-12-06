"""Provider adapters and single-use local dispatch for the Tamarind rehearsal."""

import hashlib
import json
import os
import re
import shutil
import time
from collections import Counter
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from subprocess import CompletedProcess, check_output
from threading import Lock

from jsonschema import Draft202012Validator

import fyralis
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.product_ask_cli import ProductAskCliProvider
from fyralis.semantic_loop import RunMode
from scripts.serve_company_preview import AskCalls

ROOT = Path(__file__).resolve().parents[2]
KIND = "shaurya-tamarind-signed-v1"
MODEL, EFFORT = "gpt-6-sol", "medium"
TIMEOUT = 120
RUN_WINDOW = 1800
ASK_INTERPRETATION_CONTACTS = 4
ASK_ANSWER_CONTACTS = 18
ASSIMILATION_CONTACTS = 16
LIMITS = {
    "interpretation": ASK_INTERPRETATION_CONTACTS,
    "answering": ASK_ANSWER_CONTACTS,
    "assimilation": ASSIMILATION_CONTACTS,
}
INPUT_BYTES, INPUT_TOKENS = 2_000_000, 300_000
_lane = ContextVar("tamarind_qualification_lane", default=None)
_question = ContextVar("qualification_signed_question", default=None)


def tamarind_text(content):
    return "Tamarind" in content and "T-940" in content


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def executable():
    found = shutil.which(CodexCliConfig().executable)
    if found is None:
        raise FileNotFoundError("The configured Codex CLI executable is unavailable")
    return Path(found).resolve(strict=True)


def allowance_claim(name):
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{1,100}", name):
        raise PermissionError("Use the exact named local model allowance")
    return Path.home() / ".local/share/fyralis/qualification-allowances" / (name + ".json")


class SettledRun:
    """Carry only the fully settled prefix of the original Tamarind run."""

    def __init__(self, directory, allowance):
        self.directory = directory.resolve(strict=True)
        self.ledger = self.directory / "model"
        original_claim = allowance_claim(allowance)
        self.claim = original_claim.with_name(original_claim.stem + "-continuation.json")
        self.deadline = original_claim.stat().st_mtime + RUN_WINDOW
        result_path = self.directory / "result.json"
        evidence_path = self.directory / "evidence.json"
        original = json.loads(original_claim.read_bytes())
        prior = json.loads(result_path.read_bytes())
        native_proof = self.directory.parent / "native-final" / "result.json"
        evidence = json.loads(evidence_path.read_bytes())
        self.usage = prior["usage"]
        self.counts = self.usage["contacts_by_stage"]
        spent = self.usage["physical_calls"]
        if (
            original
            != {
                "allowance": allowance,
                "output": str(self.directory),
                "proof_sha256": sha(native_proof),
                "scope": LIMITS,
            }
            or prior["kind"] != KIND
            or prior["status"] != "failed"
            or not all(name in evidence["checkpoints"] for name in ("opening_ask", "paid"))
            or prior["evidence_sha256"] != sha(evidence_path)
            or prior["scope"] != json.loads(native_proof.read_bytes())["scope"]
            or spent != prior["physical_calls"]
            or spent != self.usage["reported_input_calls"]
            or not 0 < spent < sum(LIMITS.values())
            or sum(self.counts.values()) != spent
            or self.usage["unknown_input_calls"]
            or self.usage["in_flight_calls"]
            or self.usage["reserved_input_tokens"]
            or json.loads((self.ledger / "usage.json").read_bytes())
            != {key: value for key, value in self.usage.items() if key != "contacts_by_stage"}
        ):
            raise PermissionError("The original settled model ledger cannot be continued")
        paths = [original_claim, result_path, evidence_path, native_proof]
        paths.extend(
            self.ledger / f"call-{ordinal:04d}-{kind}.json"
            for ordinal in range(1, spent + 1)
            for kind in ("request", "response")
        )
        self.files = {str(path): sha(path) for path in paths}
        self.checkpoints = evidence["checkpoints"]

    def check(self):
        if time.time() >= self.deadline:
            raise PermissionError("The original Tamarind model contact window expired")
        if any(sha(Path(name)) != expected for name, expected in self.files.items()):
            raise PermissionError("The original settled Tamarind receipt changed")


class ReplayedAssimilation(CodexCliProvider):
    """Replay exact settled provider outputs through native validation without inference."""

    def __init__(self, settled_run):
        self.settled_run = settled_run
        self.replayed = []
        self.ordinals = [
            ordinal
            for ordinal in range(1, settled_run.usage["physical_calls"] + 1)
            if self.read(ordinal, "request")["prompt"].startswith(
                "Evidence references are source-local, fallible interpretations."
            )
        ]
        if len(self.ordinals) != settled_run.counts["assimilation"]:
            raise PermissionError("The original Assimilation contacts could not be identified")
        super().__init__(
            CodexCliConfig(model=MODEL, reasoning_effort=EFFORT, timeout_seconds=TIMEOUT),
            runner=self.transport,
            tool_runner=self.transport,
        )

    def read(self, ordinal, kind):
        path = self.settled_run.ledger / f"call-{ordinal:04d}-{kind}.json"
        if sha(path) != self.settled_run.files[str(path)]:
            raise PermissionError("An original Assimilation receipt changed")
        return json.loads(path.read_bytes())

    def transport(self, command, prompt, _workspace, timeout, *_args, **_kwargs):
        if len(self.replayed) == len(self.ordinals):
            raise PermissionError("There are no remaining settled Assimilation outputs to replay")
        ordinal = self.ordinals[len(self.replayed)]
        prior = self.read(ordinal, "request")
        schema = json.loads(Path(command[command.index("--output-schema") + 1]).read_bytes())
        if prior != {"prompt": prompt, "schema": schema, "timeout_seconds": timeout}:
            raise PermissionError(
                f"Settled Assimilation input {ordinal} differs from the rebuilt case"
            )
        result = self.read(ordinal, "response")
        Path(command[command.index("--output-last-message") + 1]).write_text(result["text"])
        self.replayed.append(ordinal)
        return CompletedProcess(command, 0, "", "")


def scope(
    cli,
    socket,
    configuration,
    *,
    paths=(),
    limits=LIMITS,
    input_bytes=INPUT_BYTES,
    input_tokens=INPUT_TOKENS,
):
    if Path(fyralis.__file__).resolve() != ROOT / "src/fyralis/__init__.py":
        raise PermissionError("Use the Fyralis source from this qualification checkout")
    paths = check_output(
        [
            "git",
            "ls-files",
            "--cached",
            "--others",
            "--exclude-standard",
            "-z",
            "--",
            "src/fyralis",
            "migrations",
            "uv.lock",
            "pyproject.toml",
            "scripts/serve_company_preview.py",
            "scripts/serve_shaurya_demo.py",
            "scripts/company_host_config.py",
            "scripts/company_work_preview.py",
            "scripts/serve_company_work_team.py",
            "tests/support/staff_workflow_host.py",
            "tests/support/shaurya_tamarind_qualification.py",
            "tests/support/shaurya_tamarind_models.py",
            "tests/support/shaurya_brief_morning.py",
            "tests/support/shaurya_three_role_pilot.py",
            "tests/support/jagadamba_photo_rehearsal.py",
            "tests/conftest.py",
            "tests/retrieval/conftest.py",
            "tests/product/test_shaurya_tamarind_model_gate.py",
            *paths,
        ],
        cwd=ROOT,
    )
    digest = hashlib.sha256()
    for name in sorted(set(paths.split(b"\0")) - {b""}):
        path = ROOT / os.fsdecode(name)
        digest.update(
            name + b"\0" + (bytes.fromhex(sha(path)) if path.is_file() else b"absent") + b"\0"
        )
    return {
        "checkout": str(ROOT),
        "source_sha256": digest.hexdigest(),
        "commit": check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
        "postgres_socket": str(socket.resolve()),
        "configuration": configuration,
        "executable": str(cli),
        "executable_sha256": sha(cli),
        "model": MODEL,
        "effort": EFFORT,
        "timeout_seconds": TIMEOUT,
        "window_seconds": RUN_WINDOW,
        "contacts": limits,
        "input_bytes": input_bytes,
        "input_tokens": input_tokens,
    }


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True) + "\n")


class DispatchProof:
    def __init__(self, path, fingerprint, required_checks, *, kind=KIND, required_checkpoints=()):
        self.path = path.resolve()
        self.fingerprint = fingerprint
        self.required_checks = required_checks
        self.kind = kind
        self.required_checkpoints = set(required_checkpoints)
        self.seal = self.check()

    def check(self):
        try:
            content = json.loads(self.path.read_bytes())
            evidence_path = self.path.parent / "evidence.json"
            evidence = json.loads(evidence_path.read_bytes())
            if (
                content["kind"] != self.kind
                or content["status"] != "passed"
                or type(content["physical_calls"]) is not int
                or content["physical_calls"] != 0
                or content["scope"] != self.fingerprint()
                or content["evidence_sha256"] != sha(evidence_path)
                or set(evidence["checks"]) != self.required_checks
                or any(value is not True for value in evidence["checks"].values())
                or not self.required_checkpoints <= set(evidence.get("checkpoints", ()))
                or getattr(self, "seal", content["evidence_sha256"]) != content["evidence_sha256"]
            ):
                raise ValueError("Mismatched or incomplete signed native rehearsal")
            return content["evidence_sha256"]
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise PermissionError(
                "A passing exact-source Tamarind native proof is required before model contact"
            ) from error


class LiveAsk(ProductAskCliProvider):
    def __init__(
        self,
        cli,
        output,
        proof,
        admitted_messages,
        allowance,
        *,
        limits=LIMITS,
        allows_assimilation=tamarind_text,
        settled_run=None,
        input_bytes=INPUT_BYTES,
        input_tokens=INPUT_TOKENS,
    ):
        self.cli, self.proof, self.admitted_messages = cli, proof, frozenset(admitted_messages)
        self.allowance = allowance
        self.settled_run = settled_run
        self.claim = settled_run.claim if settled_run else allowance_claim(allowance)
        self.limits = limits
        self.allows_assimilation = allows_assimilation
        self.output = output
        self.deadline = time.monotonic() + RUN_WINDOW
        self.called = Counter(settled_run.counts if settled_run else {})
        self.interpreted = set()
        self._claimed = False
        self._claim_lock = Lock()
        self.calls = AskCalls(
            settled_run.ledger if settled_run else output / "model",
            calls=sum(limits.values()),
            input_bytes=input_bytes,
            input_tokens=input_tokens,
            before_contact=self.check,
            resume=settled_run is not None,
        )
        super().__init__(
            CodexCliConfig(
                executable=str(cli), model=MODEL, reasoning_effort=EFFORT, timeout_seconds=TIMEOUT
            ),
            runner=self.invoke,
            tool_runner=self.invoke,
            stage_preflight=self.calls.stage_preflight,
        )

    def check(self):
        self.proof.check()
        if self.settled_run is not None:
            self.settled_run.check()
        if time.monotonic() >= self.deadline:
            raise PermissionError("The Tamarind model contact window expired")

    def invoke(self, command, prompt, workspace, timeout, environment=None, abort=None):
        self.check()
        lane = _lane.get()
        if (
            lane not in self.limits
            or tuple(command[:2]) != (str(self.cli), "exec")
            or timeout > TIMEOUT
        ):
            raise PermissionError("This model contact is outside the approved Tamarind workflow")
        with self._claim_lock:
            if self.called[lane] >= self.limits[lane]:
                raise PermissionError("This Tamarind model lane used its full allowance")
            if not self._claimed:
                self.claim.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                with self.claim.open("x") as stream:
                    json.dump(
                        {
                            "allowance": self.allowance,
                            "output": str(self.output),
                            "proof_sha256": sha(self.proof.path),
                            "scope": self.limits,
                        },
                        stream,
                    )
                    stream.flush()
                    os.fsync(stream.fileno())
                self._claimed = True
            self.called[lane] += 1
        return self.calls.invoke(command, prompt, workspace, timeout, environment, abort)

    def interpret_ask_turn(self, *, message, context):
        if message not in self.admitted_messages or message in self.interpreted:
            raise PermissionError(
                "Only the four declared Tamarind questions may use Ask interpretation"
            )
        self.interpreted.add(message)
        token = _lane.set("interpretation")
        try:
            return super().interpret_ask_turn(message=message, context=context)
        finally:
            _lane.reset(token)

    @contextmanager
    def assimilation_scope(self, evidence):
        if not self.allows_assimilation(evidence.candidate.content):
            raise PermissionError("Assimilation is limited to the admitted Tamarind originals")
        token = _lane.set("assimilation")
        try:
            yield
        finally:
            _lane.reset(token)

    def _deliberate(self, request, runner):
        question = (
            _question.get()
            or request.question_user_message
            or (request.context.trigger.question or "").split("\n", 1)[0]
        )
        if request.mode == RunMode.ASSIMILATE:
            trigger = set(request.context.trigger.evidence_handles)
            if not any(
                item.handle in trigger and self.allows_assimilation(item.content)
                for item in request.context.visible_evidence
            ):
                raise PermissionError("Assimilation is limited to the admitted Tamarind originals")
            lane = "assimilation"
        elif request.mode == RunMode.QUESTION and question in self.admitted_messages:
            lane = "answering"
        else:
            raise PermissionError("The model request is outside the approved Tamarind scope")
        token = _lane.set(lane)
        try:
            return super()._deliberate(request, runner)
        finally:
            _lane.reset(token)

    @contextmanager
    def question_scope(self, question):
        if question not in self.admitted_messages:
            raise PermissionError("Use a declared signed qualification question")
        token = _question.set(question)
        try:
            yield
        finally:
            _question.reset(token)


LEARNING_QUESTION = (
    "Can the accepted Finance evidence establish whether Tamarind kept its Friday T-940 promise?"
)


class FixtureLearning(CodexCliProvider):
    """Script the two responses at the native Learning CLI schema boundary."""

    def __init__(self):
        self.contacts = []
        super().__init__(CodexCliConfig(), runner=self.transport, tool_runner=self.transport)

    def transport(self, command, prompt, _workspace, _timeout, *_args, **_kwargs):
        frontier_marker, result_marker = "HOST LEARNING FRONTIER\n", "HOST LEARNING INPUT\n"
        if frontier_marker in prompt:
            packet = json.loads(prompt.split(frontier_marker, 1)[1])["frontier"]
            rows = self.matching(packet["frontier_entries"])
            output = {
                "selection_json": json.dumps(
                    {
                        "seeds": [
                            {
                                "hypothesis": LEARNING_QUESTION,
                                "why_useful": "Compare the Sales report with corrected postings.",
                                "source_entry_version_ids": [
                                    row["entry_version_id"] for row in rows
                                ],
                                "focus_object_ids": list(
                                    dict.fromkeys(row["object_id"] for row in rows)
                                ),
                            }
                        ]
                    }
                )
            }
        else:
            packet = json.loads(prompt.split(result_marker, 1)[1])
            assert packet["question"] == LEARNING_QUESTION, packet
            rows = self.matching(row for row in packet["state"] if row["kind"] == "observed")
            observations = [
                {"entry_version_id": row["entry_version_id"], "quote": row["statement"]}
                for row in rows
            ]
            explanation = (
                "The reviewed Sales report establishes the original Friday promise. "
                "The corrected Finance history separates a withdrawn allocation from cleared cash."
            )
            output = {
                "action": "result",
                "explanation": explanation,
                "payload_json": json.dumps(
                    {
                        "decision": "investigation",
                        "observations": observations,
                        "related_entry_version_ids": [],
                        "reason": explanation,
                        "novelty_reason": "The latest Finance cutoff needs new matched originals.",
                        "next_needed": (
                            "Accepted aging and bank allocations at the same current cutoff."
                        ),
                        **(
                            {
                                "capability_review": {
                                    "disposition": "not_supported",
                                    "reason": explanation,
                                    "observations": observations,
                                }
                            }
                            if "capability_review" in json.dumps(packet["result_contract"])
                            else {}
                        ),
                    }
                ),
            }
        schema = Path(command[command.index("--output-schema") + 1])
        Draft202012Validator(json.loads(schema.read_text())).validate(output)
        self.contacts.append(
            {"entry_versions": [row["entry_version_id"] for row in rows], "output": output}
        )
        write_json(Path(command[command.index("--output-last-message") + 1]), output)
        return CompletedProcess(command, 0, "", "")

    @staticmethod
    def matching(rows):
        records = [
            row
            for row in rows
            if re.search(r"Tamarind.*T-940|T-940.*Tamarind", row["statement"], re.S)
        ]
        assert len({row["entry_version_id"] for row in records}) >= 2, records
        return records[:4]
