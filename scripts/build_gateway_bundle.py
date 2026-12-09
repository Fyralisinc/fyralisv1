"""Keep the existing controlled root-wheel release input while installing explicit plugins."""

import subprocess
import sys
import tempfile
from pathlib import Path

from hatchling.builders.hooks.plugin.interface import BuildHookInterface

PLUGINS = ("web", "whatsapp", "sap_b1")


class CustomBuildHook(BuildHookInterface):
    def initialize(self, version, build_data):
        root = Path(self.root)
        if self.target_name == "sdist":
            # Explicit build inputs make wheel-from-root-sdist independent of VCS
            # discovery. Do not include Node dependencies, vendor SDKs or outputs.
            for script in ("build_gateway_bundle.py", "gateway_plugin_build.py"):
                path = root / "scripts" / script
                build_data.setdefault("force_include", {})[str(path)] = "scripts/" + script
            for plugin in PLUGINS:
                directory = root / "plugins" / plugin / "python"
                for path in directory.rglob("*"):
                    if (
                        path.is_file()
                        and "__pycache__" not in path.parts
                        and (path.suffix == ".py" or path.name in {"pyproject.toml", "README.md"})
                    ):
                        build_data.setdefault("force_include", {})[str(path)] = path.relative_to(
                            root
                        ).as_posix()
            return
        if self.target_name != "wheel":
            return
        self._temporary = tempfile.TemporaryDirectory(prefix="fyralis-bundled-plugins-")
        directory = Path(self._temporary.name)
        for plugin in PLUGINS:
            result = subprocess.run(
                [sys.executable, "-m", "hatchling", "build", "-t", "wheel", "-d", str(directory)],
                cwd=root / "plugins" / plugin / "python",
                capture_output=True,
                text=True,
            )
            if result.returncode:
                raise RuntimeError(f"The {plugin} plugin wheel failed: {result.stderr}")
        wheels = tuple(directory.glob("*.whl"))
        if len(wheels) != len(PLUGINS):
            raise RuntimeError("The exact three trusted plugin wheels were not built")
        for wheel in wheels:
            build_data.setdefault("force_include", {})[str(wheel)] = (
                "fyralis/gateway_plugins/" + wheel.name
            )

    def finalize(self, version, build_data, artifact_path):
        if hasattr(self, "_temporary"):
            self._temporary.cleanup()
