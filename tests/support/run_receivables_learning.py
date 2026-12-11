"""Qualify and run a bounded synthetic receivables Learning pass on local PostgreSQL."""

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4
from xml.etree.ElementTree import ParseError

import psycopg
import pytest
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from fyralis.app.receivables_case_evidence import SOURCE
from fyralis.foundation import EvidenceId, ObjectId, RunId
from fyralis.retrieval import RetrievalSnapshot
from fyralis.semantic_loop import ScientificLearningFrontierRequest, ScientificLearningSeedRequest
from fyralis.providers import CodexCliConfig, CodexCliProvider
from scripts.migrate import apply_migrations
from scripts.serve_company_preview import AskCalls
from tests.product.test_receivables_learning import CASES, LIVE_PLUGIN
from tests.support.jagadamba_model import MODEL, REASONING_EFFORT
from tests.support.jagadamba_photo_rehearsal import _one_pass
from tests.support.taught_followups_rehearsal import ROOT, Journey, scope

TEST = "tests/product/test_receivables_learning.py::test_native_collection_learning"
AUDIT = ("make", "-j", "2", "test-learning-audit")
JOURNEY = Journey(TEST, LIVE_PLUGIN, (), ())
TIMEOUT = 240
MAX_OBSERVATION_CONTACTS = 4
MAX_LEARNING_CONTACTS = 8
_POPEN = subprocess.Popen


def digest(content):
    return hashlib.sha256(content).hexdigest()


def snapshot(executable):
    runtime = scope(executable, JOURNEY)
    files = {
        path
        for directory in ("architecture", "scripts", "tests", "fyralis_evaluation")
        for path in (ROOT / directory).rglob("*")
        if path.is_file() and path.suffix in {".py", ".json", ".sql"}
    }
    files.update(ROOT / name for name in ("Makefile", "AGENTS.md"))
    guarantees = json.loads((ROOT / "scripts/consolidation_guarantees.json").read_text())
    for guarantee in guarantees["guarantees"]:
        for test in guarantee["tests"]:
            files.update(ROOT / item["path"] for item in test.get("fixture_files", ()))
    for path in sorted(files):
        runtime["source"][str(path.relative_to(ROOT))] = digest(path.read_bytes())
    return {
        "runtime": runtime,
        "timeout_seconds": TIMEOUT,
        "assimilation_allowance": len(CASES) * MAX_OBSERVATION_CONTACTS,
        "learning_allowance": MAX_LEARNING_CONTACTS,
    }


def write_json(path, value):
    pending = path.with_suffix(".tmp")
    pending.write_text(json.dumps(value, indent=2, ensure_ascii=False, default=str) + "\n")
    pending.replace(path)


def qualify(directory, executable):
    before = snapshot(executable)
    audit_log = directory / "audit.log"
    junit = directory / "intake-and-learning.xml"
    native_log = directory / "native.log"
    with audit_log.open("x") as result:
        audit = subprocess.run(
            AUDIT, cwd=ROOT, stdout=result, stderr=subprocess.STDOUT, check=False
        )
    with native_log.open("x") as result:
        native = subprocess.run(
            [
                sys.executable,
                "-m",
                "pytest",
                TEST,
                "-p",
                "no:cacheprovider",
                f"--junitxml={junit}",
                "--tb=short",
            ],
            cwd=ROOT,
            stdout=result,
            stderr=subprocess.STDOUT,
            check=False,
        )
    if audit.returncode != 0 or native.returncode != 0 or not _one_pass(junit):
        raise SystemExit("The source-bound Learning audit or native test failed. See the logs.")
    if before != snapshot(executable):
        raise SystemExit("Source changed during the Learning audit.")
    write_json(
        directory / "proof.json",
        {
            "kind": "native-receivables-learning-v1",
            "scope": before,
            "audit_command": AUDIT,
            "audit_exit_code": audit.returncode,
            "audit_log": digest(audit_log.read_bytes()),
            "native_exit_code": native.returncode,
            "native_junit": digest(junit.read_bytes()),
        },
    )


