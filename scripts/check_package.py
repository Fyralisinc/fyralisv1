"""Build and verify the installed product outside the source checkout."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    with tempfile.TemporaryDirectory(prefix="fyralis-package-") as directory:
        subprocess.run(["uv", "build", "--wheel", "--out-dir", directory], cwd=ROOT, check=True)
        (wheel,) = Path(directory).glob("*.whl")
        with ZipFile(wheel) as archive:
            assert not any("/evaluation/" in name for name in archive.namelist())
            manifest = json.loads((ROOT / "migrations/manifest.json").read_text())
            paths = [
                "manifest.json",
                *(path for component in manifest["components"] for path in component["migrations"]),
            ]
            for path in paths:
                assert (
                    archive.read("fyralis/migrations/" + path)
                    == (ROOT / "migrations" / path).read_bytes()
                )
        subprocess.run(
            [
                sys.executable,
                "-I",
                "-c",
                "import sys; sys.path.insert(0,sys.argv[1]); "
                "import fyralis.app; from fyralis.app.migrations import load_migration_bundle; "
                "assert sys.argv[1] in fyralis.app.__file__; "
                "assert load_migration_bundle().origin == 'package'; "
                "assert not any(n.startswith(('fyralis_evaluation','fyralis.evaluation')) "
                "for n in sys.modules)",
                str(wheel),
            ],
            cwd=directory,
            check=True,
        )
    print("installed product: PASS (migrations included; evaluation excluded)")


if __name__ == "__main__":
    main()
