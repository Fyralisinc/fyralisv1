from __future__ import annotations

import argparse
import json
import os
import sys
from collections.abc import Sequence
from typing import TextIO


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="fyralis")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("version")

    release = commands.add_parser("release")
    release_commands = release.add_subparsers(dest="release_command", required=True)
    release_commands.add_parser("inspect")

    migrations = commands.add_parser("migrations")
    migration_commands = migrations.add_subparsers(dest="migration_command", required=True)
    migration_commands.add_parser("inspect")
    migration_commands.add_parser("apply")
    return parser


def _print_json(value: object, output: TextIO) -> None:
    print(json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")), file=output)


def main(
    argv: Sequence[str] | None = None,
    *,
    stdout: TextIO | None = None,
    stderr: TextIO | None = None,
) -> int:
    output = stdout or sys.stdout
    error_output = stderr or sys.stderr
    args = _parser().parse_args(argv)

    if args.command == "version":
        from fyralis import __version__

        print(__version__, file=output)
        return 0
    if args.command == "release":
        from fyralis.app.release import runtime_release_inspection

        _print_json(runtime_release_inspection(), output)
        return 0
    if args.command == "migrations" and args.migration_command == "inspect":
        from fyralis.app.migrations import migration_inspection

        _print_json(migration_inspection(), output)
        return 0
    if args.command == "migrations" and args.migration_command == "apply":
        database_url = os.getenv("FYRALIS_DATABASE_URL")
        if not database_url:
            error_output.write("set FYRALIS_DATABASE_URL before applying migrations\n")
            raise SystemExit(2)
        import psycopg

        from fyralis.app.migrations import apply_migrations

        with psycopg.connect(database_url) as connection:
            apply_migrations(connection)
        print("migrations: PASS", file=output)
        return 0
    raise AssertionError("argparse accepted an unknown command")
