from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from fyralis.app.compose import (
        Phase0Application,
        RuntimeApplication,
        compose_phase0,
        compose_runtime,
    )

__all__ = ["Phase0Application", "RuntimeApplication", "compose_phase0", "compose_runtime"]


def __getattr__(name: str) -> object:
    if name not in __all__:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    from fyralis.app.compose import (
        Phase0Application,
        RuntimeApplication,
        compose_phase0,
        compose_runtime,
    )

    return {
        "Phase0Application": Phase0Application,
        "RuntimeApplication": RuntimeApplication,
        "compose_phase0": compose_phase0,
        "compose_runtime": compose_runtime,
    }[name]
