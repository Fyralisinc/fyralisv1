"""Rehearse the portable pilot with a local synthetic manufacturer and two signed-in roles."""

import argparse
import importlib
import sys
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("release", type=Path, help="Archive-expanded release with release.json")
    parser.add_argument(
        "output", type=Path, help="New directory for receipts and browser screenshots"
    )
    parser.add_argument("--native-only", action="store_true", help="Exercise HTTP without Chrome")
    parser.add_argument(
        "--skip-permission-tests", action="store_true",
        help="Run the positive journeys without the explicit permission scenarios",
    )
    args = parser.parse_args()
    source = Path(__file__).resolve().parents[1]
    release = args.release.resolve()
    if release == source:
        parser.error("Supply the archive-expanded release and its locked Python environment")
    package = importlib.import_module("fyralis")
    if Path(package.__file__).resolve() != release / "src/fyralis/__init__.py":
        parser.error(
            "Run this command with the Python environment installed for this exact release"
        )
    sys.path.insert(0, str(release))
    sys.path.insert(1, str(source))
    from tests.support.packaged_pilot.rehearsal import rehearse

    rehearse(
        release, args.output.resolve(), native_only=args.native_only,
        exercise_permissions=not args.skip_permission_tests,
    )


if __name__ == "__main__":
    main()
