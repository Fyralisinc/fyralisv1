"""Source-bound mechanical admission. Passing proof never grants inference authority."""

import hashlib
import json
from pathlib import Path
from typing import Any

CHECKS = ("native_loop", "contracts", "architecture", "typing", "frontend", "preservation")


def source_files(root: Path) -> dict[str, str]:
    paths: list[Path] = []
    for directory in ("src/fyralis", "migrations", "web/src", "tests", "fyralis_evaluation"):
        paths.extend(
            p
            for p in (root / directory).rglob("*")
            if p.is_file() and p.suffix in {".py", ".sql", ".json", ".ts", ".tsx", ".css"}
        )
    paths.extend(
        root / p
        for p in (
            "tests/capabilities/test_human_inquiry_loop.py",
            "tests/capabilities/test_inquiry_loop.py",
            "scripts/qualify_human_inquiries.py",
            "scripts/serve_company_preview.py",
            "scripts/company_host_config.py",
            "scripts/check_consolidation_preservation.py",
            "scripts/consolidation_guarantees.json",
            "pyproject.toml",
            "architecture/public_api_snapshot.json",
            "architecture/dependencies.json",
            "deploy/release/migrations.sha256",
        )
    )
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(paths)
    }


class HumanInquiryDispatchGate:
    def __init__(self, proof: Path, runtime_root: Path):
        self.proof, self.root = proof, runtime_root

    def __call__(self) -> None:
        try:
            data: dict[str, Any] = json.loads(self.proof.read_text())
            if data.get("schema_version") != "human-inquiry-native-proof-v1":
                raise ValueError("unknown proof version")
            if any(data.get("checks", {}).get(key) is not True for key in CHECKS):
                raise ValueError("missing or failed native qualification")
            if data.get("source_files") != source_files(self.root):
                raise ValueError("stale or foreign source proof")
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise PermissionError("Human inquiry dispatch refused: " + str(error)) from error
