"""Version and migration inspection for the Jagadamba application wheel."""

import argparse
import json
from collections.abc import Sequence

from fyralis import __version__
from fyralis.app.migrations import load_migration_bundle


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fyralis")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("version")
    migrations = commands.add_parser("migrations")
    migrations.add_subparsers(dest="action", required=True).add_parser("inspect")
    if parser.parse_args(argv).command == "version":
        print(__version__)
    else:
        bundle = load_migration_bundle()
        print(
            json.dumps(
                {
                    "migration_count": bundle.migration_count,
                    "migration_set_digest": bundle.migration_set_digest,
                }
            )
        )
    return 0
