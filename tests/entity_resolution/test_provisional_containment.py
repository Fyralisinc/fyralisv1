import json
from pathlib import Path

from pydantic import BaseModel

import fyralis.answering as answering
import fyralis.memory as memory
import fyralis.objects as objects
import fyralis.retrieval as retrieval
import fyralis.semantic_loop as semantic_loop

ROOT = Path(__file__).resolve().parents[2]
CANONICAL_SOURCE_PACKAGES = (
    "answering",
    "memory",
    "objects",
    "retrieval",
    "semantic_loop",
)


def test_no_canonical_public_contract_can_carry_a_provisional_identity() -> None:
    canonical_packages = (objects, memory, retrieval, semantic_loop, answering)
    violations: list[str] = []
    for package in canonical_packages:
        for export_name in package.__all__:
            value = getattr(package, export_name)
            if not isinstance(value, type) or not issubclass(value, BaseModel):
                continue
            schema = json.dumps(value.model_json_schema(mode="validation"), sort_keys=True)
            if "provisional_identity_id" in schema:
                violations.append(f"{package.__name__}.{export_name}")

    assert violations == []


def test_no_canonical_implementation_imports_or_stores_provisional_identity() -> None:
    violations: list[str] = []
    for package_name in CANONICAL_SOURCE_PACKAGES:
        for path in (ROOT / "src" / "fyralis" / package_name).rglob("*.py"):
            source = path.read_text(encoding="utf-8")
            if "ProvisionalIdentity" in source or "provisional_identity" in source:
                violations.append(str(path.relative_to(ROOT)))

    assert violations == []
