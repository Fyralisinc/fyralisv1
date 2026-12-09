"""Candidate pins check installed plugins before native ownership is acquired."""

import hashlib
import json
from pathlib import Path

import fyralis


def core_candidate_digest(root: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(root.rglob("*.py")):
        digest.update(path.relative_to(root).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return digest.hexdigest()


def verify_plugin_candidate(module_file: str) -> None:
    package = Path(module_file).resolve().parent
    core = Path(fyralis.__file__).resolve().parent
    pin_path = package / "_core_pin.json"
    if not pin_path.is_file():
        # Editable checkout development is one explicitly shared candidate, not a
        # fallback for an unpinned installed package.
        repository = core.parent.parent
        if (
            core.parent.name == "src"
            and (repository / "pyproject.toml").is_file()
            and package.is_relative_to(repository / "plugins")
        ):
            return
        raise ImportError("The installed gateway plugin is missing its exact core candidate pin")
    pin = json.loads(pin_path.read_text())
    if pin != {
        "version": fyralis.__version__,
        "python_sources_sha256": core_candidate_digest(core),
    }:
        raise ImportError(
            "The gateway plugin and installed core candidate differ; install matching wheels"
        )
