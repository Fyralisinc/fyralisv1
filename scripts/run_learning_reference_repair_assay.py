"""Two explicitly authorized live repair calls; no full-story rerun or existing DB mutation.

First: the saved real malformed-ID packet. Second: controlled proposal rejection through the real
Scientific runtime, with a live patch call, normal admission, persisted write and call-free replay.
The original second-case proposal/discovery are scripted controls, not live semantic qualification.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.evidence import EvidenceLedger
from fyralis.foundation import FrozenClock, TenantId
from fyralis.objects import ObjectRegistry
from fyralis.providers import CodexCliConfig, CodexCliProvider
from fyralis.providers.codex_transport import CodexCliProtocolError
from fyralis.semantic_loop import learning_compat
from fyralis.semantic_loop.learning_reference_repair import prepare_reference_repair
from fyralis.semantic_loop.scientific_learning import (
    LearningHypothesisRequest,
    PostgresScientificLearningLoop,
    validate_learning_assessment_references,
)
from scripts.migrate import apply_migrations
from scripts.run_changing_company_story import RecordingTransport, source_digest
from tests.support.semantic_loop_scientific_learning import ScientificModel, _runtime

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests/semantic_loop/fixtures/learning_reference_repair"


def write(path, value):
    path.write_text(json.dumps(value, indent=2) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authorize-live", action="store_true")
    args = parser.parse_args()
    if not args.authorize_live:
        parser.error("requires --authorize-live; exactly two model calls are allowed")
    run = (
        ROOT
        / "artifacts/evaluation/learning-reference-repair-v1"
        / datetime.now(UTC).strftime("live-%Y%m%dT%H%M%SZ")
    )
    run.mkdir(parents=True)
    digest = source_digest()
    fixtures = [
        FIXTURE / "request.json",
        FIXTURE / "rejected.json",
        ROOT / "tests/semantic_loop/test_scientific_learning.py",
        ROOT / "tests/semantic_loop/test_learning_runtime.py",
    ]
    write(
        run / "freeze.json",
        {
            "runtime_digest": digest,
            "commit": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
            "physical_call_limit": 2,
            "fixture_hashes": {
                str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in fixtures
            },
        },
    )
    transport = RecordingTransport(run, limit=2)
    provider = CodexCliProvider(
        CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=300),
        runner=transport,
    )
    database = None
    receipt = {"completed": False, "physical_call_limit": 2, "runtime_digest": digest}
    try:
        request = LearningHypothesisRequest.model_validate_json(
            (FIXTURE / "request.json").read_text()
        )
        repair = prepare_reference_repair(request, (FIXTURE / "rejected.json").read_bytes())
        assert repair is not None
        request = request.model_copy(update={"repair": repair})
        response = provider.test_learning_hypothesis(request)
        validate_learning_assessment_references(request, response)
        write(run / "saved-packet-result.json", response.model_dump(mode="json"))
        print(json.dumps({"saved_packet_repaired": True, "calls": transport.calls}), flush=True)

        database = "fyralis_reference_repair_" + uuid.uuid4().hex[:12]
        with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
            admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(database)))

        def connect():
            return psycopg.connect("postgresql:///" + database)

        with connect() as c:
            apply_migrations(c)
        instant = datetime(2026, 8, 9, 12, tzinfo=UTC)
        ledger = EvidenceLedger(connect, clock=FrozenClock(instant))
        registry = ObjectRegistry(connect, ledger, clock=FrozenClock(instant))

        class ControlledProposal(ScientificModel):
            def __init__(self):
                super().__init__(write=True)

            def test_learning_hypothesis(self, q):
                if q.repair is not None:
                    self.hypothesis_requests.append(q)
                    return provider.test_learning_hypothesis(q)
                output = super().test_learning_hypothesis(q)
                observed = q.trajectories[0].entries[0].entry_version_id
                invalid = output.model_copy(
                    update={
                        "assessment": output.assessment.model_copy(
                            update={"related_entry_version_ids": (observed[:-1],)}
                        )
                    }
                )
                write(run / "runtime-injected-rejection.json", invalid.model_dump(mode="json"))
                raise CodexCliProtocolError(
                    "Controlled unissued State reference",
                    diagnostic_response_bytes=invalid.model_dump_json().encode(),
                )

        model = ControlledProposal()
        loop, frontier, seed = _runtime(
            connect, instant, ledger, registry, TenantId("reference-repair-live-control"), model
        )
        discovered = learning_compat.run_frontier_once(loop, frontier)
        seed = seed.model_copy(update={"seed_id": discovered.seed_ids[0]})
        outcome = learning_compat.run_next_seed(loop, seed)
        assert (
            outcome is not None
            and outcome.disposition == "learned_belief"
            and outcome.provider_calls == 2
        )
        before = transport.calls
        fresh = PostgresScientificLearningLoop(
            connect,
            model,
            loop._object_states,
            loop._state_writer,
            loop._investigations,
            clock=loop._clock,
        )
        replay = learning_compat.run_next_seed(fresh, seed)
        assert replay is not None and replay.replayed and transport.calls == before == 2
        with connect() as c:
            count = c.execute(
                "SELECT count(*) FROM semantic_runs.object_local_state_entry_versions "
                "WHERE formation_mode='synthesized'"
            ).fetchone()[0]
            journal = c.execute(
                "SELECT repair_journal,response_json FROM semantic_runs.attempts "
                "WHERE semantic_run_id=%s",
                (seed.seed_id,),
            ).fetchone()
            calls = c.execute(
                "SELECT semantic_calls FROM semantic_runs.runs WHERE semantic_run_id=%s",
                (seed.seed_id,),
            ).fetchone()[0]
        assert count == 1 and calls == 2 and journal[0]["status"] == "completed"
        write(
            run / "runtime-result.json",
            {
                "outcome": outcome.model_dump(mode="json"),
                "repair_journal": journal[0],
                "final_response": journal[1],
                "synthesized_entries": count,
                "journaled_calls_including_injected_original": calls,
                "replay_call_free": True,
            },
        )
        receipt.update(completed=True, saved_packet_preserved=True, runtime_write_and_replay=True)
    except Exception as error:
        receipt["error"] = repr(error)
        raise
    finally:
        if database is not None:
            subprocess.run(
                ["pg_dump", "--format=custom", "--file", str(run / "database.dump"), database],
                check=True,
            )
        receipt.update(
            physical_calls=transport.calls,
            database=database,
            source_unchanged=source_digest() == digest,
        )
        write(run / "receipt.json", receipt)
        write(
            run / "manifest.json",
            {
                str(p.relative_to(run)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in run.rglob("*")
                if p.is_file() and p.name != "manifest.json"
            },
        )
        print(json.dumps({"run": str(run), **receipt}), flush=True)


if __name__ == "__main__":
    main()