def require_proof(directory, executable):
    try:
        raw = (directory / "proof.json").read_bytes()
        proof = json.loads(raw)
        junit = directory / "intake-and-learning.xml"
        if (
            proof["kind"] != "native-receivables-learning-v1"
            or proof["audit_command"] != list(AUDIT)
            or type(proof["audit_exit_code"]) is not int
            or proof["audit_exit_code"] != 0
            or type(proof["native_exit_code"]) is not int
            or proof["native_exit_code"] != 0
            or proof["audit_log"] != digest((directory / "audit.log").read_bytes())
            or proof["native_junit"] != digest(junit.read_bytes())
            or not _one_pass(junit)
            or proof["scope"] != snapshot(executable)
        ):
            raise ValueError("Learning proof mismatch")
    except (OSError, KeyError, ValueError, TypeError, ParseError) as error:
        raise PermissionError("Missing, failed, stale or foreign Learning proof.") from error
    return digest(raw)


class LiveRun:
    def __init__(self, output, proof, executable, dsn, resume=None, accounting=None):
        self.output, self.proof, self.executable, self.dsn = output, proof, executable, dsn
        self.seal = require_proof(proof, executable)
        self.active = None
        self.evidence = set()
        self.resume = resume
        self.accounting = accounting or output
        self.workspace = self.accounting / "workspace"
        self.assimilation_calls = AskCalls(
            self.accounting / "assimilation",
            calls=len(CASES) * MAX_OBSERVATION_CONTACTS,
            resume=resume is not None,
            before_contact=self.check,
        )
        self.learning_calls = AskCalls(
            self.accounting / "learning",
            calls=MAX_LEARNING_CONTACTS,
            resume=resume is not None,
            before_contact=self.check,
        )
        config = CodexCliConfig(
            executable=str(executable),
            model=MODEL,
            reasoning_effort=REASONING_EFFORT,
            timeout_seconds=TIMEOUT,
        )

        def provider(phase, calls):
            def runner(command, prompt, workspace, timeout, environment=None, abort=None):
                return self.invoke(
                    calls, phase, command, prompt, workspace, timeout, environment, abort
                )

            return CodexCliProvider(config, runner=runner, tool_runner=runner)

        self.assimilation = provider("assimilation", self.assimilation_calls)
        self.learning = provider("learning", self.learning_calls)

    def connect(self):
        return psycopg.connect(self.dsn)

    def check(self):
        if require_proof(self.proof, self.executable) != self.seal:
            raise PermissionError("Learning proof changed during the run.")

    @contextmanager
    def observation(self, evidence):
        candidate = evidence.candidate
        identifier = str(evidence.evidence_id)
        if (
            self.active is not None
            or identifier in self.evidence
            or len(self.evidence) >= len(CASES)
            or str(candidate.tenant_id) != "jagadamba-analytics-qa"
            or candidate.source_instance_id != SOURCE
            or ":observation:" not in candidate.source_item_key
        ):
            raise PermissionError("Only the five synthetic signed observations are admitted.")
        self.evidence.add(identifier)
        self.active = "assimilation"
        self.remaining = MAX_OBSERVATION_CONTACTS
        try:
            yield
        finally:
            self.active = None

    @contextmanager
    def learning_pass(self, observations):
        observed_ids = {
            item["evidence_id"] for case in observations for item in case["observations"]
        }
        if (
            self.active is not None
            or observed_ids != self.evidence
            or len(observed_ids) != len(CASES)
        ):
            raise PermissionError("Learning requires all five assimilated observations.")
        remaining = MAX_LEARNING_CONTACTS - self.learning_calls.budget.usage.physical_calls
        self.active, self.remaining = "learning", remaining
        try:
            yield
        finally:
            self.active = None

    def acknowledge_host_repair(self, runtime, operator, witness):
        """Resume the exact saved five-case pass after a verified locator defect."""
        self.check()
        error = self.prior_job
        if [case["invoice"] for case in witness] != [case[1] for case in CASES]:
            raise PermissionError("Recovery requires the exact five signed cases in order.")
        for case in witness:
            (item,) = case["observations"]
            record = runtime.evidence.get_for_grounding(
                operator.tenant_id, EvidenceId(item["evidence_id"]), operator
            )
            if record is None or (
                record.candidate.source_instance_id != SOURCE
                or ":observation:" not in record.candidate.source_item_key
                or record.candidate.content != item["content"]
            ):
                raise PermissionError("Recovery lost its original signed observation.")
            self.evidence.add(item["evidence_id"])

        loop = runtime.scientific_learning_loop
        worker = runtime.learning_worker
        assert loop is not None and worker is not None
        job_id = error["job_id"]
        scope = {
            "tenant_id": operator.tenant_id,
            "principal": operator,
            "learning_scope": error["learning_scope"],
            "observed_through_sequence": error["observed_through_sequence"],
        }
        frontier = ScientificLearningFrontierRequest(**scope, learning_run_id=RunId(job_id))
        seed = ScientificLearningSeedRequest(
            **scope,
            snapshot=RetrievalSnapshot.model_validate_json(json.dumps(error["snapshot"])),
            fallback_owner_object_id=ObjectId(error["fallback_owner_object_id"]),
        )
        selected = tuple(error["frontier"]["seed_ids"])
        completed = {item["seed_id"]: item for item in error["seed_outcomes"]}
        pending = tuple(seed_id for seed_id in selected if seed_id not in completed)
        if not pending:
            raise PermissionError("Recovery requires unfinished research.")
        with self.connect() as connection:
            job = connection.execute(
                "SELECT status,batch_ids FROM semantic_runs.background_learning_jobs "
                "WHERE tenant_id=%s AND job_id=%s",
                (str(operator.tenant_id), job_id),
            ).fetchone()
            questions = connection.execute(
                "SELECT seed_id,status,terminal_outcome FROM semantic_runs.learning_seeds "
                "WHERE tenant_id=%s AND learning_run_id=%s ORDER BY seed_ordinal",
                (str(operator.tenant_id), job_id),
            ).fetchall()
            responses = connection.execute(
                "SELECT count(*) FROM semantic_runs.attempts WHERE tenant_id=%s "
                "AND semantic_run_id=ANY(%s) AND (response_digest IS NOT NULL OR status<>'inflight')",
                (str(operator.tenant_id), list(pending)),
            ).fetchone()
        if (
            not job
            or job[0] != "failed"
            or len(job[1]) != len(CASES)
            or tuple(row[0] for row in questions) != selected
            or any(
                (status != "completed" or durable != completed[seed_id])
                if seed_id in completed
                else (status not in ("queued", "testing") or durable is not None)
                for seed_id, status, durable in questions
            )
            or responses != (0,)
        ):
            raise PermissionError(
                "Recovery requires the acknowledged questions before publication."
            )
        checkpoint = loop._checkpoint_native_budget(
            frontier,
            selected,
            {
                "tool": "verified_host_repair",
                "arguments": {
                    "failure": error["error_type"],
                    "source_bound_proof": self.seal,
                },
            },
        )
        assert checkpoint["checkpoint"]["reason"] == "host_repair", checkpoint
        paused = loop._finish_native_pass(frontier, seed, replayed=True)
        assert paused.status == "budget_paused" and paused.paused_seed_ids == pending
        handoff = worker.resume_failed(operator, job_id, max_passes=1)
        assert (
            handoff["status"] == "budget_paused" and handoff["checkpoint_reason"] == "host_repair"
        )
        self.save("recovered-checkpoint", handoff)
        return job_id

    def invoke(self, calls, phase, command, prompt, workspace, timeout, environment, abort):
        self.check()
        if (
            self.active != phase
            or self.remaining <= 0
            or tuple(command[:2]) != (str(self.executable), "exec")
        ):
            raise PermissionError(
                "This provider contact is outside the admitted Learning rehearsal."
            )
        self.remaining -= 1
        launched = False

        def launch(arguments, *args, **kwargs):
            nonlocal launched
            self.check()
            if launched or tuple(arguments) != tuple(command):
                raise PermissionError("The admitted contact permits one native model process.")
            launched = True
            return _POPEN(arguments, *args, **kwargs)

        with patch.object(subprocess, "Popen", launch):
            return calls.invoke(command, prompt, workspace, timeout, environment, abort)

    def save(self, stem, value):
        write_json(self.output / f"{stem}.json", value)

    def close(self):
        self.assimilation_calls.close()
        self.learning_calls.close()


