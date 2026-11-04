"""Consumer checks over a cloned persisted trajectory; never supplies ideal State or answers."""

import argparse
import hashlib
import json
import uuid
from datetime import datetime
from pathlib import Path

import psycopg
from psycopg import sql

from fyralis.answering import QuestionRequest
from fyralis.foundation import PrincipalContext, PrincipalId, RunId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider, OpenAIEmbeddingTransport
from fyralis_evaluation.companyyear import (
    CompanyYearCorpusExecutor,
    CorpusExecutionConfig,
    MutableCorpusClock,
)
from scripts.run_changing_company_story import RecordingTransport
from scripts.run_rook_demo import Embeddings, write

QUESTIONS = (
    (
        "broad",
        "Who owns Anchor delivery now? What is Priya doing and who still leads Loom research?",
    ),
    ("delivery", "Who owns Anchor delivery now?"),
    (
        "person",
        (
            "What is Priya Nair's cancellation pairing arrangement, including its "
            "expected duration and what was actually confirmed?"
        ),
    ),
    (
        "history",
        (
            "How did Anchor delivery ownership and Priya Nair's cancellation "
            "pairing change between the initial July allocation and July 16? "
            "Distinguish proposals from confirmations."
        ),
    ),
    (
        "source",
        (
            "What exact words did Evan Brooks use in the July 15 confirmation "
            "concerning his Quarry review commitment and the QRY-32 staffing request? "
            "Quote the source."
        ),
    ),
)
QUESTIONS += (
    (
        "recovery",
        "What exact words did Evan Brooks use in his July 15 confirmation "
        "about his Quarry review commitment and the QRY-32 staffing request? Quote the source.",
    ),
)


def run_questions(connect, provider, embeddings, tenant, output, *, selected=QUESTIONS):
    clock = MutableCorpusClock(datetime.fromisoformat("2026-07-17T23:59:59+00:00"))
    config = CorpusExecutionConfig(
        bootstrap_max_characters=100_000,
        max_search_rounds=2,
        search_max_characters=100_000,
        provider_id="continuity-qa",
        model_version="gpt-5.6-sol",
    )
    executor = CompanyYearCorpusExecutor.compose(
        connect,
        clock=clock,
        config=config,
        model=provider,
        state_embedding_transport=embeddings,
    )
    results = []
    for key, question in selected:
        request = QuestionRequest(
            tenant_id=tenant,
            question_run_id=RunId("continuity-qa-" + key),
            principal=PrincipalContext(
                tenant_id=tenant,
                principal_id=PrincipalId("question-continuity"),
                policy_version=1,
            ),
            question=question,
            config=config.semantic_config().model_copy(
                update={
                    "bootstrap_max_characters": 256 if key == "recovery" else 100_000,
                }
            ),
        )
        answer = executor.application.answering.ask(request)
        before = (provider._runner.calls, embeddings.calls)
        replay = executor.application.answering.ask(
            request.model_copy(update={"snapshot": answer.snapshot})
        )
        if not replay.replayed or before != (provider._runner.calls, embeddings.calls):
            raise RuntimeError("QA replay made an extra model or embedding call")
        result = dict(
            question=question, answer=answer.model_dump(mode="json"), replay_call_free=True
        )
        write(output / (key + ".json"), result)
        results.append(result)
        print(json.dumps(dict(question=key, searches=answer.searches)), flush=True)
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--trajectory", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--authorize-live", action="store_true")
    parser.add_argument("--max-calls", type=int, default=20)
    parser.add_argument("--case", choices=[q[0] for q in QUESTIONS])
    parser.add_argument("--max-embedding-calls", type=int, default=30)
    args = parser.parse_args()
    if not args.authorize_live:
        parser.error("Live qualification requires --authorize-live")
    origin = json.loads((args.trajectory / "frozen.json").read_text())
    if not json.loads((args.trajectory / "result.json").read_text())["completed"]:
        parser.error("QA requires a completed trajectory")
    embedding_transport = OpenAIEmbeddingTransport()
    args.output.mkdir(parents=True, exist_ok=False)
    database = "fyralis_continuity_qa_" + uuid.uuid4().hex[:12]
    write(
        args.output / "frozen.json",
        dict(
            database=database,
            source_database=origin["database"],
            tenant=origin["tenant"],
            questions=[q for q in QUESTIONS if args.case is None or q[0] == args.case],
            recovery_bootstrap_characters=256,
            max_calls=args.max_calls,
            embedding_cap=args.max_embedding_calls,
            runner_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            runtime_hashes={
                str(p.relative_to(Path(__file__).resolve().parents[1])): hashlib.sha256(
                    p.read_bytes()
                ).hexdigest()
                for p in (Path(__file__).resolve().parents[1] / "src").rglob("*.py")
            },
            proof_boundary=(
                "ordinary QA on cloned supplied-identity component trajectory; no new assimilation"
            ),
        ),
    )
    (args.output / "runner.py").write_bytes(Path(__file__).read_bytes())
    with psycopg.connect("postgresql:///postgres", autocommit=True) as admin:
        admin.execute(
            sql.SQL("CREATE DATABASE {} TEMPLATE {}").format(
                sql.Identifier(database),
                sql.Identifier(origin["database"]),
            )
        )
    transport = RecordingTransport(args.output, limit=args.max_calls)
    provider = CodexCliProvider(
        CodexCliConfig(model="gpt-5.6-sol", reasoning_effort="medium", timeout_seconds=300),
        runner=transport,
    )
    embeddings = Embeddings(args.output, args.max_embedding_calls, embedding_transport)
    try:
        run_questions(
            lambda: psycopg.connect("postgresql:///" + database),
            provider,
            embeddings,
            TenantId(origin["tenant"]),
            args.output,
            selected=tuple(q for q in QUESTIONS if args.case is None or q[0] == args.case),
        )
    except Exception as error:
        write(
            args.output / "result.json",
            dict(completed=False, error=repr(error), calls=transport.calls),
        )
        raise
    write(
        args.output / "result.json",
        dict(completed=True, calls=transport.calls, embedding_calls=embeddings.calls),
    )


if __name__ == "__main__":
    main()
