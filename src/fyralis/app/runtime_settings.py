"""Host-owned pilot defaults, edited by explicitly authorized operators.

Saving configuration never dispatches work, changes a grant or replenishes a ledger.
The active host keeps its startup snapshot; saved changes belong to the next startup.
"""

from __future__ import annotations

import fcntl
import os
from collections.abc import Callable
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Annotated, Any, Literal

from pydantic import Field, StrictInt, model_validator

from fyralis.foundation import Contract, PrincipalContext, TenantId
from fyralis.semantic_loop import SemanticExecutionConfig

Stage = Literal["assimilation", "ask", "goals", "learning"]
STAGES: tuple[Stage, ...] = ("assimilation", "ask", "goals", "learning")


def semantic_fields() -> dict[str, dict[str, Any]]:
    """Use the actual engine schema, including its supported ranges and defaults."""
    return {
        name: value
        for name, value in SemanticExecutionConfig.model_json_schema()["properties"].items()
        if value.get("type") == "integer"
    }


def _semantic_defaults() -> dict[Stage, dict[str, int]]:
    fields = semantic_fields()
    return {stage: {name: item["default"] for name, item in fields.items()} for stage in STAGES}


class AutomationSettings(Contract):
    enabled: bool = False
    learning_every_batches: Annotated[StrictInt, Field(ge=1)] = Field(
        default=10,
        description="Completed batches since the last claim; a single-source job counts as one.",
    )
    learning_max_passes_per_cycle: Annotated[StrictInt, Field(ge=1, le=16)] = 1
    poll_seconds: Annotated[float, Field(gt=0, allow_inf_nan=False)] = 5
    lifetime_seconds: Annotated[StrictInt, Field(ge=1, le=3600)] = Field(
        default=3600,
        description="Stop new polling after this duration; admitted work settles before shutdown.",
    )
    run_work: bool = True
    run_learning: bool = True


class AssimilationSettings(Contract):
    batch_size: Annotated[StrictInt, Field(ge=1, le=100)] = 30
    max_attempts: Annotated[StrictInt, Field(ge=1, le=10)] = 2


class ProviderSettings(Contract):
    timeout_seconds: Annotated[float, Field(gt=0, allow_inf_nan=False)] = 240
    native_context_characters: Annotated[StrictInt, Field(ge=256)] = 100_000
    native_tool_calls: Annotated[StrictInt, Field(ge=1)] = Field(
        default=128, title="Native tools per Learning or Goal conversation"
    )
    response_bytes: Annotated[StrictInt, Field(ge=1)] = 1_000_000
    input_bytes: Annotated[StrictInt, Field(ge=1)] = 20_000_000
    input_tokens: Annotated[StrictInt, Field(ge=1)] = Field(
        default=2_000_000,
        description="Admission allowance for a new ledger; saving never refills existing spending.",
    )


class LearningSettings(Contract):
    min_transitions: Annotated[StrictInt, Field(ge=1, le=64)] = 1
    max_transitions: Annotated[StrictInt, Field(ge=3, le=64)] = 64

    @model_validator(mode="after")
    def ordered(self) -> LearningSettings:
        if self.min_transitions > self.max_transitions:
            raise ValueError("Learning minimum transitions must not exceed maximum transitions")
        return self


class WorkSettings(Contract):
    max_model_calls: Annotated[StrictInt, Field(ge=1, le=1000)] = 10
    max_tool_calls: Annotated[StrictInt, Field(ge=1, le=10000)] = 100


