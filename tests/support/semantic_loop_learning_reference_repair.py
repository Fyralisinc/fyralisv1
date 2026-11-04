"""Shared scenario builders; contains no test cases."""

from fyralis.semantic_loop.scientific_learning import (
    PostgresScientificLearningLoop,
)


def restart(loop):
    return PostgresScientificLearningLoop(
        loop._connect,
        loop._model,
        loop._object_states,
        loop._state_writer,
        loop._investigations,
        clock=loop._clock,
    )
