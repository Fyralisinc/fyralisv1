"""Contract-only Phase 0 harness; not a production application entrypoint."""

from dataclasses import dataclass

from fyralis.connectors import SyntheticConnector
from fyralis.providers import ScriptedProvider
from fyralis.semantic_loop import NoChangeCall, SemanticTurnResponse
from fyralis_evaluation.fakes import CanonicalReaderFake
from fyralis_evaluation.reference_memory import ReferenceMemory


@dataclass(frozen=True)
class Phase0Application:
    connector: SyntheticConnector
    provider: ScriptedProvider
    canonical_reader: CanonicalReaderFake
    reference_memory: ReferenceMemory


def compose_phase0() -> Phase0Application:
    """Compose contract-complete fakes only; no runtime component is implied."""

    return Phase0Application(
        connector=SyntheticConnector(pages=()),
        provider=ScriptedProvider(
            responses=(
                SemanticTurnResponse(
                    calls=(NoChangeCall(reason="Phase 0 no-op composition"),),
                ),
            )
        ),
        canonical_reader=CanonicalReaderFake(),
        reference_memory=ReferenceMemory(),
    )
