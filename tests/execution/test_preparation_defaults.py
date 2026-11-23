from tests.execution.test_grounding import admission_database as admission_database
from tests.execution.test_parameterized_preparation import command, installed
from tests.execution.test_work import work_database as work_database
from tests.tools.test_actions import action_database as action_database
from tests.tools.test_dispatch import P


def test_new_work_defaults_respect_grants_and_preserve_admitted_replay(admission_database):
    work, builder, state, _, _ = installed(admission_database)
    original = work.prepare_command(P, command("original"))
    builder.new_work_limits = (2, 3)
    assert work.prepare_command(P, command("original")) == original
    new = work.prepare_command(P, command("new-defaults"))
    assert (new.request.max_model_calls, new.request.max_tool_calls) == (2, 3)
    builder.new_work_limits = (100, 100)
    capped = work.prepare_command(P, command("still-grant-bounded"))
    assert (capped.request.max_model_calls, capped.request.max_tool_calls) == (8, 4)
    assert not state["calls"]