def execute(directory, proof, executable, resume=None):
    require_proof(proof, executable)
    admin_dsn = os.environ["FYRALIS_TEST_ADMIN_DSN"]
    admin_target = conninfo_to_dict(admin_dsn)
    if (
        not Path(admin_target.get("host", "")).is_absolute()
        or admin_target.get("dbname") != "postgres"
    ):
        raise PermissionError("Set FYRALIS_TEST_ADMIN_DSN to the isolated local PostgreSQL socket.")
    accounting = None
    if resume:
        previous = json.loads((resume / "database.json").read_text())
        database, oid = previous["database"], previous["oid"]
        error = json.loads((resume / "worker-result.json").read_text())
        custody = resume / "allowance-custody.json"
        accounting = (
            Path(json.loads(custody.read_text())["directory"]).resolve()
            if custody.exists()
            else resume
        )
        original = json.loads((accounting / "database.json").read_text())
        known_defect = (
            error.get("error_type") == "ValidationError"
            and "workspace-artifact:" in error.get("error", "")
        ) or (
            error.get("error_type") == "ValueError"
            and error.get("error") == "Exploration closed after final submission"
        )
        if (
            not re.fullmatch(r"fyralis_receivables_learning_[0-9a-f]{12}", database)
            or previous["retired"] is not False
            or type(oid) is not int
            or original != previous
            or not (accounting / "workspace" / "erp-receivables").is_dir()
            or error.get("status") != "failed"
            or not known_defect
            or _one_pass(resume / "live.xml")
        ):
            raise PermissionError("Select the retained rehearsal for a verified host defect.")
        for phase in ("assimilation", "learning"):
            usage = json.loads((accounting / phase / "accounting.json").read_text())["usage"]
            if any(
                usage[key] != 0
                for key in (
                    "in_flight_calls",
                    "reserved_input_tokens",
                    "unknown_input_calls",
                )
            ):
                raise PermissionError("The previous contact usage must be fully settled.")
        with psycopg.connect(admin_dsn, autocommit=True) as admin:
            if admin.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (database,)
            ).fetchone() != (oid,):
                raise PermissionError("Recovery database identity changed.")
    else:
        database = f"fyralis_receivables_learning_{uuid4().hex[:12]}"
        with psycopg.connect(admin_dsn, autocommit=True) as admin:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))
            oid = admin.execute(
                "SELECT oid FROM pg_database WHERE datname=%s", (database,)
            ).fetchone()[0]
    dsn = make_conninfo(admin_dsn, dbname=database)
    write_json(directory / "database.json", {"database": database, "oid": oid, "retired": False})
    if resume is None:
        with psycopg.connect(dsn) as connection:
            apply_migrations(connection)
    model = LiveRun(directory, proof, executable, dsn, resume, accounting)
    if resume:
        model.prior_job = error
        model.save("allowance-custody", {"directory": str(accounting), "reused": True})

    class Registration:
        def pytest_configure(self, config):
            config.pluginmanager.register(model, LIVE_PLUGIN)

    try:
        result = pytest.main(
            [TEST, "--tb=short", "-p", "no:cacheprovider", f"--junitxml={directory / 'live.xml'}"],
            plugins=[Registration()],
        )
    finally:
        model.close()
    if result != 0 or not _one_pass(directory / "live.xml"):
        return int(result) or 1
    with psycopg.connect(admin_dsn, autocommit=True) as admin:
        current = admin.execute(
            "SELECT oid FROM pg_database WHERE datname=%s", (database,)
        ).fetchone()
        if current != (oid,):
            raise RuntimeError("Owned Learning database changed identity. It was retained.")
        admin.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(database)))
    write_json(directory / "database.json", {"database": database, "oid": oid, "retired": True})
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument(
        "--proof", type=Path, help="Run live using the exact passing audit directory."
    )
    parser.add_argument(
        "--resume-host-repair",
        type=Path,
        help="Reopen the retained artifact-locator rehearsal within its original allowance.",
    )
    args = parser.parse_args()
    if args.resume_host_repair and not args.proof:
        parser.error("Host repair requires the passing audit for the repaired source.")
    available = shutil.which(CodexCliConfig().executable)
    if not available:
        parser.error("The configured model CLI is unavailable.")
    executable = Path(available).resolve(strict=True)
    os.umask(0o077)
    directory = args.output.resolve()
    directory.mkdir(parents=True, exist_ok=False)
    if args.proof:
        return execute(
            directory,
            args.proof.resolve(),
            executable,
            args.resume_host_repair.resolve() if args.resume_host_repair else None,
        )
    qualify(directory, executable)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
