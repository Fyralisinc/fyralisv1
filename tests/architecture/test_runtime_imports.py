"""Keep evaluation harnesses out of normal runtime imports."""

import subprocess
import sys


def test_runtime_and_source_import_do_not_load_evaluation() -> None:
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; import fyralis.app; import fyralis.app.source_trial; "
            "assert not any(name.startswith('fyralis_evaluation') for name in sys.modules)",
        ],
        check=True,
    )
