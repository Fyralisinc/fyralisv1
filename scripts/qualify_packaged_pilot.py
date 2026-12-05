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
        "--journey",
        choices=("standard", "jagadamba-abc", "jagadamba-text", "jagadamba-shared-ask"),
        default="standard",
    )
    parser.add_argument(
        "--model-mode", choices=("deterministic", "real", "real-reuse"), default="deterministic"
    )
    parser.add_argument("--proof", type=Path, help="Passing deterministic Jagadamba receipt")
    parser.add_argument(
        "--skip-permission-tests",
        action="store_true",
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
    if args.journey in {"jagadamba-abc", "jagadamba-text", "jagadamba-shared-ask"}:
        if args.native_only or args.skip_permission_tests:
            parser.error("Jagadamba A/B/C requires the signed browser and permission assertions")
        if (args.model_mode != "deterministic") != (args.proof is not None):
            parser.error("Only real-model Jagadamba requires a deterministic --proof")
        if args.model_mode == "real-reuse" and args.journey != "jagadamba-text":
            parser.error("Real-model reuse requires the signed Ask journey")
        from tests.support.jagadamba_rehearsal import rehearse_jagadamba

        rehearse_jagadamba(
            release,
            args.output.resolve(),
            source=source,
            mode=args.model_mode,
            proof=args.proof,
            text_first=args.journey == "jagadamba-text",
            shared_ask=args.journey == "jagadamba-shared-ask",
        )
        return
    if args.model_mode != "deterministic" or args.proof:
        parser.error("Real-model qualification is available for the Jagadamba journey")
    from tests.support.packaged_pilot.rehearsal import rehearse

    rehearse(
        release,
        args.output.resolve(),
        native_only=args.native_only,
        exercise_permissions=not args.skip_permission_tests,
    )


if __name__ == "__main__":
    main()
