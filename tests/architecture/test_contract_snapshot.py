import json

from pydantic import BaseModel

from scripts.check_contract_snapshot import (
    PUBLIC_MODELS,
    PUBLIC_PACKAGES,
    SNAPSHOT,
    current_snapshot,
    exported_contract_models,
)


def test_public_contract_snapshot_matches() -> None:
    assert json.loads(SNAPSHOT.read_text()) == current_snapshot()


def test_every_exported_pydantic_contract_is_snapshotted() -> None:
    assert "ingestion" in PUBLIC_PACKAGES
    snapshotted = {f"{model.__module__}.{model.__name__}" for model in PUBLIC_MODELS}
    exported = {
        f"{model.__module__}.{model.__name__}"
        for model in exported_contract_models()
        if issubclass(model, BaseModel)
    }

    assert exported <= snapshotted


def test_nested_contract_definitions_are_self_contained() -> None:
    snapshot = current_snapshot()
    context = snapshot["fyralis.retrieval.types.ContextBundle"]

    assert "$defs" in context
    assert "RunHandle" in context["$defs"]
