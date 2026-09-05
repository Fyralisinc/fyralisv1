"""Run provider-free, explicitly selected Slack/Notion trial control stages."""

import argparse
import os
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import psycopg
from psycopg import Connection

from fyralis.app.source_trial import (
    TrialScriptedThinkControllerV1,
    TrialThinkControlsV1,
    TrialThinkPlannerV1,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    preflight = commands.add_parser("think-preflight", help="freeze provider-free batch controls")
    scripted = commands.add_parser("think-scripted", help="run the bounded no-change model fake")
    for command in (preflight, scripted):
        command.add_argument("--database-url-env", required=True)
        command.add_argument("--output", type=Path, required=True)
    preflight.add_argument("--import-receipt", type=Path, required=True)
    preflight.add_argument("--import-receipt-sha256", required=True)
    preflight.add_argument("--batch-size", type=int, default=10)
    preflight.add_argument("--prompt-character-limit", type=int, default=60_000)
    preflight.add_argument("--maximum-stage-batches", type=int, choices=(1, 5, 25), default=1)
    scripted.add_argument("--preflight-receipt", type=Path, required=True)
    scripted.add_argument("--preflight-receipt-sha256", required=True)
    scripted.add_argument("--batch-limit", type=int, required=True)
    return parser


def _connect(database_url: str) -> Callable[[], Connection[Any]]:
    return lambda: psycopg.connect(database_url)


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        database_url = os.environ[args.database_url_env]
    except KeyError:
        raise SystemExit("configured database environment variable is absent") from None
    if args.command == "think-preflight":
        controls = TrialThinkControlsV1(
            assimilation_batch_size=args.batch_size,
            rendered_prompt_character_limit=args.prompt_character_limit,
            maximum_stage_batches=args.maximum_stage_batches,
        )
        TrialThinkPlannerV1(_connect(database_url)).freeze(
            args.import_receipt,
            args.import_receipt_sha256,
            controls,
            args.output,
        )
    else:
        TrialScriptedThinkControllerV1(_connect(database_url)).run(
            args.preflight_receipt,
            args.preflight_receipt_sha256,
            args.output,
            batch_limit=args.batch_limit,
        )
    print(f"wrote content-free receipt: {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
