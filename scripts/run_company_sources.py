#!/usr/bin/env python3
"""Import, preflight, understand and query one sealed company snapshot."""

import argparse
import json
import os
from pathlib import Path

import psycopg

from fyralis.answering import QuestionRequest
from fyralis.app import compose_runtime
from fyralis.app.company_sources import company_source_status, import_company_sources
from fyralis.app.source_trial import (
    TrialGroundingCatalogV1,
    TrialImportLimitsV1,
    TrialLiveThinkControllerV1,
    TrialThinkControlsV1,
    TrialThinkPlannerV1,
    TrialThinkPreflightV2,
    _atomic_receipt,
    _exact_receipt_bytes,
)
from fyralis.connectors.runtime import (
    JiraTrialObservationSpoolV2,
    TrialFileCustody,
    TrialObservationSpool,
)
from fyralis.evaluation import EvaluationOnlyModelAdapter
from fyralis.foundation import PrincipalContext, PrincipalId, RunId, TenantId
from fyralis.providers import CodexCliConfig, CodexCliProvider


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url-env", default="FYRALIS_DATABASE_URL")
    commands = parser.add_subparsers(dest="command", required=True)
    ingest = commands.add_parser("import", help="import every selected sealed source before Think")
    ingest.add_argument(
        "--input", nargs=2, action="append", required=True, metavar=("CAPTURE_ROOT", "SPOOL_ROOT")
    )
    ingest.add_argument("--output", type=Path, required=True)
    ingest.add_argument("--batch-size", type=int, default=10)
    ingest.add_argument("--max-observations", type=int, default=2_000_000)
    ingest.add_argument("--max-evidence", type=int, default=5_000_000)
    ingest.add_argument("--grounding-catalog", type=Path)
    preflight = commands.add_parser("preflight")
    preflight.add_argument("--import-receipt", type=Path, required=True)
    preflight.add_argument("--import-receipt-sha256", required=True)
    preflight.add_argument("--batch-size", type=int, default=10)
    preflight.add_argument("--prompt-character-limit", type=int, default=60_000)
    preflight.add_argument("--output", type=Path, required=True)
    think = commands.add_parser("think", help="run or resume exactly the frozen batches")
    status = commands.add_parser("status", help="show content-free frozen-run coverage")
    for command in (think, status):
        command.add_argument("--preflight", type=Path, required=True)
        command.add_argument("--preflight-sha256", required=True)
    think.add_argument("--output", type=Path, required=True)
    think.add_argument("--batch-limit", type=int)
    think.add_argument("--acknowledge-physical-call-ceiling", type=int, required=True)
    ask = commands.add_parser("ask", help="answer through current Retrieval and cited release")
    ask.add_argument("--tenant", required=True)
    ask.add_argument("--question-id", required=True, help="stable ID for this exact question")
    ask.add_argument("--question", required=True)
    ask.add_argument("--output", type=Path, required=True)
    ask.add_argument("--physical-call-limit", type=int, default=4)
    for command in (think, ask):
        command.add_argument("--authorize-model-data-egress", action="store_true", required=True)
        command.add_argument("--model", default="gpt-5.6-sol")
        command.add_argument("--reasoning-effort", default="medium")
    return parser


def _outside_repository(path: Path) -> None:
    if not path.is_absolute() or path.resolve().is_relative_to(Path(__file__).resolve().parents[1]):
        raise ValueError("company data and receipts require absolute paths outside the repository")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    database_url = os.environ.get(args.database_url_env)
    if not database_url:
        raise ValueError(f"set {args.database_url_env} to the isolated migrated company database")

    def connect():
        return psycopg.connect(database_url)

    for name in ("output", "preflight", "import_receipt", "grounding_catalog"):
        path = getattr(args, name, None)
        if path is not None:
            _outside_repository(path)
    if args.command == "import":
        spools = []
        for capture, normalized in args.input:
            _outside_repository(Path(capture))
            _outside_repository(Path(normalized))
            manifest = TrialFileCustody(Path(capture)).verify_sealed()
            if manifest.source_type == "jira":
                spools.append(JiraTrialObservationSpoolV2(Path(normalized), manifest))
            else:
                spools.append(TrialObservationSpool(Path(normalized), manifest))
        catalog = (
            None
            if args.grounding_catalog is None
            else TrialGroundingCatalogV1.model_validate_json(args.grounding_catalog.read_bytes())
        )
        result = import_company_sources(
            connect,
            tuple(spools),
            args.output,
            limits=TrialImportLimitsV1(
                assimilation_batch_size=args.batch_size,
                max_observations=args.max_observations,
                max_evidence=args.max_evidence,
            ),
            grounding_catalog=catalog,
        )
        print(
            f"Imported {result.evidence_count} Evidence "
            f"from {len(result.source_instance_ids)} sources"
        )
    elif args.command == "preflight":
        plan = TrialThinkPlannerV1(connect).freeze(
            args.import_receipt,
            args.import_receipt_sha256,
            TrialThinkControlsV1(
                assimilation_batch_size=args.batch_size,
                rendered_prompt_character_limit=args.prompt_character_limit,
            ),
            args.output,
        )
        print(
            f"Frozen {len(plan.batches)} batches; model call ceiling={plan.physical_call_ceiling}"
        )
    elif args.command in {"status", "think"}:
        plan = TrialThinkPreflightV2.model_validate_json(
            _exact_receipt_bytes(args.preflight, args.preflight_sha256, "preflight")
        )
        if args.command == "think":
            result = TrialLiveThinkControllerV1(
                connect,
                config=CodexCliConfig(model=args.model, reasoning_effort=args.reasoning_effort),
            ).run(
                args.preflight,
                args.preflight_sha256,
                args.output,
                data_egress_acknowledged=args.authorize_model_data_egress,
                acknowledged_physical_call_ceiling=args.acknowledge_physical_call_ceiling,
                batch_limit=args.batch_limit,
            )
            print(
                f"Completed batches={result.completed_batches}; "
                f"remaining={result.remaining_planned_batches}"
            )
        print(json.dumps(company_source_status(connect, plan), sort_keys=True))
    else:
        provider = CodexCliProvider(
            CodexCliConfig(model=args.model, reasoning_effort=args.reasoning_effort)
        )
        bounded = EvaluationOnlyModelAdapter(provider, physical_call_limit=args.physical_call_limit)
        app = compose_runtime(connect, bounded)
        tenant = TenantId(args.tenant)
        answer = app.answering.ask(
            QuestionRequest(
                tenant_id=tenant,
                question_run_id=RunId(args.question_id),
                principal=PrincipalContext(
                    tenant_id=tenant,
                    principal_id=PrincipalId("source-trial-live-think"),
                    policy_version=1,
                ),
                question=args.question,
            )
        )
        _atomic_receipt(args.output, answer.model_copy(update={"replayed": False}))
        print(answer.rendered_text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