class RuntimeSettings(Contract):
    automation: AutomationSettings = Field(default_factory=AutomationSettings)
    assimilation: AssimilationSettings = Field(default_factory=AssimilationSettings)
    semantics: dict[Stage, dict[str, StrictInt]] = Field(default_factory=_semantic_defaults)
    provider: ProviderSettings = Field(default_factory=ProviderSettings)
    learning: LearningSettings = Field(default_factory=LearningSettings)
    work: WorkSettings = Field(default_factory=WorkSettings)

    @model_validator(mode="after")
    def valid_semantics(self) -> RuntimeSettings:
        if set(self.semantics) != set(STAGES):
            raise ValueError("Configure all four semantic stages")
        allowed = semantic_fields().keys()
        for stage, values in self.semantics.items():
            if values.keys() != allowed:
                raise ValueError(f"{stage}: use the declared semantic tuning fields")
            SemanticExecutionConfig.model_validate(values)
        return self

    def semantic_config(
        self, stage: Stage, base: SemanticExecutionConfig
    ) -> SemanticExecutionConfig:
        return SemanticExecutionConfig.model_validate(
            {
                **base.model_dump(mode="python"),
                **self.semantics[stage],
                "native_context_characters": self.provider.native_context_characters,
            }
        )


class SettingsDocument(Contract):
    revision: Annotated[StrictInt, Field(ge=0)] = 0
    settings: RuntimeSettings = Field(default_factory=RuntimeSettings)


class SettingsUpdate(Contract):
    expected_revision: Annotated[StrictInt, Field(ge=0)]
    changes: dict[str, bool | StrictInt | float] = Field(min_length=1, max_length=128)


class SettingsConflict(ValueError):
    pass


class RuntimeSettingsService:
    def __init__(
        self,
        path: Path,
        tenant: TenantId,
        authorize: Callable[[PrincipalContext], bool],
        *,
        defaults: RuntimeSettings | None = None,
    ) -> None:
        self.path, self.tenant, self.authorize = path, tenant, authorize
        self.defaults = defaults or RuntimeSettings()
        self.active = self._read()
        self.automation_status: Callable[[], dict[str, Any]] = lambda: {"status": "not_started"}

    def permitted(self, principal: PrincipalContext) -> bool:
        return principal.tenant_id == self.tenant and self.authorize(principal)

    def _require(self, principal: PrincipalContext) -> None:
        if not self.permitted(principal):
            raise PermissionError("Runtime settings management is not granted to this operator")

    def _read(self) -> SettingsDocument:
        try:
            raw = self.path.read_bytes()
        except FileNotFoundError:
            return SettingsDocument(settings=self.defaults)
        return SettingsDocument.model_validate_json(raw)

    def read(self, principal: PrincipalContext) -> dict[str, Any]:
        self._require(principal)
        saved = self._read()
        return {
            **saved.model_dump(mode="json"),
            "active_revision": self.active.revision,
            "active_settings": self.active.settings.model_dump(mode="json"),
            "restart_required": saved.settings != self.active.settings,
            "schema": RuntimeSettings.model_json_schema(),
            "semantic_fields": semantic_fields(),
            "automation_status": self.automation_status(),
        }

    def update(self, principal: PrincipalContext, request: SettingsUpdate) -> dict[str, Any]:
        self._require(principal)
        with self.path.with_suffix(self.path.suffix + ".lock").open("a+b") as lock:
            os.chmod(lock.name, 0o600)
            fcntl.flock(lock, fcntl.LOCK_EX)
            saved = self._read()
            if saved.revision != request.expected_revision:
                raise SettingsConflict(
                    "Settings changed. Read the current revision and retry your edits."
                )
            values = saved.settings.model_dump(mode="json")
            for key, value in request.changes.items():
                parts = key.split(".")
                parent = values
                for part in parts[:-1]:
                    if part not in parent or not isinstance(parent[part], dict):
                        raise ValueError(f"Unknown settings field: {key}")
                    parent = parent[part]
                if parts[-1] not in parent or isinstance(parent[parts[-1]], dict):
                    raise ValueError(f"Choose one declared settings field: {key}")
                parent[parts[-1]] = value
            updated = SettingsDocument(
                revision=saved.revision + 1, settings=RuntimeSettings.model_validate(values)
            )
            temporary: Path | None = None
            try:
                with NamedTemporaryFile(
                    mode="w", dir=self.path.parent, prefix=self.path.name + ".", delete=False
                ) as stream:
                    temporary = Path(stream.name)
                    stream.write(updated.model_dump_json(indent=2) + "\n")
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temporary, self.path)
                temporary = None
            finally:
                if temporary is not None:
                    temporary.unlink(missing_ok=True)
        return self.read(principal)
