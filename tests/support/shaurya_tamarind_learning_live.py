"""Full Learning audit proof and one bounded synthetic Learning provider allowance."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path
from threading import Lock

import fyralis
from fyralis.providers import CodexCliConfig, CodexCliProvider
from scripts.serve_company_preview import AskCalls
from tests.support.shaurya_tamarind_models import (
    EFFORT,
    MODEL,
    DispatchProof,
    allowance_claim,
    executable,
    sha,
    write_json,
)

ROOT = Path(__file__).resolve().parents[2]
KIND = ALLOWANCE = "shaurya-tamarind-blind-learning-v3"
AUDIT_KIND = "shaurya-tamarind-learning-full-audit-v1"
AUDIT_COMMAND = ("make", "test-learning-audit")
# The unchanged target, including its prerequisites and every selected test.
AUDIT_TARGET_SHA256 = "99f019dfc7d9db9dcd6092b9bb74277a628cbb7436864a276538ae50d94c770c"
MAX_CONTACTS, INPUT_BYTES, INPUT_TOKENS = 12, 2_000_000, 300_000
TIMEOUT, RUN_WINDOW = 180, 1800
STAGES = {
    "learning-host-discovery": "discovery",
    "learning-discovery": "discovery",
    "learning-host-settlement": "settlement",
    "learning-host-batch": "settlement",
    "learning-hypothesis": "settlement",
    "learning-hypotheses": "settlement",
    "learning-conversation": "settlement",
    "learning-pass": "native_pass",
}
LIMITS = {"discovery": 4, "settlement": 8, "native_pass": 4}
_LOG_FILENAME = "learning-audit.log"


def _source_identity():
    if Path(fyralis.__file__).resolve() != ROOT / "src/fyralis/__init__.py":
        raise PermissionError("Use the Fyralis source from this qualification checkout")
    makefile = ROOT / "Makefile"
    for other in (ROOT / "GNUmakefile", ROOT / "makefile"):
        if other.exists() and not other.samefile(makefile):
            raise PermissionError("The required Learning audit Makefile is shadowed")
    recipe = re.search(rb"(?m)^test-learning-audit:[^\n]*\n(?:\t[^\n]*\n)*", makefile.read_bytes())
    if recipe is None or hashlib.sha256(recipe[0]).hexdigest() != AUDIT_TARGET_SHA256:
        raise PermissionError("The required complete Learning audit target has changed")
    paths = subprocess.check_output(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
        cwd=ROOT,
    )
    members = sorted(set(paths.split(b"\0")) - {b""})
    digest = hashlib.sha256()
    for name in members:
        path = ROOT / os.fsdecode(name)
        content_hash = bytes.fromhex(sha(path)) if path.is_file() else b"absent"
        digest.update(name + b"\0" + content_hash + b"\0")
    return {
        "checkout": str(ROOT),
        "commit": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip(),
        "source_files": len(members),
        "source_sha256": digest.hexdigest(),
        "audit_target_sha256": AUDIT_TARGET_SHA256,
    }


def audit_tools():
    tools = {}
    for program in ("make", "uv", "python3", sys.executable):
        found = shutil.which(program)
        if found is None:
            raise FileNotFoundError(f"A required Learning audit executable is missing: {program}")
        path = Path(found).resolve(strict=True)
        tools[program] = {"path": str(path), "sha256": sha(path)}
    return tools


def _passed_tests(log: Path) -> int:
    lines = log.read_text(errors="replace").strip().splitlines()
    if not lines:
        return 0
    result = re.fullmatch(r"([1-9][0-9]*) passed(?:, [0-9]+ warnings?)? in .+", lines[-1])
    return int(result[1]) if result else 0


def record_learning_audit(directory: Path) -> int:
    """Execute the complete provider-free Make target and retain its source-bound result."""
    before, tools = _source_identity(), audit_tools()
    directory.mkdir(mode=0o700, parents=True, exist_ok=False)
    log = directory / _LOG_FILENAME
    environment = os.environ.copy()
    for inherited in (
        "MAKEFLAGS",
        "MAKEFILES",
        "MFLAGS",
        "GNUMAKEFLAGS",
        "MAKELEVEL",
        "PYTEST_ADDOPTS",
    ):
        environment.pop(inherited, None)
    environment.update(
        {
            "UV_OFFLINE": "1",
            "UV_FROZEN": "1",
            "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PY_COLORS": "0",
            "NO_COLOR": "1",
        }
    )
    with log.open("xb") as stream:
        result = subprocess.run(
            (tools["make"]["path"], AUDIT_COMMAND[1]),
            cwd=ROOT,
            env=environment,
            stdout=stream,
            stderr=subprocess.STDOUT,
            check=False,
        )
    after = _source_identity()
    passed = _passed_tests(log)
    ok = result.returncode == 0 and passed > 0 and before == after and tools == audit_tools()
    write_json(
        directory / "audit-result.json",
        {
            "kind": AUDIT_KIND,
            "command": list(AUDIT_COMMAND),
            "exit_code": result.returncode,
            "status": "passed" if ok else "failed",
            "before": before,
            "after": after,
            "tools": tools,
            "passed_tests": passed,
            "log_sha256": sha(log),
        },
    )
    return 0 if ok else 1


def learning_scope(pg_socket: Path, configuration):
    cli = executable()
    return {
        "source": _source_identity(),
        "postgres_socket": str(pg_socket.resolve()),
        "configuration": configuration,
        "executable": str(cli),
        "executable_sha256": sha(cli),
        "allowance": ALLOWANCE,
        "model": MODEL,
        "effort": EFFORT,
        "timeout_seconds": TIMEOUT,
        "window_seconds": RUN_WINDOW,
        "physical_contacts": MAX_CONTACTS,
        "contacts_by_stage": LIMITS,
        "input_bytes": INPUT_BYTES,
        "input_tokens": INPUT_TOKENS,
    }


class _LearningAuditProof:
    def __init__(self, path, source):
        self.path, self.source = path.resolve(), source
        self.seal = self.check()

    def check(self):
        try:
            log = self.path.parent / _LOG_FILENAME
            raw = self.path.read_bytes()
            proof = json.loads(raw)
            seal = hashlib.sha256(raw).hexdigest()
            passed = _passed_tests(log)
            if (
                proof["kind"] != AUDIT_KIND
                or proof["status"] != "passed"
                or proof["command"] != list(AUDIT_COMMAND)
                or type(proof["exit_code"]) is not int
                or proof["exit_code"] != 0
                or proof["before"] != self.source
                or proof["after"] != self.source
                or proof["tools"] != audit_tools()
                or passed <= 0
                or proof["passed_tests"] != passed
                or proof["log_sha256"] != sha(log)
                or seal != getattr(self, "seal", seal)
            ):
                raise ValueError("Incomplete, changed or foreign Learning audit result")
            return seal
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise PermissionError(
                "A complete passing exact-source Learning audit is required before model contact"
            ) from error


class LiveLearning(CodexCliProvider):
    """Apply the two proofs and one-use allowance at the production CLI transport boundary."""

    def __init__(
        self,
        output,
        native_proof,
        audit_proof,
        fingerprint,
        required_checks,
        *,
        allowance,
        required_checkpoints=(),
    ):
        if allowance != ALLOWANCE:
            raise PermissionError("The new synthetic Tamarind Learning allowance is required")
        self.claim = allowance_claim(allowance)
        if self.claim.exists():
            raise PermissionError("The Tamarind Learning allowance was already used")
        self._fingerprint = fingerprint
        scope = self._scope = json.loads(json.dumps(fingerprint()))
        self.audit = _LearningAuditProof(audit_proof, scope["source"])
        self.proof = DispatchProof(
            native_proof,
            lambda: scope,
            required_checks,
            kind=KIND,
            required_checkpoints=required_checkpoints,
        )
        self.cli = scope["executable"]
        self.deadline = time.monotonic() + RUN_WINDOW
        self.counts = Counter()
        self._claimed = False
        self._contact_lock = Lock()
        self.calls = AskCalls(
            output / "model",
            calls=MAX_CONTACTS,
            input_bytes=INPUT_BYTES,
            input_tokens=INPUT_TOKENS,
            before_contact=self.check,
        )
        super().__init__(
            CodexCliConfig(
                executable=self.cli,
                model=MODEL,
                reasoning_effort=EFFORT,
                timeout_seconds=TIMEOUT,
            ),
            runner=self.invoke,
            tool_runner=self.invoke,
            stage_preflight=self._preflight,
        )

    def check(self):
        if time.monotonic() >= self.deadline:
            raise PermissionError("The Tamarind Learning model contact window expired")
        if self._fingerprint() != self._scope:
            raise PermissionError("The audited Tamarind Learning source or configuration changed")
        self.proof.check()
        self.audit.check()

    def _preflight(self, stage):
        lane = STAGES.get(stage)
        if lane is None or self.counts[lane] >= LIMITS[lane]:
            raise PermissionError("The model stage is outside the Tamarind Learning allowance")
        self.calls.stage_preflight(stage)
        return lane

    def invoke(self, command, prompt, workspace, timeout, environment=None, abort=None):
        schema = Path(command[command.index("--output-schema") + 1])
        stage = schema.name.removesuffix("-response.schema.json")
        if tuple(command[:2]) != (self.cli, "exec") or not 0 < timeout <= TIMEOUT:
            raise PermissionError("The model command is outside the Tamarind Learning allowance")

        def check_abort():
            if abort is not None:
                abort()
            if time.monotonic() >= self.deadline:
                raise PermissionError("The Tamarind Learning model contact window expired")

        with self._contact_lock:
            self.calls.check_host_contact()
            lane = self._preflight(stage)
            if not self._claimed:
                self.claim.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                try:
                    with self.claim.open("x") as stream:
                        json.dump(
                            {
                                "allowance": ALLOWANCE,
                                "model_output": str(self.calls.directory),
                                "audit_proof_sha256": self.audit.seal,
                                "native_proof_sha256": sha(self.proof.path),
                            },
                            stream,
                        )
                        stream.flush()
                        os.fsync(stream.fileno())
                except FileExistsError as error:
                    raise PermissionError(
                        "The Tamarind Learning allowance was already used"
                    ) from error
                self._claimed = True
            try:
                return self.calls.invoke(
                    command,
                    prompt,
                    workspace,
                    timeout,
                    environment,
                    check_abort,
                )
            finally:
                spent = int(self.calls.budget.snapshot()["physical_calls"] or 0)
                self.counts[lane] += spent - sum(self.counts.values())

    def usage(self):
        return self.calls.budget.snapshot() | {"contacts_by_stage": dict(self.counts)}

    def close(self):
        self.calls.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("operation", choices=("audit",))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    return record_learning_audit(args.output)


if __name__ == "__main__":
    raise SystemExit(main())
