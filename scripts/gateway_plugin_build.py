"""Build controlled plugin wheels from one exact root candidate; no independent releases."""

import ast
import hashlib
import json
import tempfile
from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface
from hatchling.metadata.plugin.interface import MetadataHookInterface


def candidate(project_root):
    root = Path(project_root).resolve().parents[2]
    core = root / "src/fyralis"
    if not (core / "gateway/compatibility.py").is_file():
        raise ValueError(
            "Gateway plugin wheels require the matching complete Fyralis source candidate"
        )
    module = ast.parse((core / "__init__.py").read_text())
    version = next(
        ast.literal_eval(node.value)
        for node in module.body
        if isinstance(node, ast.Assign)
        and any(
            isinstance(target, ast.Name) and target.id == "__version__" for target in node.targets
        )
    )
    digest = hashlib.sha256()
    for path in sorted(core.rglob("*.py")):
        digest.update(path.relative_to(core).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    return {"version": version, "python_sources_sha256": digest.hexdigest()}


class CustomMetadataHook(MetadataHookInterface):
    def update(self, metadata):
        pin = candidate(self.root)
        metadata["version"] = pin["version"]
        metadata["dependencies"] = [f"fyralis=={pin['version']}"]


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version, build_data):
        if self.target_name != "wheel":
            raise ValueError(
                "Gateway plugins use controlled candidate wheels only; source distributions are not supported"
            )
        pin = candidate(self.root)
        (package,) = (Path(self.root) / "src").iterdir()
        self._temporary = tempfile.TemporaryDirectory(prefix="fyralis-plugin-pin-")
        path = Path(self._temporary.name) / "_core_pin.json"
        path.write_text(json.dumps(pin, sort_keys=True) + "\n")
        build_data.setdefault("force_include", {})[str(path)] = package.name + "/_core_pin.json"

    def finalize(self, version, build_data, artifact_path):
        self._temporary.cleanup()
