"""Source-bound mechanical admission. Passing proof never grants inference authority."""

import hashlib
import json
from pathlib import Path
from typing import Any

CHECKS = (
    "media_loop",
    "native_loop",
    "contracts",
    "architecture",
    "typing",
    "frontend",
    "frontend_build",
    "preservation",
)


def source_files(root: Path, *, installed: bool = False) -> dict[str, str]:
    # A verified installation ships runtime resources, not company-bearing test/evaluation
    # fixtures. Qualification records both closures; development canaries require the full one.
    paths: set[Path] = set()
    for directory in (
        "src/fyralis",
        "migrations",
        "plugins/web/client/src",
        "plugins/web/client/public",
        "deploy/release",
        "plugins/web/python/src",
        "plugins/whatsapp/python/src",
        "plugins/sap_b1/python/src",
    ):
        for p in (root / directory).rglob("*"):
            if (
                not p.is_file()
                or "__pycache__" in p.parts
                or p.suffix in {".pyc", ".pyo"}
                or p.name == ".DS_Store"
            ):
                continue
            relative = p.relative_to(root)
            if (
                installed
                and relative.parts[:4] == ("plugins", "web", "client", "src")
                and (
                    "prototypes" in relative.parts[4:]
                    or "test" in relative.parts[4:]
                    or ".test." in p.name
                )
            ):
                continue
            paths.add(p)
    runtime_inputs = (
        "README.md",
        "pyproject.toml",
        "uv.lock",
        "plugins/web/python/pyproject.toml",
        "plugins/whatsapp/python/pyproject.toml",
        "plugins/sap_b1/python/pyproject.toml",
        "scripts/gateway_plugin_build.py",
        "scripts/build_gateway_bundle.py",
        "scripts/run_whatsapp_gateway_core.py",
        "plugins/web/client/package.json",
        "plugins/web/client/package-lock.json",
        "plugins/web/client/index.html",
        "plugins/web/client/vite.config.ts",
        "plugins/web/client/tsconfig.json",
        "plugins/web/client/tsconfig.app.json",
        "plugins/web/client/tsconfig.node.json",
        "scripts/serve_company_preview.py",
        "scripts/serve_company_work_team.py",
        "scripts/work_system_gate.py",
        "scripts/qualify_goal_work_loop.py",
        "scripts/qualify_unfamiliar_company_work.py",
        "scripts/qualification_dependencies.py",
        "scripts/browser_origin.py",
        "scripts/company_host_config.py",
        "scripts/company_human_processing.py",
        "scripts/company_release.py",
        "scripts/prepare_company_release.py",
        "scripts/company_work_preview.py",
        "scripts/compact_database_history.py",
        "scripts/migrate.py",
        "scripts/check_package.py",
    )
    paths.update(root / p for p in runtime_inputs)
    if not installed:
        for directory in ("tests", "fyralis_evaluation"):
            paths.update(
                p
                for p in (root / directory).rglob("*")
                if p.is_file() and p.suffix in {".py", ".sql", ".json"}
            )
        paths.update(
            root / p
            for p in (
                "plugins/web/client/media-proof.html",
                "scripts/qualify_human_inquiries.py",
                "scripts/run_contextual_walkthrough.py",
                "scripts/run_alpen_human_inquiry.py",
                "scripts/support/alpen_inquiry_inputs.py",
                "scripts/run_human_inquiry_live.py",
                "architecture/runtime_paths.json",
                "scripts/check_consolidation_preservation.py",
                "scripts/consolidation_guarantees.json",
                "architecture/public_api_snapshot.json",
                "architecture/dependencies.json",
            )
        )
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)
    }


class HumanInquiryDispatchGate:
    def __init__(self, proof: Path, runtime_root: Path, *, installed: bool = False):
        self.proof, self.root, self.installed = proof, runtime_root, installed

    def __call__(self) -> None:
        try:
            data: dict[str, Any] = json.loads(self.proof.read_text())
            if data.get("schema_version") != "human-inquiry-native-proof-v1":
                raise ValueError("unknown proof version")
            if any(data.get("checks", {}).get(key) is not True for key in CHECKS):
                raise ValueError("missing or failed native qualification")
            if data.get(
                "installed_source_files" if self.installed else "source_files"
            ) != source_files(self.root, installed=self.installed):
                raise ValueError("stale or foreign source proof")
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise PermissionError("Human inquiry dispatch refused: " + str(error)) from error
